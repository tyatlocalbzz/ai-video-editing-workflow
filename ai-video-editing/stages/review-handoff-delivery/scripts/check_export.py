"""Read-only timeline and signal checks. Findings require review, never auto-edit."""
import argparse
import hashlib
from urllib.parse import urlparse
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


def inside(rect, bounds):
    x, y, xx, yy = rect
    l, t, r, b = bounds
    return l <= x < xx <= r and t <= y < yy <= b


def inspect_plan(plan, fps, width, height):
    n, data = plan["frames"], plan["export_checks"]
    screen = [0, 0, width, height]
    spans = data.get("sources", [])
    if not spans:
        yield "unchecked source reuse"
    seen = {}
    for source, start, end in spans:
        if not source or not 0 <= start < end:
            yield f"invalid source range {source} {start}-{end}"
            continue
        for a, b in seen.setdefault(source, []):
            if start < b and end > a:
                yield f"review reuse {source} {max(start,a)}-{min(end,b)}"
                break
        seen[source].append((start, end))
    if "expect_hook" not in data:
        yield "unchecked hook requirement"
    if "cues" not in data:
        yield "unchecked text"
        return
    cues = sorted(data["cues"], key=lambda c: c["in"])
    hooks = [c for c in cues if c["kind"] == "hook"]
    if hooks or data.get("expect_hook"):
        start = data.get("hook_start_frame", 0)
        if type(start) is not int or not 0 <= start < n:
            yield "invalid hook start"
            start = 0
        stop = start + round(fps * Fraction(str(data.get("hook_seconds", 15))))
        if stop <= start or stop > n:
            yield "hook duration outside runtime"
        cursor = start
        for c in hooks:
            if c["in"] != cursor:
                yield f"hook gap or overlap at {cursor}"
            cursor = c["out"]
        if cursor != stop:
            yield f"hook ends at {cursor}, expected {stop}"
    for i, c in enumerate(cues):
        a, b = c["in"], c["out"]
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= n:
            yield f"invalid text range at {a}"
        if c["kind"] == "speech":
            if not c.get("spoken"):
                yield f"unchecked speech timing at {a}"
            else:
                first, last = c["spoken"]
                if not 0 <= first < last <= n or max(abs(a-first), abs(b-last)) > data.get("tolerance", 2):
                    yield f"speech timing at {a}"
        box = c.get("box")
        if not box:
            yield f"unchecked text position at {a}"
            continue
        if not inside(box, screen) or not inside(box, c.get("safe", data.get("safe", screen))):
            yield f"text outside frame or safe area at {a}"
        for other in cues[:i] + data.get("protect", []):
            if a < other["out"] and b > other["in"] and other.get("box"):
                x, y, r, d = box
                l, t, xx, yy = other["box"]
                if max(x,l) < min(r,xx) and max(y,t) < min(d,yy):
                    yield f"text collision at {max(a,other['in'])}"


def fading(values, floor):
    import numpy as np
    for length in (5, 10, 20, 40):
        if len(values) < length:
            continue
        x = np.asarray(values[-length:])
        if x[0] > floor and x[-1] < .23*x[0] and np.mean(np.diff(x) <= .04*x[0]) >= .75:
            return True
    return False


def inspect_audio(y, joins, fps, rate=16000):
    import numpy as np
    # Compare 100 ms near each boundary to earlier material, allowing AAC error.
    block = rate // 10
    for frame in sorted(set(joins)):
        p = round(frame*rate/fps)
        if not 0 < p < len(y):
            continue
        around = np.abs(np.diff(y[max(0,p-480):p+480]))
        if around.size and np.max(around) > max(.13, 12*np.mean(around)):
            yield f"possible audio click at {frame}"
        for shift in (0, -block, block):
            start = p + shift
            sample = y[start:start+block] if start >= 0 else []
            history = y[max(0,start-2*rate):start]
            if len(sample) != block or len(history) < block or np.std(sample) < .008:
                continue
            window = np.cumsum(np.r_[0., history.astype(float)**2])
            energy = window[block:]-window[:-block]
            corr = np.correlate(history, sample, 'valid')
            if np.max(corr / np.sqrt(np.maximum(energy,1e-9)*np.dot(sample,sample))) > .965:
                yield f"possible repeated audio near {frame}"
                break
    tail = y[-2*rate:]
    unit = rate//20
    if len(tail) >= 5*unit:
        rms = np.sqrt(np.mean(tail[len(tail)%unit:].reshape(-1,unit)**2, axis=1))
        if fading(rms, .006):
            yield "possible audio fade at end"


def stem_flags(samples, joins, fps):
    return {int(item.split()[-1]) for item in inspect_audio(samples, joins, fps)
            if item.startswith("possible repeated audio near ")}


def classify_repeats(issues, voice, music, joins, fps):
    """Keep each timestamp. Correlation around a cut is a lead, not a verdict."""
    speech = stem_flags(voice, joins, fps)
    score = stem_flags(music, joins, fps)
    for item in issues:
        if item.startswith("possible repeated audio near "):
            frame = int(item.split()[-1])
            if frame in speech:
                item = f"possible repeated dialogue near {frame}"
            elif frame in score:
                item = f"repeat also in music only near {frame}"
        yield item


def sound(path):
    import numpy as np
    pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", "-nostdin",
        "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"])
    return np.frombuffer(pcm, "<f4")


def summarize(issues):
    """Keep missing evidence and recurring warnings visible without hundreds of lines."""
    groups = ("unchecked speech timing at ", "repeat also in music only near ")
    grouped = []
    for prefix in groups:
        frames = [int(i[len(prefix):]) for i in issues if i.startswith(prefix)]
        if len(frames) > 1:
            grouped.append(prefix)
            yield f"{prefix.strip()} {len(frames)} locations (first frame {min(frames)})"
    for issue in issues:
        if not issue.startswith(tuple(grouped)):
            yield issue


def inspect_file(plan, video, dialogue=None, music=None):
    import numpy as np
    data = plan["export_checks"]
    meta = json.loads(subprocess.check_output([
        "ffprobe","-v","error","-show_streams","-of","json",str(video)]))
    v = next(s for s in meta["streams"] if s["codec_type"] == "video")
    fps = Fraction(v["avg_frame_rate"])
    count = int(v["nb_frames"]) if v.get("nb_frames") else None
    if count != plan["frames"] or fps != Fraction(str(data["fps"])):
        yield "frame count or cadence mismatch or unverified"
    yield from inspect_plan(plan, fps, v["width"], v["height"])
    def decode(*args):
        return subprocess.check_output(["ffmpeg","-v","error","-xerror","-nostdin",*args,"-"])
    # Decode only the end of the picture. Full decode and playback remain separate.
    pixels = decode("-sseof","-2","-i",str(video),"-map","0:v:0","-vf",
                    "fps=20,scale=32:18,format=gray","-f","rawvideo")
    levels = np.frombuffer(pixels,np.uint8).reshape(-1,576).mean(axis=1)
    if not len(levels):
        yield "unchecked picture tail"
    elif fading(levels, 16) or levels[-1] < 4:
        yield "possible picture fade or black ending"
    if any(s["codec_type"] == "audio" for s in meta["streams"]):
        signal = sound(video)
        if abs(len(signal)/16000-plan["frames"]/float(fps)) > .1:
            yield "audio duration mismatch"
        if "joins" not in plan:
            yield "unchecked audio joins"
        joins = plan.get("joins", [])
        issues = list(inspect_audio(signal, joins, fps))
        if dialogue and music:
            voice, score = sound(dialogue), sound(music)
            if max(abs(len(track)-len(signal)) for track in (voice, score)) > 1600:
                yield "stem duration mismatch, repeat attribution unchecked"
            else:
                issues = classify_repeats(issues, voice, score, joins, fps)
        yield from issues
    elif not data.get("silent"):
        yield "missing audio"


def audience(permissions):
    """Ignore order and display names. Do not log identities."""
    if not isinstance(permissions, list) or not permissions:
        return None
    grants = set()
    for p in permissions:
        kind, role = p.get("type"), p.get("role")
        if kind not in ("user", "group", "domain", "anyone") or not role:
            return None
        key = ("*" if kind=="anyone" else p.get("domain") if kind=="domain"
               else p.get("emailAddress") or p.get("id"))
        discovery = p.get("allowFileDiscovery") if kind in ("domain", "anyone") else None
        if not key or (kind in ("domain","anyone") and type(discovery) is not bool):
            return None
        grants.add((kind, key.casefold(), role, discovery))
    return grants


def verify_drive(video, meta, folder, expected=None):
    if not folder or meta.get("parent_ids") != [folder]:
        yield "Drive folder mismatch or unverified"
    expected = expected or {}
    if meta.get("title") != expected.get("title", video.name):
        yield "Drive filename changed"
    if not expected.get("id") or not meta.get("id"):
        yield "Drive file ID unchecked"
    elif meta["id"] != expected["id"]:
        yield "Drive file ID changed"
    url = urlparse(meta.get("url") or "")
    if (url.scheme != "https" or url.hostname != "drive.google.com"
            or url.path.rstrip("/") != f"/file/d/{meta.get('id')}/view"):
        yield "Drive direct link missing or inconsistent"
    before, now = (audience(m.get("permissions")) for m in (expected, meta))
    if before is None or now is None:
        yield "Drive permissions unchecked"
    elif before != now:
        yield "Drive permissions changed"
    if any(p.get("type") == "anyone" for p in meta.get("permissions") or []) and (
            not before or not any(g[0]=="anyone" for g in before)):
        yield "Drive access broader than verified scope (anyone)"
    key = "sha256" if meta.get("sha256_checksum") else "md5"
    h = hashlib.new(key)
    with video.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    if h.hexdigest() != meta.get(key+"_checksum") or str(video.stat().st_size) != str(meta.get("size")):
        yield "Drive bytes missing or different"


def arguments(with_drive=False):
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("video", type=Path)
    parser.add_argument("--dialogue", type=Path)
    parser.add_argument("--music", type=Path)
    if with_drive:
        parser.add_argument("metadata", nargs="?", type=Path)
        parser.add_argument("folder", nargs="?")
    args = parser.parse_args()
    if bool(args.dialogue) != bool(args.music):
        parser.error("supply both --dialogue and --music or neither")
    if with_drive and bool(args.metadata) != bool(args.folder):
        parser.error("supply both Drive metadata and expected folder or neither")
    return args


if __name__ == "__main__":
    args = arguments(with_drive=True)
    plan = json.loads(args.plan.read_text())
    issues = list(inspect_file(plan, args.video, args.dialogue, args.music))
    if args.metadata:
        issues.extend(verify_drive(args.video, json.loads(args.metadata.read_text()),
                                   args.folder, plan["export_checks"].get("drive")))
    print(json.dumps(dict(summary=list(summarize(issues)), findings=issues,
                          drive_checked=bool(args.metadata), playback_checked=False)))
    sys.exit(int(bool(issues)))
