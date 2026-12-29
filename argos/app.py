"""Point d'entrée d'Argos.

Instance unique (GApplication). `argos PHOTO` ouvre la photo dans son dossier, `argos DOSSIER` la grille du dossier,
`argos` seul le dernier dossier ouvert (sinon Images). Chaque ouverture depuis l'extérieur (Nautilus, Odysseus,
« Ouvrir avec ») réutilise la visionneuse, comme gThumb.
"""

from __future__ import annotations

import os
import signal
import sys
import threading

# Vidéos : PAS de décodeur matériel de GStreamer dans Argos (vu chez Tof : MKV HEVC 10 bits « Lecture impossible »,
# « streaming stopped, reason not-negotiated » — les images de vah265dec, en mémoire de la carte graphique, ne passent
# pas dans le lecteur de GTK 4.14 ; gst-play-1.0 les lisait avec sa propre fenêtre). Décodage logiciel (avdec_*) :
# léger pour un petit lecteur. Posé avant que GStreamer ne démarre (le module média de GTK le charge à la 1re vidéo) ;
# un réglage de l'utilisateur dans la même variable reste, et passe après (il gagne).
HW_DECODERS = ("vah264dec", "vah265dec", "vavp8dec", "vavp9dec", "vaav1dec", "vampeg2dec", "vajpegdec",
               "vaapih264dec", "vaapih265dec", "vaapivp8dec", "vaapivp9dec", "vaapiav1dec", "vaapimpeg2dec",
               "vaapivc1dec", "vaapijpegdec", "vaapidecodebin", "nvh264dec", "nvh265dec", "nvvp8dec", "nvvp9dec",
               "nvav1dec", "nvmpeg2videodec", "nvh264sldec", "nvh265sldec", "nvvp9sldec", "nvav1sldec",
               "v4l2slh264dec", "v4l2slh265dec", "v4l2slvp8dec", "v4l2slvp9dec", "v4l2slav1dec")


def software_video_decoding(env=os.environ):
    ours = ",".join(f"{name}:NONE" for name in HW_DECODERS)
    user = env.get("GST_PLUGIN_FEATURE_RANK", "")
    if ours not in user:
        env["GST_PLUGIN_FEATURE_RANK"] = ours + ("," + user if user else "")


software_video_decoding()

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, APP_NAME, VERSION  # noqa: E402
from .backend import folder as fold  # noqa: E402
from .i18n import tr  # noqa: E402
from .settings import settings  # noqa: E402

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def start_folder() -> str:
    """« Ouvrir Argos sur » (Préférences → Général, demande d'un utilisateur) : dernier dossier (défaut), dossier
    Images ou dossier choisi ; disparu → Images."""
    choice = settings["startup"]
    if choice == "folder" and settings["startup_folder"] and os.path.isdir(settings["startup_folder"]):
        return settings["startup_folder"]
    if choice == "last" and settings["last_folder"] and os.path.isdir(settings["last_folder"]):
        return settings["last_folder"]
    return fold.pictures_dir()


class ArgosApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        GLib.set_application_name(APP_NAME)

    def do_startup(self):
        Adw.Application.do_startup(self)
        display = Gdk.Display.get_default()
        if display is not None:
            css = Gtk.CssProvider()
            css.load_from_path(os.path.join(DATA_DIR, "base.css"))
            Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            Gtk.IconTheme.get_for_display(display).add_search_path(os.path.join(DATA_DIR, "icons"))
            Gtk.Window.set_default_icon_name(APP_ID)
        from .ui.preferences import apply_theme
        apply_theme()
        from .backend import edit
        threading.Thread(target=edit.sweep_backups, daemon=True).start()
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (self.quit(), False)[1])
        for name, cb, accels in (("preferences", self._prefs, ["<Control>comma"]),
                                 ("about", self._about, []),
                                 ("quit", self._close_all, ["<Control>q"]),
                                 ("close", self._close_window, ["<Control>w"])):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda _a, _p, cb=cb: cb())
            self.add_action(a)
            self.set_accels_for_action(f"app.{name}", accels)

    def _window(self, *, activate=False):
        from .ui.window import MainWindow
        # Une fenêtre Annoter peut avoir le focus ou être la seule encore ouverte.
        for win in self.get_windows():
            if isinstance(win, MainWindow):
                return win
        win = MainWindow(self)
        from .ui.shortcuts import attach_help
        attach_help(win)
        if activate:
            win.open_folder(start_folder())
        return win

    def do_activate(self):
        self._window(activate=True).present()

    def do_open(self, files, n_files, hint):
        paths = [f.get_path() for f in files if f.get_path()]
        win = self._window()
        if paths:
            win.open_path(paths[0])
        else:
            win.open_folder(fold.pictures_dir())
        win.present()

    def _close_all(self):
        # Chaque fenêtre peut refuser la fermeture ou attendre la fin d'une écriture.
        # GTK quitte automatiquement après la fermeture de la dernière fenêtre.
        for win in list(self.get_windows()):
            win.close()

    def _close_window(self):
        win = self.get_active_window()
        if win is not None:
            win.close()

    def _prefs(self):
        from .ui.preferences import PreferencesWindow
        PreferencesWindow(self.get_active_window()).present()

    def _about(self):
        about = Adw.AboutWindow(transient_for=self.get_active_window(), application_name=APP_NAME,
                                application_icon=APP_ID, version=VERSION, developer_name="Tof",
                                license_type=Gtk.License.GPL_3_0,
                                comments=tr("Visionneuse de photos simple et rapide"),
                                website="https://github.com/ToFpon/Argos",
                                issue_url="https://github.com/ToFpon/Argos/issues")
        about.add_credit_section(tr("Remerciements"), ["Ponce De Leon https://forum.zorin.com/u/Ponce-De-Leon"])
        about.present()


def _process_name(name: str):
    """« argos » dans le Moniteur système, ps, killall, au lieu de « python3 » (lanceur `python3 -c …`) : le
    Moniteur système trouve aussi l'icône en comparant ce nom à l'Exec du .desktop (vu avec Calypso)."""
    try:
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        libc.prctl(15, ctypes.c_char_p(name.encode()[:15]), 0, 0, 0)     # 15 = PR_SET_NAME
    except (OSError, AttributeError):
        pass


def _give_memory_back():
    """Photo refermée : sa mémoire repart tout de suite au système. Sans ce réglage, la bibliothèque C garde pour elle
    les blocs de moins de 32 Mo (une photo de 8 Mpx) : un défilement rapide laissait des gigaoctets à Argos."""
    try:
        import ctypes
        ctypes.CDLL(None).mallopt(-3, 1024 * 1024)                       # -3 = M_MMAP_THRESHOLD
    except (OSError, AttributeError):
        pass


def main(argv=None) -> int:
    if "--version" in (argv or sys.argv[1:]):
        print(f"{APP_NAME} {VERSION}")
        return 0
    _process_name("argos-viewer")
    _give_memory_back()
    GLib.set_prgname(APP_ID)
    return ArgosApp().run(argv if argv is not None else sys.argv)
