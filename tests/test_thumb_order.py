"""Ordre des miniatures (retour de Tof : la grille se remplissait du BAS vers le haut, « troublant ») : servies dans
l'ordre des demandes — GTK lie les cases de haut en bas."""

import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from argos.ui import thumbs  # noqa: E402


class ThumbOrderTest(unittest.TestCase):
    def test_first_requested_first_served(self):
        old = thumbs.WORKERS
        thumbs.WORKERS = 1
        try:
            loader = thumbs.ThumbLoader(64)
        finally:
            thumbs.WORKERS = old
        order, gate = [], threading.Event()

        def make(path, mtime):
            gate.wait(5)                      # la première attend que toutes les demandes soient posées
            order.append(path)
            return None
        loader._make = make
        names = [f"/photos/{i:02d}.jpg" for i in range(8)]
        for n in names:
            loader.get(n, 0.0, lambda tex: None)
        loader.get(names[3], 0.0, lambda tex: None)       # redemandée (case reliée) : garde sa place
        loader.cancel(names[5], loader._queue[names[5]][1][0])   # case recyclée : abandonnée
        gate.set()
        deadline = time.time() + 5
        while len(order) < 7 and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(order, [n for n in names if n != names[5]])


if __name__ == "__main__":
    unittest.main()
