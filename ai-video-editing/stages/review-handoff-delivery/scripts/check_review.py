"""Check an existing edit plan before describing its exact export as ready for approval."""
import hashlib
import json
import sys
from pathlib import Path

PASSES = ("picture", "sound", "muted", "continuity", "meaning", "packaging", "technical")

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()

def pending(plan, video):
    checks = plan.get("review", {})
    if not video.is_file() or not video.stat().st_size or checks.get("sha256") != digest(video):
        yield "missing or changed export"
    for check in PASSES:
        if checks.get(check) != "complete":
            yield check
    if not checks.get("version") or not checks.get("source_use"):
        yield "version or source-use evidence"
    blind = checks.get("blind", {})
    if not (blind.get("fresh") is True and blind.get("full_playback") is True
            and blind.get("response") and blind.get("recall") and blind.get("match") == "aligned"):
        yield "independent review"
    if not checks.get("visual_decision") or checks.get("visual_test") not in ("compared", "no optional layer"):
        yield "visual check"
    if not isinstance(plan.get("joins"), list) or not plan.get("frames") or not checks.get("timebase"):
        yield "missing cut map or timebase"
        return
    rows = checks.get("cuts", [])
    required = set(plan["joins"]) - {0, plan["frames"]}
    for frame in required:
        if type(frame) is not int or not 0 < frame < plan["frames"]:
            yield f"invalid boundary at {frame}"
        if frame + 1 in required and not any(r.get("frame") == frame and r.get("single_frame_verified") is True for r in rows):
            yield f"check single-frame interval at {frame}"
    if {r.get("frame") for r in rows} != required or len(rows) != len(required):
        yield "cut rows must match unique internal join frames"
    for row in rows:
        v, a = row.get("visibility"), row.get("awkwardness")
        if not ((type(v) is int and 1 <= v <= 5) or (v == "N/A" and row.get("audio_only") is True)):
            yield f"visibility at {row.get('frame')}"
        if type(a) is not int or not 1 <= a <= 5:
            yield f"awkwardness at {row.get('frame')}"
        if not row.get("decision") or row.get("replayed") is not True:
            yield f"decision or normal-speed replay at {row.get('frame')}"
    if checks.get("open_issues") != []:
        yield "unresolved or unreported issues"

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    from check_export import arguments, inspect_file, summarize
    args = arguments()
    plan, video = json.loads(args.plan.read_text()), args.video
    issues = list(pending(plan, video))
    if "export_checks" in plan and video.is_file():
        # Manual resolutions are evidence for this exact export only (digest above).
        reviewed = plan.get("review", {}).get("resolved_findings", {}) if "missing or changed export" not in issues else {}
        for finding in inspect_file(plan, video, args.dialogue, args.music):
            if not str(reviewed.get(finding) or "").strip():
                issues.append(finding)
    print("First cut. Pending: " + ", ".join(summarize(issues)) if issues else "Evidence complete for approval review. No approval or publishing action.")
    sys.exit(int(bool(issues)))
