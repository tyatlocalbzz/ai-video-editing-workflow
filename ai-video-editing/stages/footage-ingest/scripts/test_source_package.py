import copy
import json
from pathlib import Path
import tempfile
import unittest

import build_source_package as package


class SourcePackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.map = self.root / 'source-map.json'
        self.output = self.root / 'revision-1'
        self.camera = self.source('camera', 'video', 4)
        self.mic = self.source('mic', 'audio', 10)
        self.words = self.root / 'words.json'
        self.words.write_text(json.dumps({'words': [
            {'word': 'before', 'start': 0, 'end': 1},
            {'word': 'edge', 'start': 1.8, 'end': 2.2},
            {'word': 'during', 'start': 3, 'end': 4},
            {'word': 'after', 'start': 8, 'end': 9},
            {'word': 'other voice', 'start': 9, 'end': 9.5},
            {'word': 'untimed'}]}))
        self.mic.update(words_path=str(self.words), attribution=[
            {'start': 0, 'end': 9, 'person_id': 'p1', 'evidence': 'Reviewed speaker intervals; wearer confirmed by the producer'}])
        output = self.root / 'synced.mov'; output.write_bytes(b'synced fixture')
        self.receipt = self.root / 'sync.json'
        self.receipt.write_text(json.dumps({'schema': 'footage-remux/1', 'camera': self.camera['path'],
            'camera_sha256': self.camera['sha256'], 'video_duration': 4, 'output': str(output),
            'output_sha256': package.sha(output), 'copied_stream_verification': [{'fixture': True}],
            'added_sample_verification': [{'trim_and_padding_verified': True}],
            'tracks': [{'source': self.mic['path'], 'source_sha256': self.mic['sha256'],
                        'sync_status': 'verified', 'camera_overlap': [0, 4],
                        'offset_seconds': 2, 'label': 'Mic A', 'method': 'Known synthetic test relationship',
                        'anchors': [{'camera_seconds': t, 'recorder_seconds': t+2} for t in [0, 2, 4]]}]}))
        self.data = {'schema': 'video-source-package/1', 'shoot': 'Test shoot',
            'people': [{'id': 'p1', 'name': 'Person One', 'identity_evidence': 'Producer confirmed Recorder A'}],
            'sources': [self.camera, self.mic], 'sync_receipts': [str(self.receipt)]}

    def source(self, ident, kind, duration):
        path = self.root / ident; path.write_bytes(ident.encode())
        return {'id': ident, 'kind': kind, 'path': str(path), 'sha256': package.sha(path), 'duration': duration}

    def run_build(self):
        self.map.write_text(json.dumps(self.data)); return package.build(self.map, self.output)

    def person_text(self, name):
        return (self.output / 'Transcripts/People/Person One' / name).read_text()

    def test_partition_preserves_partial_words_unknown_speakers_and_untimed_text(self):
        result = self.run_build()
        self.assertEqual(result['total_words'], 6)
        self.assertEqual(result['word_counts'], {'unresolved': 2, 'partial_video': 1,
                                               'video': 1, 'unattributed': 1, 'invalid_word_timing': 1})
        footage = self.person_text('01 - Video Overlap.txt')
        self.assertIn('during', footage); self.assertIn('PARTIAL WORD', footage)
        self.assertNotIn('other voice', footage)
        audio = self.person_text('02 - Audio Only - NO VERIFIED VIDEO.txt')
        self.assertIn('before', audio); self.assertIn('after', audio)
        self.assertIn('NOT PROOF OF NO VIDEO', audio)
        self.assertEqual(result['timing_issues']['mic'][0]['text'], 'untimed')

    def test_multiple_camera_references_do_not_duplicate_speech(self):
        camera2 = self.source('camera2', 'video', 4); self.data['sources'].append(camera2)
        receipt = json.loads(self.receipt.read_text()); receipt['camera'] = camera2['path']; receipt['camera_sha256'] = camera2['sha256']
        extra = self.root/'extra.json'; extra.write_text(json.dumps(receipt)); self.data['sync_receipts'].append(str(extra))
        self.run_build(); text = self.person_text('01 - Video Overlap.txt')
        self.assertEqual(text.count('] during'), 1)
        self.assertIn('VIDEO camera2', text); self.assertIn('VIDEO camera |', text)

    def test_nonoverlap_requires_review_of_current_camera_set(self):
        self.map.write_text(json.dumps(self.data))
        camera_set = package.prepare(self.data)[4]
        self.mic['outside_video'] = [{'start': 0, 'end': 1.5, 'camera_set_sha256': camera_set, 'evidence': 'Reviewed complete camera inventory on anchored timeline'}]
        result = self.run_build(); self.assertEqual(result['word_counts']['audio_only'], 1)
        self.assertIn('] before', self.person_text('02 - Audio Only - NO VERIFIED VIDEO.txt'))
        self.mic['outside_video'][0]['camera_set_sha256'] = 'stale'
        with self.assertRaisesRegex(ValueError, 'current camera inventory'): self.run_build()

    def test_conflicting_nonoverlap_refused(self):
        self.mic['outside_video'] = [{'start': 2, 'end': 3, 'camera_set_sha256': package.prepare(self.data)[4], 'evidence': 'review'}]
        with self.assertRaisesRegex(ValueError, 'conflicts'): self.run_build()

    def test_identity_and_mixed_speaker_conflicts_require_resolution(self):
        self.data['people'][0]['identity_evidence'] = ''
        with self.assertRaisesRegex(ValueError, 'identity evidence'): self.run_build()
        self.data['people'][0]['identity_evidence'] = 'confirmed'
        self.mic['attribution'].append({'start': 8, 'end': 9.5, 'person_id': 'p1', 'evidence': 'review'})
        with self.assertRaisesRegex(ValueError, 'overlap'): self.run_build()

    def test_empty_person_categories_and_visual_sources_are_explicit(self):
        self.data['sources'].append(self.source('photo', 'photo', 0)); self.data['people'].append(
            {'id': 'p2', 'name': 'Person Two', 'identity_evidence': 'confirmed'})
        self.run_build()
        text = (self.output/'START HERE.md').read_text()
        self.assertIn('photo — photo', text); self.assertIn('Visual review: unreviewed', text)
        self.assertIn('No confirmed attributed words', (self.output/'Transcripts/People/Person Two/01 - Video Overlap.txt').read_text())

    def test_reuse_is_checked_and_modified_outputs_or_new_sources_are_preserved(self):
        result = self.run_build(); self.assertEqual(self.run_build(), result)
        person = self.output/'Transcripts/People/Person One/01 - Video Overlap.txt'
        person.write_text('manual correction')
        with self.assertRaisesRegex(ValueError, 'edited'): self.run_build()
        self.assertEqual(person.read_text(), 'manual correction')
        self.data['sources'].append(self.source('later_camera', 'video', 2))
        with self.assertRaisesRegex(ValueError, 'new revision'): self.run_build()

    def test_changed_media_and_sync_output_rejected(self):
        Path(self.mic['path']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'fingerprint'): self.run_build()
        Path(self.mic['path']).write_bytes(b'mic')
        (self.root/'synced.mov').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'Synced output changed'): self.run_build()

    def test_mislinked_transcript_is_rejected(self):
        payload=json.loads(self.words.read_text());payload['source']=str(self.root/'a-different-mic.wav')
        self.words.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError, 'different media source'):self.run_build()

    def test_unverified_or_drifting_sync_evidence_cannot_supply_footage(self):
        receipt=json.loads(self.receipt.read_text());receipt['tracks'][0]['anchors'][-1]['recorder_seconds']+=.1
        self.receipt.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError,'drift'):self.run_build()

    def test_low_word_alignment_scores_remain_visible(self):
        payload=json.loads(self.words.read_text());payload['words'][2]['score']=.1
        self.words.write_text(json.dumps(payload));self.run_build()
        self.assertIn('CHECK WORD TIMING/WORDING',self.person_text('01 - Video Overlap.txt'))

    def test_wearer_confirmation_does_not_assign_nearby_voices(self):
        self.mic['wearer_id']='p1';self.mic['attribution']=[]
        result=self.run_build()
        self.assertEqual(result['word_counts']['unattributed'],5)
        text=self.person_text('02 - Audio Only - NO VERIFIED VIDEO.txt')
        self.assertIn('Source coverage: mic',text)
        self.assertNotIn('] other voice',text)
        self.assertIn('No confirmed attributed words',text)
        self.assertIn('STATUS: PENDING SPEECH ATTRIBUTION',text)

    def test_duplicate_reference_is_accounted_without_repeating_person_speech(self):
        preferred = self.source('preferred', 'audio', 10); self.data['sources'].append(preferred)
        preferred_words = self.root/'preferred-words.json'; preferred_words.write_text(json.dumps({'words': [
            {'word': 'during', 'start': 3, 'end': 4}]}))
        preferred.update(words_path=str(preferred_words), attribution=copy.deepcopy(self.mic['attribution']))
        receipt = json.loads(self.receipt.read_text())
        receipt['tracks'][0].update(source=preferred['path'], source_sha256=preferred['sha256'])
        proof = self.root/'preferred-sync.json'; proof.write_text(json.dumps(receipt)); self.data['sync_receipts'].append(str(proof))
        self.mic['duplicate_ranges'] = [{'start': 3, 'end': 4, 'preferred_source': 'preferred',
            'preferred_start': 3, 'preferred_end': 4, 'evidence': 'Same exchange verified; use preferred transcript'}]
        result = self.run_build()
        self.assertEqual(result['word_counts']['duplicate_reference'], 1)
        self.assertEqual(self.person_text('01 - Video Overlap.txt').count('] during'), 1)
        preferred_words.write_text(json.dumps({'words': []}))
        with self.assertRaisesRegex(ValueError, 'does not retain'): self.run_build()

    def test_camera_transcript_uses_camera_clock_without_recorder_sync(self):
        self.camera.update(words_path=str(self.words), duration=10, attribution=self.mic['attribution'])
        self.data['sources'] = [self.camera]; self.data['sync_receipts'] = []
        result = self.run_build()
        self.assertEqual(result['word_counts']['video'], 4)
        self.assertIn('Original camera audio', self.person_text('01 - Video Overlap.txt'))
        self.assertEqual(result['source_coverage']['camera']['verified_audio_links'], [])
        self.assertIn('Source audio signal: unreviewed.', (self.output/'START HERE.md').read_text())

    def test_coverage_keeps_signal_match_and_gap_evidence_separate(self):
        self.camera['coverage_checks'] = [{'method': 'audio_signal', 'result': 'zero_signal', 'track': 'Embedded audio',
                                           'start': 1, 'end': 2, 'evidence': 'Measured both channels'}]
        self.camera['audio_candidates'] = [{'audio_source_id': 'mic', 'camera_range': [0, 1],
                                           'audio_range': [7, 8], 'evidence': 'An unverified alternate mapping',
                                           'receipt': 'A candidate cannot supply a verification receipt'}]
        self.mic['coverage_checks'] = [{'method': 'picture_search', 'result': 'no_match_found',
                                        'start': 7, 'end': 8, 'evidence': 'Sampled camera candidates'}]
        self.mic['outside_video'] = [{'start': 0, 'end': 1.5, 'camera_set_sha256': package.prepare(self.data)[4],
                                      'evidence': 'Reviewed camera inventory'}]
        coverage = self.run_build()['source_coverage']
        self.assertEqual(coverage['camera']['clock'], 'original_file_elapsed_seconds')
        self.assertEqual(coverage['camera']['duration_seconds'], 4)
        self.assertEqual(coverage['camera']['checks'][0]['result'], 'zero_signal')
        self.assertEqual(coverage['camera']['verified_audio_links'][0]['audio_range'], [2, 6])
        self.assertEqual(coverage['camera']['verified_audio_links'][0]['camera_range'], [0, 4])
        self.assertEqual(coverage['mic']['checks'][0]['result'], 'no_match_found')
        self.assertEqual(coverage['mic']['confirmed_camera_gaps'][0]['end'], 1.5)
        self.assertNotIn('receipt', coverage['camera']['audio_candidates'][0])
        self.assertIn('Recorder candidate (sync unverified)', (self.output/'START HERE.md').read_text())

    def test_coverage_rejects_out_of_bounds_checks_and_candidate_times(self):
        self.camera['coverage_checks'] = [{'method': 'moving_picture', 'result': 'reviewed',
                                           'start': 3, 'end': 5, 'evidence': 'Attempted review'}]
        with self.assertRaisesRegex(ValueError, 'out-of-range'):
            self.run_build()
        self.camera['coverage_checks'] = []
        self.camera['audio_candidates'] = [{'audio_source_id': 'mic', 'camera_range': [0, 1],
                                           'audio_range': [9, 11], 'evidence': 'Proposed source'}]
        with self.assertRaisesRegex(ValueError, 'out-of-range'):
            self.run_build()


if __name__ == '__main__': unittest.main()
