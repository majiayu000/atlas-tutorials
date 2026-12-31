"""Exercise the package checker with small, local tutorial sources."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.checker = self.root / "tests" / "validate_package.py"
        self.checker.parent.mkdir()
        shutil.copyfile(Path(__file__).resolve().parents[1] / self.checker.name, self.checker)
        self.rows = [{"id": n, "path": f"{n}.md"} for n in range(1, 49)]
        for item in self.rows:
            (self.root / item["path"]).write_text("## 检查\n" + "text " * 200, encoding="utf-8")

    def check(self, text, *, passed=False):
        (self.root / "catalog.json").write_text(text, encoding="utf-8")
        proc = subprocess.run([sys.executable, str(self.checker)],
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0 if passed else 1, proc.stderr)
        self.assertTrue(proc.stdout, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["passed"], passed)
        return report

    def test_true_and_whole_floats_are_not_integer_ids(self):
        for value in (True, 1.0):
            with self.subTest(value=value):
                self.rows[0]["id"] = value
                report = self.check(json.dumps(self.rows))
                self.assertIn("integer id", report["problems"][0])

    def test_bad_records_do_not_hide_other_tutorials(self):
        self.rows[:4] = [None, {"path": "2.md"}, {"id": [3]}, {"id": 4, "path": []}]
        report = self.check(json.dumps(self.rows))
        self.assertEqual(report["counts"]["tutorials"], 44)
        for n in range(1, 5):
            self.assertIn(f"row {n} ", report["problems"][n - 1])

    def test_syntax_and_root_errors_still_produce_one_diagnostic(self):
        for text in ('[{"id":', '{"items": []}'):
            with self.subTest(text=text):
                report = self.check(text)
                self.assertEqual(len(report["problems"]), 1)
                self.assertIn("catalog.json", report["problems"][0])

    def test_distinct_ids_must_resolve_to_distinct_sources(self):
        for duplicate in ("1.md", "./1.md", "nested/../1.md"):
            with self.subTest(duplicate=duplicate):
                (self.root / "nested").mkdir(exist_ok=True)
                self.rows[1]["path"] = duplicate
                result = self.check(json.dumps(self.rows))
                self.assertEqual(result["counts"]["tutorials"], 47)
                self.assertEqual(result["problems"], [
                    f"catalog.json: ID 2 repeats the tutorial source for ID 1: {duplicate}"
                ])

    def test_unique_integer_ids_in_any_order(self):
        report = self.check(json.dumps(self.rows[::-1]), passed=True)
        self.assertEqual(report["counts"]["tutorials"], 48)
        self.assertEqual(report["counts"]["json_files"], 1)
        self.rows[0]["id"] = 2
        self.assertIn("IDs 1..48", self.check(json.dumps(self.rows))["problems"][0])
