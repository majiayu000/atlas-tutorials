"""Offline checks for tutorial 30: offsets refer to the selected audio stream."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import audio_chunks


class ChunkTimingTests(unittest.TestCase):
    def plan(self, streams, duration='3', origin='0', rendered_seconds=None):
        info = {'format': {'duration': duration, 'start_time': origin}, 'streams': streams}
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / 'chunks'
            argv = ['audio_chunks.py', '--input', 'sample.mov', '--out', str(out),
                    '--seconds', '1', '--overlap', '0']
            call_index = 0
            def render_pcm(command, **kwargs):
                nonlocal call_index
                seconds = (float(command[command.index('-t') + 1]) if rendered_seconds is None
                           else rendered_seconds[call_index])
                call_index += 1
                with wave.open(command[-1], 'wb') as wav:
                    wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                    wav.writeframes(b'\x00\x00' * round(seconds * 16000))

            with patch.object(sys, 'argv', argv), patch.object(audio_chunks, 'probe', return_value=info), \
                    patch.object(audio_chunks.subprocess, 'run', side_effect=render_pcm) as render:
                status = audio_chunks.main()
            if status and not out.exists():
                render.assert_not_called()
                return status, []
            rows = json.loads((out / 'chunks.json').read_text())
            self.assertEqual(len(rows), render.call_count - int(bool(status)))
            for row, call in zip(rows, render.call_args_list):
                command = call.args[0]
                self.assertEqual(command[command.index('-map') + 1], '0:a:0')
                self.assertEqual(float(command[command.index('-ss') + 1]), row['offset_seconds'])
                self.assertAlmostEqual(float(command[command.index('-t') + 1]),
                                       row['end_seconds'] - row['offset_seconds'])
            return status, [(r['offset_seconds'], r['end_seconds']) for r in rows]

    def test_shorter_first_audio_ends_before_the_container(self):
        streams = [{'codec_type': 'video', 'duration': '3'},
                   {'codec_type': 'audio', 'duration': '1.25'},
                   {'codec_type': 'audio', 'duration': '3'}]
        self.assertEqual(self.plan(streams), (0, [(0, 1), (1, 1.25)]))

    def test_delayed_audio_uses_the_container_origin(self):
        stream = {'codec_type': 'audio', 'duration': '1.25', 'start_time': '4.75'}
        self.assertEqual(self.plan([stream], origin='4'), (0, [(0.75, 1.75), (1.75, 2)]))

    def test_no_audio_rejected_before_creating_a_plan(self):
        self.assertEqual(self.plan([{'codec_type': 'video'}]), (2, []))

    def test_empty_wav_is_not_added_to_the_manifest(self):
        stream = {'codec_type': 'audio', 'duration': 'N/A'}
        self.assertEqual(self.plan([stream], rendered_seconds=[1, 0, 0]), (2, [(0, 1)]))

    def test_nonempty_codec_padding_is_not_an_empty_wav(self):
        stream = {'codec_type': 'audio', 'duration': 'N/A'}
        self.assertEqual(self.plan([stream], duration='2', rendered_seconds=[.993, 1]),
                         (0, [(0, 1), (1, 2)]))

    def test_unknown_stream_duration_uses_container_end(self):
        stream = {'codec_type': 'audio', 'duration': 'N/A'}
        self.assertEqual(self.plan([stream], duration='1.25'), (0, [(0, 1), (1, 1.25)]))
