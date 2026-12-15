#!/usr/bin/env python3
"""Preview every caption style on a real frame, side by side.

  preview.py [--bg VIDEO] [--t SECONDS] [--text "caption text"] [--styles a,b,...]
             [--position low|middle|high] [--size 1.0] [-o sheet.jpg]

Default background: a frame from the first video in references/ (the channel look).
"""
import argparse, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
import editor  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bg")
    ap.add_argument("--t", type=float)
    ap.add_argument("--text", default="Your brain is quietly deleting today.")
    ap.add_argument("--styles", default=",".join(editor.CAPTION_STYLES))
    ap.add_argument("--position", default="low")
    ap.add_argument("--size", type=float, default=1.0)
    ap.add_argument("-o", default=str(REPO / "build" / "caption-styles.jpg"))
    a = ap.parse_args()
    bg = Path(a.bg) if a.bg else next(f for f in sorted((REPO / "references").iterdir())
                                      if f.suffix.lower() in editor.VIDEO_EXT)
    t = a.t if a.t is not None else editor.probe(bg)["duration"] * 0.4
    W, H = editor.FORMATS["short"]
    ws = a.text.split()
    words = [{"w": w, "s": i * 0.1, "e": i * 0.1 + 0.1} for i, w in enumerate(ws)]
    words[-1]["e"] = 2.0
    timing = {"lines": [{"start": 0.0, "end": 2.0, "words": words}], "total": 2.0}
    tiles = []
    with tempfile.TemporaryDirectory() as td:
        for name in a.styles.split(","):
            cfg = {"format": "short", "captions": "words", "caption_style": name,
                   "caption_position": a.position, "caption_size": a.size}
            ass = Path(td) / f"{name}.ass"
            editor.write_ass(ass, timing, cfg, W, H)
            out = Path(td) / f"{name}.jpg"
            # show the caption fully faded in (0.9 s into the event)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(bg), "-vf",
                            f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                            f"setpts=PTS-STARTPTS+0.9/TB,ass=filename={ass}:fontsdir={REPO / 'fonts'},"
                            "scale=432:768", "-frames:v", "1", "-q:v", "3", str(out)], check=True)
            tiles.append((name, out))
        sheet = Image.new("RGB", (432 * len(tiles), 768 + 34), "black")
        dr = ImageDraw.Draw(sheet)
        for i, (name, img) in enumerate(tiles):
            sheet.paste(Image.open(img), (i * 432, 34))
            from PIL import ImageFont
            fnt = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", 20)
            dr.text((i * 432 + 12, 6), name, fill="white", font=fnt)
        Path(a.o).parent.mkdir(parents=True, exist_ok=True)
        sheet.save(a.o, quality=90)
    print(a.o)


if __name__ == "__main__":
    main()
