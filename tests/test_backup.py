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
