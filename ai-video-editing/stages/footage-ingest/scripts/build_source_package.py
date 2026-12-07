#!/usr/bin/env python3
"""Build a factual shoot entry and checked person views from reviewed source evidence.

No speech recognition, speaker identification, sync discovery, or creative ranking.
Input is a revisioned snapshot of the existing shoot source map; see the reference.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile

from remux_audio import validate_anchors

VERSION = 1


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def span(start, end, duration):
    start, end = float(start), float(end)
    require(all(math.isfinite(x) for x in (start, end, duration)) and
            0 <= start < end <= duration + .001, 'Invalid or out-of-range interval')
    return start, end


def clock(seconds):
    ms = round(seconds * 1000)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}'


def source_checks(source):
    methods = {
        'transcript': {'reviewed'},
        'sampled_picture': {'reviewed'},
        'moving_picture': {'reviewed'},
        'listening': {'reviewed'},
        'audio_signal': {'signal_present', 'zero_signal', 'no_audio_stream'},
        'picture_search': {'no_match_found'},
    }
    checks = []
    for check in source.get('coverage_checks', []):
        method = check.get('method')
        require(check.get('result') in methods.get(method, ()) and check.get('evidence'),
                'Coverage check needs a supported method, result and evidence')
        if method in ('audio_signal', 'listening'):
            require(check.get('track'), 'Audio coverage check needs a source track')
        start, end = span(check['start'], check['end'], source['duration'])
        checks.append({**check, 'start': start, 'end': end})
    return checks


def safe_name(name):
    require(isinstance(name, str) and name.strip(), 'Missing person name')
    result = re.sub(r'[/\\\x00-\x1f:*?"<>|]', '_', name.strip())
    require(result not in ('.', '..'), 'Unsafe person name')
    return result


def load_words(path, duration, source_path=None):
    data = json.loads(Path(path).read_text())
    if isinstance(data, dict) and data.get('source') and source_path:
        require(Path(data['source']).resolve() == Path(source_path).resolve(), 'Transcript names a different media source')
    words = data if isinstance(data, list) else data.get('words')
    if words is None:
        words = [word for segment in data.get('segments', []) for word in segment.get('words', [])]
    require(isinstance(words, list), 'Expected word timings or WhisperX segments')
    good, issues = [], []
    for index, word in enumerate(words):
        text = word.get('word', word.get('text', '')).strip()
        require(bool(text), 'Empty transcript word')
        try:
            start, end = span(word['start'], word['end'], duration)
        except (ValueError, KeyError, TypeError):
            issues.append({'index': index, 'text': text, 'reason': 'Missing or invalid word timing'})
            continue
        good.append({'index': index, 'text': text, 'start': start, 'end': end,
                     'score': word.get('score')})
    require(all(a['start'] <= b['start'] for a, b in zip(good, good[1:])),
            'Word timings must be in source order')
    return good, issues


def prepare(snapshot):
    require(snapshot.get('schema') == 'video-source-package/1', 'Unsupported source map schema')
    require(bool(snapshot.get('shoot')), 'Missing shoot identity')
    sources, people, paths = {}, {}, set()
    for person in snapshot.get('people', []):
        require(person['id'] not in people and person.get('identity_evidence'),
                'Person IDs must be unique and identity evidence is required')
        folder = safe_name(person['name'])
        require(folder.casefold() not in paths, 'Person folder names collide')
        paths.add(folder.casefold())
        people[person['id']] = {**person, 'folder': folder}
    for item in snapshot['sources']:
        require(item['id'] not in sources, 'Duplicate source ID')
        require(item['kind'] in ('video', 'audio', 'photo', 'other'), 'Unknown source kind')
        source = dict(item)
        path = Path(source['path']).resolve(strict=True)
        require(source.get('sha256') == sha(path), 'Source fingerprint mismatch: ' + source['id'])
        source['path'] = str(path)
        require(not any(s['path'] == source['path'] for s in sources.values()), 'Duplicate source path')
        source['duration'] = float(source.get('duration', 0))
        require(math.isfinite(source['duration']) and source['duration'] >= 0, 'Invalid duration')
        review = source.get('visual', {'status': 'unreviewed' if source['kind'] in ('video', 'photo') else 'not_applicable'})
        require(review['status'] in ('unreviewed', 'sampled', 'complete', 'not_applicable'), 'Invalid visual state')
        if source['kind'] in ('video', 'photo'):
            require(review['status'] != 'not_applicable', 'Picture source cannot bypass visual review')
            if review['status'] != 'unreviewed':
                require(review.get('observations') and review.get('evidence'), 'Visual observations need evidence')
        source['visual'] = review
        source['words'], source['timing_issues'] = [], []
        if source.get('words_path'):
            source['words'], source['timing_issues'] = load_words(source['words_path'], source['duration'], source['path'])
            source['words_sha256'] = sha(source['words_path'])
        source['coverage_checks'] = source_checks(source)
        assignments = source.get('attribution', [])
        for assignment in assignments:
            span(assignment['start'], assignment['end'], source['duration'])
            require(assignment.get('person_id') in people and assignment.get('evidence'),
                    'Speech attribution needs a confirmed person and evidence')
        assignments = sorted(assignments, key=lambda a: a['start'])
        require(all(a['end'] <= b['start'] for a, b in zip(assignments, assignments[1:])),
                'Speaker attribution intervals overlap; resolve mixed speech first')
        source['attribution'] = assignments
        require(not source.get('wearer_id') or source['wearer_id'] in people,
                'Wearer reference needs a confirmed person; it does not assign speech')
        sources[source['id']] = source
    cameras = {s['path']: s for s in sources.values() if s['kind'] == 'video'}
    camera_set = hashlib.sha256(canonical(sorted((s['id'], s['sha256']) for s in cameras.values())).encode()).hexdigest()
    by_path = {s['path']: s for s in sources.values()}
    mappings, receipts = defaultdict(list), {}
    for camera in cameras.values():
        if camera['duration'] > 0:
            mappings[camera['id']].append({'start': 0, 'end': camera['duration'], 'offset': 0,
                'camera': camera['id'], 'track': 'Original camera audio', 'receipt': None})
    for receipt_path in snapshot.get('sync_receipts', []):
        receipt_path = Path(receipt_path).resolve(strict=True)
        receipt = json.loads(receipt_path.read_text())
        require(receipt.get('schema') == 'footage-remux/1', 'Expected verified remux receipt')
        camera = cameras.get(str(Path(receipt['camera']).resolve()))
        require(camera is not None and receipt['camera_sha256'] == camera['sha256'], 'Receipt camera changed or absent')
        require(sha(receipt['output']) == receipt['output_sha256'], 'Synced output changed')
        require(receipt.get('copied_stream_verification') and receipt.get('added_sample_verification'),
                'Receipt lacks media verification')
        require(len(receipt['added_sample_verification']) == len(receipt['tracks']) and
                all(v.get('trim_and_padding_verified') is True for v in receipt['added_sample_verification']),
                'Receipt does not verify every added track')
        receipts[str(receipt_path)] = sha(receipt_path)
        require(abs(float(receipt['video_duration']) - camera['duration']) <= .01, 'Camera duration differs from receipt')
        for track in receipt['tracks']:
            source = by_path.get(str(Path(track['source']).resolve()))
            require(source is not None and track['source_sha256'] == source['sha256'], 'Receipt recorder changed or absent')
            require(track.get('sync_status') == 'verified', 'Unverified recorder mapping')
            start, end = span(*track['camera_overlap'], camera['duration'])
            validate_anchors(track, start, end)
            offset = float(track['offset_seconds'])
            span(start + offset, end + offset, source['duration'])
            mappings[source['id']].append({'start': start + offset, 'end': end + offset,
                'offset': offset, 'camera': camera['id'], 'track': track['label'], 'receipt': str(receipt_path),
                'stream_index': track.get('stream_index')})
    for source in sources.values():
        for duplicate in source.get('duplicate_ranges', []):
            a, b = span(duplicate['start'], duplicate['end'], source['duration'])
            require(duplicate.get('preferred_source') in sources and duplicate['preferred_source'] != source['id']
                    and duplicate.get('evidence'), 'Duplicate exclusion needs another source and evidence')
            preferred = sources[duplicate['preferred_source']]
            pa, pb = span(duplicate['preferred_start'], duplicate['preferred_end'], preferred['duration'])
            original_words = [w for w in source['words'] if a <= w['start'] and w['end'] <= b]
            preferred_words = [w for w in preferred['words'] if pa <= w['start'] and w['end'] <= pb]
            normalize = lambda words: [re.sub(r'\W', '', w['text']).casefold() for w in words]
            require(original_words and normalize(original_words) == normalize(preferred_words),
                    'Preferred transcript does not retain the duplicate exchange; review corrections before exclusion')
            def identities(item, words):
                return [next((r['person_id'] for r in item['attribution']
                    if r['start'] <= w['start'] and w['end'] <= r['end']), None) for w in words]
            ids = identities(source, original_words)
            require(None not in ids and ids == identities(preferred, preferred_words),
                    'Duplicate exchange requires consistent confirmed speaker attribution')
            require(not any(max(pa, r['start']) < min(pb, r['end']) for r in preferred.get('duplicate_ranges', [])),
                    'Preferred transcript is itself excluded; resolve duplicate chain')
            for original, chosen in zip(original_words, preferred_words):
                original_video = {m['camera'] for m in mappings[source['id']]
                    if max(original['start'], m['start']) < min(original['end'], m['end'])}
                preferred_video = {m['camera'] for m in mappings[preferred['id']]
                    if max(chosen['start'], m['start']) < min(chosen['end'], m['end'])}
                require(original_video <= preferred_video, 'Preferred transcript would lose verified camera references')
        for reviewed in source.get('outside_video', []):
            a, b = span(reviewed['start'], reviewed['end'], source['duration'])
            require(reviewed.get('evidence') and reviewed.get('camera_set_sha256') == camera_set,
                    'Non-overlap review must identify evidence and the current camera inventory fingerprint')
            require(not any(max(a, m['start']) < min(b, m['end']) for m in mappings[source['id']]),
                    'Non-overlap review conflicts with verified footage')
    return sources, people, mappings, receipts, camera_set


def summarize_coverage(sources, mappings):
    result = {}
    for source in sources.values():
        result[source['id']] = {
            'name': Path(source['path']).name, 'locator': source.get('url') or source['path'],
            'kind': source['kind'], 'duration_seconds': source['duration'],
            'clock': 'original_file_elapsed_seconds' if source['duration'] else 'not_applicable',
            'visual': source['visual'], 'checks': source['coverage_checks'],
            'word_timings': source.get('words_path'), 'timed_word_count': len(source['words']),
            'attribution': source['attribution'], 'confirmed_camera_gaps': source.get('outside_video', []),
            'verified_audio_links': [], 'audio_candidates': [],
        }
    for ident, matches in mappings.items():
        for match in matches:
            if not match['receipt']:
                continue  # A camera's own transcript clock says nothing about signal.
            start, end, offset = match['start'], match['end'], match['offset']
            link = {'camera_id': match['camera'], 'camera_range': [start - offset, end - offset],
                    'audio_source_id': ident, 'audio_range': [start, end], 'track': match['track'],
                    'stream_index': match['stream_index'], 'receipt': match['receipt']}
            for source_id in dict.fromkeys((ident, match['camera'])):
                result[source_id]['verified_audio_links'].append(link)
    for source in sources.values():
        for candidate in source.get('audio_candidates', []):
            recorder = sources.get(candidate.get('audio_source_id'))
            require(source['kind'] == 'video' and recorder is not None and recorder['kind'] == 'audio'
                    and candidate.get('evidence'), 'Audio candidate needs a picture source, recorder and evidence')
            link = {'camera_id': source['id'], 'audio_source_id': recorder['id'],
                    'camera_range': list(span(*candidate['camera_range'], source['duration'])),
                    'audio_range': list(span(*candidate['audio_range'], recorder['duration'])),
                    'track': candidate.get('track'), 'evidence': candidate['evidence']}
            result[source['id']]['audio_candidates'].append(link)
            result[recorder['id']]['audio_candidates'].append(link)
    return result


def classify(word, source, mappings):
    matches = [m for m in mappings if max(word['start'], m['start']) < min(word['end'], m['end'])]
    if matches:
        # A word touching the edge is retained, with no claim the entire word has video.
        full = any(m['start'] <= word['start'] and word['end'] <= m['end'] for m in matches)
        return ('video' if full else 'partial_video'), matches
    outside = any(r['start'] <= word['start'] and word['end'] <= r['end'] for r in source.get('outside_video', []))
    return ('audio_only' if outside else 'unresolved'), []


def passages(records):
    groups = []
    for row in records:
        key = (row['source'], row['category'], tuple((m['camera'], m['track'], m['offset']) for m in row['matches']))
        if (groups and groups[-1]['key'] == key and row['start'] - groups[-1]['end'] <= 2
                and len(groups[-1]['words']) < 28):
            groups[-1]['words'].append(row['text']); groups[-1]['end'] = row['end']
            groups[-1]['check_words'] |= row['check_words']
        else:
            groups.append({**row, 'key': key, 'words': [row['text']]})
    return groups


def render_person(person, records, sources):
    header = [person['name'],
              ('STATUS: PENDING SPEECH ATTRIBUTION — coverage notes only; not a completed person transcript.' if not records
               else 'STATUS: Attributed machine-transcript view; unassigned speech stays in source transcripts.'),
              'Identity evidence: ' + person['identity_evidence'],
              'Machine transcript view; wording and exact cut boundaries require source listening.',
              'Video overlap does not establish speaker visibility. Times retain original source clocks.', '']
    for source in sources.values():
        if source.get('wearer_id') == person['id'] or any(a['person_id'] == person['id'] for a in source['attribution']):
            header += [f"Source coverage: {source['id']} | {source.get('date', 'date unknown')} | {source['duration']:.3f}s",
                       'Full source: ' + source['path'],
                       'Source words: ' + str(len(source['words'])) + '; untimed/invalid words: ' + str(len(source['timing_issues'])),
                       'Source limits: ' + str(source.get('notes', 'Machine draft; speaker and audio review limits remain explicit.'))]
    header += ['Only reviewed attributed words appear below; wearer confirmation alone does not assign surrounding voices.', '']
    results = {}
    for filename, categories in [('01 - Video Overlap.txt', ['video', 'partial_video']),
                                  ('02 - Audio Only - NO VERIFIED VIDEO.txt', ['audio_only', 'unresolved'])]:
        lines = header.copy()
        for category in categories:
            title = {'video': 'VERIFIED VIDEO OVERLAP', 'partial_video': 'PARTIAL WORD AT VIDEO BOUNDARY — CHECK SOURCE',
                     'audio_only': 'OUTSIDE ESTABLISHED VIDEO COVERAGE',
                     'unresolved': 'VIDEO MATCH UNRESOLVED — NOT PROOF OF NO VIDEO'}[category]
            lines += [title]
            selected = [r for r in records if r['category'] == category]
            if not selected: lines.append('No confirmed attributed words in this category for the supplied source revision.')
            for row in passages(selected):
                source = sources[row['source']]
                lines.append(('CHECK WORD TIMING/WORDING ' if row['check_words'] else '') +
                             f"[{source['id']} | {source.get('date', 'date unknown')} | {Path(source['path']).name} | "
                             f"source {clock(row['start'])} → {clock(row['end'])}] " + ' '.join(row['words']))
                for match in row['matches']:
                    a, b = max(row['start'], match['start']), min(row['end'], match['end'])
                    lines.append(f"  VIDEO {match['camera']} | {clock(a-match['offset'])} → {clock(b-match['offset'])} | {match['track']}")
            lines.append('')
        results[filename] = '\n'.join(lines)
    return results


def build(map_path, output):
    map_path, output = Path(map_path).resolve(strict=True), Path(output).absolute()
    raw = json.loads(map_path.read_text())
    sources, people, mappings, receipts, camera_set = prepare(raw)
    coverage = summarize_coverage(sources, mappings)
    per_person, counts, unknown = defaultdict(list), Counter(), []
    for source in sources.values():
        for word in source['words']:
            if any(r['start'] <= word['start'] and word['end'] <= r['end']
                   for r in source.get('duplicate_ranges', [])):
                counts['duplicate_reference'] += 1
                continue
            assigned = [a for a in source['attribution'] if a['start'] <= word['start'] and word['end'] <= a['end']]
            if not assigned:
                unknown.append({'source': source['id'], **word, 'reason': 'Speaker attribution unresolved'})
                counts['unattributed'] += 1
                continue
            category, matches = classify(word, source, mappings[source['id']])
            check = (word.get('score') is not None and float(word['score']) < .5) or word['end']-word['start'] > 1.5
            per_person[assigned[0]['person_id']].append({**word, 'source': source['id'], 'category': category,
                                                       'matches': matches, 'check_words': check})
            counts[category] += 1
        counts['invalid_word_timing'] += len(source['timing_issues'])
    expected = sum(len(s['words']) + len(s['timing_issues']) for s in sources.values())
    require(sum(counts.values()) == expected, 'Transcript word accounting failed')
    files = {}
    lines = [f"# {raw['shoot']} — START HERE", '', '## Available material',
             'This source revision covers the supplied files below; it does not establish that every shoot device has arrived.',
             'Footage, audio-only material, Plaud context and unresolved evidence have different uses.',
             '[Per-source coverage and clocks](#source-inventory)', '']
    kinds = Counter(s['kind'] for s in sources.values())
    lines += ['Supplied primary media: ' + ', '.join(f'{count} {kind}' for kind, count in kinds.items()),
              'Picture-source review: ' + canonical(dict(Counter(s['visual']['status'] for s in sources.values()
                                                       if s['kind'] in ('video', 'photo')))), '']
    inventory = ['## Source inventory', '']
    for source in sources.values():
        review = source['visual']
        summary = coverage[source['id']]
        inventory += [f"### {source['id']} — {source['kind']}",
                  f"Source: [{Path(source['path']).name}](<{source.get('url') or source['path']}>)",
                  f"Date: {source.get('date', 'unknown')}; duration: {source['duration']:.3f}s; clock: {summary['clock']}",
                  f"Visual review: {review['status']}"]
        for observation in review.get('observations', []):
            inventory.append('Visual observation: ' + canonical(observation))
        inventory += [f"Timed words: {len(source['words'])}; invalid/untimed words: {len(source['timing_issues'])}"]
        if source.get('words_path'):
            inventory.append(f"Full source transcript/timings: [word timings](<{source['words_path']}>)")
        for assignment in summary['attribution']:
            person = people[assignment['person_id']]['name']
            start, end = float(assignment['start']), float(assignment['end'])
            inventory.append(f"Confirmed speaker: {person}, {clock(start)}–{clock(end)}. {assignment['evidence']}")
        for check in summary['checks']:
            track = f" ({check['track']})" if check.get('track') else ''
            inventory.append(f"Check: {check['method']}{track}, {clock(check['start'])}–{clock(check['end'])}; {check['result']}. {check['evidence']}")
        if source['kind'] in ('video', 'audio') and not any(c['method'] == 'audio_signal' for c in summary['checks']):
            inventory.append('Source audio signal: unreviewed.')
        for link in summary['verified_audio_links'] + summary['audio_candidates']:
            verified = 'receipt' in link
            label = 'Verified recorder mapping' if verified else 'Recorder candidate (sync unverified)'
            (c0, c1), (a0, a1) = link['camera_range'], link['audio_range']
            inventory.append(f"{label}: {link['camera_id']} {clock(c0)}–{clock(c1)} → "
                             f"{link['audio_source_id']} {clock(a0)}–{clock(a1)}"
                             + (f"; track {link['track']}" if link.get('track') else '')
                             + ('.' if verified else f". {link['evidence']}"))
        for gap in summary['confirmed_camera_gaps']:
            inventory.append(f"Confirmed camera gap: {clock(float(gap['start']))}–{clock(float(gap['end']))}. {gap['evidence']}")
        inventory += ['Notes/restrictions: ' + str(source.get('notes', 'None supplied; use existing client restrictions.')), '']
        if source.get('wearer_id'):
            inventory += ['Confirmed wearer: ' + people[source['wearer_id']]['name'] + '; speech attribution is separate.', '']
    lines += ['## People and transcripts', '']
    if not people:
        lines.append('No confirmed person views yet; source transcripts remain available below. Speaker identity/attribution is pending.')
    for ident, person in people.items():
        folder = 'Transcripts/People/' + person['folder']
        for name, body in render_person(person, per_person[ident], sources).items():
            path = folder + '/' + name
            files[path] = body
            pending_label = ' — attribution pending' if not per_person[ident] else ''
            lines.append(f"- [{person['name']} — {name}{pending_label}](<{path}>)")
    lines += ['', '## Context and remaining work',
              'Shoot-level Footage Transcript and Plaud Context remain separate entry documents.']
    for entry in raw.get('entry_links', []):
        lines.append(f"- [{entry['label']}](<{entry['location']}>)")
    lines += ['Word accounting: ' + canonical(dict(counts)),
              f'{len(unknown)} words remain unattributed; they are preserved in the full source transcripts and build receipt.',
              'Unreviewed visuals, speaker attribution, matching, source listening and delivery remain pending wherever not verified.']
    for note in raw.get('pending', []): lines.append('- ' + note)
    lines += ['', *inventory]
    files['START HERE.md'] = '\n'.join(lines) + '\n'
    signature = hashlib.sha256(canonical({'version': VERSION, 'builder': sha(__file__), 'input': sha(map_path),
        'sources': [(s['id'], s['sha256'], s.get('words_sha256')) for s in sources.values()], 'receipts': receipts}).encode()).hexdigest()
    hashes = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in files.items()}
    receipt = {'schema': 'video-source-package-build/1', 'signature': signature, 'camera_set_sha256': camera_set,
               'word_counts': dict(counts), 'total_words': expected, 'unattributed_words': unknown,
               'timing_issues': {s['id']: s['timing_issues'] for s in sources.values() if s['timing_issues']},
               'source_map': str(map_path), 'source_map_sha256': sha(map_path), 'source_coverage': coverage,
               'files': hashes}
    if output.exists():
        previous = json.loads((output / 'build-receipt.json').read_text())
        require(previous['signature'] == signature, 'Changed inputs; preserve output and use a new revision directory')
        require(previous == receipt, 'Build receipt changed; preserve and inspect before reuse')
        require(all(sha(output / name) == digest for name, digest in hashes.items()),
                'Generated view was edited; preserve it and reconcile before rebuilding')
        return previous
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix='.source-package-', dir=output.parent))
    try:
        for name, text in files.items():
            path = temporary / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text)
        (temporary / 'build-receipt.json').write_text(json.dumps(receipt, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
        require(not output.exists(), 'Output appeared during build')
        os.rename(temporary, output)
    finally:
        if temporary.exists(): shutil.rmtree(temporary)
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_map', type=Path)
    parser.add_argument('--output', required=True, type=Path, help='New internal revision directory')
    args = parser.parse_args()
    try:
        result = build(args.source_map, args.output)
        print('Built source overview and person transcripts:', args.output)
        print('Word accounting:', canonical(result['word_counts']))
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f'error: {error}\n')
