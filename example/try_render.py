"""Create a clean and styled demonstration using generated media in a new folder."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

RENDERER = Path(__file__).resolve().parents[1] / "ai-video-editing/tools/portrait/render.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    folder.mkdir(parents=True, exist_ok=False)
    source = folder / "sample.mp4"
    subprocess.run([os.environ.get("FFMPEG", "ffmpeg"), "-v", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=360x640:rate=30", "-f", "lavfi", "-i", "sine=frequency=220",
                    "-af", "volume=0.15", "-t", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(source)], check=True)
    plan = {"preset": "teaching-portrait-v1", "source": source.name, "width": 720, "fps": 30,
            "ranges": [[6, 84], [90, 138]], "hook": {"lines": ["Did the second", "test improve?"], "end_frame": 44},
            "cues": [[12, 44, "Start with a *baseline*"], [64, 78, "Test again"], [100, 132, "Now compare *both*"]],
            "visuals": [{"kind": "progress-comparison", "source_frames": [12, 82], "top": 630,
                         "rows": [{"at": 12, "label": "First", "percent": 50},
                                  {"at": 48, "label": "Second", "percent": 75}]}]}
    spec = folder / "plan.json"
    spec.write_text(json.dumps(plan, indent=2) + "\n")
    for name, options in [("clean", ["--clean"]), ("styled", [])]:
        subprocess.run([sys.executable, str(RENDERER), str(spec), str(folder / f"{name}.mp4"), *options], check=True)


if __name__ == "__main__":
    main()
