import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import manifest


class ManifestScanTests(unittest.TestCase):
    def call(self, root, output):
        with patch.object(sys, 'argv', ['manifest.py', '--root', str(root), '--output', str(output)]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            return manifest.main(), err.getvalue()

    def test_unreadable_child_aborts_before_writing(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            blocked = root / 'nested'
            blocked.mkdir()
            (blocked / 'unseen').write_bytes(b'second')
            (root / 'visible').write_bytes(b'first')
            output = root / 'delivery.json'
            scan = os.scandir

            def denied(path):
                if Path(path) == blocked:
                    raise PermissionError('cannot enumerate nested')
                return scan(path)

            with patch('os.scandir', side_effect=denied):
                code, err = self.call(root, output)
            self.assertEqual(code, 2)
            self.assertIn('cannot enumerate nested', err)
            self.assertFalse(output.exists())

    def test_complete_tree_keeps_sorted_paths_and_hashes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'nested').mkdir()
            (root / 'visible').write_bytes(b'first')
            (root / 'nested' / 'unseen').write_bytes(b'second')
            output = root / 'delivery.json'
            self.assertEqual(self.call(root, output), (0, ''))
            self.assertEqual(json.loads(output.read_text(encoding='utf-8'))['files'], [
                {'path': name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
                for name, data in [('nested/unseen', b'second'), ('visible', b'first')]
            ])
