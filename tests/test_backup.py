"""Ne jamais donner une copie de secours incomplète à la retouche."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.backend import edit  # noqa: E402


class BackupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.photo = Path(tmp.name, "photo.png")
        self.photo.write_bytes(b"original")
        self.cache = Path(tmp.name, "undo")
        change = patch.object(edit, "UNDO_DIR", str(self.cache))
        change.start()
        self.addCleanup(change.stop)

    def test_partial_copy(self):
        def partial(src, dst):
            Path(dst).write_bytes(b"ori")
            raise OSError(28, "ENOSPC")

        with patch.object(edit.shutil, "copy2", partial), self.assertRaises(OSError) as exc:
            edit.backup(self.photo)
        self.assertEqual(exc.exception.errno, 28)
        self.assertEqual(list(self.cache.iterdir()), [])
        self.assertEqual(self.photo.read_bytes(), b"original")

    def test_delayed_error(self):
        with patch.object(os, "fsync", side_effect=OSError(5, "EIO")), self.assertRaises(OSError):
            edit.Undo(self.photo)
        self.assertEqual(list(self.cache.iterdir()), [])
        self.assertEqual(self.photo.read_bytes(), b"original")

    def test_damaged_backup(self):
        undo = edit.Undo(str(self.photo))
        self.photo.write_bytes(b"retouche")
        undo.written = self.photo.stat()
        Path(undo.copy).write_bytes(b"ori")
        with self.assertRaises(OSError):
            undo.restore(str(self.photo))
        self.assertEqual(self.photo.read_bytes(), b"retouche")
        self.assertTrue(Path(undo.copy).exists())

    def test_backup_replaced_during_restore(self):
        undo = edit.Undo(str(self.photo))
        self.photo.write_bytes(b"retouche")
        undo.written = self.photo.stat()
        other = self.photo.with_name("autre")
        other.write_bytes(b"nouvelle")
        os.utime(other, ns=(other.stat().st_atime_ns, os.stat(undo.copy).st_mtime_ns))
        sync = os.fsync

        def swap(fd):
            sync(fd)
            os.replace(other, undo.copy)

        with patch.object(os, "fsync", swap), self.assertRaises(OSError):
            undo.restore(str(self.photo))
        self.assertEqual(self.photo.read_bytes(), b"retouche")
        self.assertEqual(Path(undo.copy).read_bytes(), b"nouvelle")
        self.assertFalse(list(self.photo.parent.glob(".argos-*")))
