#!/usr/bin/env python3
"""Compare all presentation times and decoded RGBA64 pixels in two videos."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess


def read_frames(ffmpeg, path):
    result = subprocess.run([
        ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin', '-xerror',
        '-copyts', '-i', str(path), '-map', '0:v:0',
        '-pix_fmt', 'rgba64le', '-c:v', 'rawvideo', '-threads:v', '1',
        '-fps_mode', 'passthrough', '-enc_time_base', 'demux',
        '-f', 'framehash', '-hash', 'sha256', '-',
    ], check=True, capture_output=True, text=True)
    headers = {}
    frames = []
    for line in result.stdout.splitlines():
        if line.startswith('#'):
            if ':' in line:
                key, value = line[1:].split(':', 1)
                headers[key.strip()] = value.strip()
            continue
        _, _, pts, duration, _, digest = (field.strip() for field in line.split(','))
        frames.append((int(pts), int(duration), digest))
    if not frames:
        raise ValueError(f'{path.name} yielded no decoded video frames.')
    clock = Fraction(headers['tb 0'])
    start = frames[0][0]
    timing = [((pts - start) * clock, duration * clock) for pts, duration, _ in frames]
    pixels = [digest for _, _, digest in frames]
    geometry = {key: headers[key] for key in ('dimensions 0', 'sar 0')}
    return geometry, timing, pixels


def compare(left, right):
    left_geometry, left_timing, left_pixels = left
    right_geometry, right_timing, right_pixels = right
    timing_diffs = [i for i, pair in enumerate(zip(left_timing, right_timing)) if pair[0] != pair[1]]
    pixel_diffs = [i for i, pair in enumerate(zip(left_pixels, right_pixels)) if pair[0] != pair[1]]
    equal_geometry = left_geometry == right_geometry
    equal_count = len(left_pixels) == len(right_pixels)
    return {
        'exact_decoded_video': equal_geometry and equal_count and not timing_diffs and not pixel_diffs,
        'pixel_format': 'rgba64le',
        'reference_geometry': left_geometry,
        'recreation_geometry': right_geometry,
        'reference_frame_count': len(left_pixels),
        'recreation_frame_count': len(right_pixels),
        'pixel_differences_in_shared_frames': len(pixel_diffs),
        'first_pixel_difference_frames': pixel_diffs[:10],
        'timing_differences_in_shared_frames': len(timing_diffs),
        'first_timing_difference_frames': timing_diffs[:10],
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('reference', type=Path)
    cli.add_argument('recreation', type=Path)
    cli.add_argument('--ffmpeg', default=shutil.which('ffmpeg'))
    args = cli.parse_args()
    if not args.ffmpeg:
        cli.error('FFmpeg is required. Add it to PATH or set --ffmpeg.')
    try:
        left = read_frames(args.ffmpeg, args.reference)
        right = read_frames(args.ffmpeg, args.recreation)
        result = compare(left, right)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        cli.exit(2, f'Comparison could not run: {getattr(error, "stderr", None) or error}\n')
    print(json.dumps(result, indent=2))
    return 0 if result['exact_decoded_video'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
