import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main


CHECKER = Path(__file__).with_name("check_starting_sequence.py")
SEQUENCE = "01 - Approved starting sequence"
PROJECT = "Approved edit v003.prproj"
NOTE = f"""Project file: {PROJECT}
Starting sequence: {SEQUENCE}
Return destination: Reply in this assignment’s editing thread
First review: Please propose a date when you confirm playback.
"""


class HandoffReadinessTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.project = root / PROJECT
        self.project.write_bytes(b"project fixture")
        self.note = root / "START HERE.txt"

    def check(self, note, *, full=True, playback=True):
        self.note.write_text(note, encoding="utf-8-sig")
        command = [sys.executable, str(CHECKER), "--expected", SEQUENCE, str(self.note)]
        if full:
            command.extend(["--project", str(self.project)])
            if playback:
                command.append("--preparer-playback-checked")
        return subprocess.run(command, capture_output=True, text=True)

    def test_date_or_proposal_and_explicit_return_pass(self):
        for first_review in ["Please propose a date when you confirm playback.", "Dec 10 at 2 p.m. CT"]:
            with self.subTest(first_review=first_review):
                note = NOTE.replace("Please propose a date when you confirm playback.", first_review)
                result = self.check(note)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn("PACKAGE READY", result.stdout)
                self.assertIn("Record editor playback separately", result.stdout)

    def test_missing_fields_and_playback_are_reported_together(self):
        lines = NOTE.splitlines()
        result = self.check("\n".join(lines[:2]), playback=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("return destination", result.stdout)
        self.assertIn("first-review date", result.stdout)
        self.assertIn("from a fresh local extraction", result.stdout)

    def test_existing_sequence_only_invocation_remains_available(self):
        result = self.check(f"Starting sequence: {SEQUENCE}", full=False)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Sequence-only check", result.stdout)
        self.assertNotIn("PACKAGE READY", result.stdout)

    def test_ambiguous_or_wrong_sequence_blocks_both_modes(self):
        for full in (False, True):
            for note in (NOTE + "Start in **02 - Alternate**", NOTE.replace(SEQUENCE, "02 - Alternate")):
                with self.subTest(full=full, note=note):
                    result = self.check(note, full=full)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn("UNREADY", result.stdout)

    def test_placeholders_and_conflicting_returns_are_blocked(self):
        result = self.check(
            NOTE.replace("Please propose a date when you confirm playback.", "[agreed date]")
            + "Return folder: A second location\n"
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("first-review date", result.stdout)
        self.assertIn("A second location", result.stdout)

    def test_wrong_or_missing_project_is_blocked(self):
        wrong_project = self.check(NOTE.replace(PROJECT, "Other cut.prproj"))
        self.assertEqual(wrong_project.returncode, 1)
        self.assertIn("Name only the assigned project", wrong_project.stdout)
        self.project.unlink()
        missing = self.check(NOTE)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("Locate the editable project", missing.stdout)


if __name__ == "__main__":
    main()
