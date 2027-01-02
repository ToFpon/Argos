"""Retouche simple par ImageMagick (repris des outils image d'Odysseus) : pivoter, recadrer, convertir.

Écriture sûre : résultat sous un nom caché dans le dossier de destination, mis sur disque (fsync), puis
`os.replace` (remplacer l'original) ou posé sous un nom libre (« photo (2).png ») — jamais d'écrasement non voulu.
JPEG : qualité gardée (`-quality` de l'original si ImageMagick la retrouve, sinon 92), profil ICC et EXIF gardés,
orientation EXIF remise à « normale » (`-auto-orient` avant toute chose : ce qu'on voit est ce qu'on enregistre).
"""

from __future__ import annotations

import contextlib
import os
import shutil
import struct
import subprocess
import tempfile
from typing import Optional

from ..i18n import tr

# Formats d'enregistrement proposés : extension → nom affiché
SAVE_FORMATS = {
    "jpg": "JPEG", "png": "PNG", "webp": "WebP", "tif": "TIFF", "bmp": "BMP", "gif": "GIF",
}


class EditError(Exception):
    pass


def magick_command() -> Optional[list[str]]:
    if shutil.which("magick"):
        return ["magick"]
    if shutil.which("convert"):
        return ["convert"]
    return None


@contextlib.contextmanager
def magick_paths(src: str, out: str):
    """(entrée, sortie) à donner à ImageMagick. Il lit « %d », « %o », « %x »… d'un chemin comme un GABARIT, à
    l'entrée comme à la sortie, et « %% » n'y échappe pas (« 50%off.jpg », dossier « Taux 5%o » : « no images
    defined », audit de novembre 2026, repris d'Odysseus) → avec un « % », il ne voit que des liens aux noms sûrs
    dans un dossier privé. `out` doit exister (fichier vide) : le lien écrit à travers."""
    if "%" not in src and "%" not in out:
        yield src, out
        return
    safe = tempfile.mkdtemp(prefix="argos-img-")
    try:
        im_src = os.path.join(safe, "in" + os.path.splitext(src)[1].lower())
        os.symlink(os.path.abspath(src), im_src)
        if not os.path.lexists(out):
            with open(out, "x"):
                pass
        im_out = os.path.join(safe, "out")
        os.symlink(os.path.abspath(out), im_out)
        yield im_src, im_out
        if os.path.isfile(im_out) and not os.path.islink(im_out):
            shutil.move(im_out, out)               # un codeur a recréé la sortie au lieu d'écrire à travers
    finally:
        shutil.rmtree(safe, ignore_errors=True)


def free_name(path: str) -> str:
    """« photo.png » s'il est libre, sinon « photo (2).png », « photo (3).png »…"""
    if not os.path.lexists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.lexists(f"{stem} ({n}){ext}"):
        n += 1
    return f"{stem} ({n}){ext}"


def _quality(src: str) -> str:
    try:
        with magick_paths(src, os.devnull) as (im_src, _out):
            out = subprocess.run(["identify", "-format", "%Q", im_src + "[0]"], capture_output=True, text=True,
                                 errors="replace", timeout=20)
        q = int(out.stdout.strip() or 0)
        if 1 <= q <= 100:
            return str(q)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return "92"


def several(path: str) -> bool:
    """L'image a-t-elle plusieurs pages ou images (TIFF numérisé, WebP / GIF / PNG animé) ? D'après l'en-tête."""
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    try:
        with open(path, "rb") as f:
            head = f.read(32)
            if head[:4] == b"RIFF" and head[8:16] == b"WEBPVP8X":
                return len(head) > 20 and bool(head[20] & 2)
            if head[:4] in (b"II*\0", b"MM\0*", b"II+\0", b"MM\0+"):
                end, big = "<" if head[:1] == b"I" else ">", b"+" in head[:4]
                (offset,) = struct.unpack_from(end + ("Q" if big else "I"), head, 8 if big else 4)
                f.seek(offset)
                (n,) = struct.unpack(end + ("Q" if big else "H"), f.read(8 if big else 2))
                f.seek(n * (20 if big else 12), os.SEEK_CUR)
                return any(f.read(8 if big else 4))              # adresse de la page suivante
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                f.seek(8)
                while len(chunk := f.read(8)) == 8 and chunk[4:] != b"IDAT":
                    if chunk[4:] == b"acTL":
                        return True
                    f.seek(struct.unpack(">I", chunk[:4])[0] + 4, os.SEEK_CUR)
                return False
        if head[:4] == b"GIF8":
            return not GdkPixbuf.PixbufAnimation.new_from_file(path).is_static_image()
    except (OSError, struct.error, OverflowError, ValueError, GLib.Error):
        pass
    return False


def several_text() -> str:
    # Traducteurs : précédé du nom de l'image et de « : »
    return tr("plusieurs pages ou images, seule la première serait gardée. L'original est laissé tel quel.")


def build_args(src: str, rotation: int = 0, crop: Optional[tuple[int, int, int, int]] = None,
               out_ext: str = "", quality: str = "", every: bool = False) -> list[str]:
    """Arguments d'ImageMagick (sans la commande ni la sortie). crop = (x, y, l, h) en pixels de l'image AFFICHÉE
    (après l'orientation EXIF et le quart de tour). every : toutes les pages d'un TIFF."""
    args = [os.path.abspath(src) + ("[0-99999]" if every else "[0]"), "-auto-orient"]
    if rotation % 4:
        args += ["-rotate", str(90 * (rotation % 4))]
    if crop is not None:
        x, y, w, h = crop
        args += ["-crop", f"{w}x{h}+{x}+{y}", "+repage"]
    ext = (out_ext or os.path.splitext(src)[1].lstrip(".")).lower()
    if ext in ("jpg", "jpeg", "webp"):
        args += ["-quality", quality or "92"]
    if ext in ("jpg", "jpeg", "bmp"):
        args += ["-background", "white", "-alpha", "remove", "-alpha", "off"]
    return args


def apply(src: str, dest: str, rotation: int = 0, crop=None, replace: bool = False,
          undo: Optional[Undo] = None, source_version: Optional[os.stat_result] = None) -> str:
    """Écrit le résultat dans `dest` (remplacé seulement si `replace`, sinon nom libre). Renvoie le chemin écrit."""
    cmd = magick_command()
    if cmd is None:
        raise EditError("ImageMagick")
    if replace and os.path.islink(dest):
        dest = os.path.realpath(dest)             # lien symbolique : c'est la photo visée qu'on remplace, le lien reste
    if undo is not None:
        source_version = undo.original
    if source_version is not None:
        _check_source(source_version, os.stat(src))
    expected = _destination(dest, replace, undo)
    folder = os.path.dirname(os.path.abspath(dest)) or "."
    ext = os.path.splitext(dest)[1].lstrip(".").lower()
    # TIFF numérisé : toutes les pages pivotées ; « [0] » ne gardait que la première, le reste perdu
    every = ext in ("tif", "tiff") and os.path.splitext(src)[1].lower() in (".tif", ".tiff") and crop is None
    if replace and not every and os.path.realpath(src) == os.path.realpath(dest) and several(src):
        raise EditError(f"{os.path.basename(src)} : {several_text()}")
    quality = _quality(src) if ext in ("jpg", "jpeg", "webp") and os.path.splitext(src)[1].lower() in (
        ".jpg", ".jpeg", ".webp") else ""
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".argos-", suffix="." + (ext or "png"))
    os.close(fd)
    try:
        with magick_paths(src, tmp) as (im_src, im_out):
            r = subprocess.run(cmd + build_args(im_src, rotation, crop, ext, quality, every)
                               + [f"{ext}:{im_out}" if ext else im_out],
                               capture_output=True, text=True, errors="replace", timeout=300)
        if r.returncode != 0 or os.path.getsize(tmp) == 0:
            raise EditError((r.stderr or "").strip().splitlines()[-1] if r.stderr.strip() else "ImageMagick")
        with open(tmp, "rb") as fh:
            os.fsync(fh.fileno())
            if undo is not None:
                undo.written = os.fstat(fh.fileno())
        if source_version is not None:
            _check_source(source_version, os.stat(src))
        target = _publish(tmp, dest, expected)
        dfd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
        return target
    except subprocess.TimeoutExpired as e:
        raise EditError(tr("ImageMagick a dépassé le délai de cinq minutes.")) from e
    except OSError as e:
        raise EditError(e.strerror or str(e)) from e
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# Annoter (repris d'Odysseus) : image dessinée écrite par GdkPixbuf. Extension → format de GdkPixbuf.
PIXBUF_FORMATS = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp", "bmp": "bmp", "tif": "tiff",
                  "tiff": "tiff"}


def pixbuf_writable(path: str) -> bool:
    """GdkPixbuf sait-il écrire ce format ? (WebP : seulement avec webp-pixbuf-loader)"""
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    fmt = PIXBUF_FORMATS.get(os.path.splitext(path)[1].lower().lstrip("."))
    return fmt is not None and any(f.get_name() == fmt and f.is_writable() for f in GdkPixbuf.Pixbuf.get_formats())


def gexiv2():
    """GExiv2 : 0.10, ou 0.16 depuis Ubuntu 26.10 (les mêmes fonctions). ValueError ou ImportError s'il n'est pas là."""
    import gi
    try:
        gi.require_version("GExiv2", "0.10")
    except ValueError:
        gi.require_version("GExiv2", "0.16")
    from gi.repository import GExiv2
    return GExiv2


def _copy_metadata(src: str, dest: str):
    """EXIF / XMP / IPTC de la photo d'origine (date, appareil, auteur) recopiés dans l'image annotée, orientation
    remise à « normale » (les pixels sont déjà tournés) et vignette EXIF retirée (elle montrerait la photo sans les
    annotations). Sans GExiv2 ou sur un format qu'il refuse : rien, l'image reste bonne."""
    try:
        GExiv2 = gexiv2()
        m = GExiv2.Metadata()
        m.open_path(src)
        m.set_orientation(GExiv2.Orientation.NORMAL)
        try:
            m.erase_exif_thumbnail()
        except Exception:  # noqa: BLE001
            pass
        m.save_file(dest)
    except Exception:  # noqa: BLE001 — métadonnées en plus, jamais une raison d'échouer
        pass


def surface_pixbuf(surface):
    """Surface cairo OPAQUE (ARGB32, fond déjà peint) → GdkPixbuf RGB sans alpha, par tranches d'octets (rapide même
    sur 24 Mpx). Gdk.pixbuf_get_from_surface est déprécié et garde l'alpha (un PNG deux fois trop lourd)."""
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    surface.flush()
    w, h, stride = surface.get_width(), surface.get_height(), surface.get_stride()
    data = bytes(surface.get_data())
    rows = bytearray(w * 3 * h)
    for y in range(h):                       # ARGB32 petit-boutiste = B, G, R, A ; opaque : prémultiplié = direct
        line = data[y * stride:y * stride + w * 4]
        out = y * w * 3
        rows[out:out + w * 3:3] = line[2::4]
        rows[out + 1:out + w * 3:3] = line[1::4]
        rows[out + 2:out + w * 3:3] = line[0::4]
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(rows)), GdkPixbuf.Colorspace.RGB, False, 8,
                                           w, h, w * 3)


def write_surface(surface, dest: str, replace: bool = False, meta_from: Optional[str] = None,
                  undo: Optional[Undo] = None) -> str:
    """Écrit une image cairo dans `dest` comme `apply` : nom caché dans le dossier, fsync, puis remplacement (lien
    symbolique : la photo visée) ou nom libre. PNG par cairo (transparence gardée), autres formats par GdkPixbuf
    (surface opaque attendue). `meta_from` : métadonnées reprises de cette photo. Renvoie le chemin écrit."""
    if replace and os.path.islink(dest):
        dest = os.path.realpath(dest)
    expected = _destination(dest, replace, undo)
    folder = os.path.dirname(os.path.abspath(dest)) or "."
    ext = os.path.splitext(dest)[1].lower().lstrip(".")
    fmt = PIXBUF_FORMATS.get(ext)
    if fmt is None or (fmt != "png" and not pixbuf_writable(dest)):
        raise EditError(ext or dest)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".argos-", suffix="." + ext)
    os.close(fd)
    try:
        if fmt == "png":
            surface.write_to_png(tmp)
        else:
            keys, values = [], []
            if fmt == "jpeg":
                keys, values = ["quality"], [_quality(meta_from) if meta_from and magick_command() else "92"]
            surface_pixbuf(surface).savev(tmp, fmt, keys, values)
        if os.path.getsize(tmp) == 0:
            raise EditError(dest)
        if meta_from:
            _copy_metadata(meta_from, tmp)
        with open(tmp, "rb") as fh:
            os.fsync(fh.fileno())
            if undo is not None:
                undo.written = os.fstat(fh.fileno())
        target = _publish(tmp, dest, expected)
        dfd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
        return target
    except OSError as e:
        raise EditError(e.strerror or str(e)) from e
    except Exception as e:  # GLib.Error de savev, cairo.Error
        if isinstance(e, EditError):
            raise
        raise EditError(getattr(e, "message", None) or str(e)) from e
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _destination(dest: str, replace: bool, undo: Optional[Undo]) -> Optional[os.stat_result]:
    """Version à remplacer avant le rendu, ou None pour chercher un nom libre."""
    if not replace:
        return None
    if undo is not None:
        return undo.original
    try:
        return os.lstat(dest)
    except FileNotFoundError:
        return None


def _publish(tmp: str, dest: str, expected: Optional[os.stat_result]) -> str:
    if expected is not None:
        current = os.lstat(dest)
        if not _unchanged(expected, current):
            raise EditError(tr("La photo a changé pendant l’enregistrement. Elle a été conservée."))
        os.chmod(tmp, current.st_mode & 0o7777)
        os.replace(tmp, dest)
        return dest
    target = _place_new(tmp, dest)
    os.chmod(target, 0o666 & ~_umask())
    return target


def _place_new(tmp: str, dest: str) -> str:
    """Pose `tmp` sous un nom libre : lien dur (échoue si le nom vient d'être pris : on prend le suivant), repli par
    renommage là où les liens durs n'existent pas (FAT, exFAT)."""
    for _ in range(50):
        target = free_name(dest)
        try:
            os.link(tmp, target)
            os.remove(tmp)
            return target
        except FileExistsError:
            continue
        except OSError:
            if os.path.lexists(target):
                continue
            os.rename(tmp, target)
            return target
    raise EditError(dest)


def _umask() -> int:
    m = os.umask(0)
    os.umask(m)
    return m


UNDO_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "argos", "undo")


def backup(path: str) -> str:
    """Copie de l'original avant de le remplacer (« Annuler » du toast) ; balayée au démarrage suivant."""
    os.makedirs(UNDO_DIR, mode=0o700, exist_ok=True)
    fd, copy = tempfile.mkstemp(dir=UNDO_DIR, suffix=os.path.splitext(path)[1])
    try:
        try:
            shutil.copy2(path, copy)
            os.fsync(fd)  # détecter aussi les erreurs différées avant de remplacer la photo
        finally:
            os.close(fd)
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(copy)
        raise
    return copy


def _unchanged(saved, current):
    return (saved is not None and os.path.samestat(saved, current)
            and saved.st_size == current.st_size and saved.st_mtime_ns == current.st_mtime_ns)


def _check_source(expected, current):
    if expected is not None and not _unchanged(expected, current):
        raise EditError(tr("La photo a changé depuis son affichage. Elle a été conservée."))


class Undo:
    """Associe la sauvegarde à la version écrite, relevée avant de publier le fichier temporaire."""

    def __init__(self, path: str, expected: Optional[os.stat_result] = None):
        self.original = os.stat(path)
        _check_source(expected, self.original)
        self.copy = backup(path)
        self.saved_copy = os.lstat(self.copy)
        self.written = None

    def restore(self, path: str):
        restore(self.copy, path, self)

    def check(self, path: str):
        if not _unchanged(self.written, os.lstat(path)):
            raise OSError(tr("La photo a changé depuis l’enregistrement. Elle a été conservée."))
        if not _unchanged(self.saved_copy, os.lstat(self.copy)):
            raise OSError(tr("La copie de sauvegarde a changé. La photo a été conservée."))


def restore(copy: str, path: str, undo: Optional[Undo] = None):
    """Remet l'original (copie cachée à côté, fsync, échange) puis efface la sauvegarde. Lien symbolique : la photo
    visée est remise, le lien reste."""
    path = os.path.realpath(path)
    if undo is not None:
        undo.check(path)
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".argos-", suffix=os.path.splitext(path)[1])
    os.close(fd)
    try:
        shutil.copy2(copy, tmp)
        with open(tmp, "rb") as fh:
            os.fsync(fh.fileno())
        if undo is not None:
            undo.check(path)  # la copie de l’original a pu prendre du temps
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    os.remove(copy)


def sweep_backups(max_age_s: float = 86400):
    import time
    try:
        for name in os.listdir(UNDO_DIR):
            p = os.path.join(UNDO_DIR, name)
            # Sous Linux, copy2 reprend le mtime de la photo, mais pas le ctime de son inode.
            if time.time() - os.lstat(p).st_ctime > max_age_s:
                os.remove(p)
    except OSError:
        pass
