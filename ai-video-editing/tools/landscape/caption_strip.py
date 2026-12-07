"""Render the shared Sales Script Reveal overlay for either export path."""
import importlib.util
from pathlib import Path
import subprocess

from PIL import Image

WIDTH, HEIGHT = 1280, 720
STRIP_Y, STRIP_HEIGHT = 478, 116

def caption_input(rate):
    return ['-f','rawvideo','-pix_fmt','rgba','-s',f'{WIDTH}x{STRIP_HEIGHT}','-r',str(rate),'-i','-']

def overlay(base='0:v', layer='1:v'):
    return f'[{base}][{layer}]overlay=y={STRIP_Y}:eof_action=pass[v]'

def write_frames(stream, state):
    preset_path = Path(__file__).resolve().parent.parent / 'caption/caption_style.py'
    spec = importlib.util.spec_from_file_location('sales_script_reveal', preset_path)
    preset = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(preset)
    caption = preset.Captions(WIDTH)
    caption.height = HEIGHT

    def render(text, age, baseline, size, center):
        frame = caption.frame(text, age, baseline, size)
        box = frame.getbbox()
        if box is None or not (STRIP_Y <= box[1] < box[3] <= STRIP_Y + STRIP_HEIGHT):
            raise ValueError(f'Caption outside overlay strip: {text}')
        strip = frame.crop((0, STRIP_Y, WIDTH, STRIP_Y + STRIP_HEIGHT))
        if center != WIDTH // 2:
            shifted = Image.new('RGBA', strip.size)
            shifted.alpha_composite(strip, (center - WIDTH // 2, 0))
            strip = shifted
        return strip.tobytes()

    blank = bytes(WIDTH * STRIP_HEIGHT * 4)
    cursor = 0
    for start, end, text, baseline, size, center in state['cues']:
        for _ in range(cursor, start):
            stream.write(blank)
        settled = None
        for index in range(end - start):
            if settled is None:
                pixels = render(text, index / state['fps'], baseline, size, center)
                if index >= 4:
                    settled = pixels
            else:
                pixels = settled
            stream.write(pixels)
        cursor = end
    for _ in range(cursor, state['duration_frames']):
        stream.write(blank)

def run_caption_render(command, state):
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        try:
            with proc.stdin:
                write_frames(proc.stdin, state)
        except BaseException:
            if proc.poll() is None:
                proc.terminate()
            raise
        if proc.wait():
            raise subprocess.CalledProcessError(proc.returncode, command)
