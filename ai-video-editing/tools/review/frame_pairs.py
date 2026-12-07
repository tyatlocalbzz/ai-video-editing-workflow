#!/usr/bin/env python3
"""Make a labeled contact sheet of aligned decoded frames from two videos."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw


def integers(value):
    try:
        return tuple(int(part) for part in value.split(','))
    except ValueError as error:
        raise argparse.ArgumentTypeError('Enter comma-separated integers.') from error


def crop_box(value):
    box = integers(value)
    if len(box) != 4 or min(box[:2]) < 0 or min(box[2:]) <= 0:
        raise argparse.ArgumentTypeError('Enter left,top,width,height in display pixels.')
    return box


def decode(ffmpeg, video, frames, crop, directory):
    directory.mkdir()
    select = '+'.join(f'eq(n\\,{number})' for number in frames)
    filters = [f'select={select}']
    if crop:
        x, y, width, height = crop
        filters.append(f'crop={width}:{height}:{x}:{y}:exact=1')
    filters.append('scale=640:360:force_original_aspect_ratio=decrease')
    subprocess.run([
        ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin', '-xerror',
        '-i', str(video), '-map', '0:v:0', '-vf', ','.join(filters),
        '-fps_mode', 'passthrough', '-frames:v', str(len(frames)), '-threads', '1',
        str(directory / '%04d.png'),
    ], check=True)
    extracted = sorted(directory.glob('*.png'))
    if len(extracted) != len(frames):
        raise ValueError(f'{video.name} has no decoded frame at one or more requested positions.')
    return [Image.open(frame).convert('RGB') for frame in extracted]


def sheet(left, right, numbers, offset):
    column = max(image.width for image in left + right)
    row = max(image.height for image in left + right)
    padding, label = 8, 20
    output = Image.new('RGB', (column * 2 + padding * 3,
                              (row + padding + label) * len(numbers) + padding), '#202124')
    draw = ImageDraw.Draw(output)
    for index, (frame, original, match) in enumerate(zip(numbers, left, right)):
        y = padding + index * (row + padding + label)
        for x, name, image in [
            (padding, f'Reference | frame {frame}', original),
            (column + padding * 2, f'Recreation | frame {frame + offset}', match),
        ]:
            draw.text((x, y), name, fill='white')
            output.paste(image, (x + (column - image.width) // 2, y + label))
    return output


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('reference', type=Path)
    cli.add_argument('recreation', type=Path)
    cli.add_argument('output', type=Path)
    cli.add_argument('--frames', type=integers, required=True)
    cli.add_argument('--right-offset', type=int, default=0)
    cli.add_argument('--reference-crop', type=crop_box)
    cli.add_argument('--recreation-crop', type=crop_box)
    cli.add_argument('--ffmpeg', default=shutil.which('ffmpeg'))
    args = cli.parse_args()
    numbers = sorted(set(args.frames))
    right_numbers = [frame + args.right_offset for frame in numbers]
    if not numbers or min(numbers[0], right_numbers[0]) < 0:
        cli.error('Decoded frame numbers must be nonnegative on both sides.')
    if not args.ffmpeg:
        cli.error('FFmpeg is required. Add it to PATH or set --ffmpeg.')
    if args.output.resolve() in (args.reference.resolve(), args.recreation.resolve()):
        cli.error('Output must be a separate file from the inputs.')
    with TemporaryDirectory(prefix='video-style-frames-') as temp:
        temp = Path(temp)
        try:
            left = decode(args.ffmpeg, args.reference, numbers, args.reference_crop, temp / 'left')
            right = decode(args.ffmpeg, args.recreation, right_numbers, args.recreation_crop, temp / 'right')
        except (ValueError, subprocess.CalledProcessError) as error:
            cli.exit(1, f'Frame extraction failed: {error}\n')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    sheet(left, right, numbers, args.right_offset).save(args.output)


if __name__ == '__main__':
    main()
