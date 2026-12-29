"""Passer vite sur une série de photos ne doit pas les empiler en mémoire."""

import os
import subprocess
import sys
import time
import unittest
import weakref
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from argos.backend import loader  # noqa: E402

# Des blocs de 10 Mo (une photo de 3 Mpx) lus par plusieurs fils, puis rendus.
GIVE_BACK = """
import ctypes, sys, threading
sys.path.insert(0, sys.argv[1])
from argos import app
app._give_memory_back()
libc = ctypes.CDLL(None)
libc.malloc.restype = ctypes.c_void_p
libc.free.argtypes = [ctypes.c_void_p]
libc.malloc.argtypes = [ctypes.c_size_t]
SIZE = 10 * 1024 * 1024
def rss():
    return int(open("/proc/self/status").read().split("VmRSS:")[1].split()[0]) // 1024
def work():
    libc.free(libc.malloc(2 * SIZE))
    held = []
    for _ in range(30):
        p = libc.malloc(SIZE)
        ctypes.memset(p, 1, SIZE)
        held.append((p, libc.malloc(64000)))
    for p, _small in held:
        libc.free(p)
before = rss()
threads = [threading.Thread(target=work) for _ in range(2)]
for t in threads: t.start()
for t in threads: t.join()
print(rss() - before)
"""


class MemoryTest(unittest.TestCase):
    def test_pictures_left_behind(self):
        """GLib occupé à dessiner : rien n'est livré. Seules la dernière photo et le cache restent."""
        waiting, seen, shown = [], [], []

        def read(path):
            pic = loader.Picture(path, None, 10, 10, 1, "PNG")
            seen.append(weakref.ref(pic))
            return pic

        with patch.object(loader, "load", read), patch.object(loader.GLib, "idle_add", waiting.append):
            reader = loader.Loader()
            for i in range(60):
                reader.request(f"photo{i}", shown.append)
                end = time.time() + 5
                while reader.cached(f"photo{i}") is None and time.time() < end:
                    time.sleep(0.001)
            end = time.time() + 5
            while len(waiting) < 60 and time.time() < end:
                time.sleep(0.001)
            alive = sum(r() is not None for r in seen)
            self.assertLessEqual(alive, loader.CACHE_ITEMS + 1)
            for deliver in waiting:
                deliver()
        self.assertEqual([p.path for p in shown], ["photo59"])

    def test_memory_given_back(self):
        out = subprocess.run([sys.executable, "-c", GIVE_BACK, ROOT], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertLess(int(out.stdout.split()[-1]), 60)


if __name__ == "__main__":
    unittest.main()
