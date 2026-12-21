"""Une miniature gardée ou en cours de fabrication peut appartenir à l'ancienne photo."""

import os
import sys
import threading
import unittest
from queue import Queue
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.ui import thumbs  # noqa: E402


class ThumbVersionTest(unittest.TestCase):
    def setUp(self):
        with patch.object(thumbs, "WORKERS", 1):
            self.reader = thumbs.ThumbLoader()
        self.results = Queue()
        dispatch = patch.object(thumbs.GLib, "idle_add", lambda cb: cb())
        dispatch.start()
        self.addCleanup(dispatch.stop)

    def test_cached_date(self):
        self.reader._make = lambda path, stamp: stamp
        for stamp in (10.0, 20.0):
            self.reader.get("photo", stamp, self.results.put)
            self.assertEqual(self.results.get(timeout=5), stamp)

    def test_pending_date(self):
        started, resume = threading.Event(), threading.Event()

        def make(path, stamp):
            if path == "first":
                started.set()
                resume.wait(5)
            return stamp

        self.reader._make = make
        self.reader.get("first", 1, lambda tex: None)
        self.assertTrue(started.wait(5))
        self.reader.get("photo", 10, lambda tex: None)
        self.reader.get("photo", 20, self.results.put)
        resume.set()
        self.assertEqual(self.results.get(timeout=5), 20)

    def test_forget_during_generation(self):
        started, resume = threading.Event(), threading.Event()

        def make(path, stamp):
            if not started.is_set():
                started.set()
                resume.wait(5)
                return "ancienne"
            return "nouvelle"

        self.reader._make = make
        self.reader.get("photo", 10, lambda tex: None)
        self.assertTrue(started.wait(5))
        self.reader.forget("photo")
        resume.set()
        self.reader.get("barrière", 1, self.results.put)
        self.results.get(timeout=5)
        self.reader.get("photo", 10, self.results.put)
        self.assertEqual(self.results.get(timeout=5), "nouvelle")

    def test_forget_preserves_waiters(self):
        for active in (False, True):
            with self.subTest(active=active):
                started, resume = threading.Event(), threading.Event()
                got = []

                def make(path, stamp):
                    if not started.is_set():
                        started.set()
                        resume.wait(5)
                        return "ancienne"
                    return path

                self.reader._make = make
                path = "active.svg" if active else "nouvelle.svg"
                if not active:
                    self.reader.get("bloque", 1, lambda tex: None)
                    self.assertTrue(started.wait(5))
                self.reader.get(path, 1, got.append)
                self.assertTrue(started.wait(5))
                self.reader.forget(path)
                self.reader.forget(path)  # CHANGED puis CHANGES_DONE_HINT
                self.reader.get("fin-" + path, 1, self.results.put)
                resume.set()
                self.assertEqual(self.results.get(timeout=5), "fin-" + path)
                self.assertEqual(got, [path])
