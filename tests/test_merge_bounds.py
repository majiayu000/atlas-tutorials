"""Offline CLI checks for absolute chunk bounds and chunk-relative cues."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "subtitles.py"


class ChunkBoundsTests(unittest.TestCase):
    def merge(self, chunk, start=0, end=2, *args, raw=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, dest = root / "chunks.json", root / "merged.srt"
            (root / "cues.json").write_text(json.dumps([
                {"start": start, "end": end, "text": "example"}
            ]), encoding="utf-8")
            source.write_text(json.dumps([
                chunk if raw else {"offset_seconds": 10.25, "segments_file": "cues.json", **chunk}
            ]), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "merge", "--input", str(source),
                 "--output", str(dest), *args], capture_output=True, text=True,
            )
            return result, dest.read_text(encoding="utf-8") if dest.exists() else None

    def test_global_cue_times_cannot_be_offset_twice(self):
        # Still within the full recording after the wrong offset is applied.
        result, output = self.merge({"end_seconds": 12.25}, 10.25, 12.25,
                                    "--duration", "60", "--allow-overlap")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("cues.json", result.stderr)
        self.assertIsNone(output)

    def test_cue_must_finish_inside_its_own_chunk(self):
        result, output = self.merge({"end_seconds": 12.25}, 1, 2.001)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("exceeds", result.stderr)
        self.assertIsNone(output)

    def test_optional_absolute_end_and_rounding(self):
        for chunk in ({}, {"end_seconds": 12.25}, {"end_seconds": 12.24999}):
            with self.subTest(chunk=chunk):
                result, output = self.merge(chunk)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("00:00:10,250 --> 00:00:12,250", output)

    def test_invalid_declared_end_does_not_disable_validation(self):
        for bound in (10, 10.25, None, True, "12.25", float("inf")):
            with self.subTest(bound=bound):
                result, output = self.merge({"end_seconds": bound})
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("end_seconds", result.stderr)
                self.assertIsNone(output)

    def test_malformed_chunk_entries_report_manifest_index(self):
        for chunk in (None, [], 17, "cues.json", {}, {"offset_seconds": 0}, {"offset_seconds": 0, "segments_file": ""}):
            with self.subTest(chunk=chunk):
                result, output = self.merge(chunk, raw=True)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("chunk 1", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertIsNone(output)
