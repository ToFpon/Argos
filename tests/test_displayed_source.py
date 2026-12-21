"""Une rotation ne doit pas suivre un lien redirigé après affichage."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.backend import edit, loader  # noqa: E402
from argos.ui import window  # noqa: E402


@unittest.skipUnless(edit.magick_command(), "ImageMagick")
class DisplayedSourceTest(unittest.TestCase):
    def test_redirect(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(edit, "UNDO_DIR", tmp):
            photo, other, link = (Path(tmp, n) for n in ("a.png", "b.png", "lien.png"))
            subprocess.run(edit.magick_command() + ["-size", "40x20", "xc:red", str(photo)], check=True)
            shutil.copy2(photo, other)  # même taille et même date, autre inode
            before = other.read_bytes()
            link.symlink_to(photo)
            win = Mock(_saving=False, _after_save=[], picture=loader.load(str(link)))
            self.assertFalse(win.picture.error)
            win._edit_params.return_value = (1, None)
            link.unlink()
            link.symlink_to(other)
            with patch.object(window.threading, "Thread") as thread, \
                    patch.object(window.GLib, "idle_add", side_effect=lambda cb: cb()):
                window.MainWindow.save(win)
                thread.call_args.kwargs["target"]()
            self.assertEqual(other.read_bytes(), before)
            self.assertEqual(photo.read_bytes(), before)
            self.assertEqual(link.resolve(), other)
            win._save_failed.assert_called_once()
            win._saved.assert_not_called()
