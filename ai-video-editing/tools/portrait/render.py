"""Render an editable, source-timed portrait teaching video in one encoding pass."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1]
PRESET = json.loads((HERE / 'preset.json').read_text())
for component in ('hook', 'captions'):
    sys.path.insert(0, str((KIT / PRESET[component]).parent))
sys.path.insert(0, str(KIT / 'stages/code-edit-execution/scripts'))
from caption_style import Captions, SETTLE
from hook import bubble
from timeline import map_cues
from visuals import attach_visuals


def draw_bands(plan, mapped, width, count):
    engine = Captions(width)
    size = plan.get('caption_size', PRESET['caption_size'])
    baseline = plan.get('caption_baseline', PRESET['caption_baseline'])
    band_top = engine.pixels(baseline - 150)
    height = 2 * round(engine.pixels(220) / 2)
    if band_top < 0 or band_top + height > width * 16 // 9:
        raise ValueError('Caption baseline places text outside the frame')
    blank = Image.new('RGBA', (width, height))
    empty = blank.tobytes()

    @lru_cache(maxsize=8)
    def tile(text, phase):
        glyph, ascent = engine.prepare(text, size)
        y = engine.pixels(baseline + SETTLE[phase]) - band_top - ascent
        if y < 0 or y + glyph.height > height:
            raise ValueError(f'Caption exceeds band: {text}')
        image = blank.copy()
        image.paste(glyph, ((width-glyph.width)//2, y))
        return image.tobytes()

    def frames():
        cursor = 0
        for start, end, text in mapped:
            if not text.strip():
                raise ValueError('Empty caption')
            for _ in range(cursor, start):
                yield empty
            for age in range(end-start):
                yield tile(text, min(age, len(SETTLE)-1))
            cursor = end
        for _ in range(cursor, count):
            yield empty
    return band_top, height, frames()


def render(plan_path, destination, clean):
    plan = json.loads(plan_path.read_text())
    if plan['preset'] != PRESET['id'] or plan['fps'] != 30 or plan['width'] not in (720,1080):
        raise ValueError('This preset supports a 30 fps portrait output at width 720 or 1080')
    if destination.exists():
        raise FileExistsError('Choose a new version: ' + str(destination))
    width = plan['width']
    height = width * 16 // 9
    ranges = plan['ranges']
    if any(type(i) is not int for span in ranges for i in span):
        raise ValueError('Ranges require integer frame boundaries')
    mapped = map_cues(ranges, [] if clean else plan['cues'])
    count = sum(b-a for a,b in ranges)
    center = plan.get('crop_center_x',0.5)
    if not 0 <= center <= 1:
        raise ValueError('Invalid horizontal crop center')
    src = plan_path.parent / plan['source']
    cmd = [os.getenv('FFMPEG','ffmpeg'),'-nostdin','-v','error','-i',str(src)]
    # Each trim uses the same zero-based picture clock and corresponding sample clock.
    graph = [f'[0:v]setpts=PTS-STARTPTS,fps=30,crop=w=min(iw\\,ih*9/16):h=min(ih\\,iw*16/9):x=iw*{center}-ow/2:y=(ih-oh)/2,scale={width}:{height},setsar=1[vbase]',
             '[0:a:0]asetpts=PTS-STARTPTS[abase]']
    spans = len(ranges)
    for kind, split in [('v','split'),('a','asplit')]:
        graph.append(f'[{kind}base]{split}={spans}'+''.join(f'[{kind}{i}]' for i in range(spans)))
    for i,(first,last) in enumerate(ranges):
        graph.extend([f'[v{i}]trim=start_frame={first}:end_frame={last},setpts=PTS-STARTPTS[p{i}]',
                      f'[a{i}]atrim=start={first/30:.9f}:end={last/30:.9f},asetpts=PTS-STARTPTS[s{i}]'])
    graph.append(''.join(f'[p{i}][s{i}]' for i in range(spans))+f'concat=n={spans}:v=1:a=1[joined][audio]')
    graph.append('[joined]settb=1/30,setpts=N[picture]')
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        temp = Path(tmp)
        picture = '[picture]'
        frames = None
        if not clean:
            hook = plan.get('hook')
            if hook and not 0 < hook['end_frame'] <= count:
                raise ValueError('Hook ends outside the timeline')
            top = round((hook or {}).get('top', PRESET['hook_top'])*width/1080)
            art = bubble(hook['lines'], scale=1.64*width/720) if hook else Image.new('RGBA', (2, 2))
            limit = round(PRESET['hook_max_width']*width/1080)
            if art.width > limit:
                art = art.resize((limit,round(art.height*limit/art.width)),Image.Resampling.LANCZOS)
            if not 0 <= top <= height-art.height:
                raise ValueError('Hook outside frame')
            art.save(temp/'hook.png')
            band_top,band_height,frames = draw_bands(plan,mapped,width,count)
            cmd.extend(['-i',str(temp/'hook.png'),'-f','rawvideo','-pix_fmt','rgba','-s',f'{width}x{band_height}','-r','30','-i','pipe:0'])
            hook_end = hook['end_frame'] if hook else 0
            graph.append(f"[picture][1:v]overlay=(W-w)/2:{top}:enable='lt(n,{hook_end})'[hooked]")
            canvas = attach_visuals(cmd, graph, '[hooked]', plan, plan_path.parent, temp, first_input=3)
            graph.append(f'{canvas}[2:v]overlay=0:{band_top}:shortest=1[styled]')
            picture='[styled]'
        output=temp/'output.mp4'
        cmd.extend(['-filter_complex_threads','2','-filter_complex',';'.join(graph),'-map',picture,'-map','[audio]',
                    '-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-threads:v','4',
                    '-c:a','aac','-b:a','160k','-movflags','+faststart',str(output)])
        with subprocess.Popen(cmd,stdin=subprocess.PIPE if frames is not None else subprocess.DEVNULL) as proc:
            if frames is not None:
                with proc.stdin:
                    for frame in frames:
                        proc.stdin.write(frame)
            if proc.wait():
                raise RuntimeError('FFmpeg render failed')
        # Check the real stream count before committing the finished version.
        probe = os.getenv('FFPROBE') or str(Path(cmd[0]).with_name('ffprobe'))
        actual = subprocess.check_output([probe,'-v','error','-select_streams','v:0','-show_entries','stream=nb_frames','-of','csv=p=0',str(output)],text=True).strip()
        if int(actual) != count:
            raise ValueError(f'Expected {count} frames, got {actual}. Check retained source bounds.')
        os.link(output, destination)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--clean',action='store_true')
    args=parser.parse_args()
    render(args.plan,args.output,args.clean)
