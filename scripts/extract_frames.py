#!/usr/bin/env python3
"""
extract_frames.py - pull the key still frames out of a raw phone golf-swing video.

Takes any clip straight off a phone (.mov/.mp4/.m4v, HEVC or H.264, HDR or SDR,
30 to 240 fps, any orientation, any filename) and writes:

  OUTDIR/frames/01_address_t1.234s.jpg ...   about 11 key frames
  OUTDIR/contact_sheet.jpg                   all frames in one labelled grid
  OUTDIR/report.json                         timings, confidence, warnings

How the swing is found (best signal first):
  1. audio + motion : a sharp click that lines up with a burst of movement
  2. motion only    : the biggest burst of movement in the clip
  3. fallback       : evenly spaced frames across the clip

Phase names are ESTIMATES made from timing. Look at the frames before trusting
a label, and re-sample with --impact or --from/--to when one is off.

Usage:
  extract_frames.py VIDEO [OUTDIR]
  extract_frames.py VIDEO --info               # print clip facts only
  extract_frames.py VIDEO --swing 2            # second swing in a multi-swing clip
  extract_frames.py VIDEO --impact 3.42        # you know when impact is
  extract_frames.py VIDEO --from 3.3 --to 3.6 --count 12   # dense look at a window
  extract_frames.py VIDEO --even --count 12    # skip detection

Needs Python 3.8+ and one video reader. It uses the first it finds:
  1. ffmpeg with ffprobe        best: sound, HDR, every phone format
  2. ffmpeg on its own, or pip install imageio-ffmpeg
                                same results; no system install or admin rights
  3. OpenCV (cv2) with NumPy    picture only, so impact is found from movement alone
Pillow is optional (labels on the sheet).

The sweep-then-dense-window idea is adapted from bjornj12/golf-coach
(MIT, (c) 2026 Bjorn Jonsson); the implementation here is new.
"""
import argparse
import array
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction

ANALYSIS_W = 64          # width of the tiny grey frames used for motion
AUDIO_SR = 16000
FFMPEG = "ffmpeg"         # replaced by pick_engine() when only a bundled copy exists
HDR_TRANSFERS = {"arib-std-b67": "HLG", "smpte2084": "PQ"}


def die(msg, code=1):
    print("extract_frames.py: " + msg, file=sys.stderr)
    sys.exit(code)


def run(cmd, binary=False):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    err = p.stderr.decode("utf-8", "replace")
    return p.returncode, (p.stdout if binary else p.stdout.decode("utf-8", "replace")), err


def ratio(s):
    try:
        return float(Fraction(s))
    except (ValueError, ZeroDivisionError, TypeError):
        return 0.0


# --------------------------------------------------------------------------- probe

def probe(path):
    rc, out, err = run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                        "-of", "json", path])
    if rc != 0:
        die("ffprobe cannot read this file. It may be a partial upload or not a video.\n" + err.strip())
    data = json.loads(out)
    vids = [s for s in data.get("streams", []) if s.get("codec_type") == "video"
            and not (s.get("disposition") or {}).get("attached_pic")]
    if not vids:
        die("no video stream in this file")
    v = vids[0]
    rot = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rot = int(round(float(sd["rotation"])))
    if not rot and (v.get("tags") or {}).get("rotate"):
        rot = -int(v["tags"]["rotate"])
    w, h = int(v["width"]), int(v["height"])
    dw, dh = (h, w) if abs(rot) % 180 == 90 else (w, h)
    dur = float(v.get("duration") or data.get("format", {}).get("duration") or 0)
    avg, r = ratio(v.get("avg_frame_rate")), ratio(v.get("r_frame_rate"))
    fps = avg or r
    if fps > 1000 or fps <= 0:
        fps = r if 0 < r <= 1000 else 30.0
    # Newer iPhones carry a second spatial-audio track ffmpeg cannot decode.
    audio = None
    idx = -1
    for s in data["streams"]:
        if s.get("codec_type") == "audio":
            idx += 1
            if audio is None and s.get("codec_name") not in (None, "unknown", "apac"):
                audio = idx
    tags = {}
    tags.update(data.get("format", {}).get("tags") or {})
    return {
        "file": os.path.basename(path), "codec": v.get("codec_name"),
        "stored_size": [w, h], "rotation_deg": rot, "display_size": [dw, dh],
        "orientation": "vertical" if dh > dw else "horizontal",
        "fps": round(fps, 2), "duration_s": round(dur, 3),
        "hdr": HDR_TRANSFERS.get(v.get("color_transfer")),
        "audio_stream": audio, "has_audio": audio is not None,
        "recorded_at": tags.get("com.apple.quicktime.creationdate") or tags.get("creation_time"),
        "device": tags.get("com.apple.quicktime.model"),
    }


def probe_ffmpeg_only(path):
    """Same facts as probe(), read from ffmpeg's own banner when ffprobe is missing."""
    _, _, err = run([FFMPEG, "-hide_banner", "-nostdin", "-i", path])
    vid = None
    for m in re.finditer(r"Stream #\d+:\d+[^\n]*?: Video: ([^\n]+)((?:\n\s{4,}(?!Stream)[^\n]*)*)", err):
        if "attached pic" not in m.group(1):
            vid = m
            break
    size = vid and re.search(r"[ ,](\d{2,5})x(\d{2,5})", vid.group(1))
    if not size:
        die("ffmpeg cannot read this file. It may be a partial upload or not a video.\n" + err.strip()[-400:])
    line, extra = vid.group(1), vid.group(2)
    m = re.search(r"rotation of (-?[\d.]+) degrees", extra)
    rot = int(round(float(m.group(1)))) if m else 0
    w, h = int(size.group(1)), int(size.group(2))
    dw, dh = (h, w) if abs(rot) % 180 == 90 else (w, h)
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    dur = int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)) if d else 0.0
    f = re.search(r"([\d.]+)(k?) fps", line) or re.search(r"([\d.]+)(k?) tbr", line)
    fps = float(f.group(1)) * (1000 if f.group(2) else 1) if f else 30.0
    if not 0 < fps <= 1000:
        fps = 30.0
    audio = None
    for i, a in enumerate(re.findall(r"Stream #\d+:\d+[^\n]*?: Audio: (\w+)", err)):
        if a not in ("none", "unknown", "apac"):
            audio = i
            break
    tag = lambda k: (re.search(r"^\s*%s\s*: (.+)$" % re.escape(k), err, re.M) or [None, None])[1]
    return {
        "file": os.path.basename(path), "codec": line.split()[0].strip(","),
        "stored_size": [w, h], "rotation_deg": rot, "display_size": [dw, dh],
        "orientation": "vertical" if dh > dw else "horizontal",
        "fps": round(fps, 2), "duration_s": round(dur, 3),
        "hdr": next((v for k, v in HDR_TRANSFERS.items() if k in line), None),
        "audio_stream": audio, "has_audio": audio is not None,
        "recorded_at": tag("com.apple.quicktime.creationdate") or tag("creation_time"),
        "device": tag("com.apple.quicktime.model"),
    }


# --------------------------------------------------------------------------- OpenCV fallback

def cv_frames(path):
    """Yield (time, capture) for each frame. Call capture.retrieve() only when the picture is needed."""
    import cv2
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        die("OpenCV cannot read this file. It may be a partial upload, or a format this OpenCV build lacks.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n, last = 0, -1.0
    while cap.grab():
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
        if t <= last or (n and t == 0):                       # some builds do not report time
            t = last + 1.0 / fps if last >= 0 else 0.0
        yield t, cap
        last, n = t, n + 1
    cap.release()


def probe_cv(path):
    import cv2
    cap = cv2.VideoCapture(path)
    ok, frame = cap.read() if cap.isOpened() else (False, None)
    if not ok:
        die("OpenCV cannot read this file. It may be a partial upload, or a format this OpenCV build lacks.")
    dh, dw = frame.shape[:2]                                  # already turned upright by OpenCV 4.5+
    fps = cap.get(cv2.CAP_PROP_FPS)
    fps = fps if 0 < fps <= 1000 else 30.0
    count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    code = int(cap.get(cv2.CAP_PROP_FOURCC))
    rot = int(cap.get(cv2.CAP_PROP_ORIENTATION_META)) if hasattr(cv2, "CAP_PROP_ORIENTATION_META") else 0
    cap.release()
    return {
        "file": os.path.basename(path), "codec": "".join(chr(code >> 8 * i & 255) for i in range(4)).strip("\0 ") or "unknown",
        "stored_size": [dw, dh], "rotation_deg": rot, "display_size": [dw, dh],
        "orientation": "vertical" if dh > dw else "horizontal",
        "fps": round(fps, 2), "duration_s": round(max(count, 1) / fps, 3), "hdr": None,
        "audio_stream": None, "has_audio": None, "recorded_at": None, "device": None,
    }


def motion_curve_cv(path, info):
    import cv2
    import numpy as np
    dw, dh = info["display_size"]
    ah = max(16, int(round(ANALYSIS_W * dh / dw / 2)) * 2)
    rate = min(info["fps"], 60.0)
    if info["duration_s"] * rate > 9000:
        rate = max(8.0, 9000 / info["duration_s"])
    prev, curve, luma, k = None, [], [], 0
    for t, cap in cv_frames(path):
        if t + 0.5 / info["fps"] < k / rate:
            continue
        ok, img = cap.retrieve()
        if not ok:
            continue
        g = cv2.cvtColor(cv2.resize(img, (ANALYSIS_W, ah), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.int16)
        d = np.abs(g - prev) if prev is not None else np.zeros_like(g)
        v, prev = float(d[d > 10].sum()) / g.size, g
        while k / rate <= t + 0.5 / info["fps"]:              # variable frame rate: hold through gaps
            curve.append(v)
            luma.append(float(g.mean()))
            v, k = 0.0, k + 1
    if len(curve) < 3:
        die("could not decode enough video frames")
    curve[0] = curve[1]
    return rate, curve, sum(luma) / len(luma)


def grab_all_cv(path, info, jobs, side):
    """One pass through the clip, saving each wanted frame. Seeking is unreliable in phone video."""
    import cv2
    dw, dh = info["display_size"]
    k = min(1.0, side / max(dw, dh))
    size = (max(2, int(dw * k)), max(2, int(dh * k)))

    def save(img, dest):
        ok, buf = cv2.imencode(".jpg", cv2.resize(img, size, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 93])
        if ok:
            with open(dest, "wb") as f:
                f.write(buf.tobytes())

    todo, img = sorted(jobs), None
    for t, cap in cv_frames(path):
        if not todo:
            break
        near_end = t > info["duration_s"] - 0.3
        if t + 0.5 / info["fps"] < todo[0][0] and not near_end:
            continue
        ok, got = cap.retrieve()
        img = got if ok else img
        while todo and img is not None and t + 0.5 / info["fps"] >= todo[0][0]:
            save(img, todo.pop(0)[1])
    for _, dest in todo:                                      # asked for a moment past the last frame
        if img is not None:
            save(img, dest)


def pick_engine(want):
    """Which video reader to use: 'ffmpeg', 'ffmpeg-only' or 'opencv'."""
    global FFMPEG
    if want in (None, "ffmpeg"):
        if shutil.which("ffmpeg"):
            return "ffmpeg" if shutil.which("ffprobe") else "ffmpeg-only"
    if want in (None, "ffmpeg", "imageio"):
        try:
            import imageio_ffmpeg
            FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
            return "ffmpeg-only"
        except Exception:                                     # noqa: BLE001 - not installed, or no binary for this system
            pass
    if want in (None, "opencv"):
        try:
            import cv2  # noqa: F401
            import numpy  # noqa: F401
            return "opencv"
        except ImportError:
            pass
    die("no way to read video here. Any one of these fixes it:\n"
        "  - install ffmpeg (macOS: brew install ffmpeg; Debian/Ubuntu: sudo apt-get install ffmpeg; Windows: winget install ffmpeg)\n"
        "  - python3 -m pip install imageio-ffmpeg\n"
        "  - python3 -m pip install opencv-python-headless numpy\n"
        "Or skip the script: ask the golfer for still pictures (references/no-shell.md).")


# --------------------------------------------------------------------------- signals

def motion_curve(path, info):
    """Amount of movement between frames, sampled evenly. ffmpeg auto-rotates."""
    if info["reader"] == "opencv":
        return motion_curve_cv(path, info)
    dw, dh = info["display_size"]
    aw = ANALYSIS_W
    ah = max(16, int(round(aw * dh / dw / 2)) * 2)
    rate = min(info["fps"], 60.0)
    if info["duration_s"] * rate > 9000:           # very long clip: sample more coarsely
        rate = max(8.0, 9000 / info["duration_s"])
    cmd = [FFMPEG, "-v", "error", "-nostdin", "-i", path, "-map", "0:v:0", "-an",
           "-vf", "fps=%.4f:start_time=0,scale=%d:%d:flags=area,format=gray" % (rate, aw, ah),
           "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    size = aw * ah
    prev, curve, luma = None, [], []
    while True:
        buf = p.stdout.read(size)
        if len(buf) < size:
            break
        luma.append(sum(buf) / size)
        if prev is None:
            curve.append(0.0)
        else:
            # Small differences are sensor noise; ignore them.
            curve.append(sum(d for d in (abs(a - b) for a, b in zip(buf, prev)) if d > 10) / size)
        prev = buf
    err = p.stderr.read().decode("utf-8", "replace")
    p.wait()
    if len(curve) < 3:
        die("could not decode enough video frames.\n" + err.strip()[:600])
    curve[0] = curve[1]
    return rate, curve, sum(luma) / len(luma)


def smooth(x, n):
    if n <= 1:
        return list(x)
    half, out = n // 2, []
    for i in range(len(x)):
        seg = x[max(0, i - half):i + half + 1]
        out.append(sum(seg) / len(seg))
    return out


def audio_clicks(path, info):
    """Sharp onsets in the sound: [(time, strength)], strongest first."""
    if info["audio_stream"] is None:
        return []
    rc, raw, _ = run([FFMPEG, "-v", "error", "-nostdin", "-i", path,
                      "-map", "0:a:%d" % info["audio_stream"], "-vn",
                      "-af", "highpass=f=900,aresample=%d:async=1:first_pts=0" % AUDIO_SR,
                      "-ac", "1", "-f", "s16le", "-"], binary=True)
    if rc != 0 or len(raw) < AUDIO_SR // 5:
        return []
    pcm = array.array("h")
    pcm.frombytes(raw[:len(raw) // 2 * 2])
    if sys.byteorder == "big":
        pcm.byteswap()
    hop = AUDIO_SR // 200                                     # 5 ms
    env = [math.sqrt(sum(s * s for s in pcm[i:i + hop]) / hop)
           for i in range(0, len(pcm) - hop, hop)]
    if not env or max(env) < 40:
        return []
    floor = sorted(env)[len(env) // 2] + 8
    hits = []
    for i in range(3, len(env) - 1):
        before = env[max(0, i - 24):i - 1]
        local = sum(before) / len(before) + floor
        s = env[i] / local
        if s >= 4 and env[i] == max(env[max(0, i - 20):i + 21]):
            hits.append((i * hop / AUDIO_SR, s))
    hits.sort(key=lambda h: -h[1])
    return hits[:40]


# --------------------------------------------------------------------------- swing finder

def motion_peaks(m, rate, gap_s):
    order = sorted(range(len(m)), key=lambda i: -m[i])
    top, picked = m[order[0]], []
    for i in order:
        if m[i] < 0.35 * top or len(picked) >= 24:
            break
        if all(abs(i - j) > gap_s * rate for j in picked):
            picked.append(i)
    return picked


def find_swings(m, rate, clicks, dur, high):
    """Candidate impacts, best first: how much moves, whether it looks like a swing, whether it clicks."""
    srt = sorted(m)
    base, peak = srt[len(srt) // 4], srt[-1]
    if peak < 0.25 or peak < base * 2.5 + 0.1:
        return []                                             # nothing really moves
    span = peak - base
    cands = []
    for i in motion_peaks(m, rate, 0.3):
        t = i / rate
        mo = (m[i] - base) / span
        best = None
        for ct, cs in clicks:
            if abs(ct - t) <= 0.30:
                sc = min(cs, 40) / 40 * (1 - abs(ct - t) / 0.6)
                if best is None or sc > best[1]:
                    best = (ct, sc)
        when = best[0] if best else t
        ph = find_phases(m, rate, when, dur, high)
        fit = ph["fit"] if ph and ph["plausible"] else 0.0
        look = 0.5 * mo + fit
        cands.append({"impact": when, "look": look, "score": look + (0.6 + best[1] if best else 0.0),
                      "method": "audio+motion" if best else "motion", "phases": ph})
    cands.sort(key=lambda c: -c["score"])
    kept = []
    for c in cands:                                           # one entry per swing
        ph = c["phases"]
        reach = max(1.2, 1.5 * (ph["impact"] - ph["start"])) if ph and ph["plausible"] else 1.2
        if c["look"] >= 0.45 * cands[0]["look"] and all(abs(c["impact"] - k["impact"]) > max(reach, k["reach"]) for k in kept):
            kept.append(dict(c, reach=reach))
    return kept


def find_phases(m, rate, impact, dur, high):
    """Find the quiet spot at the top that best splits a backswing burst from a downswing burst.

    Every possible top before impact is scored at its own time scale, so the same
    code handles real-time clips and slow-mo that was stretched on export.
    """
    n = len(m)
    base = sorted(m)[n // 10]
    cum = [0.0]
    for v in m:
        cum.append(cum[-1] + max(0.0, v - base))

    def mean(a, b):                                           # times in seconds
        i, j = max(0, int(round(a * rate))), min(n, int(round(b * rate)) + 1)
        return (cum[j] - cum[i]) / (j - i) if j > i else 0.0

    amp = max(m[max(0, int((impact - 0.12) * rate)):int((impact + 0.12) * rate) + 2] or [0]) - base
    if amp <= 0:
        return None
    live = [0]
    for v in m:
        live.append(live[-1] + (v - base > 0.06 * amp))

    def busy(a, b):                                           # share of the time something moves
        i, j = max(0, int(round(a * rate))), min(n, int(round(b * rate)) + 1)
        return (live[j] - live[i]) / (j - i) if j > i else 0.0

    best = None
    k0 = max(0, int((impact - (0.6 if high else 4.0)) * rate))
    for k in range(k0, int((impact - 0.15) * rate) + 1):
        t = k / rate
        ds = impact - t
        hump = min(mean(t - 2.2 * ds, t - 0.5 * ds), mean(t + 0.3 * ds, impact))
        if hump < 0.05 * amp:
            continue
        valley = mean(t - 0.08 * ds, t + 0.08 * ds)
        before = mean(t - 5.0 * ds, t - 3.9 * ds) if t - 3.9 * ds > 0 else 0.0
        sc = (hump - valley - 0.7 * min(before, hump)) / hump
        sc *= min(busy(t - 2.2 * ds, t - 0.5 * ds), busy(t + 0.3 * ds, impact)) ** 2
        sc -= 0.10 * abs(math.log(ds / 0.27, 2))              # mild preference for normal speed
        if 0.45 < ds < 0.85:                                  # too slow for real time, too fast for slow-mo
            sc -= 0.25
        if best is None or sc > best[0]:
            best = (sc, t)
    if best is None:
        return None
    sc, top = best
    ds = impact - top
    # back through the backswing until it goes quiet and stays quiet
    ti = int(round(top * rate))
    lo = max(0, int((top - 6 * ds) * rate))
    back_peak = max(m[lo:ti + 1]) - base
    quiet, hold = base + 0.12 * back_peak, max(2, int(0.45 * ds * rate))
    i = max(0, int((top - 0.5 * ds) * rate))
    while i > lo and not all(v <= quiet for v in m[max(0, i - hold):i + 1]):
        i -= 1
    start = i / rate
    # forward to the held finish
    i, lim = int((impact + 0.8 * ds) * rate), min(n - 1, int((impact + 5 * ds) * rate))
    qf = base + 0.12 * amp
    while i < lim and not all(v <= qf for v in m[i:min(n, i + hold)]):
        i += 1
    bs = top - start
    return {"start": start, "top": top, "impact": impact, "finish": min(i / rate, dur),
            "fit": round(sc, 2), "plausible": sc >= 0.30 and 0.9 <= bs / ds <= 7.0}


def key_times(ph, fps, dur, scale):
    s, t, i, f = ph["start"], ph["top"], ph["impact"], ph["finish"]
    bs, ds = t - s, i - t
    step = max(1.0 / fps, min(0.012 * scale, ds * 0.08))
    f = max(f, i + 1.2 * ds)
    pts = [("address", s - 0.35 * ds), ("takeaway", s + 0.30 * bs), ("halfway-back", s + 0.60 * bs),
           ("top", t), ("transition", t + 0.35 * ds), ("delivery", t + 0.78 * ds),
           ("pre-impact", i - step), ("impact", i), ("post-impact", i + step),
           ("follow-through", i + 0.45 * ds), ("finish", f)]
    last = max(0.0, dur - 1.5 / fps)
    return [(n, min(max(0.0, x), last)) for n, x in pts]


# --------------------------------------------------------------------------- output

def video_filters(info, side):
    dw, dh = info["display_size"]
    k = min(1.0, side / max(dw, dh))
    size = "scale=%d:%d" % (max(2, int(dw * k) // 2 * 2), max(2, int(dh * k) // 2 * 2))
    plain = size + ",format=yuvj420p"
    if info["hdr"]:
        tm = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0,"
              "zscale=t=bt709:m=bt709:r=tv,format=yuv420p," + plain)
        return [tm, plain]                                    # second one if zscale is missing
    return [plain]


def grab(path, info, t, dest, filters):
    err = ""
    for vf in list(filters):
        for tt in (t, max(0.0, t - 2.0 / info["fps"]), max(0.0, t - 0.15)):   # step back at the tail
            rc, _, err = run([FFMPEG, "-v", "error", "-nostdin", "-y", "-ss", "%.4f" % tt, "-i", path,
                              "-map", "0:v:0", "-frames:v", "1", "-vf", vf, "-q:v", "2", dest])
            if rc == 0 and os.path.exists(dest) and os.path.getsize(dest) > 0:
                if filters[0] != vf:
                    filters.remove(filters[0])
                    info["tonemapped"] = False
                return True
    print("  frame at %.3fs failed: %s" % (t, err.strip()[:200]), file=sys.stderr)
    return False


def contact_sheet(files, labels, dest, cols):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return sheet_ffmpeg(files, dest, cols) if shutil.which(FFMPEG) or os.path.isfile(FFMPEG) else sheet_cv(files, dest, cols)
    ims = [Image.open(f).convert("RGB") for f in files]
    w, h = ims[0].size
    tw = 360 if h >= w else 480
    th = int(round(tw * h / w))
    bar, pad = 34, 6
    rows = math.ceil(len(ims) / cols)
    sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + bar + pad) + pad), (18, 18, 18))
    try:
        font = ImageFont.load_default(20)
    except TypeError:
        font = ImageFont.load_default()
    d = ImageDraw.Draw(sheet)
    for k, (im, lab) in enumerate(zip(ims, labels)):
        x, y = pad + (k % cols) * (tw + pad), pad + (k // cols) * (th + bar + pad)
        d.text((x + 6, y + 5), lab, fill=(255, 255, 255), font=font)
        sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y + bar))
    sheet.save(dest, quality=88)
    return "labelled"


def sheet_cv(files, dest, cols):
    try:
        import cv2
        import numpy as np
    except ImportError:
        return "failed (install Pillow)"
    ims = [cv2.imdecode(np.fromfile(f, dtype=np.uint8), cv2.IMREAD_COLOR) for f in files]
    h, w = ims[0].shape[:2]
    tw = 360 if h >= w else 480
    th = int(round(tw * h / w))
    ims = [cv2.copyMakeBorder(cv2.resize(i, (tw, th), interpolation=cv2.INTER_AREA), 3, 3, 3, 3, cv2.BORDER_CONSTANT) for i in ims]
    ims += [np.zeros_like(ims[0])] * (-len(ims) % cols)
    cv2.imencode(".jpg", cv2.vconcat([cv2.hconcat(ims[k:k + cols]) for k in range(0, len(ims), cols)]))[1].tofile(dest)
    return "unlabelled (install Pillow for labels); order is left to right, top to bottom"


def sheet_ffmpeg(files, dest, cols):
    rows = math.ceil(len(files) / cols)
    with tempfile.TemporaryDirectory() as td:
        for k, f in enumerate(files):
            shutil.copy(f, os.path.join(td, "%03d.jpg" % (k + 1)))
        rc, _, err = run([FFMPEG, "-v", "error", "-nostdin", "-y", "-framerate", "1", "-i",
                          os.path.join(td, "%03d.jpg"), "-vf",
                          "scale=360:-2,tile=%dx%d:padding=6:margin=6" % (cols, rows),
                          "-frames:v", "1", "-q:v", "3", dest])
    if rc != 0:
        print("  contact sheet failed: " + err.strip()[:200], file=sys.stderr)
        return "failed"
    return "unlabelled (install Pillow for labels); order is left to right, top to bottom"


def even_times(a, b, n):
    if n == 1:
        return [(a + b) / 2]
    return [a + (b - a) * k / (n - 1) for k in range(n)]


# --------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("outdir", nargs="?")
    ap.add_argument("--info", action="store_true", help="print clip facts and stop")
    ap.add_argument("--swing", type=int, metavar="N", help="use the Nth detected swing, in time order")
    ap.add_argument("--impact", type=float, metavar="SEC", help="impact time, if you know it")
    ap.add_argument("--from", dest="t0", type=float, metavar="SEC")
    ap.add_argument("--to", dest="t1", type=float, metavar="SEC")
    ap.add_argument("--even", action="store_true", help="evenly spaced frames, no detection")
    ap.add_argument("--count", type=int, default=10, help="frames for --even, --from/--to and fallback")
    ap.add_argument("--size", type=int, default=1280, help="longest side of each frame in pixels")
    ap.add_argument("--cols", type=int, default=4, help="contact sheet columns")
    ap.add_argument("--reader", choices=("ffmpeg", "imageio", "opencv"), help="force one video reader")
    a = ap.parse_args()

    if not os.path.isfile(a.video):
        die("no such file: " + a.video)
    if (a.t0 is None) != (a.t1 is None):
        die("--from and --to go together")
    if a.count < 1 or a.count > 60:
        die("--count must be 1 to 60")
    engine = pick_engine(a.reader)
    info = {"ffmpeg": probe, "ffmpeg-only": probe_ffmpeg_only, "opencv": probe_cv}[engine](a.video)
    info["reader"] = engine
    dur, fps = info["duration_s"], info["fps"]
    high = fps >= 100
    info["slow_mo"] = ("high-frame-rate capture (%d fps, real-time timestamps)" % round(fps)) if high else "no"
    if a.info:
        print(json.dumps(info, indent=2))
        return

    out = a.outdir or tempfile.mkdtemp(prefix="swing-")
    fdir = os.path.join(out, "frames")
    os.makedirs(fdir, exist_ok=True)
    for old in os.listdir(fdir):                              # only clear our own earlier output
        if old[:2].isdigit() and "_t" in old and old.endswith("s.jpg"):
            os.remove(os.path.join(fdir, old))

    warn, swings, ph, method, conf = [], [], None, "", ""
    bright = None
    if a.t0 is not None:
        t0, t1 = max(0.0, a.t0), min(a.t1, max(0.0, dur - 1.0 / fps))
        if t1 <= t0:
            die("--from/--to window is outside the clip (duration %.2fs)" % dur)
        pts = [("window", t) for t in even_times(t0, t1, a.count)]
        method, conf = "manual window", "n/a"
    elif a.even:
        pts = [("even", t) for t in even_times(0.02 * dur, 0.97 * dur, a.count)]
        method, conf = "evenly spaced (requested)", "n/a"
    else:
        rate, raw, bright = motion_curve(a.video, info)
        # drop one-frame glitches: scene cuts and duplicated frames
        for k in range(1, len(raw) - 1):
            nb = max(raw[k - 1], raw[k + 1])
            if raw[k] > 5 * nb + 0.3 or raw[k] < 0.02 * min(raw[k - 1], raw[k + 1]):
                raw[k] = (raw[k - 1] + raw[k + 1]) / 2
        m = smooth(raw, max(1, int(round(rate * 0.05))) | 1)
        clicks = audio_clicks(a.video, info)
        if a.impact is not None:
            if not 0 <= a.impact <= dur:
                die("--impact is outside the clip (duration %.2fs)" % dur)
            swings = [{"impact": a.impact, "score": 1.0, "method": "manual impact"}]
        else:
            swings = find_swings(m, rate, clicks, dur, high)
        chosen = swings[0] if swings else None
        ordered = sorted(swings, key=lambda c: c["impact"])
        if a.swing is not None:
            if not 1 <= a.swing <= len(ordered):
                die("--swing %d asked for, but %d swing(s) were detected" % (a.swing, len(ordered)))
            chosen = ordered[a.swing - 1]
        if chosen:
            ph = find_phases(m, rate, chosen["impact"], dur, high)
            method = chosen["method"]
            if ph and not ph["plausible"]:
                if a.impact is None and chosen["method"] == "motion":
                    ph = None
                else:                                         # trust impact, use a typical tempo
                    i = chosen["impact"]
                    ph = {"start": max(0.0, i - 1.10), "top": max(0.0, i - 0.28), "impact": i,
                          "finish": min(dur, i + 0.9), "plausible": False}
                    warn.append("Top of swing was not clear; frames before impact use a typical tempo.")
        if ph:
            ds = ph["impact"] - ph["top"]
            stretched = (not high) and ph["plausible"] and ds > 0.55
            if stretched:
                info["slow_mo"] = "likely slow-mo baked into the export (downswing lasts %.2fs on screen)" % ds
            pts = key_times(ph, fps, dur, max(1.0, ds / 0.27))
            conf = {"audio+motion": "high", "manual impact": "high"}.get(method, "medium")
            if not ph["plausible"] or (method == "motion" and ph.get("fit", 0) < 0.45):
                conf = "low"
            if ph["start"] < 0.10:
                warn.append("The clip starts at or after the takeaway; address may be missing.")
            if ph["impact"] + 0.8 * ds > dur:
                warn.append("The clip ends soon after impact; the finish may be missing.")
            if len(ordered) > 1:
                warn.append("%d possible swings or bursts of movement at %s s. Used %.2f s; pick another with --swing N."
                            % (len(ordered), ", ".join("%.2f" % c["impact"] for c in ordered), chosen["impact"]))
        else:
            method, conf = "evenly spaced (no swing detected)", "low"
            pts = [("even", t) for t in even_times(0.02 * dur, 0.97 * dur, a.count)]
            warn.append("No clear swing found; these are evenly spaced frames. Find the swing by eye, then re-run with --impact or --from/--to.")
        srt = sorted(m)
        if srt[len(srt) // 4] > 0.10 * srt[-1] and "baked" not in info["slow_mo"]:
            warn.append("The whole picture moves (handheld or panning camera, or a busy background); timing is less reliable.")
            conf = {"high": "medium", "medium": "low"}.get(conf, conf)
        if bright < 45:
            warn.append("The clip is very dark; club and hands may not be readable.")
    if not high and info["slow_mo"] == "no":
        warn.append("%d fps clip: the club will blur near impact. Do not judge clubface from it; ask for 240 fps slow-mo." % round(fps))
    if min(info["display_size"]) < 480:
        warn.append("Low resolution (%dx%d); it may have been compressed when it was sent." % tuple(info["display_size"]))

    if engine == "opencv":
        warn.append("Read with OpenCV: no sound, so impact comes from movement only, and HDR clips may look washed out. Check the impact frame by eye.")
    filters = video_filters(info, a.size)
    files, labels, rows = [], [], []
    dests = [os.path.join(fdir, "%02d_%s_t%.3fs.jpg" % (k, name, t)) for k, (name, t) in enumerate(pts, 1)]
    if engine == "opencv":
        grab_all_cv(a.video, info, [(t, d) for (_, t), d in zip(pts, dests)], a.size)
    for k, ((name, t), dest) in enumerate(zip(pts, dests), 1):
        if os.path.exists(dest) if engine == "opencv" else grab(a.video, info, t, dest, filters):
            files.append(dest)
            labels.append("%d %s  %.2fs" % (k, name, t))
            rows.append({"n": k, "phase_estimate": name, "t": round(t, 3), "file": dest})
    if not files:
        die("no frames could be decoded")
    sheet = os.path.join(out, "contact_sheet.jpg")
    kind = contact_sheet(files, labels, sheet, min(a.cols, len(files)))

    timing = None
    if ph and ph["plausible"]:
        bs, ds = ph["top"] - ph["start"], ph["impact"] - ph["top"]
        timing = {"takeaway_start_s": round(ph["start"], 3), "top_s": round(ph["top"], 3),
                  "impact_s": round(ph["impact"], 3), "tempo_ratio_estimate": round(bs / ds, 1),
                  "note": "estimates from movement and sound, not measurements"}
    rep = {"clip": info, "detection": {"method": method, "confidence": conf,
           "impact_candidates_s": sorted(round(c["impact"], 3) for c in swings)},
           "timing": timing, "warnings": warn, "contact_sheet": sheet, "contact_sheet_type": kind,
           "frames": rows}
    if bright is not None:
        rep["clip"]["mean_brightness_0_255"] = round(bright)
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=2)

    print("clip: %s %dx%d %s, %.1f fps, %.2fs, rotation %d%s" % (
        info["codec"], info["display_size"][0], info["display_size"][1], info["orientation"],
        fps, dur, info["rotation_deg"], (", HDR " + info["hdr"]) if info["hdr"] else ""))
    print("slow-mo: " + info["slow_mo"])
    print("detection: %s, confidence %s" % (method, conf))
    if timing:
        print("estimates: takeaway %.2fs, top %.2fs, impact %.3fs, tempo about %.1f:1" % (
            ph["start"], ph["top"], ph["impact"], timing["tempo_ratio_estimate"]))
    for w in warn:
        print("warning: " + w)
    print("%d frames -> %s" % (len(files), fdir))
    print("contact sheet (%s) -> %s" % (kind, sheet))


if __name__ == "__main__":
    main()
