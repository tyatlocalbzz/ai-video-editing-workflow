import json
from pathlib import Path
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
import remux_audio as mod


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg/ffprobe required')
class RemuxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.camera = self.root/'camera.mov'; self.audio = self.root/'mic.wav'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=size=64x64:rate=25:duration=4',
                        '-f','lavfi','-i','sine=frequency=300:sample_rate=48000:duration=4',
                        '-map','0:v','-map','1:a','-map','1:a','-c:v','libx264','-threads','1',
                        '-c:a','pcm_s24le',str(self.camera)],check=True)

    def plan(self, duration, offset):
        rng = random.Random(42)
        samples = [rng.randint(-12000,12000) for _ in range(round(duration*48000))]
        with wave.open(str(self.audio),'wb') as w:
            w.setparams((1,2,48000,0,'NONE','not compressed'))
            w.writeframes(struct.pack('<'+'h'*len(samples),*samples))
        start,end = mod.interval(4,duration,offset)
        self.output = self.root/'result.mov'
        p = {'camera':str(self.camera),'output':str(self.output),'tracks':[{
            'source':str(self.audio),'stream_index':0,'label':'Wearable 1','offset_seconds':offset,
            'sync_status':'verified','method':'Synthetic fixture with known offset',
            'anchors':[{'camera_seconds':t,'recorder_seconds':t+offset} for t in [start,(start+end)/2,end]]}]}
        self.path=self.root/'plan.json';self.path.write_text(json.dumps(p));return p

    def assert_audio(self, duration, offset):
        self.plan(duration,offset);r=mod.remux(self.path)
        decoded=lambda f,stream:subprocess.check_output(['ffmpeg','-v','error','-i',str(f),'-map',stream,'-c:a','pcm_s32le','-f','s32le','-'])
        source=decoded(self.audio,'0:a:0');actual=decoded(self.output,'0:a:2')
        expected=(b'\0'*(max(0,round(-offset*48000))*4)+source[max(0,round(offset*48000))*4:])[:4*48000*4]
        expected+=b'\0'*(4*48000*4-len(expected))
        self.assertEqual(actual,expected)
        self.assertEqual(len(r['copied_stream_verification']),3)
        with self.assertRaisesRegex(ValueError,'already exists'):mod.remux(self.path)

    def test_recorder_starts_before_and_ends_after_video(self): self.assert_audio(8,2)
    def test_recorder_ends_early(self): self.assert_audio(3,1)
    def test_recorder_starts_late(self): self.assert_audio(6,-1)
    def test_recorder_is_shorter_at_both_ends(self): self.assert_audio(1,-1)
    def test_missing_or_unverified_anchors_refused(self):
        p=self.plan(6,0);p['tracks'][0]['sync_status']='candidate';self.path.write_text(json.dumps(p))
        with self.assertRaisesRegex(ValueError,'verified'):mod.remux(self.path)
        self.assertFalse(self.output.exists())
    def test_drift_refused(self):
        p=self.plan(6,0);p['tracks'][0]['anchors'][-1]['recorder_seconds']+=.1;self.path.write_text(json.dumps(p))
        with self.assertRaisesRegex(ValueError,'drift'):mod.remux(self.path)
    def test_no_overlap(self):
        for offset in (10,-10):
            with self.assertRaisesRegex(ValueError,'No overlap'):mod.interval(4,5,offset)

    def test_float_headroom_is_preserved_with_padding_and_trim(self):
        for codec, raw, width in [('pcm_f32le', 'f32le', 4), ('pcm_f64le', 'f64le', 8)]:
            with self.subTest(codec=codec):
                self.plan(6,-1)
                self.output = self.root/(codec+'.mov')
                p=json.loads(self.path.read_text());p['output']=str(self.output)
                self.path.write_text(json.dumps(p))
                self.audio.unlink()
                subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',
                    'aevalsrc=2.5*sin(2*PI*300*t):s=48000:d=6','-c:a',codec,str(self.audio)],check=True)
                result=mod.remux(self.path)
                self.assertEqual(result['tracks'][0]['output_codec'],codec)
                decode=lambda path,selector:subprocess.check_output(['ffmpeg','-v','error','-i',str(path),'-map',selector,'-c:a',codec,'-f',raw,'-'])
                source=decode(self.audio,'0:a:0');actual=decode(self.output,'0:a:2')
                self.assertEqual(actual,bytes(48000*width)+source[:3*48000*width])
                self.assertEqual(mod.probe(self.output)[-1]['codec_name'],codec)

    def test_32_bit_integer_precision_is_preserved(self):
        self.plan(6,1); self.audio.unlink()
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',
            'aevalsrc=0.123456789*sin(2*PI*317*t):s=48000:d=6','-c:a','pcm_s32le',str(self.audio)],check=True)
        result=mod.remux(self.path)
        self.assertEqual(result['tracks'][0]['output_codec'],'pcm_s32le')

if __name__ == '__main__':unittest.main()
