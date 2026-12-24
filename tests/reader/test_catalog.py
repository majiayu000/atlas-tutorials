import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(importlib.util.find_spec("markdown_it"), "install requirements-docs.txt")
class ReaderCatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name)
        self.builder = root / "tools" / "build_reader.py"
        self.builder.parent.mkdir()
        shutil.copyfile(Path(__file__).resolve().parents[2] / "tools" / self.builder.name,
                        self.builder)
        for name in (
            "README.md", "CATALOG.md", "common/EXECUTION.md", "common/DELIVERY.md",
            "SOURCES.md", "verification/REPORT.md", "PUBLISHING.md", "scripts/README.md",
            "third-party/README.md", "lessons/a.md", "lessons/b.md",
        ):
            path = root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("# " + name, encoding="utf-8")
        self.items = [
            {"id": i, "path": f"lessons/{slug}.md", "slug": slug,
             "category": "shared", "title": "shared"}
            for i, slug in enumerate(("a", "b"), 1)
        ]

    def build(self):
        (self.root / "catalog.json").write_text(json.dumps(self.items), encoding="utf-8")
        return subprocess.run([sys.executable, str(self.builder)], cwd=self.root,
                              capture_output=True, text=True, encoding="utf-8")

    def test_independent_lessons_can_share_metadata(self):
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        for slug in ("a", "b"):
            html = (self.root / "guides" / f"{slug}.html").read_text(encoding="utf-8")
            self.assertIn(f"lessons/{slug}.md", html)

    def test_conflicts_leave_previous_outputs_untouched(self):
        conflicts = (("path", "lessons/./a.md"), ("slug", "a"), ("slug", "index"),
                     ("slug", "A"), ("slug", "Index"))
        for key, value in conflicts:
            with self.subTest(key=key, value=value):
                self.items[1].update(path="lessons/b.md", slug="b")
                self.items[1][key] = value
                index = self.root / "index.html"
                index.write_bytes(b"previous")
                result = self.build()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("catalog", result.stderr)
                self.assertEqual(index.read_bytes(), b"previous")
                self.assertFalse((self.root / "guides").exists())
                self.assertFalse((self.root / "sitemap.xml").exists())

    def test_article_id_collisions_do_not_replace_outputs(self):
        for first, second in (("lessons/a.b.md", "lessons/a-b.md"),
                              ("lessons/a/b.md", "lessons/a--b.md"),
                              ("README.md", "lessons/b.md")):
            with self.subTest(first=first, second=second):
                for path in (first, second):
                    target = self.root / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("# " + path, encoding="utf-8")
                self.items[0]["path"], self.items[1]["path"] = first, second
                index = self.root / "index.html"
                index.write_bytes(b"previous reader")
                result = self.build()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("catalog", result.stderr)
                self.assertEqual(index.read_bytes(), b"previous reader")
                self.assertFalse((self.root / "sitemap.xml").exists())
                self.assertFalse((self.root / "guides").exists())
