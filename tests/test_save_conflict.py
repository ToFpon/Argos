"""Une photo arrivée pendant le rendu ne doit pas être remplacée."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.backend import edit  # noqa: E402


class SaveConflictTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "photo.png"
        self.path.write_bytes(b"avant")

    @unittest.skipUnless(edit.magick_command(), "ImageMagick")
    def test_rotate(self):
        import subprocess
        subprocess.run(edit.magick_command() + ["-size", "20x10", "xc:red", str(self.path)], check=True)
        other = self.folder / "autre.png"
        other.write_bytes(b"autre")
        sync = os.fsync

        def swap(fd):
            sync(fd)
            if other.exists():
                os.replace(other, self.path)

        with patch.object(edit, "UNDO_DIR", str(self.folder / "undo")):
            undo = edit.Undo(str(self.path))
        with patch.object(os, "fsync", swap), self.assertRaises(edit.EditError):
            edit.apply(str(self.path), str(self.path), rotation=1, replace=True, undo=undo)
        self.assertEqual(self.path.read_bytes(), b"autre")
        self.assertFalse(list(self.folder.glob(".argos-*")))

    def test_annotation(self):
        import cairo
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 4, 4)
        with patch.object(edit, "UNDO_DIR", str(self.folder / "undo")):
            undo = edit.Undo(str(self.path))
        self.path.write_bytes(b"changement sur place")
        with self.assertRaises(edit.EditError):
            edit.write_surface(surface, str(self.path), replace=True, undo=undo)
        self.assertEqual(self.path.read_bytes(), b"changement sur place")
        self.assertFalse(list(self.folder.glob(".argos-*")))

    def test_removed_original(self):
        import cairo
        with patch.object(edit, "UNDO_DIR", str(self.folder / "undo")):
            undo = edit.Undo(str(self.path))
        self.path.unlink()
        with self.assertRaises(edit.EditError):
            edit.write_surface(cairo.ImageSurface(cairo.FORMAT_ARGB32, 4, 4), str(self.path),
                               replace=True, undo=undo)
        self.assertFalse(self.path.exists())

    def test_export_changed_destination(self):
        import cairo
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 4, 4)
        other = self.folder / "autre.png"
        other.write_bytes(b"nouvelle photo")
        sync = os.fsync

        def swap(fd):
            sync(fd)
            if other.exists():
                os.replace(other, self.path)

        with patch.object(os, "fsync", swap), self.assertRaises(edit.EditError):
            edit.write_surface(surface, str(self.path), replace=True)
        self.assertEqual(self.path.read_bytes(), b"nouvelle photo")
        self.assertFalse(list(self.folder.glob(".argos-*")))
        self.assertEqual(edit.write_surface(surface, str(self.path), replace=True), str(self.path))

    @unittest.skipUnless(edit.magick_command(), "ImageMagick")
    def test_export_new_destination_taken(self):
        import subprocess
        subprocess.run(edit.magick_command() + ["-size", "20x10", "xc:red", str(self.path)], check=True)
        dest = self.folder / "export.png"
        sync = os.fsync

        def arrive(fd):
            sync(fd)
            if not dest.exists():
                dest.write_bytes(b"autre photo")

        with patch.object(os, "fsync", arrive):
            written = edit.apply(str(self.path), str(dest), rotation=1, replace=True)
        self.assertEqual(dest.read_bytes(), b"autre photo")
        self.assertEqual(Path(written), self.folder / "export (2).png")
        self.assertTrue(Path(written).read_bytes().startswith(b"\x89PNG"))
