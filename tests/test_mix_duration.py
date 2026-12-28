"""Exercise the documented mix-audio picture-length contract with local media."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FFMPEG, FFPROBE = shutil.which('ffmpeg'), shutil.which('ffprobe')


@unittest.skipUnless(FFMPEG and FFPROBE, 'ffmpeg and ffprobe required')
class MixDurationTests(unittest.TestCase):
    def test_mix_follows_picture_not_original_audio(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            voice = root / 'voice.wav'
            music = root / 'music.wav'
            for path, freq, dur in [(voice, 440, 3), (music, 550, .4)]:
                subprocess.run([FFMPEG, '-v', 'error', '-f', 'lavfi',
                                '-i', f'sine=frequency={freq}:duration={dur}', str(path)],
                               check=True, capture_output=True, timeout=30)
            for original in (None, .5, 1, 3):
                clip = root / f'clip-{original}.mp4'
                args = [FFMPEG, '-v', 'error', '-f', 'lavfi', '-i',
                        'color=c=blue:s=64x64:r=10:d=1']
                if original is not None:
                    args += ['-f', 'lavfi', '-i', f'sine=frequency=220:duration={original}', '-c:a', 'aac']
                subprocess.run([*args, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(clip)],
                               check=True, capture_output=True, timeout=30)
                for overlay in ([], [str(music)]):
                    with self.subTest(original=original, music=bool(overlay)):
                        out = root / f'mix-{original}-{bool(overlay)}.mp4'
                        result = subprocess.run([sys.executable, str(ROOT / 'scripts/media_ops.py'),
                                                 'mix-audio', '--inputs', str(clip), str(voice), *overlay,
                                                 '--output', str(out)], capture_output=True, timeout=30)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        info = json.loads(subprocess.check_output(
                            [FFPROBE, '-v', 'error', '-show_entries',
                             'stream=codec_type,duration:format=duration', '-of', 'json', str(out)], timeout=30))
                        streams = {s['codec_type']: float(s['duration']) for s in info['streams']}
                        self.assertAlmostEqual(streams['video'], 1, delta=.025)
                        self.assertAlmostEqual(streams['audio'], 1, delta=.025)
                        self.assertAlmostEqual(float(info['format']['duration']), 1, delta=.025)
