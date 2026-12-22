"""Exercise the standalone receipt reader without invoking Atlas."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "receipt_id.py"


class ReceiptFieldTests(unittest.TestCase):
    def read_receipt(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            path.write_text(text, encoding="utf-8")
            return subprocess.run([sys.executable, str(SCRIPT), str(path)],
                                  capture_output=True, text=True, encoding="utf-8")

    def test_duplicate_fields_are_not_last_value_wins(self):
        for text in (
            '{"id":"first","id":"second"}',
            '{"prediction_id":"first","prediction_id":"second"}',
            '{"id":null,"id":"second","prediction_id":"second"}',
            r'{"id":"first","\u0069d":"second"}',
        ):
            with self.subTest(text=text):
                result = self.read_receipt(text)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("不要因此自动重新生成", result.stderr)
                self.assertNotIn("second", result.stderr)

    def test_agreeing_aliases_and_independent_nested_fields(self):
        result = self.read_receipt(
            '{"id":"same","prediction_id":"same","data":{"id":"other"}}'
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "same")
