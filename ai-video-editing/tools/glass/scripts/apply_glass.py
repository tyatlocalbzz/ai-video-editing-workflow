"""Apply black-glass cues to RGB frames or interleaved float32 PCM on an edited clock."""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

from glass import composite, layout, settings_for, sound_samples


def load_cues(path):
    project = json.loads(Path(path).read_text())
    cues = sorted(project["cues"], key=lambda cue: cue["start"])
    ids = set()
    end = 0
    for cue in cues:
        if not cue["id"] or cue["id"] in ids:
            raise ValueError(f"Missing or repeated cue ID: {cue['id']}")
        ids.add(cue["id"])
        if not all(math.isfinite(cue[k]) for k in ("start", "end")) or not end <= cue["start"] < cue["end"]:
            raise ValueError(f"Overlapping or invalid cue interval: {cue['id']}")
        if cue["kind"] not in ("lower_third", "prompt") or not cue["text"].strip():
            raise ValueError(f"Invalid overlay: {cue['id']}")
        if cue.get("sound") not in (None, "tap", "brush", "brush_tap"):
            raise ValueError(f"Unknown sound: {cue['id']}")
        end = cue["end"]
    return project, cues


def picture(args, project, cues):
    settings = settings_for((args.width, args.height), project.get("placement"))
    panels = [layout(cue, settings) for cue in cues]
    nbytes = args.width*args.height*3
    frame_index = index = 0
    while True:
        raw = sys.stdin.buffer.read(nbytes)
        if not raw:
            break
        if len(raw) != nbytes:
            raise ValueError("Truncated RGB frame")
        now = args.offset + float(frame_index/args.fps)
        while index < len(cues) and now >= cues[index]["end"]:
            index += 1
        if index < len(cues) and now >= cues[index]["start"]:
            cue = cues[index]
            image = Image.frombytes("RGB", (args.width,args.height),raw)
            composite(image,panels[index],settings,now-cue["start"],cue["end"]-now)
            raw = image.tobytes()
        sys.stdout.buffer.write(raw)
        frame_index += 1


def audio(args, project, cues):
    # Process sample-wise so an excerpt and a full-length mix give identical results.
    settings = settings_for((1920,1080))
    events = []
    for cue in cues:
        sound = cue.get("sound")
        for kind in ("brush","tap"):
            if sound not in (kind,"brush_tap"):
                continue
            delay = settings["entrance_seconds"] if kind == "tap" else 0
            time = cue["start"]+delay
            if time >= cue["end"]:
                raise ValueError(f"{cue['id']} ends before its {kind}")
            events.append((round(time*args.rate),sound_samples(kind,args.rate,settings)))
    position = round(args.offset*args.rate)
    while True:
        raw = sys.stdin.buffer.read(8192*args.channels*4)
        if not raw:
            break
        block = np.frombuffer(raw,dtype="<f4").reshape(-1,args.channels).copy()
        for start, sound in events:
            left, right = max(position,start), min(position+len(block),start+len(sound))
            if left < right:
                region = block[left-position:right-position]
                effect = sound[left-start:right-start,None]
                room = np.maximum(0,1-np.abs(region).max(axis=1,keepdims=True))
                region += np.clip(effect,-room,room)
        sys.stdout.buffer.write(block.tobytes())
        position += len(block)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode",required=True)
    video = modes.add_parser("picture")
    video.add_argument("--width",type=int,required=True)
    video.add_argument("--height",type=int,required=True)
    video.add_argument("--fps",type=Fraction,required=True)
    pcm = modes.add_parser("audio")
    pcm.add_argument("--rate",type=int,required=True)
    pcm.add_argument("--channels",type=int,required=True)
    for mode in (video,pcm):
        mode.add_argument("cues",type=Path)
        mode.add_argument("--offset",type=float,default=0,help="Edited seconds at start of input")
    args = parser.parse_args()
    if any(getattr(args,k,1)<=0 for k in ("fps","width","height","rate","channels")):
        parser.error("Stream dimensions, frame rate, sample rate and channels must be positive")
    project,cues = load_cues(args.cues)
    (picture if args.mode=="picture" else audio)(args,project,cues)
