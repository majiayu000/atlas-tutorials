"""Check overlaps at the same millisecond precision as the written SRT."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "subtitles.py"


class SubtitleOverlapTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_cli(self, action, source, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), action, "--input", str(source), *args],
            capture_output=True, text=True,
        )

    def test_one_rendered_millisecond_requires_explicit_approval(self):
        src, dest = self.root / "segments.json", self.root / "cues.srt"
        src.write_text(json.dumps([{"start": 0, "end": 1, "text": "a"},
                                   {"start": .999, "end": 2, "text": "b"}]))
        blocked = self.run_cli("from-json", src, "--output", str(dest))
        with self.subTest(action="from-json"):
            self.assertEqual(blocked.returncode, 2)
            self.assertIn("overlap", blocked.stderr)
            self.assertFalse(dest.exists())

        approved = self.root / "approved.srt"
        allowed = self.run_cli("from-json", src, "--output", str(approved), "--allow-overlap")
        self.assertEqual(allowed.returncode, 0, allowed.stderr)
        self.assertIn("00:00:00,999", approved.read_text())
        blocked = self.run_cli("lint", approved)
        with self.subTest(action="lint"):
            self.assertEqual(blocked.returncode, 2)
            self.assertIn("overlap", blocked.stderr)
        self.assertEqual(self.run_cli("lint", approved, "--allow-overlap").returncode, 0)

    def test_chunk_offset_can_move_a_cue_into_the_previous_millisecond(self):
        chunks = []
        for n, offset in enumerate([0, .9994]):
            name = f"segment-{n}.json"
            (self.root / name).write_text(json.dumps([{"start": 0, "end": 1, "text": "x"}]))
            chunks.append({"segments_file": name, "offset_seconds": offset})
        source = self.root / "chunks.json"
        source.write_text(json.dumps(chunks))
        dest = self.root / "merged.srt"
        result = self.run_cli("merge", source, "--output", str(dest))
        self.assertEqual(result.returncode, 2)
        self.assertIn("overlap", result.stderr)
        self.assertFalse(dest.exists())

    def test_touching_after_rounding_needs_no_override(self):
        src, dest = self.root / "segments.json", self.root / "cues.srt"
        src.write_text(json.dumps([{"start": 0, "end": 1.0001, "text": "a"},
                                   {"start": .9999, "end": 2, "text": "b"}]))
        result = self.run_cli("from-json", src, "--output", str(dest))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(dest.read_text().count("00:00:01,000"), 2)
        self.assertEqual(self.run_cli("lint", dest).returncode, 0)
