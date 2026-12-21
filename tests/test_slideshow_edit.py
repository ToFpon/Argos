import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.ui import window  # noqa: E402


class SlideshowEditTest(unittest.TestCase):
    def test_tick_during_edit(self):
        for pending, cropping, saving in ((True, False, False), (False, True, False), (False, False, True)):
            with self.subTest(pending=pending, cropping=cropping, saving=saving), patch.object(window, "toast"):
                win = Mock(_slideshow_paused=False, _saving=saving)
                win.stack.get_visible_child_name.return_value = "viewer"
                win.view.cropping = cropping
                win.pending.return_value = pending
                win.toggle_slideshow_pause = lambda: window.MainWindow.toggle_slideshow_pause(win)
                self.assertFalse(window.MainWindow._slideshow_tick(win))
                win._go.assert_not_called()
                win._arm_slideshow.assert_not_called()
                self.assertTrue(win._slideshow_paused)
                win.pending.return_value = win.view.cropping = win._saving = False
                win.toggle_slideshow_pause()
                win._arm_slideshow.assert_called_once()
                self.assertFalse(win._slideshow_paused)
