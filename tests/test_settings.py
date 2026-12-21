"""Une préférence numérique invalide ne doit pas bloquer la fenêtre ou le diaporama."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.settings import DEFAULTS, Settings  # noqa: E402


class NumericSettingsTest(unittest.TestCase):
    def test_invalid_numbers(self):
        for key, value in (("window_width", 2**32), ("window_height", -8),
                           ("slideshow_delay", 0), ("slideshow_delay", 4294968),
                           ("grid_size", float("inf")), ("info_ratio", float("nan")),
                           ("strip_height", True)):
            with self.subTest(key=key, value=value), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp, "settings.json")
                path.write_text(json.dumps({key: value, "sidebar": False, "window_maximized": True}))
                prefs = Settings(path)
                self.assertEqual(prefs[key], DEFAULTS[key])
                self.assertFalse(prefs["sidebar"])
                self.assertTrue(prefs["window_maximized"])

    def test_valid_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "settings.json")
            data = {"window_width": 1440, "info_ratio": 0.62, "slideshow_delay": 12}
            path.write_text(json.dumps(data))
            self.assertEqual(Settings(path).data, data)
