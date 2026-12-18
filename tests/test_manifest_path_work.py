"""Delivery manifests need not canonicalize each ordinary file."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import manifest


class ManifestPathWorkTests(unittest.TestCase):
    def test_resolves_only_root_and_output_for_regular_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sub = root / 'sub'
            sub.mkdir()
            files = {'first.txt': b'one', **{f'sub/{n:03}.txt': str(n).encode() for n in range(128)}}
            for name, data in files.items():
                (root / name).write_bytes(data)
            output = root / 'manifest.json'
            resolve = Path.resolve
            calls = []

            def record(path, *args, **kwargs):
                calls.append(path)
                return resolve(path, *args, **kwargs)

            with patch.object(Path, 'resolve', record), patch.object(
                sys, 'argv', ['manifest.py', '--root', str(sub / '..'),
                              '--output', str(sub / '../manifest.json')]
            ):
                self.assertEqual(manifest.main(), 0)

            self.assertEqual(json.loads(output.read_text())['files'], [
                {'path': name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
                for name, data in sorted(files.items())
            ])
            self.assertEqual(len(calls), 2)
