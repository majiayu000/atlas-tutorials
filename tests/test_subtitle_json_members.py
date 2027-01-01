"""Offline cue and chunk JSON must have unambiguous timing and text fields."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "subtitles.py"


class SubtitleJsonMemberTests(unittest.TestCase):
    def run_case(self, action, raw, nested=None, *, existing=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        source = root / "input.json"
        output = root / "output" / "subtitles.srt"
        source.write_text(raw, encoding="utf-8")
        if nested is not None:
            (root / "cue.json").write_text(nested, encoding="utf-8")
        if existing:
            output.parent.mkdir()
            output.write_text("prior subtitle\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), action, "--input", str(source),
             "--output", str(output)], capture_output=True, text=True,
        )
        self.assertEqual(source.read_text(encoding="utf-8"), raw)
        if nested is not None:
            self.assertEqual((root / "cue.json").read_text(encoding="utf-8"), nested)
        return result, output

    def test_duplicate_members_reject_before_writing_any_subtitle(self):
        for action, raw, nested, label, field in (
            ("from-json", '[{"start":0,"end":1,"text":"Earlier draft","text":"Later draft"}]',
             None, "input.json", "text"),
            ("from-json", r'[{"start":0,"end":1,"text":"First","\u0074ext":"Second"}]',
             None, "input.json", "text"),
            ("merge", '[{"segments_file":"cue.json","offset_seconds":0,"offset_seconds":2}]',
             '[{"start":0,"end":1,"text":"Fixture"}]', "input.json", "offset_seconds"),
            ("merge", '[{"segments_file":"cue.json","offset_seconds":0}]',
             '[{"start":0,"start":0.5,"end":1,"text":"Fixture"}]', "cue.json", "start"),
        ):
            with self.subTest(action=action, field=field, label=label):
                result, output = self.run_case(action, raw, nested)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(f"{label}: duplicate JSON field {field!r}", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(output.parent.exists())

    def test_duplicate_input_preserves_existing_output(self):
        result, output = self.run_case(
            "from-json", '[{"start":0,"end":1,"text":"First","text":"Second"}]',
            existing=True,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("duplicate JSON field 'text'", result.stderr)
        self.assertEqual(output.read_text(encoding="utf-8"), "prior subtitle\n")

    def test_valid_direct_and_merged_cues_keep_text_and_timing(self):
        cue = '[{"start":0.25,"end":1,"text":"Fixture"}]'
        result, output = self.run_case("from-json", cue)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output.read_text(encoding="utf-8"),
                         "1\n00:00:00,250 --> 00:00:01,000\nFixture\n")
        result, output = self.run_case(
            "merge", '[{"segments_file":"cue.json","offset_seconds":2}]', cue,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output.read_text(encoding="utf-8"),
                         "1\n00:00:02,250 --> 00:00:03,000\nFixture\n")


if __name__ == "__main__":
    unittest.main()
