"""Write WebVTT for ordered ranges of one constant-frame-rate source."""
import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path


def interval(start, end):
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise ValueError("source ranges must be positive-length integer frame intervals")


def timestamp(frame, fps):
    milliseconds = round(1000 * frame / fps)
    seconds, ms = divmod(milliseconds, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02}:{minute:02}:{sec:02}.{ms:03}"


def build_vtt(plan):
    num, den = plan["fps"]
    if any(type(n) is not int or n <= 0 for n in (num, den)):
        raise ValueError("supply fps as a positive integer numerator and denominator")
    fps = Fraction(num, den)
    previous_end = 0
    for start, end, words in plan["captions"]:
        interval(start, end)
        if start < previous_end or not isinstance(words, str) or not words.strip():
            raise ValueError("supply ordered, nonoverlapping cues with spoken text")
        previous_end = end
    if not plan["ranges"]:
        raise ValueError("supply at least one retained range")

    blocks = ["WEBVTT"]
    offset = 0
    for first, last in plan["ranges"]:
        interval(first, last)
        for start, end, words in plan["captions"]:
            if end <= first or start >= last:
                continue
            if start < first or end > last:
                raise ValueError(f"review spoken cue at frames {start}–{end} across cut {first}–{last}")
            begin = timestamp(offset + start - first, fps)
            finish = timestamp(offset + end - first, fps)
            blocks.append(f"{begin} --> {finish}\n{words}")
        offset += last - first
    return "\n\n".join(blocks) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    try:
        result = build_vtt(json.loads(args.plan.read_text(encoding="utf-8")))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Cut plan: {error}\n")
    sys.stdout.buffer.write(result.encode("utf-8"))
