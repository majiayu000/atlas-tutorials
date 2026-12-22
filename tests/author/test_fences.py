"""Run the document checker on a private, synthetic mini-package."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class AuthorFenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.checker = self.root / "tests" / "validate_package.py"
        self.checker.parent.mkdir()
        shutil.copyfile(Path(__file__).resolve().parents[1] / self.checker.name, self.checker)
        catalog = [{"id": n, "path": f"{n}.md"} for n in range(1, 49)]
        (self.root / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
        for item in catalog:
            (self.root / item["path"]).write_text("## 检查\n" + "text " * 200, encoding="utf-8")

    def check(self, text):
        (self.root / "example.md").write_text(text, encoding="utf-8")
        result = subprocess.run([sys.executable, str(self.checker)],
                                text=True, capture_output=True)
        report = json.loads(result.stdout)
        self.assertEqual(result.returncode, 0 if report["passed"] else 1, result.stderr)
        return report

    def test_shell_fences_use_their_marker_and_length(self):
        report = self.check(
            "~~~~bash\nif then\n~~~~~\n"
            "````sh\nif then\n````\n"
            "  ``` bash title\n  if then\n  ```\n"
        )
        self.assertFalse(report["passed"])
        self.assertEqual(report["counts"]["bash_blocks"], 3)
        self.assertEqual(len(report["problems"]), 3)
        for n, issue in enumerate(report["problems"], 1):
            self.assertIn(f"example.md shell block {n}:", issue)

    def test_markdown_examples_are_not_live_commands_or_links(self):
        report = self.check(
            "````markdown\n```bash\nif then\n```\n"
            "~~~\n[demo](missing.md)\n````\n"
            "[real](1.md)\n```sh\necho ok\n```\n"
        )
        self.assertTrue(report["passed"], report["problems"])
        self.assertEqual(report["counts"]["bash_blocks"], 1)
        self.assertEqual(report["counts"]["local_links"], 1)

    def test_real_links_still_checked_and_shell_is_only_parsed(self):
        report = self.check(
            "~~~text\n[demo](missing.md)\n~~~\n"
            "```bash\nexit 9\n```\n[real](gone.md)\n"
        )
        self.assertEqual(report["problems"], ["example.md: missing link gone.md"])
        self.assertEqual(report["counts"]["bash_blocks"], 1)

    def test_unclosed_shell_fence_reaches_end_of_file(self):
        report = self.check("~~~sh\nif then")
        self.assertEqual(report["counts"]["bash_blocks"], 1)
        self.assertFalse(report["passed"])


    def test_local_link_destinations_with_parentheses_and_titles(self):
        for name in ("chapter (overview).md", "figure(1).png", "image.png"):
            (self.root / name).touch()
        report = self.check(
            '[chapter](<chapter (overview).md> "Overview")\n'
            "[figure](figure(1).png 'Explanation')\n"
            '![image](image.png (Caption))\n'
            '[real](1.md#check)\n'
            '[external](https://example.com/page)\n'
        )
        self.assertTrue(report["passed"], report["problems"])
        self.assertEqual(report["counts"]["local_links"], 4)

    def test_missing_parenthesized_destination_reports_whole_path(self):
        report = self.check('[missing](chapter(draft).md)\n')
        self.assertEqual(report["counts"]["local_links"], 1)
        self.assertEqual(report["problems"], ["example.md: missing link chapter(draft).md"])

    def test_missing_destination_with_wrapped_label_is_reported(self):
        report = self.check("[wrapped\nlabel](missing.md)\n")
        self.assertEqual(report["counts"]["local_links"], 1)
        self.assertEqual(report["problems"], ["example.md: missing link missing.md"])

    def test_label_does_not_span_blank_line(self):
        report = self.check("[not a label\n\nstill text](missing.md)\n")
        self.assertEqual(report["counts"]["local_links"], 0)

    def test_unusual_destinations_are_checked_instead_of_skipped(self):
        for link, target in (
            ("[spaces](missing file.md)", "missing file.md"),
            ('[title on next line](missing.md\n"Title")', "missing.md"),
            ("[open](missing(draft.md)", "missing(draft.md"),
            ("[angle](<missing.md)", "missing.md"),
        ):
            with self.subTest(link=link):
                report = self.check(link + "\n")
                self.assertEqual(report["counts"]["local_links"], 1)
                self.assertEqual(report["problems"], [f"example.md: missing link {target}"])
