#!/usr/bin/env python3
"""Resume whole-shoot waveform matching, verified remux, and source coverage reports."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile

import remux_audio as media

# Optional only for this worker; ordinary ingest/remux remain standard-library tools.
try:
    import numpy as np
    from scipy.signal import butter, sosfilt, correlate
except ImportError:
    np = None

VERSION = 2
RATE = 8000
SETTINGS = {'rate': RATE, 'band_hz': [200, 3500], 'max_error_seconds': .020,
            'discovery_correlation': .08, 'strong_correlation': .12, 'peak_ratio': 1.2}


def save(path, data):
    path = Path(path)
    fd, name = tempfile.mkstemp(prefix='.checkpoint-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data, f, indent=2, allow_nan=False); f.write('\n')
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def peak(y, x, rate=RATE):
    """Normalized waveform match, with a competing peak outside a 20 ms neighborhood."""
    n = len(x)
    if n < 16 or len(y) < n: return None
    x = np.asarray(x, dtype='float64'); x = x - x.mean()
    energy = float(x @ x)
    if energy < 1e-12: return None
    y = np.asarray(y, dtype='float64')
    cs = np.r_[0., np.cumsum(y*y)]; cm = np.r_[0., np.cumsum(y)]
    power = np.maximum(cs[n:]-cs[:-n]-(cm[n:]-cm[:-n])**2/n, 1e-20)
    score = correlate(y, x, mode='valid', method='fft') / np.sqrt(power*energy)
    k = int(np.argmax(np.abs(score)))
    other = np.abs(score).copy(); radius = max(1, round(.020*rate))
    other[max(0, k-radius):k+radius+1] = 0
    second = float(other.max())
    return {'seconds': k/rate, 'correlation': float(score[k]), 'second_peak': second,
            'peak_ratio': abs(float(score[k]))/max(second, 1e-12)}


def reliable(anchor):
    return (abs(anchor['correlation']) >= SETTINGS['strong_correlation'] and
            anchor['peak_ratio'] >= SETTINGS['peak_ratio'])


def coverage(anchors, start, end):
    times = [a['camera_seconds'] for a in anchors]
    return (len(set(times)) >= 3 and min(times) <= start+.2*(end-start) and
            max(times) >= end-.2*(end-start) and
            any(start+.2*(end-start) <= t <= end-.2*(end-start) for t in times))


def decide(anchors, start, end):
    strong = [a for a in anchors if reliable(a)]
    if not strong: return {'state': 'unresolved', 'reason': 'No unambiguous strong anchors'}
    offset = float(np.median([a['offset'] for a in strong]))
    # Never discard a strong disagreement to manufacture acceptance.
    conflicts = [a for a in strong if abs(a['offset']-offset) > SETTINGS['max_error_seconds']]
    if conflicts:
        return {'state': 'unresolved', 'reason': 'Conflicting timing evidence; investigate drift, gaps, reflections or repeated sound',
                'candidate_offset': offset, 'conflicts': conflicts}
    if not coverage(strong, start, end):
        return {'state': 'unresolved', 'reason': 'Insufficient beginning/interior/end evidence', 'candidate_offset': offset}
    return {'state': 'verified', 'offset_seconds': offset, 'anchors': strong}


def match_pair(camera, recorder):
    """Search the shorter recording inside the longer; supports brief recorders."""
    cd, rd = len(camera)/RATE, len(recorder)/RATE
    shorter = min(cd, rd)
    if shorter < .25:
        return {'state': 'unresolved', 'reason': 'Overlap too short for independent waveform anchors'}
    window = min(4., shorter/10)
    starts = np.linspace(.01, shorter-window-.01, max(9, math.ceil(shorter/60)))
    discovery = []
    reverse = rd < cd
    for t in starts:
        x = (recorder if reverse else camera)[round(t*RATE):round((t+window)*RATE)]
        m = peak(camera if reverse else recorder, x)
        if not m: continue
        c, r = (m['seconds'], float(t)) if reverse else (float(t), m['seconds'])
        discovery.append({**m, 'camera_seconds': c, 'recorder_seconds': r, 'offset': r-c})
    seeds = [a for a in discovery if abs(a['correlation']) >= SETTINGS['discovery_correlation'] and a['peak_ratio'] >= 1.15]
    groups = []
    for a in seeds:
        cluster = [b for b in seeds if abs(b['offset']-a['offset']) <= .08]
        if len(cluster) >= 2 and not any(abs(a['offset']-g) < .1 for g in groups):
            groups.append(float(np.median([b['offset'] for b in cluster])))
    trials = []
    for offset in groups:
        start, end = max(0., -offset), min(cd, rd-offset)
        window = min(4., (end-start)/10)
        margin = min(.2, (end-start)/30)
        anchors = []
        for t in np.linspace(start+margin+.01, end-window-margin-.01, 13):
            x = camera[round(t*RATE):round((t+window)*RATE)]
            base = max(0., t+offset-margin)
            y = recorder[round(base*RATE):round((t+offset+window+margin)*RATE)]
            m = peak(y, x)
            if m:
                r = base+m['seconds']
                anchors.append({**m, 'camera_seconds': float(t), 'recorder_seconds': r, 'offset': r-t})
        trials.append({'seed_offset': offset, 'overlap': [start, end], 'measured_anchors': anchors,
                       **decide(anchors, start, end)})
    verified = [t for t in trials if t['state'] == 'verified']
    result = {'discovery': discovery, 'trials': trials}
    if len(verified) == 1:
        return {**result, **{k: verified[0][k] for k in ('state', 'offset_seconds', 'anchors')}}
    return {**result, 'state': 'unresolved' if seeds else 'no_verified_match',
            'reason': 'Multiple plausible mappings' if len(verified)>1 else 'No unique mapping passed verification'}


def reconcile(channels):
    good = [c for c in channels if c['result']['state'] == 'verified']
    if not good:
        return {'state': 'unresolved' if any(c['result']['state']=='unresolved' for c in channels) else 'no_verified_match'}
    chosen = good[0]
    offset = chosen['result']['offset_seconds']
    if any(abs(c['result']['offset_seconds']-offset) > .020 for c in good):
        return {'state': 'unresolved', 'reason': 'Camera reference channels disagree'}
    # An alternate channel is a cross-check, not permission to hide strong conflicts.
    if any(t.get('conflicts') for c in channels for t in c['result'].get('trials', [])):
        return {'state': 'unresolved', 'reason': 'Strong conflicting evidence requires review even though another channel matched'}
    return {'state': 'verified', 'reference_stream': chosen['stream_index'],
            'reference_channel': chosen.get('channel_index', 0),
            'offset_seconds': offset, 'anchors': chosen['result']['anchors']}


def inspect(entry, kind):
    path = Path(entry['path']).expanduser().resolve(strict=True)
    streams = media.probe(path)
    audios = [s for s in streams if s['codec_type']=='audio']
    videos = [s for s in streams if s['codec_type']=='video']
    if kind == 'camera' and len(videos) != 1: raise ValueError('Camera must have one video: '+str(path))
    selected = entry.get('reference_streams', [audios[0]['index']] if audios else []) if kind=='camera' else [entry.get('stream_index', audios[0]['index'] if audios else -1)]
    if not selected: raise ValueError('No reference audio: '+str(path))
    references = []
    for index in selected:
        found = [s for s in audios if s['index']==index]
        if len(found)!=1 or found[0].get('channels',0)<1 or (kind=='recorder' and found[0]['channels']!=1) or abs(float(found[0].get('start_time',0)))>.001:
            raise ValueError('Select zero-start camera audio or mono recorder streams: '+str(path))
        references.extend({'stream_index': index, 'channel_index': channel}
                          for channel in range(found[0]['channels']))
    return {'path': str(path), 'sha256': media.fingerprint(path), 'streams': selected,
            'label': entry.get('label', path.stem), 'kind': kind, 'references': references}


def run(config_path, job, match_only=False):
    if np is None: raise ValueError('This worker requires numpy and scipy in its Python environment')
    config = json.loads(Path(config_path).read_text()); job = Path(job).resolve()
    inputs = [inspect(e, 'camera') for e in config['cameras']] + [inspect(e, 'recorder') for e in config['recorders']]
    if not config['cameras'] or not config['recorders']: raise ValueError('Supply camera and recorder inventories')
    keys = [(x['path'], tuple(x['streams']), x['kind']) for x in inputs]
    if len(keys)!=len(set(keys)): raise ValueError('Duplicate inventory entries')
    signature = digest({'inputs': inputs, 'settings': SETTINGS, 'version': VERSION,
                        'worker': media.fingerprint(Path(__file__)), 'remux': media.fingerprint(Path(media.__file__))})
    job.mkdir(parents=True, exist_ok=True)
    lock = job/'worker.lock'; fd = os.open(lock, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600)
    os.write(fd, str(os.getpid()).encode()); os.close(fd)
    try:
        state_path = job/'state.json'
        if state_path.exists():
            state = json.loads(state_path.read_text())
            if state['signature'] != signature: raise ValueError('Inputs/settings/worker changed; preserve this job and use a new revision directory')
        else:
            state = {'schema': 'shoot-audio/1', 'signature': signature, 'inputs': inputs,
                     'settings': SETTINGS, 'pairs': {}, 'outputs': {}, 'complete': False}
            save(state_path, state)
        cameras = [x for x in inputs if x['kind']=='camera']; recorders = [x for x in inputs if x['kind']=='recorder']
        cache = job/'analysis'; cache.mkdir(exist_ok=True)
        def audio(item, index, channel=0):
            key = digest([item['sha256'], index, channel, SETTINGS]); path = cache/(key+'.npy')
            if not path.exists():
                import subprocess
                p = subprocess.run(['ffmpeg','-nostdin','-v','error','-i',item['path'],'-map',f'0:{index}',
                                    '-af',f'pan=mono|c0=c{channel}','-ar',str(RATE),'-ac','1','-f','f32le','-'],capture_output=True)
                if p.returncode: raise ValueError(p.stderr.decode(errors='replace')[-3000:])
                # Warnings remain visible in the job, even when FFmpeg returned success.
                if p.stderr: (cache/(key+'.decode-warning.txt')).write_bytes(p.stderr)
                a = sosfilt(butter(3, SETTINGS['band_hz'], fs=RATE, btype='bandpass', output='sos'),
                            np.frombuffer(p.stdout,dtype='<f4')).astype('float32')
                temporary = path.with_suffix('.tmp.npy'); np.save(temporary, a); os.replace(temporary,path)
            return np.load(path, mmap_mode='r')
        for ci, camera in enumerate(cameras):
            for ri, recorder in enumerate(recorders):
                key = f'{ci}:{ri}'
                if key in state['pairs']: continue
                channels = []
                for reference in camera['references']:
                    index, channel = reference['stream_index'], reference['channel_index']
                    result = match_pair(audio(camera,index,channel), audio(recorder,recorder['streams'][0]))
                    channels.append({**reference, 'result': result})
                state['pairs'][key] = {'camera': ci, 'recorder': ri, 'channels': channels, **reconcile(channels)}
                save(state_path,state)
                print(Path(camera['path']).name, recorder['label'], state['pairs'][key]['state'], flush=True)
            if match_only: continue
            tracks = []
            for ri, recorder in enumerate(recorders):
                result = state['pairs'][f'{ci}:{ri}']
                if result['state']=='verified':
                    tracks.append({'source':recorder['path'], 'stream_index':recorder['streams'][0],
                                   'label':recorder['label'], 'offset_seconds':result['offset_seconds'],
                                   'sync_status':'verified', 'method':'Distributed normalized waveform anchors; all measured/conflicting evidence in state.json; reference stream '+str(result['reference_stream'])+' channel '+str(result['reference_channel']),
                                   'anchors':result['anchors']})
            if not tracks:
                state['outputs'][str(ci)] = {'state':'camera_audio_only', 'path':camera['path'],
                                             'reason':'No verified wearable attachment; original camera file retained'}
                save(state_path,state); continue
            target = job/(f'{ci+1:03d}-'+Path(camera['path']).stem+'-with-wearables.mov')
            plan = {'camera':camera['path'],'output':str(target),'tracks':tracks}
            plan_path = target.with_suffix('.plan.json'); receipt = target.with_suffix('.remux.json')
            if plan_path.exists() and json.loads(plan_path.read_text())!=plan:
                raise ValueError('Existing plan differs; preserve it and use a new revision')
            if not plan_path.exists(): save(plan_path,plan)
            if target.exists() or receipt.exists():
                if not (target.exists() and receipt.exists()): raise ValueError('Partial output/receipt; inspect and preserve before retrying')
                proof=json.loads(receipt.read_text())
                if proof.get('plan_sha256')!=media.fingerprint(plan_path) or proof.get('output_sha256')!=media.fingerprint(target):
                    raise ValueError('Existing output or receipt does not match this plan')
            else:
                video_duration = float(next(s for s in media.probe(camera['path']) if s['codec_type']=='video')['duration'])
                required = Path(camera['path']).stat().st_size + sum(
                    round(video_duration * int(next(s for s in media.probe(t['source']) if s['index']==t['stream_index'])['sample_rate']))*3
                    for t in tracks)
                if shutil.disk_usage(job).free < required*1.2: raise ValueError('Insufficient free space for remux and verification')
                media.remux(plan_path)
            state['outputs'][str(ci)]={'state':'remux_verified','path':str(target),'receipt':str(receipt)}
            save(state_path,state)
        state['complete'] = not match_only and len(state['outputs'])==len(cameras)
        state['matching_complete'] = True
        save(state_path,state)
        report = {'schema':'shoot-audio-coverage/1', 'matching_complete':True, 'output_pass_complete':state['complete'],
                  'cameras':[], 'recorders':[], 'limitations':['No listening or editor-import certification.',
                  'No automatic drift correction; unresolved evidence stays pending.', 'Transcription remains a separate stage.']}
        for ci,camera in enumerate(cameras):
            pairs = [v for v in state['pairs'].values() if v['camera']==ci]
            output = state['outputs'].get(str(ci))
            tracks = []
            if output and output['state']=='remux_verified':
                receipt = json.loads(Path(output['receipt']).read_text())
                camera_count = len(receipt['copied_stream_verification'])-1
                tracks = [{'audio_track':camera_count+i+1, 'label':t['label'], 'source':t['source'],
                           'coverage_seconds':t['camera_overlap'], 'leading_silence_seconds':t['leading_silence_seconds'],
                           'trailing_silence_seconds':t['trailing_silence_seconds']} for i,t in enumerate(receipt['tracks'])]
            report['cameras'].append({'source':camera['path'], 'output':output, 'wearable_tracks':tracks, 'matches':pairs})
        for ri,recorder in enumerate(recorders):
            pairs = [v for v in state['pairs'].values() if v['recorder']==ri]
            report['recorders'].append({'source':recorder['path'],'label':recorder['label'],
                'verified_camera_indices':[v['camera'] for v in pairs if v['state']=='verified'],
                'state':'attached' if any(v['state']=='verified' for v in pairs) and not match_only else
                        'verified_match' if any(v['state']=='verified' for v in pairs) else
                        'unresolved' if any(v['state']=='unresolved' for v in pairs) else 'no_verified_match'})
        save(job/'coverage.json',report)
        lines=['# Shoot audio coverage','', '| Camera | Result | Output |','|---|---|---|']
        for c in report['cameras']:
            output=c['output'] or {'state':'matching_only','path':c['source']}
            count=sum(v['state']=='verified' for v in c['matches'])
            lines.append(f"| {Path(c['source']).name} | {count} verified wearable matches; {output['state']} | {output['path']} |")
        lines+=['','Added track coverage (camera seconds):','']
        for c in report['cameras']:
            for t in c['wearable_tracks']:
                start,end=t['coverage_seconds']
                lines.append(f"- {Path(c['source']).name}, audio track {t['audio_track']}: {t['label']}, {start:.3f}–{end:.3f}s; silence outside this range.")
        lines+=['','Recorder coverage:','']+[f"- {r['label']}: {r['state']}" for r in report['recorders']]
        lines+=['','See coverage.json and per-output receipts for source identities, anchors, track coverage and silence padding. All inputs remain intact.','',*report['limitations']]
        (job/'coverage.md').write_text('\n'.join(lines)+'\n')
        return report
    finally:
        lock.unlink(missing_ok=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inventory', type=Path); parser.add_argument('--job', required=True, type=Path)
    parser.add_argument('--match-only',action='store_true')
    args=parser.parse_args()
    try: run(args.inventory,args.job,args.match_only)
    except (ValueError,OSError,KeyError,TypeError) as e: parser.exit(1,f'error: {e}\n')
