"""TIFF de plusieurs pages (document numérisé), WebP / GIF / PNG animé : remplacer l'original n'en gardait que la
PREMIÈRE page (pivoter puis Ctrl+S, Ctrl+E, Annoter)."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from argos.backend import edit, imagetools  # noqa: E402


def frames(path):
    out = subprocess.run(["identify", "-format", "%wx%h ", path], capture_output=True, text=True, check=True)
    return out.stdout.split()


def content(path):
    with open(path, "rb") as f:
        return f.read()


@unittest.skipUnless(imagetools.tool(), "ImageMagick absent")
class MultiPageTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)

    def make(self, name, *args):
        path = os.path.join(self.d, name)
        subprocess.run(["convert", *args, "-size", "60x40", "xc:red", "xc:green", "xc:blue", path], check=True)
        return path

    def test_rotate_keeps_all_pages(self):
        for name in ("scan.tif", "scan.TIFF"):
            path = self.make(name)
            edit.apply(path, path, rotation=1, replace=True)
            self.assertEqual(frames(path), ["40x60"] * 3, name)
            copy = edit.apply(path, os.path.join(self.d, "copie.tif"), rotation=1)
            self.assertEqual(frames(copy), ["60x40"] * 3)
            os.remove(copy)

    def test_crop_in_place_refused(self):
        path = self.make("scan.tif")
        link = os.path.join(self.d, "lien.tif")
        os.symlink(path, link)
        before = content(path)
        for p in (path, link):
            with self.assertRaises(edit.EditError):
                edit.apply(p, p, crop=(0, 0, 10, 10), replace=True)
        self.assertEqual(content(path), before)
        copy = edit.apply(path, os.path.join(self.d, "copie.tif"), crop=(0, 0, 10, 10))
        self.assertEqual(frames(copy), ["10x10"])
        self.assertEqual(sorted(os.listdir(self.d)), ["copie.tif", "lien.tif", "scan.tif"])

    def test_single_page_still_cropped(self):
        path = os.path.join(self.d, "une.tif")
        subprocess.run(["convert", "-size", "60x40", "xc:red", path], check=True)
        edit.apply(path, path, crop=(0, 0, 10, 10), replace=True)
        self.assertEqual(frames(path), ["10x10"])

    def test_batch(self):
        for name in ("scan.tif", "anim.webp", "anim.gif"):
            path = self.make(name, *(() if name == "scan.tif" else ("-delay", "20")))
            before = content(path)
            with self.assertRaises(imagetools.ToolError):
                imagetools.process(imagetools.Job(), [path], imagetools.Options(replace=True, fmt="png"))
            self.assertEqual(content(path), before)
            self.assertEqual(os.listdir(self.d), [name])
            imagetools.process(imagetools.Job(), [path], imagetools.Options(replace=True, rotate=90))
            self.assertEqual(frames(path), ["40x60"] * 3, name)
            os.remove(path)

    def test_several_on_broken_files(self):
        path = os.path.join(self.d, "casse")
        for data in (b"", b"II*\0", b"II*\0\xff\xff\xff\xff", b"MM\0*\0\0\0\x08\xff\xff", b"RIFF",
                     b"\x89PNG\r\n\x1a\n\0\0"):
            with open(path, "wb") as f:
                f.write(data)
            self.assertFalse(edit.several(path), data)


if __name__ == "__main__":
    unittest.main()
