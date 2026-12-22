"""Check file identity in the blind review CLI with plain text samples."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "blind_pack.py"


class BlindInputTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.first = self.root / "original.txt"
        self.first.write_text("sample", encoding="utf-8")
        self.second = self.root / "second.txt"
        self.out = self.root / "pack"

    def pack(self, *files):
        return subprocess.run([sys.executable, str(SCRIPT), "--inputs", *files,
                               "--out", self.out], text=True, capture_output=True)

    def test_hard_link_is_not_a_second_candidate(self):
        try:
            os.link(self.first, self.second)
        except OSError as exc:
            self.skipTest(f"hard links unavailable: {exc}")
        result = self.pack(self.first, self.second)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("distinct regular files", result.stderr)
        self.assertFalse(self.out.exists())

    def test_repeated_paths_and_directories_remain_invalid(self):
        for other in (self.first, self.root):
            with self.subTest(other=other):
                self.assertEqual(self.pack(self.first, other).returncode, 2)
                self.assertFalse(self.out.exists())

    def test_separate_files_with_matching_bytes_can_be_rated(self):
        self.second.write_bytes(self.first.read_bytes())
        result = self.pack(self.first, self.second)
        self.assertEqual(result.returncode, 0, result.stderr)
        mapping = json.loads((self.out / "private-map.json").read_text(encoding="utf-8"))["mapping"]
        self.assertEqual({row["source"] for row in mapping},
                         {str(self.first.resolve()), str(self.second.resolve())})
        with (self.out / "review" / "ratings.csv").open(encoding="utf-8", newline="") as f:
            self.assertEqual([row["candidate"] for row in csv.DictReader(f)],
                             ["candidate-01.txt", "candidate-02.txt"])
