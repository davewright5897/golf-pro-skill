#!/usr/bin/env python3
"""
heic_to_jpg.py - turn phone photos (HEIC/HEIF, JPG, PNG, WebP) into upright JPGs.

  heic_to_jpg.py PHOTO [PHOTO ...] [-o OUTDIR] [--size 2048]
  heic_to_jpg.py FOLDER -o OUTDIR

Looks at the file's contents, not its extension (phones and chat apps mislabel
them). Applies the rotation, shrinks to --size, and drops metadata, so GPS
location does not travel with the picture. Originals are never changed.

Uses the first of these that works:
  1. Pillow + pillow-heif   pip install pillow pillow-heif
  2. sips                   built in on macOS
  3. heif-dec/heif-convert  apt-get install libheif-examples libheif-plugin-libde265
  4. ImageMagick with HEIC support
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile

EXTS = (".heic", ".heif", ".jpg", ".jpeg", ".png", ".webp", ".avif")
HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1", b"avif"}


def kind(path):
    with open(path, "rb") as f:
        h = f.read(16)
    if h[4:8] == b"ftyp" and h[8:12] in HEIF_BRANDS:
        return "heif"
    if h[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if h[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if h[:4] == b"RIFF" and h[8:12] == b"WEBP":
        return "webp"
    if h[4:8] == b"ftyp":
        return "video"
    return "unknown"


def finish(im, dest, size):
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):                        # flatten onto white
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    icc = im.info.get("icc_profile")
    im = im.convert("RGB")
    im.thumbnail((size, size), Image.LANCZOS)
    clean = Image.new("RGB", im.size)
    clean.paste(im)
    clean.save(dest, "JPEG", quality=92, **({"icc_profile": icc} if icc else {}))


def via_pillow(src, dest, size, k):
    from PIL import Image
    if k == "heif":
        import pillow_heif
        pillow_heif.register_heif_opener()
    with Image.open(src) as im:
        finish(im, dest, size)


def cmd(args):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip()[:200] or "exit %d" % p.returncode)


def need(*names):
    for n in names:
        if shutil.which(n):
            return n
    raise RuntimeError("/".join(names) + " not installed")


def strip_only(src, dest, size):
    """After an external decoder: resize and strip with whatever is around."""
    try:
        with __import__("PIL.Image", fromlist=["Image"]).open(src) as im:
            finish(im, dest, size)
        return
    except ImportError:
        pass
    if shutil.which("ffmpeg"):                                # re-encoding drops EXIF and GPS
        cmd(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", src, "-map_metadata", "-1", "-vf",
             "scale='min(%d,iw)':'min(%d,ih)':force_original_aspect_ratio=decrease" % (size, size),
             "-frames:v", "1", "-q:v", "2", dest])
        return
    raise RuntimeError("cannot remove metadata without Pillow or ffmpeg")


def via_sips(src, dest, size, k):
    need("sips")
    with tempfile.TemporaryDirectory() as td:
        t = os.path.join(td, "a.jpg")
        cmd(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "92", src, "--out", t])
        strip_only(t, dest, size)


def via_libheif(src, dest, size, k):
    if k != "heif":
        raise RuntimeError("only for HEIC")
    exe = need("heif-dec", "heif-convert")
    with tempfile.TemporaryDirectory() as td:
        cmd([exe, "-q", "95", src, os.path.join(td, "a.jpg")])
        got = sorted(glob.glob(os.path.join(td, "a*.jpg")))   # bursts write a-1.jpg, a-2.jpg
        if not got:
            raise RuntimeError("no output")
        strip_only(got[0], dest, size)


def via_magick(src, dest, size, k):
    exe = need("magick", "convert")
    cmd([exe, src + "[0]", "-auto-orient", "-resize", "%dx%d>" % (size, size),
         "-background", "white", "-flatten", "-strip", "-quality", "92", dest])


METHODS = [("pillow", via_pillow), ("sips", via_sips), ("libheif", via_libheif), ("imagemagick", via_magick)]


def convert(src, dest, size, only=None):
    k = kind(src)
    if k == "video":
        return None, "this is a video (maybe a Live Photo's movie half); use extract_frames.py"
    errs = []
    for name, fn in METHODS:
        if only and name != only:
            continue
        try:
            fn(src, dest, size, k)
            if os.path.getsize(dest) > 0:
                return name, k
        except ImportError as e:
            errs.append("%s: %s" % (name, e))
        except Exception as e:                                # noqa: BLE001 - try the next one
            errs.append("%s: %s" % (name, str(e)[:160]))
        if os.path.exists(dest):
            os.remove(dest)
    return None, "; ".join(errs)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("-o", "--outdir", help="default: a new temp folder")
    ap.add_argument("--size", type=int, default=2048, help="longest side in pixels")
    ap.add_argument("--method", choices=[m[0] for m in METHODS], help="force one decoder")
    a = ap.parse_args()
    files = []
    for p in a.inputs:
        if os.path.isdir(p):
            files += [os.path.join(p, f) for f in sorted(os.listdir(p)) if f.lower().endswith(EXTS)]
        else:
            files.append(p)
    if not files:
        sys.exit("heic_to_jpg.py: no photos found")
    out = a.outdir or tempfile.mkdtemp(prefix="photos-")
    os.makedirs(out, exist_ok=True)
    used, bad = set(), 0
    for src in files:
        if not os.path.isfile(src):
            print("FAILED %s: no such file" % src, file=sys.stderr)
            bad += 1
            continue
        stem = os.path.splitext(os.path.basename(src))[0]
        name, n = stem, 2
        while name in used or os.path.exists(os.path.join(out, name + ".jpg")):   # never overwrite
            name, n = "%s_%d" % (stem, n), n + 1
        used.add(name)
        dest = os.path.join(out, name + ".jpg")
        how, note = convert(src, dest, a.size, a.method)
        if how:
            print("%s -> %s (%s via %s)" % (src, dest, note, how))
        else:
            print("FAILED %s: %s" % (src, note), file=sys.stderr)
            bad += 1
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
