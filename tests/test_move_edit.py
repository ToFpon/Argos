"""Ne pas quitter une photo retouchée en la déplaçant sans consulter l’utilisateur."""

import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.ui import window  # noqa: E402


class MoveEditTest(unittest.TestCase):
    def test_move(self):
        for response in ("cancel", "save", "discard"):
            with self.subTest(response=response), patch.object(window.Gtk, "FileDialog") as dialog, \
                    patch.object(window.threading, "Thread") as thread, patch.object(window, "alert") as alert:
                win = Mock(_saving=False)
                win.stack.get_visible_child_name.return_value = "viewer"
                win.picture.path = "/photos/a.jpg"
                win._targets.return_value = [win.picture.path]
                win.pending.return_value = True
                win.view.cropping = False
                win.guard = lambda then: window.MainWindow.guard(win, then)
                picker = dialog.return_value
                picker.select_folder_finish.return_value.get_path.return_value = "/ailleurs"
                window.MainWindow.transfer(win, True)
                picker.select_folder.call_args.args[2](picker, None)
                thread.return_value.start.assert_not_called()
                alert.call_args.kwargs["callback"](response)
                if response == "cancel":
                    thread.return_value.start.assert_not_called()
                    win.revert.assert_not_called()
                    win.save.assert_not_called()
                    continue
                if response == "save":
                    thread.return_value.start.assert_not_called()
                    win.save.call_args.kwargs["after"]()
                else:
                    win.revert.assert_called_once()
                thread.return_value.start.assert_called_once()
