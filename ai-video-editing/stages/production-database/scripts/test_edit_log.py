from pathlib import Path
import tempfile
import unittest
from edit_log import append


class LogTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.record = Path(folder.name) / 'Notes.md'
        self.event = dict(id="v2-join", version="v2", stage="Sound", evidence="Mix 00:03–00:06",
                          decision="Lower music", why="First word masked",
                          result="Word clear", remaining="Human review pending")

    def test_preserve_and_retry(self):
        self.record.write_text("Original notes", encoding="utf-8")
        self.assertEqual(append(self.record, self.event), 'Saved')
        first = self.record.read_bytes()
        self.assertTrue(first.startswith(b'Original notes'))
        self.assertEqual(append(self.record, self.event), 'Already logged')
        self.assertRaises(ValueError, append, self.record, dict(self.event, why='Changed'))
        self.assertEqual(first, self.record.read_bytes())
        append(self.record, dict(self.event, id='v3-join', version='v3'))
        self.assertTrue(self.record.read_bytes().startswith(first))

    def test_incomplete_or_unexpected(self):
        for delta in [dict(id='../bad'), dict(result=''), dict(notes='extra'), dict(why='a\nb')]:
            self.assertRaises(ValueError, append, self.record, dict(self.event, **delta))
        self.assertRaises(ValueError, append, self.record, {})
        self.assertRaises(ValueError, append, self.record.with_suffix('.mov'), self.event)
        self.assertFalse(self.record.exists())

    def test_create(self):
        append(self.record, self.event)
        self.assertIn("First word masked", self.record.read_text(encoding="utf-8"))
