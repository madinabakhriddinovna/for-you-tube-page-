#!/usr/bin/env python3
"""Colour grading for the channel: make any clip look like the reference videos.

  grade.py match  <clip> [-o out.mp4] [--refs DIR] [--strength 0.8] [--finish]
      Auto colour-match: measures the clip and the reference videos in Lab colour
      space and builds a 3D LUT (.cube) that moves the clip's colour, brightness
      and contrast toward the references. --finish adds the channel's vignette
      and grain from style.yaml.
  grade.py apply  <clip> [-o out.mp4]
      Apply the fixed channel grade from style.yaml (the editor uses the same one).
  grade.py sheet  <clip> <graded> [--refs DIR]
      Before / after / reference still sheet + numbers, to judge a grade.
  grade.py lut    <clip> [--refs DIR] [--strength 0.8] -o look.cube
      Only write the LUT (e.g. to use in CapCut, Premiere, DaVinci).
"""
import argparse, json, subprocess, sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[4]
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mts"}
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def run(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"failed: {' '.join(map(str, cmd))}\n{r.stderr[-1500:]}")
    return r.stdout


def duration(p):
    return float(json.loads(run(["ffprobe", "-v", "error", "-print_format", "json",
                                 "-show_format", p]))["format"]["duration"])


def frames(src, n=8, size=160):
    """n frames spread over a video (or the image itself) as float RGB 0..1."""
    src = Path(src)
    if src.suffix.lower() in IMG_EXT:
        return [np.asarray(Image.open(src).convert("RGB").resize((size, size * 16 // 9)), np.float32) / 255]
    d, out = duration(src), []
    for k in range(n):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{d * (k + .5) / n:.2f}", "-i", str(src),
                              "-vf", f"scale={size}:{size * 16 // 9}:force_original_aspect_ratio=increase,"
                              f"crop={size}:{size * 16 // 9}", "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if raw:
            out.append(np.frombuffer(raw, np.uint8).reshape(size * 16 // 9, size, 3).astype(np.float32) / 255)
    return out


# ---- sRGB <-> CIELAB (D65), vectorised
def _lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _gam(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
WHITE = np.array([0.95047, 1.0, 1.08883])


def rgb2lab(rgb):
    xyz = _lin(rgb) @ M.T / WHITE
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab2rgb(lab):
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f > 0.2069, f ** 3, (f - 16 / 116) / 7.787) * WHITE
    return _gam(xyz @ np.linalg.inv(M).T)


def stats(imgs):
    lab = np.concatenate([rgb2lab(i).reshape(-1, 3) for i in imgs])
    return lab.mean(0), lab.std(0) + 1e-6


def ref_files(d):
    d = Path(d)
    fs = sorted(f for f in d.iterdir() if f.suffix.lower() in VIDEO_EXT | IMG_EXT
                and not f.stem.endswith(("-frames", "_sheet")))
    if not fs:
        sys.exit(f"no reference videos/images in {d}")
    return fs


def usable(im):
    """skip black title/end cards and near-empty frames"""
    return im.mean() > 0.04 and im.std() > 0.03


def ref_stats(d):
    """Lab mean/std of the reference videos, cached until the references change."""
    files = ref_files(d)
    key = [[f.name, f.stat().st_size, int(f.stat().st_mtime)] for f in files]
    cache = REPO / "build" / "ref_stats.json"
    if cache.exists():
        c = json.loads(cache.read_text())
        if c.get("dir") == str(Path(d).resolve()) and c.get("key") == key:
            return np.array(c["mean"]), np.array(c["std"])
    imgs = [im for f in files for im in frames(f, 10) if usable(im)]
    m, s = stats(imgs)
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps({"dir": str(Path(d).resolve()), "key": key,
                                 "mean": m.tolist(), "std": s.tolist()}))
    return m, s


def build_lut(src_stats, ref, strength, size=33):
    """Reinhard colour transfer in Lab, baked into a size^3 LUT."""
    (ms, ss), (mr, sr) = src_stats, ref
    ratio = np.clip(sr / ss, 0.6, 2.0)  # never stretch/crush wildly
    g = np.linspace(0, 1, size, dtype=np.float32)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")  # .cube order: red changes fastest
    rgb = np.stack([r, gg, b], -1).reshape(-1, 3)
    lab = rgb2lab(rgb)
    moved = (lab - ms) * ratio + mr
    out = lab + (moved - lab) * strength
    out[:, 0] = np.clip(out[:, 0], 0, 100)
    return np.clip(lab2rgb(out), 0, 1)


def write_cube(lut, path, size=33):
    with open(path, "w") as f:
        f.write(f'TITLE "channel match"\nLUT_3D_SIZE {size}\n')
        for r, g, b in lut:
            f.write(f"{r:.5f} {g:.5f} {b:.5f}\n")


def finish_filter():
    try:
        import yaml
        g = (yaml.safe_load((REPO / "style.yaml").read_text()) or {}).get("grade", {})
    except Exception:
        g = {}
    f = []
    if g.get("vignette"):
        f.append("vignette=PI/5")
    if g.get("grain"):
        f.append(f"noise=alls={int(g['grain'])}:allf=t")
    return f


def _style_grade():
    import yaml
    return (yaml.safe_load((REPO / "style.yaml").read_text()) or {}).get("grade", {})


def channel_filter():
    sys.path.insert(0, str(REPO))
    import editor
    return editor.grade_filter({"grade": _style_grade()})


def render(clip, vf, out):
    has_audio = "audio" in run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
                                "-of", "csv=p=0", clip])
    run(["ffmpeg", "-y", "-v", "error", "-i", clip, "-vf", vf + ",format=yuv420p",
         "-c:v", "libx264", "-preset", "medium", "-crf", "17",
         *(["-c:a", "copy"] if has_audio else ["-an"]), "-movflags", "+faststart", out])


def default_out(clip, tag):
    c = Path(clip)
    return str(c.with_name(f"{c.stem}_{tag}.mp4"))


# ---- commands
def cmd_lut(a, write_to=None):
    src = stats(frames(a.clip, 10))
    ref = ref_stats(a.refs)
    path = write_to or a.o
    write_cube(build_lut(src, ref, a.strength), path)
    return path


def cmd_match(a):
    out = a.o or default_out(a.clip, "graded")
    cube = str(Path(out).with_suffix(".cube"))
    cmd_lut(a, cube)
    vf = [f"lut3d=file='{cube}':interp=tetrahedral"] + (finish_filter() if a.finish else [])
    render(a.clip, ",".join(vf), out)
    print(f"graded: {out}\nLUT:    {cube}")
    sheet(a.clip, out, a.refs)


def cmd_apply(a):
    out = a.o or default_out(a.clip, "channel")
    render(a.clip, channel_filter() or "null", out)
    print(f"graded: {out}")
    sheet(a.clip, out, a.refs)


def describe(imgs):
    lab = np.concatenate([rgb2lab(i).reshape(-1, 3) for i in imgs])
    L, A, B = lab[:, 0], lab[:, 1], lab[:, 2]
    return {"brightness": L.mean(), "contrast": np.percentile(L, 95) - np.percentile(L, 5),
            "colourfulness": np.hypot(A, B).mean(), "warm(+)/cool(-)": B.mean(),
            "magenta(+)/green(-)": A.mean()}


def sheet(clip, graded, refs):
    before, after = frames(clip, 4, 240), frames(graded, 4, 240)
    rall = [im for f in ref_files(refs) for im in frames(f, 6, 120) if usable(im)]
    rf = [next((im for im in frames(f, 3, 240)[1:] if usable(im)), None) for f in ref_files(refs)[:4]]
    rf = [im for im in rf if im is not None]
    d = {"reference": describe(rall), "before": describe(before), "after": describe(after)}
    print(f"\n{'':22s}{'reference':>10s}{'before':>9s}{'after':>9s}")
    for k in d["reference"]:
        print(f"{k:22s}{d['reference'][k]:10.1f}{d['before'][k]:9.1f}{d['after'][k]:9.1f}")
    rows = [("BEFORE", before), ("AFTER", after), ("REFERENCE", rf)]
    w, h = 240, 426
    cols = max(len(r[1]) for r in rows)
    img = Image.new("RGB", (cols * w, len(rows) * (h + 24)), "black")
    from PIL import ImageDraw
    dr = ImageDraw.Draw(img)
    for ri, (label, ims) in enumerate(rows):
        y = ri * (h + 24)
        dr.text((6, y + 5), label, fill="white")
        for ci, im in enumerate(ims):
            img.paste(Image.fromarray((im * 255).astype(np.uint8)), (ci * w, y + 24))
    out = Path(graded).with_name(Path(graded).stem + "_sheet.jpg")
    img.save(out, quality=88)
    print(f"\nsheet:  {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("match", "apply", "lut"):
        s = sub.add_parser(name)
        s.add_argument("clip")
        s.add_argument("-o")
        s.add_argument("--refs", default=str(REPO / "references"))
        s.add_argument("--strength", type=float, default=0.8)
        s.add_argument("--finish", action="store_true")
    s = sub.add_parser("sheet")
    s.add_argument("clip")
    s.add_argument("graded")
    s.add_argument("--refs", default=str(REPO / "references"))
    a = ap.parse_args()
    if a.cmd == "lut" and not a.o:
        sys.exit("lut needs -o file.cube")
    {"match": cmd_match, "apply": cmd_apply, "lut": lambda a: print(cmd_lut(a)),
     "sheet": lambda a: sheet(a.clip, a.graded, a.refs)}[a.cmd](a)


if __name__ == "__main__":
    main()
