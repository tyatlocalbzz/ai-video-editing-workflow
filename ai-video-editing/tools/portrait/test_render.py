"""Exercise the multi-range frame-boundary regression using generated picture and sound."""
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from render import render


class TeachingReelTest(unittest.TestCase):
    def test_trimmed_styled_clean_and_revision(self):
        ffmpeg = os.environ.get('FFMPEG', 'ffmpeg')
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            source = root / 'source.mp4'
            subprocess.run([ffmpeg,'-v','error','-f','lavfi','-i','testsrc2=size=320x180:rate=30000/1001',
                            '-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','5',
                            '-c:v','libx264','-c:a','aac',str(source)],check=True)
            plan = {'preset':'teaching-portrait-v1','source':source.name,'width':720,'fps':30,
                    'ranges':[[33,67],[110,149]],'hook':{'lines':['Are we','making progress?'],'end_frame':20},
                    'cues':[[34,50,'*One*'],[114,132,'and *two*']]}
            spec = root / 'plan.json'
            spec.write_text(json.dumps(plan))
            styled, clean = root/'styled.mp4', root/'clean.mp4'
            render(spec,styled,False)
            render(spec,clean,True)
            def audio_hash(path):
                return subprocess.check_output([ffmpeg,'-v','error','-i',str(path),'-map','0:a','-c','copy','-f','hash','-'])
            self.assertEqual(audio_hash(styled),audio_hash(clean))
            original_hash=hashlib.sha256(styled.read_bytes()).digest()
            plan['ranges'][0][0]+=1
            spec.write_text(json.dumps(plan))
            render(spec,root/'revision.mp4',False)
            self.assertEqual(original_hash,hashlib.sha256(styled.read_bytes()).digest())
            with self.assertRaises(FileExistsError):
                render(spec,styled,False)

    def test_source_timed_teaching_inserts(self):
        from PIL import Image
        ffmpeg = os.environ.get('FFMPEG', 'ffmpeg')
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            subprocess.run([ffmpeg,'-v','error','-f','lavfi','-i','color=black:size=180x320:rate=30',
                            '-f','lavfi','-i','sine=frequency=220','-t','3','-c:v','libx264',
                            '-c:a','aac',str(root/'src.mp4')],check=True)
            Image.new('RGBA',(40,20),'white').save(root/'layer.png')
            plan = {'preset':'teaching-portrait-v1','source':'src.mp4','fps':30,
                    'width':720,'ranges':[[10,80]],'hook':{'lines':['Test','hook'],'end_frame':2},
                    'cues':[],'visuals':[
                        {'kind':'progress-comparison','source_frames':[20,55],'top':600,
                         'rows':[{'at':20,'label':'Last','percent':50},
                                 {'at':34,'label':'This','percent':50}]},
                        {'kind':'artwork','source_frames':[60,78],'width':300,'top':900,'png':'layer.png'}]}
            spec = root/'plan.json'
            spec.write_text(json.dumps(plan))
            video = root/'with-art.mp4'
            render(spec,video,False)
            def pixels(x,y):
                return subprocess.check_output([ffmpeg,'-v','error','-i',str(video),'-an','-vf',
                    f'crop=2:2:{x}:{y},scale=1:1,format=gray','-f','rawvideo','-'])
            first, second, art = pixels(200,418), pixels(200,488), pixels(360,620)
            self.assertEqual(len(first),70)
            for sample, before, during, after in [(first,9,18,45),(second,23,32,45),(art,49,58,68)]:
                self.assertLess(sample[before],10)
                self.assertGreater(sample[during],220)
                self.assertLess(sample[after],10)
            plan['ranges'][0][0] = 22
            spec.write_text(json.dumps(plan))
            with self.assertRaisesRegex(ValueError,'crossing retained boundary'):
                render(spec,root/'clipped.mp4',False)
