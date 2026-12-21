"""Fermeture de la fenêtre d'annotation après un export abandonné."""

import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.ui import annotate  # noqa: E402


class AnnotationCloseTest(unittest.TestCase):
    def test_refused_destination_allows_close_again(self):
        for target in (None, "/tmp/image.inconnu"):
            with self.subTest(target=target), patch.object(annotate.Gtk, "FileDialog") as dialog, \
                    patch.object(annotate, "alert") as alert:
                win = Mock(path="/tmp/photo.svg", dirty=True, _saving=False,
                           _close_after_save=True, _close_asked=True)
                picker = dialog.return_value
                picker.save_finish.return_value.get_path.return_value = target
                annotate.AnnotateWindow.save_as(win)
                callback = picker.save.call_args.args[2]
                callback(picker, None)
                win._write.assert_not_called()
                self.assertFalse(win._close_after_save)
                self.assertFalse(win._close_asked)
                alert.reset_mock()
                self.assertTrue(annotate.AnnotateWindow._on_close(win))
                alert.assert_called_once()
