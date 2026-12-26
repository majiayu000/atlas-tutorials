"""Exercise tutorial 33's square-pixel output using a synthetic anamorphic clip."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FFMPEG = shutil.which('ffmpeg')


@unittest.skipUnless(FFMPEG, 'ffmpeg is required for the media integration test')
class AnamorphicFitTests(unittest.TestCase):
    def cli(self, root, source, action, mode, suffix):
        output = root / ('result' + suffix)
        subprocess.run([sys.executable, str(ROOT / 'scripts/media_ops.py'), action,
                        '--inputs', str(source), '--width', '64', '--height', '64',
                        '--mode', mode, '--output', str(output)], check=True, capture_output=True, timeout=30)
        raw = subprocess.check_output([FFMPEG, '-v', 'error', '-i', str(output),
                                      '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], timeout=30)
        self.assertEqual(len(raw), 64 * 64 * 3)
        return lambda x, y: tuple(raw[(y*64+x)*3:(y*64+x)*3+3])

    def source(self, root, sar):
        # Coded size is always square. The center half is green; sides are red.
        ppm = root / 'bars.ppm'
        row = bytes((255, 0, 0))*16 + bytes((0, 255, 0))*32 + bytes((255, 0, 0))*16
        ppm.write_bytes(b'P6\n64 64\n255\n' + row*64)
        source = root / 'sample.mkv'
        subprocess.run([FFMPEG, '-v', 'error', '-loop', '1', '-framerate', '10',
                        '-i', str(ppm), '-vf', 'setsar=' + sar, '-frames:v', '3',
                        '-c:v', 'ffv1', str(source)], check=True, timeout=30)
        return source

    def test_contain_uses_display_ratio_for_normalized_video(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pixel = self.cli(root, self.source(root, '2/1'), 'normalize-video', 'contain', '.mp4')
            # The 2:1 picture fits in the middle 32 rows of a square canvas.
            self.assertGreater(min(pixel(32, 5)), 220)
            self.assertGreater(pixel(32, 32)[1], 200)

    def test_contain_pillarboxes_narrow_pixels(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pixel = self.cli(root, self.source(root, '1/2'), 'fit-image', 'contain', '.png')
            self.assertGreater(min(pixel(4, 32)), 220)
            self.assertGreater(pixel(32, 32)[1], 200)

    def test_cover_crops_anamorphic_image_in_display_space(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pixel = self.cli(root, self.source(root, '2/1'), 'fit-image', 'cover', '.png')
            # Filling the canvas crops the red side bars off both sides.
            for x in (4, 59):
                self.assertGreater(pixel(x, 32)[1], 200)

    def test_square_pixels_keep_the_full_coded_frame(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pixel = self.cli(root, self.source(root, '1/1'), 'fit-image', 'contain', '.png')
            self.assertGreater(pixel(32, 5)[1], 200)
            self.assertGreater(pixel(4, 32)[0], 200)
