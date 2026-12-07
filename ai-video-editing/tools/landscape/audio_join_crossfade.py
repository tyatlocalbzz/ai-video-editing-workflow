"""Apply short, duration-preserving audio blends to the shared edit plan."""
import argparse
from pathlib import Path
import subprocess

import os
import numpy as np

from edit_plan import load_edit

SAMPLE_RATE = 48000
CHANNELS = 2
QUIET_HANDLE_DBFS = -51

def rms_db(samples):
    return 20 * np.log10(max(1e-8, float(np.sqrt(np.mean(samples * samples)))))

def protected_handle(samples, endpoint, incoming):
    if rms_db(samples) <= QUIET_HANDLE_DBFS:
        return samples, False
    # Continue the retained edge smoothly without borrowing removed dialogue.
    if incoming:
        taper = np.linspace(0, 1, len(samples), endpoint=False, dtype=np.float32)
    else:
        taper = np.linspace(1, 0, len(samples), endpoint=False, dtype=np.float32)
    return (0.5 - 0.5 * np.cos(np.pi * taper))[:, None] * endpoint, True

def blend_dialogue(source, spans, rate, half_width):
    def sample(frame):
        return round(frame * SAMPLE_RATE / rate)

    duration = sample(spans[-1].output_out)
    audio = np.empty((duration, CHANNELS), dtype=np.float32)
    for span in spans:
        cut_in, cut_out = sample(span.output_in), sample(span.output_out)
        source_in = sample(span.source_in)
        segment = source[source_in:source_in + cut_out - cut_in]
        missing = cut_out - cut_in - len(segment)
        if missing:
            if span != spans[-1] or missing > sample(1):
                raise ValueError('Source audio ends before a retained range')
            segment = np.pad(segment, ((0, missing), (0, 0)))
        audio[cut_in:cut_out] = segment
    gain = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 2 * half_width, dtype=np.float32)))[:, None]
    for outgoing, incoming in zip(spans, spans[1:]):
        boundary = sample(incoming.output_in)
        if min(sample(outgoing.output_out)-sample(outgoing.output_in),
               sample(incoming.output_out)-sample(incoming.output_in)) < 2 * half_width:
            raise ValueError('A retained span is too short for this crossfade')
        outgoing_edge = sample(outgoing.source_in) + boundary - sample(outgoing.output_in)
        incoming_edge = sample(incoming.source_in)
        next_handle, protect_out = protected_handle(source[outgoing_edge:outgoing_edge + half_width],
                                                    audio[boundary-1], False)
        previous_handle, protect_in = protected_handle(source[incoming_edge-half_width:incoming_edge],
                                                       audio[boundary], True)
        left = np.concatenate((audio[boundary-half_width:boundary], next_handle))
        right = np.concatenate((previous_handle, audio[boundary:boundary+half_width]))
        audio[boundary-half_width:boundary+half_width] = left * (1.0-gain) + right * gain
        print(f'{boundary/SAMPLE_RATE:.3f}s | outgoing handle {"protected" if protect_out else "source"}'
              f' | incoming handle {"protected" if protect_in else "source"}', flush=True)
    return audio

def make_dialogue(ff, source_file, spans, rate, milliseconds):
    half_width = round(milliseconds * SAMPLE_RATE / 2000)
    if half_width < 1:
        raise ValueError('Crossfade must be at least two samples')
    raw = subprocess.check_output([ff,'-v','error','-i',str(source_file),'-map','0:a:0',
                                   '-ar',str(SAMPLE_RATE),'-ac',str(CHANNELS),'-f','f32le','-'])
    source = np.frombuffer(raw,dtype='<f4').reshape(-1,CHANNELS)
    return blend_dialogue(source, spans, rate, half_width).astype('<f4',copy=False)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('plan','source','picture','output'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    parser.add_argument('--milliseconds', type=float, default=10)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    rate, spans = load_edit(args.plan)
    ff = os.environ.get('FFMPEG', 'ffmpeg')
    audio = make_dialogue(ff, args.source, spans, rate, args.milliseconds)
    temp = args.output.with_name(f'.{args.output.stem}.partial.mp4')
    subprocess.run([ff,'-v','error','-nostdin','-y','-i',str(args.picture),'-f','f32le',
                    '-ar',str(SAMPLE_RATE),'-ac',str(CHANNELS),'-i','-',
                    '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k',
                    '-movflags','+faststart',str(temp)],input=audio.astype('<f4',copy=False).tobytes(),check=True)
    temp.rename(args.output)
    print(args.output)

if __name__ == '__main__':
    main()
