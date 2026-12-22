"""Exercise the blind pack CLI with synthetic local media bytes."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "blind_pack.py"


class BlindPackHashTests(unittest.TestCase):
    def test_candidate_digests_match_review_copies_with_bounded_reads(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            samples = {root / "partial.PNG": b"abcd" * 300_001, root / "empty.JPG": b""}
            for source, body in samples.items():
                source.write_bytes(body)
            output = root / "packet"

            argv = [str(SCRIPT), "--inputs", *map(str, samples),
                    "--out", str(output), "--seed", "13"]
            with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
                with patch.object(Path, "read_bytes", side_effect=AssertionError("whole-file byte allocation")):
                    with self.assertRaises(SystemExit) as result:
                        runpy.run_path(str(SCRIPT), run_name="__main__")
            self.assertEqual(result.exception.code, 0)

            packet = json.loads((output / "private-map.json").read_text(encoding="utf-8"))
            self.assertEqual(packet["seed"], 13)
            self.assertEqual(len(packet["mapping"]), len(samples))
            for candidate in packet["mapping"]:
                body = samples[Path(candidate["source"])]
                self.assertEqual((output / "review" / candidate["candidate"]).read_bytes(), body)
                self.assertEqual(candidate["sha256"], hashlib.sha256(body).hexdigest())
