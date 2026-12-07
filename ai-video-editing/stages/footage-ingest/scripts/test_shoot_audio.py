import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import wave
from unittest.mock import patch
import shoot_audio as worker


@unittest.skipIf(worker.np is None, 'numpy/scipy required')
class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.np = worker.np
        self.rng = self.np.random.default_rng(5)
        self.camera = self.rng.normal(size=8*worker.RATE)

    def test_early_recorder(self):
        recorder=self.np.r_[self.rng.normal(size=2*worker.RATE),self.camera,self.rng.normal(size=worker.RATE)]
        r=worker.match_pair(self.camera,recorder)
        self.assertEqual(r['state'],'verified');self.assertAlmostEqual(r['offset_seconds'],2,places=3)

    def test_brief_recorder_with_padding_both_ends(self):
        recorder=self.camera[3*worker.RATE:4*worker.RATE]
        r=worker.match_pair(self.camera,recorder)
        self.assertEqual(r['state'],'verified');self.assertAlmostEqual(r['offset_seconds'],-3,places=3)

    def test_unrelated_and_silence_not_matched(self):
        for a in [self.rng.normal(size=worker.RATE),self.np.zeros(worker.RATE)]:
            self.assertNotEqual(worker.match_pair(self.camera,a)['state'],'verified')

    def test_periodic_signal_is_ambiguous(self):
        a=self.np.sin(self.np.arange(8*worker.RATE)*2*self.np.pi*200/worker.RATE)
        self.assertNotEqual(worker.match_pair(a,a)['state'],'verified')

    def test_strong_drift_is_not_discarded(self):
        anchors=[{'camera_seconds':t,'offset':off,'correlation':.8,'peak_ratio':5} for t,off in [(0,1),(5,1),(10,1.1)]]
        result=worker.decide(anchors,0,10)
        self.assertEqual(result['state'],'unresolved');self.assertTrue(result['conflicts'])

    def test_discontinuous_recording_not_accepted(self):
        recorder=self.np.r_[self.camera[:4*worker.RATE],self.camera[5*worker.RATE:]]
        self.assertNotEqual(worker.match_pair(self.camera,recorder)['state'],'verified')

    def test_camera_crosscheck_disagreement(self):
        channels=[{'stream_index':i,'result':{'state':'verified','offset_seconds':o,'anchors':[]}} for i,o in [(1,0),(3,.1)]]
        self.assertEqual(worker.reconcile(channels)['state'],'unresolved')

    def test_alternate_camera_channel_can_verify_weak_primary(self):
        channels=[{'stream_index':1,'result':{'state':'no_verified_match'}},
                  {'stream_index':3,'result':{'state':'verified','offset_seconds':2,'anchors':[]}}]
        self.assertEqual(worker.reconcile(channels)['reference_stream'],3)
        channels[0]['result']['trials']=[{'conflicts':[{'offset':3}]}]
        self.assertEqual(worker.reconcile(channels)['state'],'unresolved')


@unittest.skipUnless(worker.np is not None and shutil.which('ffmpeg') and shutil.which('ffprobe'), 'media tools/scipy required')
class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        rng=worker.np.random.default_rng(88)
        data=(rng.normal(size=4*48000)*3000).astype('<i2')
        def wav(name, samples):
            p=self.root/name
            with wave.open(str(p),'wb') as w:
                w.setparams((1,2,48000,0,'NONE','not compressed'));w.writeframes(samples.tobytes())
            return p
        camera_audio=wav('camera.wav',data);self.recorder=wav('wearable.wav',data[48000:3*48000])
        self.unmatched=wav('unmatched.wav',(rng.normal(size=48000)*3000).astype('<i2'))
        self.camera=self.root/'camera.mov'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=size=64x64:rate=25:duration=4','-i',str(camera_audio),
                        '-map','0:v','-map','1:a','-c:v','libx264','-threads','1','-c:a','pcm_s24le',str(self.camera)],check=True)
        self.config=self.root/'inventory.json';self.job=self.root/'job'
        self.config.write_text(json.dumps({'cameras':[{'path':str(self.camera)}],
          'recorders':[{'path':str(self.recorder),'label':'Mic A'},{'path':str(self.unmatched),'label':'Unmatched'}]}))

    def test_stereo_camera_channels_remain_separate_and_preserved(self):
        stereo=self.root/'stereo.mov'
        subprocess.run(['ffmpeg','-v','error','-i',str(self.camera),
                        '-map','0:v','-map','0:a','-c:v','copy','-af','pan=stereo|c0=0*c0|c1=c0',
                        '-c:a','pcm_s24le',str(stereo)],check=True)
        config=json.loads(self.config.read_text());config['cameras']=[{'path':str(stereo)}]
        self.config.write_text(json.dumps(config))
        report=worker.run(self.config,self.job)
        pair=report['cameras'][0]['matches'][0]
        self.assertEqual(pair['state'],'verified')
        self.assertEqual(pair['reference_channel'],1)
        self.assertEqual([x['channel_index'] for x in pair['channels']],[0,1])
        output=Path(report['cameras'][0]['output']['path'])
        streams=worker.media.probe(output)
        self.assertEqual([x['channels'] for x in streams if x['codec_type']=='audio'],[2,1])
        proof=json.loads(output.with_suffix('.remux.json').read_text())
        self.assertEqual(len(proof['added_sample_verification']),1)
        with patch.object(worker,'match_pair',side_effect=AssertionError('Rematched')):
            worker.run(self.config,self.job)

    def test_end_to_end_resume_reports_and_changed_source(self):
        report=worker.run(self.config,self.job)
        self.assertTrue(report['output_pass_complete'])
        self.assertEqual(report['recorders'][0]['state'],'attached')
        self.assertIn(report['recorders'][1]['state'],('unresolved','no_verified_match'))
        target=Path(report['cameras'][0]['output']['path']);mtime=target.stat().st_mtime_ns
        receipt=json.loads(target.with_suffix('.remux.json').read_text())
        self.assertEqual(len(receipt['added_sample_verification']),1)
        self.assertAlmostEqual(receipt['tracks'][0]['leading_silence_seconds'],1,places=3)
        self.assertAlmostEqual(receipt['tracks'][0]['trailing_silence_seconds'],1,places=3)
        with patch.object(worker,'match_pair',side_effect=AssertionError('Rematched completed pair')):
            worker.run(self.config,self.job)
        self.assertEqual(target.stat().st_mtime_ns,mtime)
        with self.recorder.open('ab') as f:f.write(b'changed')
        with self.assertRaisesRegex(ValueError,'changed'):worker.run(self.config,self.job)
        self.assertFalse((self.job/'worker.lock').exists())

    def test_multiple_wearables_keep_separate_coverage(self):
        second=self.root/'second.wav'
        subprocess.run(['ffmpeg','-v','error','-i',str(self.camera),'-map','0:a:0','-t','1',str(second)],check=True)
        config=json.loads(self.config.read_text());config['recorders'][1]={'path':str(second),'label':'Mic B'}
        self.config.write_text(json.dumps(config));report=worker.run(self.config,self.job)
        tracks=report['cameras'][0]['wearable_tracks']
        self.assertEqual([t['label'] for t in tracks],['Mic A','Mic B'])
        self.assertEqual([t['audio_track'] for t in tracks],[2,3])
        self.assertAlmostEqual(tracks[0]['leading_silence_seconds'],1,places=3)
        self.assertAlmostEqual(tracks[1]['trailing_silence_seconds'],3,places=3)

    def test_match_only_then_resume_output(self):
        first=worker.run(self.config,self.job,True)
        self.assertFalse(first['output_pass_complete']);self.assertFalse(list(self.job.glob('*.mov')))
        with patch.object(worker,'match_pair',side_effect=AssertionError('Rematched completed pair')):
            second=worker.run(self.config,self.job)
        self.assertTrue(second['output_pass_complete'])

    def test_resume_after_interrupted_remux(self):
        with patch.object(worker.media,'remux',side_effect=OSError('interrupted')):
            with self.assertRaisesRegex(OSError,'interrupted'):worker.run(self.config,self.job)
        with patch.object(worker,'match_pair',side_effect=AssertionError('Rematched completed pair')):
            result=worker.run(self.config,self.job)
        self.assertTrue(result['output_pass_complete'])

    def test_corrupted_output_refused(self):
        report=worker.run(self.config,self.job)
        target=Path(report['cameras'][0]['output']['path'])
        with target.open('ab') as f:f.write(b'changed')
        with self.assertRaisesRegex(ValueError,'does not match'):worker.run(self.config,self.job)

    def test_lock_and_camera_only_report(self):
        d=json.loads(self.config.read_text());d['recorders']=d['recorders'][1:];self.config.write_text(json.dumps(d))
        self.job.mkdir();(self.job/'worker.lock').write_text('123')
        with self.assertRaises(FileExistsError):worker.run(self.config,self.job)
        self.assertTrue((self.job/'worker.lock').exists());(self.job/'worker.lock').unlink()
        r=worker.run(self.config,self.job)
        self.assertEqual(r['cameras'][0]['output']['state'],'camera_audio_only')
        self.assertEqual(r['cameras'][0]['output']['path'],str(self.camera.resolve()))

if __name__=='__main__':unittest.main()
