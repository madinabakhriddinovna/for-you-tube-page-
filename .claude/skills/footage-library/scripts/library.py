#!/usr/bin/env python3
"""The creator's footage library: every clip the creator sends, catalogued once, reusable in
any video.

  library.py add <file-or-folder>...   copy clips in, make thumbnail strips, add stubs
  library.py list [--untagged]         show the catalogue
  library.py find <word>...            clips whose description/tags match all words
  library.py strip <clip>              (re)make a clip's thumbnail strip

Clips live in library/clips/ (not in git), thumbnail strips in library/thumbs/,
the catalogue in library/library.yaml (in git). The editor finds library clips by
name, so a project's shots can use them directly.
"""
import argparse, hashlib, json, shutil, subprocess, sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[4]
LIB = REPO / "library"
CLIPS, THUMBS, CAT = LIB / "clips", LIB / "thumbs", LIB / "library.yaml"
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mts"}
FONT = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"


def load():
    return (yaml.safe_load(CAT.read_text()) or {}) if CAT.exists() else {}


def save(cat):
    LIB.mkdir(exist_ok=True)
    CAT.write_text("# Footage library: one entry per clip. Fill in what you SEE in the thumbnails.\n"
                   + yaml.safe_dump(dict(sorted(cat.items())), sort_keys=False, allow_unicode=True, width=100))


def probe(p):
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format",
                                      "-show_streams", str(p)], capture_output=True, text=True).stdout)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    w, h = int(v["width"]), int(v["height"])
    rot = 0
    for sd in v.get("side_data_list", []):
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) % 180 == 90:
        w, h = h, w
    return float(info["format"]["duration"]), w, h


def strip(clip):
    THUMBS.mkdir(parents=True, exist_ok=True)
    d, _, _ = probe(clip)
    n = 5
    sel = "+".join(f"lt(prev_t\\,{d*(i+.5)/n:.3f})*gte(t\\,{d*(i+.5)/n:.3f})" for i in range(n))
    out = THUMBS / f"{clip.stem}.jpg"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(clip), "-vf",
                    f"select='{sel}',scale=-2:300,drawtext=fontfile={FONT}:text='%{{pts\\:hms}}':"
                    "x=6:y=6:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.6,"
                    f"tile={n}x1", "-frames:v", "1", "-vsync", "vfr", str(out)], check=True)
    return out


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cmd_add(a):
    CLIPS.mkdir(parents=True, exist_ok=True)
    cat = load()
    known = {e.get("md5"): k for k, e in cat.items()}
    files = []
    for x in a.paths:
        x = Path(x)
        files += sorted(f for f in x.rglob("*") if f.suffix.lower() in VIDEO_EXT) if x.is_dir() else [x]
    for f in files:
        h = md5(f)
        if h in known:
            print(f"skip (already in library as {known[h]}): {f.name}")
            continue
        name = f.name if not (CLIPS / f.name).exists() else f"{f.stem}_{h[:6]}{f.suffix}"
        # short readable name if the upload has a long random one
        if len(Path(name).stem) > 24:
            name = f"clip_{h[:8]}{f.suffix.lower()}"
        dst = CLIPS / name
        shutil.copy2(f, dst)
        d, w, h_ = probe(dst)
        strip(dst)
        cat[name] = {"md5": h, "duration": round(d, 1), "size": f"{w}x{h_}",
                     "orientation": "vertical" if h_ > w else "horizontal",
                     "shows": "", "light": "", "mood": "", "best_moments": "", "tags": [], "used_in": []}
        known[h] = name
        print(f"added {name}  {d:.1f}s {w}x{h_}  -> describe it from {THUMBS / (Path(name).stem + '.jpg')}")
    save(cat)


def cmd_list(a):
    for k, e in load().items():
        if a.untagged and e.get("shows"):
            continue
        used = f" used:{len(e.get('used_in') or [])}" if e.get("used_in") else ""
        print(f"{k:28s} {e['duration']:5.1f}s {e['orientation'][:4]}  {e.get('light',''):10s} "
              f"{e.get('shows') or '(not described yet)'}{used}")


def cmd_find(a):
    words = [w.lower() for w in a.words]
    for k, e in load().items():
        text = " ".join(str(v) for v in e.values()).lower()
        if all(w in text for w in words):
            print(f"{k:28s} {e['duration']:5.1f}s  {e.get('shows','')}  | {e.get('best_moments','')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add"); s.add_argument("paths", nargs="+")
    s = sub.add_parser("list"); s.add_argument("--untagged", action="store_true")
    s = sub.add_parser("find"); s.add_argument("words", nargs="+")
    s = sub.add_parser("strip"); s.add_argument("clip")
    a = ap.parse_args()
    if a.cmd == "strip":
        print(strip(CLIPS / a.clip))
    else:
        {"add": cmd_add, "list": cmd_list, "find": cmd_find}[a.cmd](a)


if __name__ == "__main__":
    main()
