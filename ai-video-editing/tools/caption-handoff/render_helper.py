"""Render the editing project's local job files to video-only alpha plates."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "caption"))
from caption_style import Captions, DEFAULT_BASELINE, WidescreenCaptions, expand_timeline

PROFILE_SIZES = {(1080, 1920), (1920, 1080)}
REQUEST = re.compile(r"([a-z0-9]{8,48})\.request\.json")
FPS = 30


def write_json(destination, data):
    temp = destination.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False) + "\n")
    temp.replace(destination)


def render(job, output, ffmpeg):
    width, height = job["width"], job["height"]
    length = job["durationFrames"]
    if (width, height) not in PROFILE_SIZES or type(length) is not int or not 1 <= length <= 18000:
        raise ValueError("Use a 1080p portrait or widescreen range up to ten minutes.")
    rows = []
    for cue in job["cues"]:
        text = cue["text"]
        if not isinstance(text, str) or len(text) > 240 or not text.strip():
            raise ValueError("Caption text must contain 1–240 characters.")
        baseline = DEFAULT_BASELINE if height > width else 735
        if cue.get("raised"):
            baseline -= 220 if height > width else 214
        size = 0
        if width > height:
            size = 64 if text.startswith("*") and text.endswith("*") and text.count("*") == 2 else 54
        elif text.startswith("*$") and text.endswith("*"):
            size = 82
        rows.append([cue["startFrame"], cue["endFrame"], text, baseline, size])

    frames = expand_timeline(FPS, length, rows)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        scratch = Path(scratch)
        captions = WidescreenCaptions(1080) if width > height else Captions(1080)
        captions.width, captions.height = width, height
        plate = scratch / "plate.mov"
        command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
                   "-pix_fmt", "rgba", "-s", f"{width}x{height}", "-r", str(FPS), "-i", "-",
                   "-an", "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", str(plate)]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
            try:
                with proc.stdin:
                    for cue in frames:
                        image = captions.frame(*cue) if cue else captions.frame()
                        proc.stdin.write(image.tobytes())
            except Exception:
                proc.terminate()
                raise
            if proc.wait():
                raise RuntimeError("FFmpeg could not render the caption plate.")
        plate.replace(output)


def process(request, ffmpeg):
    match = REQUEST.fullmatch(request.name)
    if not match or request.is_symlink() or request.stat().st_size > 2_000_000:
        return
    job_id = match[1]
    result = request.with_name(f"{job_id}.result.json")
    if result.exists():
        return
    try:
        data = json.loads(request.read_text())
    except (ValueError, OSError):
        return  # The panel may still be writing the request.

    output = request.with_name(f"caption-{job_id}.mov")
    try:
        render(data, output, ffmpeg)
    except Exception as error:
        write_json(result, {"error": str(error)})
        print(f"{job_id}: {error}", flush=True)
        return
    write_json(result, {"filename": output.name})
    print(output, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--ffmpeg", required=True)
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    if not args.jobs.is_dir():
        parser.error("Choose an existing job folder.")
    while True:
        for request in sorted(args.jobs.glob("*.request.json")):
            process(request, args.ffmpeg)
        if not args.watch:
            break
        time.sleep(1)


if __name__ == "__main__":
    main()
