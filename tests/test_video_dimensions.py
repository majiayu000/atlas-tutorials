"""Offline checks for tutorial 35: cover art is not the video being delivered."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import media_audit


class VideoDimensionTests(unittest.TestCase):
    cover = {'codec_type': 'video', 'width': 64, 'height': 48, 'disposition': {'attached_pic': 1}}
    clip = {'codec_type': 'video', 'width': 320, 'height': 180}

    def check(self, streams, **options):
        info = {'streams': [{'codec_type': 'audio'}, *streams]}
        with patch.object(media_audit, 'probe', return_value=info):
            return media_audit.audit(Path(__file__), require_audio=True, **options)

    def test_album_art_does_not_satisfy_video_dimensions(self):
        report = self.check([self.cover], width=64, height=48)
        self.assertFalse(report['passed_requested_checks'])
        self.assertFalse(report['checks']['width'])
        self.assertFalse(report['checks']['height'])
        self.assertTrue(report['checks']['audio_present'])

    def test_video_after_cover_is_checked_without_hiding_the_cover(self):
        report = self.check([self.cover, self.clip], width=320, height=180)
        self.assertTrue(report['passed_requested_checks'])
        self.assertEqual(len(report['metadata']['video']), 2)
        self.assertTrue(report['metadata']['video'][0]['attached_pic'])

    def test_audio_only_checks_and_ordinary_video_are_unchanged(self):
        self.assertTrue(self.check([self.cover])['passed_requested_checks'])
        self.assertTrue(self.check([self.clip], width=320, height=180)['passed_requested_checks'])
        self.assertFalse(self.check([self.clip], width=64)['passed_requested_checks'])
