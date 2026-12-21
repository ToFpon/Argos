"""L'annotation active ne doit pas recevoir les ouvertures de la visionneuse."""

import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argos.app import ArgosApp  # noqa: E402
from argos.ui.window import MainWindow  # noqa: E402


class OpenWindowTest(unittest.TestCase):
    def setUp(self):
        self.app = Mock()
        self.editor = Mock(spec=["present", "close"])
        self.viewer = Mock(spec=MainWindow)
        self.app.get_active_window.return_value = self.editor
        self.app.get_windows.return_value = [self.editor, self.viewer]
        self.app._window = lambda **kw: ArgosApp._window(self.app, **kw)

    def test_external_photo(self):
        photo = Mock()
        photo.get_path.return_value = "/photos/b.jpg"
        ArgosApp.do_open(self.app, [photo], 1, "")
        self.viewer.open_path.assert_called_once_with("/photos/b.jpg")
        self.viewer.present.assert_called_once()
        self.editor.close.assert_not_called()

    def test_only_editor_left(self):
        self.app.get_windows.return_value = [self.editor]
        with patch.object(MainWindow, "__new__", return_value=self.viewer), \
                patch("argos.ui.shortcuts.attach_help"), patch("argos.app.start_folder", return_value="/photos"):
            ArgosApp.do_activate(self.app)
            self.viewer.open_folder.assert_called_once_with("/photos")
            self.viewer.present.assert_called_once()
