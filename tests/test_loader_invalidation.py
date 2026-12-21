"""Une lecture en cours ne doit pas repeupler un cache invalidé."""

import os
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.backend import loader  # noqa: E402


class LoaderInvalidationTest(unittest.TestCase):
    def test_request_after_invalidation(self):
        for clear in (False, True):
            with self.subTest(clear=clear):
                started, resume, delivered = (threading.Event() for _ in range(3))
                old = loader.Picture("photo", None, 10, 20, 1, "PNG")
                new = loader.Picture("photo", None, 20, 10, 1, "PNG")
                results = []

                def read(path):
                    if not started.is_set():
                        started.set()
                        resume.wait(5)
                        return old
                    return new

                def receive(pic):
                    results.append(pic)
                    delivered.set()

                with patch.object(loader, "load", read), patch.object(loader.GLib, "idle_add", lambda cb: cb()):
                    reader = loader.Loader()
                    reader.request("photo")
                    self.assertTrue(started.wait(5))
                    if clear:
                        reader.clear()
                    else:
                        reader.forget("photo")
                    reader.request("photo", receive)
                    resume.set()
                    self.assertTrue(delivered.wait(5))
                    self.assertIs(results[0], new)
                    self.assertIs(reader.cached("photo"), new)
