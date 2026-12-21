import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.ui import window  # noqa: E402


class JumpTest(unittest.TestCase):
    def test_jump_with_changes(self):
        for key, target in ((window.Gdk.KEY_Home, 0), (window.Gdk.KEY_End, 2)):
            with self.subTest(key=key), patch.object(window, "alert") as alert:
                win = Mock(index=1, images=[1, 2, 3], _saving=False)
                win.stack.get_visible_child_name.return_value = "viewer"
                win.view.cropping = False
                win.picture.path = "/photos/b.jpg"
                win.pending.return_value = True
                win.guard = lambda then: window.MainWindow.guard(win, then)
                self.assertTrue(window.MainWindow._on_key(win, None, key, 0, 0))
                win.show_index.assert_not_called()
                alert.call_args.kwargs["callback"]("cancel")
                win.show_index.assert_not_called()
                window.MainWindow._on_key(win, None, key, 0, 0)
                alert.call_args.kwargs["callback"]("discard")
                win.show_index.assert_called_once_with(target)

    def test_already_first(self):
        win = Mock(index=0, images=[1, 2])
        win.stack.get_visible_child_name.return_value = "viewer"
        window.MainWindow._on_key(win, None, window.Gdk.KEY_Home, 0, 0)
        win.guard.assert_not_called()
        win.show_index.assert_not_called()
