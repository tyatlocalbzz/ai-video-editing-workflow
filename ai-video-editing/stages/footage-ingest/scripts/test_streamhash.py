import unittest

from remux_audio import parse_stream_hashes


class StreamHashTests(unittest.TestCase):
    def test_both_ffmpeg_formats(self):
        digest = "af" * 32
        for row in (f"0,v,SHA256={digest}", f"0,   120, {digest}"):
            self.assertEqual(parse_stream_hashes("#metadata\n" + row), [digest])

    def test_rejects_unexpected_data(self):
        for data in ("#no streams", "0, 10, missing", "1, 5, " + "ff" * 32):
            with self.assertRaises(ValueError):
                parse_stream_hashes(data)
