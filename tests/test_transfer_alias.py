"""Copier ou déplacer vers le même dossier par un autre chemin."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.ui import filemenu  # noqa: E402


class TransferAliasTest(unittest.TestCase):
    def transfer(self, photo, dest, move):
        win = Mock()
        win._targets.return_value = [str(photo)]
        with patch.object(filemenu.Gtk, "FileDialog") as dialog, \
                patch.object(filemenu.threading, "Thread") as thread, \
                patch.object(filemenu.GLib, "idle_add", side_effect=lambda cb: cb()):
            picker = dialog.return_value
            picker.select_folder_finish.return_value.get_path.return_value = str(dest)
            filemenu.FileMenu.transfer(win, move)
            picker.select_folder.call_args.args[2](picker, None)
            if thread.called:
                thread.call_args.kwargs["target"]()
        return win

    def test_same_directory(self):
        for move in (False, True):
            with self.subTest(move=move), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp, "photos")
                folder.mkdir()
                photo = folder / "a.jpg"
                photo.write_bytes(b"photo")
                alias = Path(tmp, "raccourci")
                alias.symlink_to(folder)
                win = self.transfer(photo, alias, move)
                self.assertEqual(list(folder.iterdir()), [photo])
                self.assertEqual(photo.read_bytes(), b"photo")
                win._transferred.assert_not_called()

    def test_distinct_directory(self):
        for move in (False, True):
            with self.subTest(move=move), tempfile.TemporaryDirectory() as tmp:
                photo = Path(tmp, "a.jpg")
                photo.write_bytes(b"photo")
                folder = Path(tmp, "photos")
                folder.mkdir()
                alias = Path(tmp, "raccourci")
                alias.symlink_to(folder)
                (folder / "a.jpg").write_bytes(b"autre")
                self.transfer(photo, alias, move)
                self.assertEqual((folder / "a.jpg").read_bytes(), b"autre")
                self.assertEqual((folder / "a (2).jpg").read_bytes(), b"photo")
                self.assertEqual(photo.exists(), not move)
