"""Enregistrer sous le nom de l’original doit protéger la retouche comme Ctrl+S."""

import os
import sys
import unittest
from unittest.mock import Mock, patch

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.ui import window  # noqa: E402


class SaveAsOriginalTest(unittest.TestCase):
    def choose(self, win, target):
        with patch.object(window.Gtk, "FileDialog") as dialog:
            picker = dialog.return_value
            picker.save_finish.return_value.get_path.return_value = target
            window.MainWindow.save_as(win)
            picker.save.call_args.args[2](picker, None)

    def test_original(self):
        win = Mock(_saving=False, _after_save=[])
        win.picture.path = "/tmp/photo.jpg"
        win._edit_params.return_value = (1, None)
        win.save = lambda **kw: window.MainWindow.save(win, **kw)
        with patch.object(window.threading, "Thread") as thread:
            self.choose(win, win.picture.path)
            self.assertTrue(win._saving)
            window.MainWindow.save(win)
            thread.return_value.start.assert_called_once()

    def test_copy(self):
        win = Mock(_saving=False)
        win.picture.path = "/tmp/photo.jpg"
        win._edit_params.return_value = (1, None)
        with patch.object(window.threading, "Thread") as thread:
            self.choose(win, "/tmp/copie.jpg")
            thread.return_value.start.assert_called_once()
            self.assertFalse(win._saving)
