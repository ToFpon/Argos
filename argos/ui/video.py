"""Lire une vidéo dans Gtk.Video sans rien laisser derrière elle. GTK 4.14 ne libère JAMAIS une vidéo donnée par `set_file` /
`set_filename` : chez Tof (30/12/2026), Argos tombait après quelques dizaines de vidéos (« gst_poll_read_control: assertion
'set != NULL' failed », plus aucun fichier à ouvrir, 1024 au plus). Trois défauts, contournés par des fonctions publiques :

1. `gtk_video_set_file` prend le flux deux fois (realize) et ne le rend qu'une → on lui donne le flux nous-mêmes ;
2. le lecteur lâché aussitôt après « pause » (ce que fait GTK en quittant la vidéo) ne s'arrête plus, avec tous ses fils et sa
   mémoire → fermé un peu plus tard (`CLOSE_MS`) ;
3. son contexte OpenGL n'est jamais rendu (`gst_context` de gtkgstsink.c, encore en 4.18) → pas d'OpenGL, l'image arrive par la
   mémoire ordinaire. Assez rapide (4K à 60 images / s sur 4 cœurs), sauf en 4K 10 bits : `gpu`, qui garde cette fuite-là."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

CLOSE_MS = 250


def play(video: Gtk.Video, path: str, gpu: bool = False) -> Gtk.MediaFile:
    stop(video)
    stream = Gtk.MediaFile.new()
    video.set_media_stream(stream)
    surface = video.get_native().get_surface() if video.get_realized() and not gpu else None
    if surface is not None:                  # le lecteur choisit OpenGL ou non en ouvrant le fichier
        stream.unrealize(surface)
    stream.set_filename(path)
    if surface is not None:
        stream.realize(surface)
    return stream


def stop(video: Gtk.Video):
    """Le son s'arrête tout de suite ; le lecteur se ferme quand il a eu le temps de s'arrêter."""
    stream = video.get_media_stream()
    if stream is None:
        return
    stream.pause()
    video.set_media_stream(None)

    def close():
        stream.clear()
        return False
    GLib.timeout_add(CLOSE_MS, close)
