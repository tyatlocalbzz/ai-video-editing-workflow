"""Export a clean or captioned landscape cut with one picture encode."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import os

from audio_join_crossfade import CHANNELS, SAMPLE_RATE, make_dialogue
from caption_strip import caption_input, overlay, run_caption_render
from caption_timeline import build_cues
from picture import picture_inputs, video_encode_options
from edit_plan import load_edit

here = Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('plan','source','output'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    parser.add_argument('--style', type=Path, default=here/'style.json')
    parser.add_argument('--words', type=Path)
    parser.add_argument('--cues', type=Path)
    parser.add_argument('--picture-insert', type=Path, action='append', default=[],
                        help='Full-canvas, picture-only clip at the edit frame rate. Repeat for additional inserts.')
    parser.add_argument('--picture-insert-frame', type=int, action='append', default=[],
                        help='Zero-based output frame for each picture insert, in the same order.')
    parser.add_argument('--milliseconds', type=float, default=10)
    parser.add_argument('--clean', action='store_true', help='Export picture and crossfaded audio without captions.')
    args = parser.parse_args()
    if len(args.picture_insert) != len(args.picture_insert_frame):
        parser.error('Each --picture-insert needs a matching --picture-insert-frame')
    if args.clean and (args.words or args.cues):
        parser.error('--clean does not use --words or --cues')
    if not args.clean and not (args.words and args.cues):
        parser.error('captioned export requires --words and --cues')
    targets = [args.output] if args.clean else [args.output, args.cues]
    for path in targets:
        if path.exists():
            raise FileExistsError(path)
    rate, spans = load_edit(args.plan)
    if any(not 0 <= frame < spans[-1].output_out for frame in args.picture_insert_frame):
        parser.error('--picture-insert-frame must be inside the edit')
    state = None if args.clean else build_cues(args.plan, args.words, args.style)
    ff = os.environ.get('FFMPEG', 'ffmpeg')
    pcm = make_dialogue(ff, args.source, spans, rate, args.milliseconds)
    filter_graph = picture_inputs(spans)
    links = ''.join(f'[V{i}]' for i in range(len(spans)))
    filter_graph.append(f'{links}concat=n={len(spans)}:v=1:a=0,'
                        f'settb=1/{rate.numerator},setpts=N*{rate.denominator}[picture]')
    picture = 'picture'
    first_insert = 1 + int(bool(state))
    for index, frame in enumerate(args.picture_insert_frame):
        insert = f'insert{index}'
        composite = f'composited{index}'
        offset = frame * rate.denominator
        filter_graph.extend([
            f'[{first_insert + index}:v]settb=1/{rate.numerator},setpts=N*{rate.denominator}+{offset}[{insert}]',
            f'[{picture}][{insert}]overlay=eof_action=pass:repeatlast=0[{composite}]',
        ])
        picture = composite
    if state:
        filter_graph.append(overlay(picture,'1:v'))
    video = '[v]' if state else f'[{picture}]'
    temp = args.output.with_name('.'+args.output.stem+'.partial.mp4')
    try:
        with tempfile.TemporaryDirectory(prefix='landscape-export-') as staging:
            dialogue = Path(staging)/'dialogue.f32'
            pcm.tofile(dialogue)
            command = [ff,'-v','error','-nostdin','-y','-i',str(args.source)]
            if state:
                command.extend(caption_input(rate))
            for insert in args.picture_insert:
                command.extend(['-i',str(insert)])
            audio_index = first_insert + len(args.picture_insert)
            command.extend(['-f','f32le','-ar',str(SAMPLE_RATE),'-ac',str(CHANNELS),'-i',str(dialogue),
                '-filter_complex_threads','3','-filter_complex',';'.join(filter_graph),
                '-map',video,'-map',f'{audio_index}:a:0',*video_encode_options(),
                '-fps_mode','passthrough','-c:a','aac','-b:a','192k','-movflags','+faststart',str(temp)])
            if state:
                run_caption_render(command, state)
            else:
                subprocess.run(command, check=True)
        temp.rename(args.output)
    finally:
        temp.unlink(missing_ok=True)
    if state:
        args.cues.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n')
    print(args.output)

if __name__ == '__main__':
    main()
