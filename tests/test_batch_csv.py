"""Offline CSV planning must not silently pick a different SKU or prompt."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "batch_plan.py"


class BatchCsvTests(unittest.TestCase):
    def plan(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        src, out = Path(tmp.name) / "input.csv", Path(tmp.name) / "batch"
        src.write_bytes(text.encode("utf-8-sig"))
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--csv", str(src),
             "--model", "test/offline", "--out", str(out)],
            capture_output=True, text=True,
        )
        return result, out

    def test_ambiguous_csv_fails_before_writing_plans(self):
        for csv_text in (
            "sku,prompt,prompt\nA,first,last\n",
            "sku,sku,prompt\nA,B,text\n",
            "sku,prompt\nA,good\nB,unquoted,comma\n",
            "sku,prompt\nA\n",
            "sku,prompt,reference_url\nA,text\n",
            'sku,prompt\nA,"unfinished\nB,second\n',
        ):
            with self.subTest(csv_text=csv_text):
                result, out = self.plan(csv_text)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("Error:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(out.exists())

    def test_quoted_prompt_and_explicit_blank_reference_are_preserved(self):
        result, out = self.plan(
            'note,sku,prompt,reference_url\r\nextra,A,"red, blue\n""glass""",\r\n'
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        config = json.loads((out / "A.config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["params"], {"prompt": 'red, blue\n"glass"'})
        self.assertFalse(json.loads((out / "batch.json").read_text(encoding="utf-8"))[0]["submitted"])
