#!/usr/bin/env python3
"""YouTube thumbnail (1280x720) in the channel style: a moody frame + an elegant serif title.

  thumbnail.py <video-or-image> --title "Your brain at night" [--sub "a quiet experiment"]
               [--t 12.5 | --times 5,40,90] [--align left|center|right] [--size 1.0]
               [-o out.jpg]

With --times, makes one thumbnail per time (pick the best). Text sits on a soft dark
gradient so it reads on a small phone screen. Keep titles to 2–5 words.
"""
import argparse, subprocess, sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO = Path(__file__).resolve().parents[4]
FONT = REPO / "fonts" / "CormorantGaramond-Medium.ttf"
FONT_IT = REPO / "fonts" / "CormorantGaramond-MediumItalic.ttf"
W, H = 1280, 720
CREAM = (234, 219, 200)


def frame(src, t):
    src = Path(src)
    if src.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
        im = Image.open(src).convert("RGB")
    else:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(src), "-vf",
                              f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                              "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                             capture_output=True).stdout
        if not raw:
            sys.exit(f"could not read a frame at {t}s from {src}")
        import io
        im = Image.open(io.BytesIO(raw)).convert("RGB")
    # cover-crop to 16:9
    r = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


def wrap(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + [cur] if cur else lines


def make(src, t, title, sub, align, size, out):
    im = frame(src, t)
    # soft gradient on the text side
    grad = Image.new("L", (W, H))
    gd = ImageDraw.Draw(grad)
    for x in range(W):
        f = {"left": 1 - x / W, "right": x / W, "center": 0.55}[align]
        gd.line([(x, 0), (x, H)], fill=int(255 * min(1, max(0, f * 1.25)) * 0.75))
    dark = Image.new("RGB", (W, H), (8, 10, 9))
    im = Image.composite(dark, im, grad)
    d = ImageDraw.Draw(im)
    fs = int(118 * size)
    font = ImageFont.truetype(str(FONT), fs)
    max_w = W * (0.48 if align != "center" else 0.8)
    lines = wrap(d, title, font, max_w)
    while len(lines) > 3 and fs > 60:
        fs -= 8
        font = ImageFont.truetype(str(FONT), fs)
        lines = wrap(d, title, font, max_w)
    lh = int(fs * 1.02)
    sfont = ImageFont.truetype(str(FONT_IT), int(fs * 0.42))
    block_h = lh * len(lines) + (int(fs * 0.7) if sub else 0)
    y = (H - block_h) // 2
    pad = 80
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)

    def xpos(text, f):
        w = d.textlength(text, font=f)
        return {"left": pad, "right": W - pad - w, "center": (W - w) / 2}[align]

    for i, ln in enumerate(lines):
        sd.text((xpos(ln, font) + 3, y + i * lh + 4), ln, font=font, fill=(0, 0, 0, 200))
    im.paste(Image.alpha_composite(im.convert("RGBA"), shadow.filter(ImageFilter.GaussianBlur(6))))
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        d.text((xpos(ln, font), y + i * lh), ln, font=font, fill=CREAM)
    if sub:
        sy = y + lh * len(lines) + int(fs * 0.18)
        d.text((xpos(sub, sfont), sy), sub, font=sfont, fill=(205, 190, 170))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, quality=92)
    print(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("--title", required=True)
    ap.add_argument("--sub")
    ap.add_argument("--t", type=float, default=None)
    ap.add_argument("--times")
    ap.add_argument("--align", default="left", choices=["left", "center", "right"])
    ap.add_argument("--size", type=float, default=1.0)
    ap.add_argument("-o")
    a = ap.parse_args()
    times = [float(x) for x in a.times.split(",")] if a.times else [a.t if a.t is not None else 1.0]
    base = Path(a.o) if a.o else Path(a.src).with_name(Path(a.src).stem + "_thumb.jpg")
    for k, t in enumerate(times):
        out = base if len(times) == 1 else base.with_name(f"{base.stem}_{k + 1}{base.suffix}")
        make(a.src, t, a.title, a.sub, a.align, a.size, out)


if __name__ == "__main__":
    main()
