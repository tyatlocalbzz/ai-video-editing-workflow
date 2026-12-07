"""Render the sales-script phrase captions as a transparent plate or over video."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

REFERENCE_WIDTH = 1080
DEFAULT_BASELINE = 970
REFERENCE_FRAME_RATE = 30
SETTLE = (-10.5, -6.0, -3.0, -1.5, 0.0)
SHADOW_X, SHADOW_Y = 0, 5.0
SHADOW_BLUR, SHADOW_OPACITY = 5.5, 0.52
FONTS = Path(__file__).resolve().parent / 'fonts'
FONT_FILES = {'regular': 'Poppins-Regular.ttf', 'heavy': 'Poppins-ExtraBold.ttf',
              'italic': 'Poppins-Italic.ttf'}
FONT_VARIANTS = {"": "regular", "*": "heavy", "_": "italic"}
MARKED_RUN = re.compile(r"(\*[^*]+\*|_[^_]+_)")
WIDE_TEXT_WIDTH = 558


def caption_runs(text):
    """Return the visible text and emphasis marker for each run."""
    runs = []
    for part in MARKED_RUN.split(text):
        marker = part[:1]
        if marker in ("*", "_") and part.endswith(marker):
            runs.append((part[1:-1], marker))
        elif "*" in part or "_" in part:
            raise ValueError(f"Unpaired emphasis marker: {text}")
        elif part:
            runs.append((part, ""))
    return runs


class Captions:
    def __init__(self, width):
        self.width = width
        self.height = width * 16 // 9
        self.scale = width / REFERENCE_WIDTH

    def pixels(self, distance):
        return round(distance * self.scale)

    @lru_cache(maxsize=None)
    def font(self, variant, size):
        return ImageFont.truetype(os.environ.get('VIDEO_CAPTION_FONT_' + variant.upper(), str(FONTS / FONT_FILES[variant])), self.pixels(size))

    @lru_cache(maxsize=256)
    def prepare(self, text, size_override):
        phrases = [(part, FONT_VARIANTS[marker]) for part, marker in caption_runs(text)]
        standalone = len(phrases) == 1 and phrases[0][1] == 'heavy'
        size = size_override or (74 if standalone else 62)
        for size in range(size, 15, -1):
            runs = [(part, self.font(variant, size)) for part, variant in phrases]
            if sum(font.getlength(part) for part, font in runs) <= self.width * .86:
                break

        padding = self.pixels(29)
        top = min(font.getbbox(part, anchor='ls')[1] for part, font in runs)
        bottom = max(font.getbbox(part, anchor='ls')[3] for part, font in runs)
        baseline = padding - top
        content_width = round(sum(font.getlength(part) for part, font in runs))
        mask = Image.new('L', (content_width + padding * 2, bottom - top + padding * 2))
        draw = ImageDraw.Draw(mask)
        x = padding
        for part, font in runs:
            draw.text((x, baseline), part, anchor='ls', font=font, fill=255)
            x += font.getlength(part)

        shadow_mask = Image.new('L', mask.size)
        shadow_mask.paste(mask, (self.pixels(SHADOW_X), self.pixels(SHADOW_Y)))
        shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(self.scale * SHADOW_BLUR))
        shadow_mask = shadow_mask.point(lambda value: round(value * SHADOW_OPACITY))
        rgba = Image.new('RGBA', mask.size, 'black')
        rgba.putalpha(shadow_mask)
        white = Image.new('RGBA', mask.size, 'white')
        white.putalpha(mask)
        rgba.alpha_composite(white)
        return rgba, baseline

    def frame(self, text=None, age=0, baseline=DEFAULT_BASELINE, size=None):
        rgba = Image.new('RGBA', (self.width, self.height))
        if text:
            graphic, relative_baseline = self.prepare(text, size)
            phase = min(len(SETTLE) - 1, age * REFERENCE_FRAME_RATE)
            lower = int(phase)
            higher = min(lower + 1, len(SETTLE) - 1)
            offset = SETTLE[lower] + (SETTLE[higher] - SETTLE[lower]) * (phase - lower)
            position = ((self.width - graphic.width) // 2,
                        self.pixels(baseline + offset) - relative_baseline)
            rgba.alpha_composite(graphic, dest=position)
        return rgba


class WidescreenCaptions(Captions):
    @lru_cache(maxsize=256)
    def wrap(self, text, size):
        # Chair Exit's centered picture is 608px wide within the 1920px canvas.
        runs = [(letter, marker) for part, marker in caption_runs(text) for letter in part]

        def line(start, end):
            pieces = []
            for letter, mark in runs[start:end]:
                if pieces and pieces[-1][1] == mark:
                    pieces[-1][0].append(letter)
                else:
                    pieces.append(([letter], mark))
            width = 0
            marked_up = []
            for letters, mark in pieces:
                piece = "".join(letters)
                width += self.font(FONT_VARIANTS[mark], size).getlength(piece)
                marked_up.append(f"{mark}{piece}{mark}")
            return width, "".join(marked_up)

        full_width, full_line = line(0, len(runs))
        if full_width <= WIDE_TEXT_WIDTH:
            return (full_line,)
        options = []
        plain = "".join(letter for letter, _ in runs)
        for space in re.finditer(r"\s+", plain):
            left = line(0, space.start())
            right = line(space.end(), len(runs))
            if max(left[0], right[0]) <= WIDE_TEXT_WIDTH:
                inside_emphasis = bool(runs[space.start()][1])
                options.append((inside_emphasis, abs(left[0] - right[0]), left[1], right[1]))
        if not options:
            raise ValueError(f"Shorten this cue to fit the widescreen picture: {text}")
        return min(options)[2:]

    def frame(self, text=None, age=0, baseline=735, size=54):
        result = Image.new("RGBA", (self.width, self.height))
        if text:
            lines = self.wrap(text, size)
            for index, line in enumerate(lines):
                y = baseline - (len(lines) - index - 1) * round(size * 1.16)
                result.alpha_composite(super().frame(line, age, y, size))
        return result


def expand_timeline(fps, count, cues):
    if fps < 1 or count < 1:
        raise ValueError('Frame rate and duration must be positive.')
    frames = [None] * count
    stop = 0
    for start, end, text, *position in cues:
        if not (stop <= start < end <= count) or not text.strip() or not text.replace('*', '').strip():
            raise ValueError(f'Invalid or overlapping caption at frame {start}.')
        baseline = position[0] if position else DEFAULT_BASELINE
        size = position[1] if len(position) == 2 else None
        for number in range(start, end):
            frames[number] = (text, (number - start) / fps, baseline, size)
        stop = end
    return frames


def read_timeline(path):
    spec = json.loads(path.read_text())
    fps = spec['fps']
    return fps, expand_timeline(fps, spec['duration_frames'], spec['cues'])


def render(args):
    ffmpeg = args.ffmpeg or shutil.which('ffmpeg')
    if not ffmpeg:
        raise SystemExit('Install FFmpeg or pass --ffmpeg.')
    fps, frames = read_timeline(args.cues)
    caption = Captions(args.width)
    width, height = caption.width, caption.height
    command = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-filter_complex_threads', '2',
               '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{width}x{height}',
               '-r', str(fps), '-i', '-']
    if args.alpha:
        command += ['-map', '0:v:0', '-c:v', 'prores_ks', '-profile:v', '4', '-pix_fmt', 'yuva444p10le']
    else:
        source = args.video or args.reference
        plate = f'[1:v]scale={width}:{height},setsar=1,format=yuv420p'
        if args.reference:
            graph = (f'{plate}[reference];color=c=0x39383F:s={width}x{height}:r={fps}[slate];'
                     '[slate][0:v]overlay=shortest=1[match];'
                     '[reference][match]hstack=shortest=1[picture]')
        else:
            graph = f'{plate}[base];[base][0:v]overlay=shortest=1,fps={fps}[picture]'
        command += ['-i', str(source), '-filter_complex', graph, '-map', '[picture]', '-map', '1:a:0?',
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-preset', 'veryfast', '-crf', '18',
                    '-threads:v', '4', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart']
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_name(f'.{args.output.stem}.partial{args.output.suffix}')
    command += ['-t', f'{len(frames)/fps:.8f}', str(temp)]
    proc = subprocess.Popen(command, stdin=subprocess.PIPE)
    with proc.stdin:
        try:
            for cue in frames:
                picture = caption.frame(*cue) if cue else caption.frame()
                proc.stdin.write(picture.tobytes())
        except BrokenPipeError:
            pass
    if proc.wait():
        temp.unlink(missing_ok=True)
        raise SystemExit('FFmpeg failed; see the encoder message.')
    temp.replace(args.output)
    print(f'{args.output} | {len(frames)} frames at {fps} fps')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cues', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--width', type=int, default=1080)
    parser.add_argument('--ffmpeg', default=os.environ.get('FFMPEG'))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--video', type=Path, help='Burn captions onto a 9:16 edit')
    mode.add_argument('--reference', type=Path, help='Make a private side-by-side comparison')
    mode.add_argument('--alpha', action='store_true', help='Export a transparent ProRes 4444 MOV')
    args = parser.parse_args()
    if args.width <= 0 or args.width % 18 or (args.alpha and args.output.suffix.lower() != '.mov'):
        parser.error('Use a positive width divisible by 18 and a .mov filename for alpha.')
    render(args)


if __name__ == '__main__':
    main()
