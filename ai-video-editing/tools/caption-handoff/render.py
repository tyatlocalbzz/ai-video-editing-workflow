"""Build a checked, local Premiere caption handoff from reviewed timeline cues."""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "caption"))

try:
    from caption_style import caption_runs
    from render_helper import FPS, render
except ModuleNotFoundError as error:
    if error.name != "PIL":
        raise
    raise SystemExit("Install Pillow in the active Python environment.") from error

SCHEMA = {"sequenceName", "cutRevision", "sequenceStartTimecode", "startFrame", "durationFrames", "cues"}
TC = re.compile(r"([0-9]{2}):([0-9]{2}):([0-9]{2}):([0-9]{2})")
DAY = 24 * 3600 * FPS
WIDTH, HEIGHT = 1080, 1920


def parse_timecode(value):
    match = TC.fullmatch(value) if isinstance(value, str) else None
    if match:
        hour, minute, second, frame = map(int, match.groups())
        if hour < 24 and minute < 60 and second < 60 and frame < FPS:
            return ((hour * 60 + minute) * 60 + second) * FPS + frame
    raise ValueError("Use a 30 fps non-drop-frame sequence start timecode such as 00:00:00:00.")


def timecode(frame):
    seconds, frame = divmod(frame, FPS)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}:{frame:02d}"


def validate(spec):
    if not isinstance(spec, dict) or set(spec) != SCHEMA:
        raise ValueError("Use the six top-level fields in the supplied cues.json.")
    for key in ("sequenceName", "cutRevision"):
        value = spec[key]
        if not isinstance(value, str) or not value.strip() or "\n" in value or "\r" in value:
            raise ValueError(f"Enter a single-line {key}.")
    start = spec["startFrame"]
    duration = spec["durationFrames"]
    if type(start) is not int or type(duration) is not int or start < 0 or not 1 <= duration <= 18000:
        raise ValueError("Use a nonnegative integer startFrame and 1 to 18000 durationFrames.")
    first = parse_timecode(spec["sequenceStartTimecode"]) + start
    if first + duration >= DAY:
        raise ValueError("Use a caption range that finishes before the sequence timecode wraps.")

    cues = spec["cues"]
    if not isinstance(cues, list) or not cues:
        raise ValueError("Enter at least one reviewed caption.")
    previous_end = 0
    for number, cue in enumerate(cues, 1):
        if not isinstance(cue, dict) or not {"startFrame", "endFrame", "text"} <= cue.keys() or (
            cue.keys() - {"startFrame", "endFrame", "text", "raised"}
        ):
            raise ValueError(f"Cue {number} needs startFrame, endFrame, and text, with optional raised.")
        left, right = cue["startFrame"], cue["endFrame"]
        if type(left) is not int or type(right) is not int or not previous_end <= left < right <= duration:
            raise ValueError(f"Cue {number} overlaps, is out of order, or sits outside the plate.")
        if "raised" in cue and type(cue["raised"]) is not bool:
            raise ValueError(f"Cue {number} raised must be true or false.")
        text = cue["text"]
        if not isinstance(text, str) or not text.strip() or len(text) > 240 or "\n" in text or "\r" in text:
            raise ValueError(f"Cue {number} needs one line of 1 to 240 characters.")
        try:
            runs = caption_runs(text)
        except ValueError as error:
            raise ValueError(f"Cue {number} has an unmatched emphasis marker.") from error
        if any(not part or "*" in part or "_" in part for part, _ in runs):
            raise ValueError(f"Cue {number} has an empty, nested, or unmatched emphasis marker.")
        if not "".join(part for part, _ in runs).strip():
            raise ValueError(f"Cue {number} has no visible text.")
        previous_end = right

    return first


def verify_movie(ffmpeg, path, duration, cues):
    command = [ffmpeg, "-nostdin", "-hide_banner", "-i", str(path)]
    probe = subprocess.run(
        command + ["-map", "0:v:0", "-c", "copy", "-progress", "pipe:1", "-nostats", "-f", "null", "-"],
        check=True, capture_output=True, text=True,
    )
    streams = re.findall(r"^\s+Stream #0:\d+(?:\[[^\]]+\])?: .+$",
                         probe.stderr.split("Stream mapping:")[0], re.MULTILINE)
    frame_counts = re.findall(r"^frame=(\d+)$", probe.stdout, re.MULTILINE)
    if len(streams) != 1 or not all(marker in streams[0] for marker in (
        "Video: prores", "ap4h", "yuva", f"{WIDTH}x{HEIGHT}", f"{FPS} fps",
    )) or not frame_counts or int(frame_counts[-1]) != duration:
        raise ValueError("Rendered MOV failed the ProRes 4444, alpha, dimensions, rate, or duration check.")

    first_caption = cues[0]["startFrame"]
    cursor = 0
    gap = None
    for cue in cues:
        if cursor < cue["startFrame"]:
            gap = cursor
            break
        cursor = cue["endFrame"]
    if gap is None and cursor < duration:
        gap = cursor

    samples = {first_caption: True}
    if gap is not None:
        samples[gap] = False
    select = "+".join(f"eq(n\\,{frame})" for frame in sorted(samples))
    alpha = subprocess.run(
        command + ["-loglevel", "error", "-vf", f"select={select},alphaextract,scale=64:64:flags=area,format=gray",
                   "-fps_mode", "passthrough", "-frames:v", str(len(samples)), "-f", "rawvideo", "pipe:1"],
        check=True, capture_output=True,
    ).stdout
    pixels = 64 * 64
    if len(alpha) != pixels * len(samples) or any(
        any(alpha[index * pixels:(index + 1) * pixels]) != samples[frame]
        for index, frame in enumerate(sorted(samples))
    ):
        raise ValueError("The MOV failed the visible-caption or transparent-gap check.")


def ffmpeg_path(explicit):
    if explicit:
        return explicit
    binary = shutil.which("ffmpeg")
    if binary:
        return binary
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except (ImportError, RuntimeError) as error:
        raise ValueError("FFmpeg is unavailable. Pass --ffmpeg with the local executable path.") from error


def build(input_file, output, ffmpeg):
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output folder so the previous handoff stays available.")
    if not output.parent.is_dir():
        raise ValueError("The output folder's parent must already exist.")
    spec = json.loads(input_file.read_text(encoding="utf-8"))
    first = validate(spec)
    duration = spec["durationFrames"]
    filename = f"{output.name} - Phrase Captions.mov"
    with tempfile.TemporaryDirectory(prefix=".phrase-captions-", dir=output.parent) as scratch:
        stage = Path(scratch) / "handoff"
        stage.mkdir()
        movie = stage / filename
        render({"width": WIDTH, "height": HEIGHT, "durationFrames": duration, "cues": spec["cues"]}, movie, ffmpeg)
        verify_movie(ffmpeg, movie, duration, spec["cues"])
        (stage / "cues.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (stage / "PLACEMENT.txt").write_text(
            f"Phrase Captions — Sales Script Reveal\n\n"
            f"Sequence  {spec['sequenceName']}\n"
            f"Picture revision  {spec['cutRevision']}\n"
            f"Place the start of {filename} at {timecode(first)}\n"
            f"End (exclusive)  {timecode(first + duration)}\n"
            f"Format  1080 × 1920, 30 fps non-drop-frame, ProRes 4444 alpha, {duration} frames, video only\n\n"
            f"Confirm the named sequence and picture revision. Import the MOV into Premiere.\n"
            f"Place it on a dedicated video track named Phrase Captions above picture.\n"
            f"For a correction with the same range, select the old timeline clip, select the new\n"
            f"MOV in the Project panel, then use Clip > Replace With Clip > From Bin.\n"
            f"If the range changed, remove the old overlay with regular Delete and place the\n"
            f"new plate at its stated start. Keep the previous handoff for rollback.\n"
            f"Confirm a single caption clip at the stated start and end. Keep the MOV and cues.json together.\n",
            encoding="utf-8",
        )
        if output.exists() or output.is_symlink():
            raise ValueError("The output folder appeared during rendering. Choose a different folder.")
        stage.rename(output)
    print(f"{output} | verified {duration} frames | place at {timecode(first)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cues", type=Path)
    parser.add_argument("output", type=Path, help="New handoff folder. Its parent must exist.")
    parser.add_argument("--ffmpeg")
    args = parser.parse_args()
    try:
        build(args.cues, args.output.absolute(), ffmpeg_path(args.ffmpeg))
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Caption handoff failed: {error}\n")


if __name__ == "__main__":
    main()
