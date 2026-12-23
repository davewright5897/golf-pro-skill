#!/usr/bin/env python3
"""Make synthetic phone media for testing: a stick-figure golfer with known timings.

make_test_media.py OUTDIR      needs Pillow, pillow-heif and ffmpeg with libx265
Truth (real time): takeaway 1.00s, top 1.84s, impact 2.10s, finish 2.70s
"""
import math
import os
import random
import struct
import subprocess
import sys
import wave

from PIL import Image, ImageDraw

W, H = 540, 960                   # upright picture
START, TOP, IMPACT, FIN = 1.00, 1.84, 2.10, 2.70
DUR = 4.0


def ease(x):
    return 0.5 - 0.5 * math.cos(math.pi * min(1, max(0, x)))


def angle(t):
    """Arm/club angle in degrees: 0 = ball, + = backswing, - = through swing."""
    if t < START:
        return 0
    if t < TOP:
        return 200 * ease((t - START) / (TOP - START))
    if t < IMPACT:
        x = (t - TOP) / (IMPACT - TOP)
        return 200 * (1 - x ** 1.8)
    if t < FIN:
        x = (t - IMPACT) / (FIN - IMPACT)
        return -210 * (1 - (1 - x) ** 2)
    return -210


def draw(t, swinging=True, seed=0):
    im = Image.new("RGB", (W, H), (120, 170, 210))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 700, W, H], fill=(70, 130, 60))
    d.rectangle([20, 20, 120, 60], fill=(220, 30, 30))       # red marker: top-left when upright
    a = angle(t) if swinging else 0
    cx, cy = 270, 430
    d.ellipse([240, 330, 300, 395], fill=(230, 190, 160))
    d.line([(270, 395), (270, 600)], fill=(30, 30, 80), width=46)
    d.line([(262, 600), (225, 780)], fill=(40, 40, 40), width=24)
    d.line([(278, 600), (320, 780)], fill=(40, 40, 40), width=24)
    r = math.radians(90 + a)
    hx, hy = cx + 150 * math.cos(r), cy + 150 * math.sin(r)
    r2 = math.radians(90 + a * 1.25)
    ex, ey = hx + 200 * math.cos(r2), hy + 200 * math.sin(r2)
    d.line([(cx, cy), (hx, hy)], fill=(230, 190, 160), width=20)
    d.line([(hx, hy), (ex, ey)], fill=(230, 230, 230), width=8)
    d.ellipse([ex - 14, ey - 14, ex + 14, ey + 14], fill=(20, 20, 20))
    if t < IMPACT or not swinging:
        d.ellipse([262, 785, 278, 801], fill=(255, 255, 255))
    d.text((400, 30), "%.3f" % t, fill=(0, 0, 0))
    return im


_BG = None


def busy(t, on):
    """Handheld look: textured background, camera shake, sensor noise, someone walking behind."""
    global _BG
    if _BG is None:
        rnd = random.Random(7)
        tex = Image.new("RGB", (W // 6, H // 6))
        tex.putdata([(rnd.randrange(60, 170), rnd.randrange(90, 180), rnd.randrange(60, 170)) for _ in range(tex.width * tex.height)])
        _BG = tex.resize((W, H), Image.BICUBIC)
    im = Image.blend(draw(t, on), _BG, 0.25)
    d = ImageDraw.Draw(im)
    x = int(60 + 60 * t)
    d.rectangle([x, 560, x + 28, 690], fill=(150, 60, 60))
    im = Image.blend(im, Image.effect_noise((W, H), 40).convert("RGB"), 0.06)
    s = random.Random(int(t * 1000))
    dx, dy = 2 * math.sin(t * 5) + s.uniform(-0.7, 0.7), 2 * math.cos(t * 4) + s.uniform(-0.7, 0.7)
    return im.transform((W, H), Image.AFFINE, (1, 0, dx, 0, 1, dy), Image.BILINEAR)


def audio(path, dur, impacts, stretch=1.0, chatter=()):
    sr, rnd = 44100, random.Random(1)
    n = int(sr * dur)
    s = [rnd.gauss(0, 60) for _ in range(n)]
    for t, amp in [(i, 24000) for i in impacts] + list(chatter):
        k0 = int(t * sr)
        for k in range(int(sr * 0.03 * stretch)):
            if k0 + k < n:
                s[k0 + k] += amp * math.exp(-k / (sr * 0.004 * stretch)) * math.sin(2 * math.pi * 3200 / stretch * k / sr)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", int(max(-32767, min(32767, x)))) for x in s))


def encode(out, fps, dur, tfun, enc, wav=None, rotate=True, filters="", painter=draw):
    """Pipe upright frames, store them sideways + rotation flag, exactly as a phone does."""
    tmp = out + ".tmp.mov"
    vf = ("transpose=2" if rotate else "null") + filters
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
           "-r", str(fps), "-i", "-"] + (["-i", wav] if wav else []) + ["-vf", vf] + enc
    cmd += (["-c:a", "aac", "-shortest"] if wav else []) + [tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for k in range(int(dur * fps)):
        t, on = tfun(k / fps)
        p.stdin.write(painter(t, on).tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit("encode failed: " + out)
    if rotate:
        subprocess.check_call(["ffmpeg", "-v", "error", "-y", "-display_rotation", "-90", "-i", tmp,
                               "-c", "copy", "-tag:v", "hvc1" if "libx265" in enc else "avc1", out])
        os.remove(tmp)
    else:
        os.replace(tmp, out)


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    j = lambda n: os.path.join(out, n)
    hevc = ["-c:v", "libx265", "-preset", "ultrafast", "-crf", "26", "-x265-params", "log-level=error", "-pix_fmt", "yuv420p"]
    avc = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-pix_fmt", "yuv420p"]
    hlg = ["-c:v", "libx265", "-preset", "ultrafast", "-crf", "26", "-pix_fmt", "yuv420p10le",
           "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc", "-x265-params",
           "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc"]
    # neighbour's shot at 0.6s, before our swing
    audio(j("a.wav"), DUR, [IMPACT], chatter=[(0.6, 15000)])
    encode(j("IMG_4821.MOV"), 240, DUR, lambda t: (t, True), hevc, j("a.wav"))
    encode(j("my swing (no sound).mp4"), 30, DUR, lambda t: (t, True), avc)
    # 240 fps played back 8x slower at 30 fps, as Photos exports it
    audio(j("b.wav"), 1.8 * 8, [(IMPACT - 0.8) * 8], stretch=8)
    encode(j("baked slowmo.mp4"), 30, 1.8 * 8, lambda t: (0.8 + t / 8, True), avc, j("b.wav"))
    encode(j("static.mov"), 30, 3, lambda t: (t, False), avc, rotate=False)
    encode(j("handheld busy.MOV"), 60, DUR, lambda t: (t, True), hevc, j("a.wav"), painter=busy)
    encode(j("handheld busy silent.mov"), 60, DUR, lambda t: (t, True), hevc, painter=busy)
    # practice swing at 2.1s, real one at 6.1s, HDR
    audio(j("c.wav"), 8.0, [4 + IMPACT])
    encode(j("two swings HDR.mov"), 60, 8.0, lambda t: (t % 4, True), hlg, j("c.wav"),
           filters=",zscale=pin=bt709:tin=bt709:min=bt709:rin=full:p=bt2020:t=arib-std-b67:m=bt2020nc:r=tv,format=yuv420p10le")
    for f in "abc":
        os.remove(j(f + ".wav"))

    import pillow_heif
    pillow_heif.register_heif_opener()
    im = draw(0.0)
    ex = Image.Exif()
    ex[0x0110] = "Test Phone"
    ex.get_ifd(0x8825)[1] = "N"                               # GPS block, must not survive
    ex.get_ifd(0x8825)[2] = (32.0, 59.0, 0.0)
    im.save(j("IMG_0001.HEIC"), quality=85, exif=ex)
    im.save(j("mislabelled.jpg"), format="HEIF", quality=85)
    ex[0x0112] = 6                                            # sideways JPG with a rotate flag
    im.transpose(Image.ROTATE_90).save(j("sideways.jpg"), exif=ex)
    im.convert("RGBA").save(j("shot.png"))
    print("made: " + ", ".join(sorted(os.listdir(out))))


if __name__ == "__main__":
    main()
