#!/usr/bin/env python3
"""Copy camera video/audio to MOV and attach verified constant-offset recorder tracks."""
import argparse
import hashlib
import json
import math
import os
import re
from pathlib import Path
import subprocess
import tempfile


def call(args):
    p = subprocess.run(args, capture_output=True, text=True)
    if p.returncode:
        raise ValueError(p.stderr[-3000:])
    return p.stdout, p.stderr


def probe(path):
    return json.loads(call(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(path)])[0])['streams']


def payload(path, selector):
    return call(['ffmpeg', '-v', 'error', '-i', str(path), '-map', selector,
                 '-c', 'copy', '-f', 'hash', '-hash', 'sha256', '-'])[0].strip()


def stream_hashes(path, decoded_audio=False, formats=None):
    """Hash all selected streams in one demux pass, preserving mapping order."""
    selection = ['-map', '0:a', '-c:a', 'pcm_s32le'] if decoded_audio else [
        '-map', '0:v:0', '-map', '0:a?', '-c', 'copy']
    if decoded_audio:
        for ordinal, codec in (formats or {}).items():
            selection += [f'-c:a:{ordinal}', codec]
    output, _ = call(['ffmpeg', '-v', 'error', '-i', str(path), *selection,
                      '-f', 'streamhash', '-hash', 'sha256', '-'])
    return parse_stream_hashes(output)


def parse_stream_hashes(output):
    # FFmpeg streamhash v1 uses SHA256=... and v2 reports packet bytes, hash.
    rows = []
    for line in output.splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        match = re.fullmatch(r"\s*(\d+),\s*(?:[av],SHA256=|\d+,\s*)([0-9a-fA-F]{64})\s*", line)
        if not match or int(match[1]) != len(rows):
            raise ValueError("Unexpected FFmpeg streamhash output: " + line)
        rows.append(match[2].lower())
    if not rows:
        raise ValueError("FFmpeg returned no stream hashes")
    return rows


def expected_audio_hash(track, duration):
    """Independently trim/pad decoded source bytes; no FFmpeg timing filters."""
    rate = track['sample_rate']
    width = track.get('verification_sample_bytes', 4)
    codec = track.get('verification_codec', 'pcm_s32le')
    total = round(duration * rate) * width
    leading = max(0, round(-track['offset_seconds'] * rate)) * width
    skip = max(0, round(track['offset_seconds'] * rate)) * width
    h = hashlib.sha256()
    def zeros(count):
        block = bytes(1024 * 1024)
        while count:
            n = min(count, len(block)); h.update(block[:n]); count -= n
    zeros(leading)
    remaining = total - leading
    with tempfile.TemporaryFile() as errors:
        p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-i', track['source'],
                              '-map', f"0:{track['stream_index']}", '-c:a', codec,
                              '-f', codec.removeprefix('pcm_'), '-'], stdout=subprocess.PIPE, stderr=errors)
        try:
            while True:
                block = p.stdout.read(1024 * 1024)
                if not block: break
                n = min(skip, len(block)); skip -= n; block = block[n:]
                if remaining:
                    block = block[:remaining]; h.update(block); remaining -= len(block)
            code = p.wait()
        finally:
            p.stdout.close()
            if p.poll() is None: p.kill(); p.wait()
        errors.seek(0); warnings = errors.read().decode(errors='replace')
    if code: raise ValueError('Source audio decode failed: ' + warnings[-3000:])
    zeros(remaining)
    return h.hexdigest(), warnings


def fingerprint(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def interval(video_duration, audio_duration, offset):
    """recorder_time = camera_time + offset; return overlap on camera clock."""
    if not all(math.isfinite(x) for x in (video_duration, audio_duration, offset)):
        raise ValueError('Non-finite duration/offset')
    start, end = max(0., -offset), min(video_duration, audio_duration - offset)
    if end <= start:
        raise ValueError('No overlap; leave unmatched recorder separate')
    return start, end


def validate_anchors(track, start, end):
    if track.get('sync_status') != 'verified' or not track.get('method'):
        raise ValueError('A verified signal/timecode match and named method are required')
    anchors = track.get('anchors', [])
    if len(anchors) < 3:
        raise ValueError('At least three independent timing anchors required')
    times = []
    for a in anchors:
        c, r = float(a['camera_seconds']), float(a['recorder_seconds'])
        if not all(math.isfinite(x) for x in (c, r)) or not start <= c <= end:
            raise ValueError('Anchor outside verified overlap')
        if abs(r - c - track['offset_seconds']) > .020:
            raise ValueError('Offset varies by over 20 ms; resolve drift/gaps before remux')
        times.append(c)
    if len(set(times)) < 3 or min(times) > start + .2*(end-start) or max(times) < end - .2*(end-start):
        raise ValueError('Anchors must cover the beginning, middle and end of overlap')
    middle = start + .2*(end-start), end - .2*(end-start)
    if not any(middle[0] <= x <= middle[1] for x in times):
        raise ValueError('Missing interior anchor')


def remux(plan_path):
    plan = json.loads(Path(plan_path).read_text())
    camera = Path(plan['camera']).expanduser().resolve(strict=True)
    output = Path(plan['output']).expanduser().absolute()
    receipt = output.with_suffix('.remux.json')
    tracks = plan['tracks']
    if output.suffix.lower() != '.mov' or not tracks:
        raise ValueError('A new .mov output and at least one verified recorder are required')
    if output.exists() or receipt.exists():
        raise ValueError('Output/receipt already exists; preserve it and choose a new version')
    streams = probe(camera)
    videos = [s for s in streams if s['codec_type'] == 'video']
    audios = [s for s in streams if s['codec_type'] == 'audio']
    if len(videos) != 1:
        raise ValueError('This helper requires exactly one video stream')
    if any(abs(float(s.get('start_time', 0))) > .001 for s in [videos[0], *audios]):
        raise ValueError('Nonzero camera stream start; explicit timeline handling is required')
    duration = float(videos[0]['duration'])
    prepared = []
    for t in tracks:
        t = dict(t)
        path = Path(t['source']).expanduser().resolve(strict=True)
        if output.resolve() == path or receipt.resolve() == path:
            raise ValueError('Output collides with source')
        matches = [s for s in probe(path) if s['index'] == t['stream_index'] and s['codec_type'] == 'audio']
        if len(matches) != 1:
            raise ValueError('Select an existing absolute audio stream index')
        s = matches[0]
        if abs(float(s.get('start_time', 0))) > .001 or s['channels'] != 1:
            raise ValueError('This helper supports zero-start mono recorder streams only')
        rate = int(s['sample_rate'])
        bits = int(s.get('bits_per_raw_sample') or s.get('bits_per_sample') or 0)
        sample_format = s.get('sample_fmt', '')
        if sample_format.startswith('dbl'):
            codec, verify_codec, width = 'pcm_f64le', 'pcm_f64le', 8
        elif sample_format.startswith('flt'):
            codec, verify_codec, width = 'pcm_f32le', 'pcm_f32le', 4
        elif bits <= 32:
            codec, verify_codec, width = ('pcm_s32le' if bits > 24 else 'pcm_s24le'), 'pcm_s32le', 4
        else:
            raise ValueError('Unsupported recorder sample format; preserve original separately')
        offset = round(float(t['offset_seconds']) * rate) / rate
        t['offset_seconds'] = offset
        start, end = interval(duration, float(s['duration']), offset)
        validate_anchors(t, start, end)
        prepared.append({**t, 'source': str(path), 'source_sha256': fingerprint(path), 'sample_rate': rate,
                         'output_codec': codec, 'verification_codec': verify_codec,
                         'verification_sample_bytes': width,
                         'camera_overlap': [start, end], 'leading_silence_seconds': start,
                         'trailing_silence_seconds': duration-end})
    output.parent.mkdir(parents=True, exist_ok=True)
    lock = output.with_suffix('.remux.lock')
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    temp = None
    try:
        fd, name = tempfile.mkstemp(prefix='.remux-', suffix='.mov', dir=output.parent)
        os.close(fd); temp = Path(name)
        cmd = ['ffmpeg', '-nostdin', '-v', 'warning', '-y', '-i', str(camera)]
        for t in prepared:
            cmd += ['-i', t['source']]
        filters = []
        for i, t in enumerate(prepared):
            rate = t['sample_rate']; offset = t['offset_seconds']; total = round(duration*rate)
            trim = max(0, round(offset*rate)); delay = max(0, round(-offset*rate))
            filters.append(f"[{i+1}:{t['stream_index']}]atrim=start_sample={trim},asetpts=PTS-STARTPTS,"
                           f"adelay={delay}S:all=1,apad=whole_len={total},atrim=end_sample={total}[w{i}]")
        cmd += ['-filter_complex', ';'.join(filters), '-map', '0:v:0', '-map', '0:a?']
        for i in range(len(prepared)):
            cmd += ['-map', f'[w{i}]']
        cmd += ['-map_metadata', '0', '-c:v', 'copy', '-c:a', 'copy']
        for i in range(len(audios)):
            cmd += [f'-metadata:s:a:{i}', f'title=Camera CH{i+1}', f'-disposition:a:{i}', 'default' if i==0 else '0']
        for i, t in enumerate(prepared, len(audios)):
            cmd += [f'-c:a:{i}', t['output_codec'], f'-metadata:s:a:{i}', 'title='+t['label'], f'-disposition:a:{i}', '0']
        cmd += [str(temp)]
        _, warnings = call(cmd)
        copied = []
        source_hashes, output_hashes = stream_hashes(camera), stream_hashes(temp)
        selectors = ['0:v:0', *[f'0:a:{i}' for i in range(len(audios))]]
        if len(source_hashes) != len(selectors) or source_hashes != output_hashes[:len(selectors)]:
            raise ValueError('Copied video/camera audio payload changed')
        copied = [{'stream': selector, 'sha256': 'SHA256='+digest}
                  for selector, digest in zip(selectors, source_hashes)]
        decoded = stream_hashes(temp, decoded_audio=True, formats={i: t['verification_codec']
                                for i, t in enumerate(prepared, len(audios))})
        samples = []
        for i, track in enumerate(prepared, len(audios)):
            expected, decode_warnings = expected_audio_hash(track, duration)
            warnings += decode_warnings
            if i >= len(decoded) or decoded[i] != expected:
                raise ValueError('Added audio samples differ from trimmed source and silence')
            samples.append({'audio_stream_ordinal': i, 'sha256': expected,
                            'trim_and_padding_verified': True})
        result = probe(temp)
        av = [s for s in result if s['codec_type']=='audio']
        vv = next(s for s in result if s['codec_type']=='video')
        rotation = lambda s: next((x.get('rotation') for x in s.get('side_data_list', []) if 'rotation' in x), None)
        if (rotation(videos[0]) != rotation(vv) or abs(float(vv['duration'])-duration) > .002 or
                len(av) != len(audios)+len(prepared)):
            raise ValueError('Output duration, rotation or track count changed unexpectedly')
        for s in av[len(audios):]:
            if abs(float(s['duration'])-duration) > .002 or abs(float(s.get('start_time',0))) > .002:
                raise ValueError('Added audio does not span the video timeline')
        data = {'schema': 'footage-remux/1', 'camera': str(camera), 'camera_sha256': fingerprint(camera),
                'output': str(output), 'video_duration': duration, 'tracks': prepared,
                'copied_stream_verification': copied, 'added_sample_verification': samples,
                'output_sha256': fingerprint(temp), 'plan_sha256': fingerprint(Path(plan_path)),
                'warnings': warnings,
                'limitations': 'Constant offset only; no drift correction. Auxiliary camera data streams omitted; originals preserved. Listening/editor import not certified.'}
        # Hard-link publication is atomic and refuses to replace an existing output.
        os.link(temp, output)
        with receipt.open('x') as f:
            json.dump(data, f, indent=2); f.write('\n')
        return data
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    args = parser.parse_args()
    try:
        result = remux(args.plan)
        print(result['output']); print('Verified copied video/audio; see .remux.json for coverage and warnings.')
    except (ValueError, OSError, KeyError, TypeError) as e:
        parser.exit(1, f'error: {e}\n')
