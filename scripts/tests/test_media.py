#!/usr/bin/env python3
"""Make synthetic phone clips and photos, run both media scripts, check the results.

test_media.py [WORKDIR]     needs Pillow, pillow-heif, ffmpeg with libx265
"""
import glob
import json
import os
import subprocess
import sys
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
S = os.path.dirname(HERE)
work = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="golf-media-test-")
subprocess.check_call([sys.executable, os.path.join(HERE, "make_test_media.py"), work])
fails = 0


def check(name, ok, note=""):
    global fails
    fails += not ok
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, ("  [%s]" % note) if note else ""))


def frames(clip, *args):
    out = os.path.join(work, "out", clip)
    p = subprocess.run([sys.executable, os.path.join(S, "extract_frames.py"), os.path.join(work, clip), out, *args],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode:
        print(p.stdout.decode())
        return None, out
    with open(os.path.join(out, "report.json")) as f:
        return json.load(f), out


def red(path):                                                # the marker is top-left only when upright
    r, g, b = Image.open(path).convert("RGB").resize((540, 960)).getpixel((50, 40))
    return r > 150 and g < 80 and b < 80


# clip, method, impact, tolerance, takeaway/top (or None)
CASES = [("IMG_4821.MOV", "audio+motion", 2.10, 0.01, (1.00, 1.84)),
         ("my swing (no sound).mp4", "motion", 2.10, 0.06, (1.00, 1.84)),
         ("baked slowmo.mp4", "audio+motion", 10.4, 0.05, (1.60, 8.32)),
         ("two swings HDR.mov", "audio+motion", 6.10, 0.02, (5.00, 5.84)),
         ("handheld busy.MOV", "audio+motion", 2.10, 0.02, None)]
for clip, method, imp, tol, ph in CASES:
    r, out = frames(clip)
    if not r:
        check(clip, False, "crashed")
        continue
    hit = next(f for f in r["frames"] if f["phase_estimate"] == "impact")
    n = len(glob.glob(os.path.join(out, "frames", "*.jpg")))
    check(clip + ": impact", r["detection"]["method"] == method and abs(hit["t"] - imp) <= tol,
          "%s, found %.3fs, true %.3fs, confidence %s" % (r["detection"]["method"], hit["t"], imp, r["detection"]["confidence"]))
    if ph:
        t = r["timing"]
        k = 8 if "baked" in clip else 1
        check(clip + ": takeaway and top", bool(t) and abs(t["takeaway_start_s"] - ph[0]) <= 0.06 * k and abs(t["top_s"] - ph[1]) <= 0.06 * k,
              t and "takeaway %.2fs (true %.2f), top %.2fs (true %.2f)" % (t["takeaway_start_s"], ph[0], t["top_s"], ph[1]))
    check(clip + ": upright, 8-12 frames, sheet", red(hit["file"]) and 8 <= n <= 12 and os.path.exists(os.path.join(out, "contact_sheet.jpg")), "%d frames" % n)
    if clip.startswith("IMG"):
        check("240 fps slow-mo recognised", "high-frame-rate" in r["clip"]["slow_mo"] and r["clip"]["codec"] == "hevc")
    if "baked" in clip:
        check("baked slow-mo recognised", "baked" in r["clip"]["slow_mo"])
r, _ = frames("static.mov")
check("no swing: even spacing, low confidence", bool(r) and "evenly" in r["detection"]["method"] and r["detection"]["confidence"] == "low")
r, _ = frames("handheld busy silent.mov")
check("shaky silent clip is not reported as confident", bool(r) and r["detection"]["confidence"] == "low", r and r["detection"]["method"])
r, _ = frames("two swings HDR.mov", "--swing", "1")
check("--swing 1 picks the practice swing", bool(r) and abs(r["frames"][7]["t"] - 2.1) < 0.06)
r, _ = frames("IMG_4821.MOV", "--from", "2.05", "--to", "2.15", "--count", "12")
check("dense window", bool(r) and len(r["frames"]) == 12)

# The fallback readers, for places without a full ffmpeg install
for reader, module in (("imageio", "imageio_ffmpeg"), ("opencv", "cv2")):
    try:
        __import__(module)
    except ImportError:
        print("SKIP  %s reader: %s not installed" % (reader, module))
        continue
    for clip, method, imp, tol, ph in CASES[:4]:
        r, out = frames(clip, "--reader", reader)
        if not r:
            check("%s, %s" % (reader, clip), False, "crashed")
            continue
        hit = next((f for f in r["frames"] if f["phase_estimate"] == "impact"), None)
        n = len(glob.glob(os.path.join(out, "frames", "*.jpg")))
        slack = tol if reader == "imageio" else (0.35 if "baked" in clip else 0.06)     # OpenCV has no sound to go by
        if reader == "opencv" and "two swings" in clip and hit:
            imp = min((2.10, 6.10), key=lambda v: abs(v - hit["t"]))                    # nor can it tell which one hit a ball
        check("%s reader, %s" % (reader, clip), bool(hit) and abs(hit["t"] - imp) <= slack and red(hit["file"]) and n == 11
              and os.path.exists(os.path.join(out, "contact_sheet.jpg")) and r["clip"]["display_size"] == [540, 960],
              hit and "%s, found %.3fs, true %.3fs, confidence %s" % (r["detection"]["method"], hit["t"], imp, r["detection"]["confidence"]))

for m in (None, "libheif", "imagemagick"):
    out = tempfile.mkdtemp(prefix="photos-", dir=work)
    src = [os.path.join(work, f) for f in (["IMG_0001.HEIC", "mislabelled.jpg", "sideways.jpg", "shot.png"] if m is None else ["IMG_0001.HEIC"])]
    p = subprocess.run([sys.executable, os.path.join(S, "heic_to_jpg.py"), *src, "-o", out] + (["--method", m] if m else []),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    got = glob.glob(out + "/*.jpg")
    ims = [Image.open(g) for g in got]
    if m and p.returncode:
        print("SKIP  photo decoder %s not usable here" % m)
        continue
    check("photos via %s: upright JPG, no EXIF or GPS" % (m or "default"),
          len(got) == len(src) and all(red(g) for g in got) and all(i.size == (540, 960) and not len(i.getexif()) for i in ims), "%d files" % len(got))
print("\n%s" % ("all checks passed" if not fails else "%d FAILED" % fails))
sys.exit(1 if fails else 0)
