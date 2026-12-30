"""Offline batch planning should enforce max-jobs while reading the table."""
from pathlib import Path
import subprocess
import sys
import tempfile
import tracemalloc
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import batch_plan


class BatchLimitTests(unittest.TestCase):
    def test_limit_stops_reading_after_first_excess_row(self):
        class Reader:
            fieldnames = ["sku", "prompt"]
            line_num = 1
            def __iter__(self):
                for index in range(3):
                    self.line_num += 1
                    yield {"sku": str(index), "prompt": "offline fixture"}
                self.fail_if_read()
            def fail_if_read(self):
                raise AssertionError("read beyond max-jobs plus one row")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.csv"
            path.touch()
            with patch.object(batch_plan.csv, "DictReader", return_value=Reader()):
                with self.assertRaisesRegex(ValueError, "row count exceeds max-jobs"):
                    batch_plan.build_rows(path, "test/model", None, 2)

    def test_unused_columns_do_not_accumulate_in_memory(self):
        # A realistic extra notes column is parsed but never used in plans.
        # Generate the local fixture before measuring parsing memory.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.csv"
            with path.open("w", encoding="utf-8") as f:
                f.write("note,sku,prompt,reference_url\n")
                for index in range(256):
                    f.write(f"{'n' * 65536},A{index},prompt {index},\n")
            tracemalloc.start()
            try:
                rows = batch_plan.build_rows(path, "test/model", None, 256)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            expected = [(f"A{i}", {"kind": "image", "model": "test/model",
                                  "params": {"prompt": f"prompt {i}"}})
                        for i in range(256)]
            self.assertEqual(rows, expected)
            print("peak CSV planning bytes:", peak)
            self.assertLess(peak, 4 * 1024 * 1024)

    def test_cli_excess_rows_do_not_create_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table, out = root / "input.csv", root / "plans"
            table.write_text("sku,prompt\nA,one\nB,two\nC,three\n", encoding="utf-8")
            command = [sys.executable, str(ROOT / "scripts/batch_plan.py"),
                       "--csv", str(table), "--model", "test/model",
                       "--max-jobs", "2", "--out", str(out)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("row count exceeds max-jobs", result.stderr)
            self.assertFalse(out.exists())
            table.write_text("sku,prompt\nA,one\nB,two\n", encoding="utf-8")
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((out / "batch.json").is_file())
