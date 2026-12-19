#!/usr/bin/env python3
"""Brain Editor: turns real footage + a script (+ optional voiceover/music)
into a finished YouTube Short or long-form video.

Commands:
  new <name>              create projects/<name>/ with a project.yaml template
  scan <name>             probe clips and make thumbnail strips (thumbs/)
  cleanvoice <name> <file> clean your own phone recording into the voiceover
  voice <name>            AI voiceover from the script (free Kokoro voice, per chapter)
  tts <name>              placeholder robot voiceover from the script (testing only)
  import <name> <file>    create a project from the script chat's VIDEO block
  lines <name>            write the script lines from the voiceover (no script needed)
  time <name>             compute line/word timings (from voiceover if present)
  render <name> [--draft] build the video into projects/<name>/out/
  frames <video>          make a still-frame sheet of a finished video for review
  compare <name>          reference videos (references/) vs your graded clips
"""
import argparse, difflib, json, os, random, re, shutil, subprocess, sys, time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
PROJECTS = ROOT / "projects"
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mts"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac"}
FORMATS = {"short": (1080, 1920), "long": (1920, 1080)}
FPS = 30

TEMPLATE = """\
title: "{title}"
format: long           # long = 1920x1080 YouTube video (main), short = 1080x1920 vertical
voiceover: auto        # auto = first audio file named voiceover.* in audio/, or none
music: auto            # auto = first audio file named music.* in audio/, or none
music_volume: 0.15     # music level under a voiceover (0-1)
captions: words        # words = phrase by phrase (word-pop for 'bold'), lines = whole line, off
# caption look: channel default in style.yaml; uncomment to change it for this video
# caption_style: serif   # minimal | serif | serif-italic | whisper | bold (captions skill)
# caption_position: low  # low | middle | high
# caption_size: 1.0      # 1.2 = 20% bigger
# caption_case: auto     # auto (style decides) | normal | lower | upper
uppercase: false
pace_wps: 2.6          # reading speed (words/sec) when there is no voiceover
whisper_model: small   # speech-to-text model for timing the voiceover

# vibe (see the mood-vibe skill); the channel defaults live in style.yaml
# vibe: old-world        # old-world | quiet-diary | late-night | curious | punchy
# transition: dissolve   # cut | dissolve
# speed: 0.85            # <1 = gentle slow motion on every shot
# fade_in: 0.6           # seconds from black at the start
# fade_out: 1.0          # seconds to black at the end
# chapter_titles: true   # show chapter names on screen (not over the opening)

# One entry per spoken/caption line. 'shots' are clips from clips/;
# leave shots empty and the editor will auto-assign clips.
lines:
  - text: "Write your hook here."
    shots:
      - clip: example.mp4
        start: 0        # optional: where in the clip to start (seconds)
"""


# ---------------------------------------------------------------- helpers
def run(cmd, quiet=True):
    r = subprocess.run(cmd, capture_output=quiet, text=True)
    if r.returncode != 0:
        sys.exit(f"command failed: {' '.join(map(str, cmd))}\n{(r.stderr or '')[-2000:]}")
    return r.stdout


def probe(path):
    out = run(["ffprobe", "-v", "error", "-print_format", "json",
               "-show_format", "-show_streams", str(path)])
    info = json.loads(out)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    d = {"duration": float(info["format"].get("duration", 0)), "has_audio": a is not None}
    if v:
        w, h = int(v["width"]), int(v["height"])
        rot = 0
        for sd in v.get("side_data_list", []):
            rot = int(sd.get("rotation", 0) or 0)
        rot = int(v.get("tags", {}).get("rotate", rot))
        if abs(rot) % 180 == 90:
            w, h = h, w
        d.update(width=w, height=h)
    return d


def project_dir(name):
    p = PROJECTS / name
    if not p.exists():
        sys.exit(f"no project '{name}' (looked in {p})")
    return p


def load(name):
    p = project_dir(name)
    cfg = yaml.safe_load((p / "project.yaml").read_text())
    if cfg.get("vibe"):
        if cfg["vibe"] not in VIBES:
            sys.exit(f"unknown vibe '{cfg['vibe']}'. choose: {', '.join(VIBES)}")
        for k, v in VIBES[cfg["vibe"]].items():
            cfg.setdefault(k, v)
    style = ROOT / "style.yaml"
    sty = (yaml.safe_load(style.read_text()) or {}) if style.exists() else {}
    for k, v in (sty.get("video") or {}).items():  # channel vibe defaults
        cfg.setdefault(k, v)
    cfg.setdefault("format", "short")
    cfg.setdefault("captions", "words")
    cfg.setdefault("music_volume", 0.15)
    cfg.setdefault("pace_wps", 2.6)
    cfg.setdefault("whisper_model", "small")
    cfg.setdefault("uppercase", False)
    cfg["grade"] = {**(sty.get("grade") or {}), **(cfg.get("grade") or {})}
    return p, cfg


def clip_grade(clip, cfg, p):
    """Per-clip grade. grade.match (channel default) = auto colour-match this clip to
    references/ with a LUT (color-grade skill), then vignette/grain from the grade."""
    g = cfg.get("grade") or {}
    if not g.get("match"):
        return grade_filter(cfg, p)
    sys.path.insert(0, str(ROOT / ".claude/skills/color-grade/scripts"))
    import grade as cg
    luts = p / "build" / "luts"
    luts.mkdir(parents=True, exist_ok=True)
    strength = float(g.get("match_strength", 0.8))
    cube = luts / f"{clip.stem}_{int(strength * 100)}.cube"
    if not cube.exists() or cube.stat().st_mtime < clip.stat().st_mtime:
        print(f"  matching colour of {clip.name} to references ...")
        cg.write_cube(cg.build_lut(cg.stats(cg.frames(clip, 10)), cg.ref_stats(ROOT / "references"),
                                   strength), cube)
    rest = {k: v for k, v in g.items() if k in ("vignette", "grain")}
    extra = grade_filter({"grade": rest}, p)
    return f"lut3d=file='{cube.as_posix()}':interp=tetrahedral" + ("," + extra if extra else "")


def grade_filter(cfg, p=None):
    """Colour grade as an ffmpeg filter chain (empty string = no grade)."""
    g = cfg.get("grade") or {}
    f = []
    if g.get("lut"):
        lut = next((c for c in [Path(g["lut"]), ROOT / "looks" / g["lut"], (p or ROOT) / g["lut"]]
                    if c.exists()), None)
        if not lut:
            sys.exit(f"LUT not found: {g['lut']} (put .cube files in looks/)")
        f.append(f"lut3d=file='{lut.as_posix()}'")
    if g.get("warmth"):  # kelvin, e.g. 5000 = warmer, 8000 = cooler
        f.append(f"colortemperature=temperature={g['warmth']}")
    eq = {k: g[k] for k in ("contrast", "brightness", "saturation", "gamma") if k in g}
    if eq:
        f.append("eq=" + ":".join(f"{k}={v}" for k, v in eq.items()))
    if g.get("shadows") or g.get("highlights"):  # tint, e.g. shadows: "0 0 0.05" (r g b)
        sr, sg, sb = (float(x) for x in str(g.get("shadows", "0 0 0")).split())
        hr, hg, hb = (float(x) for x in str(g.get("highlights", "0 0 0")).split())
        f.append(f"colorbalance=rs={sr}:gs={sg}:bs={sb}:rh={hr}:gh={hg}:bh={hb}")
    if g.get("fade"):  # lifted blacks, 0-0.15
        lo = float(g["fade"])
        f.append(f"curves=all='0/{lo} 1/1'")
    if g.get("vignette"):
        f.append("vignette=PI/5")
    if g.get("grain"):  # 0-20
        f.append(f"noise=alls={int(g['grain'])}:allf=t")
    return ",".join(f)


def find_audio(p, cfg, key):
    val = cfg.get(key, "auto")
    if not val or val == "none":
        return None
    if val == "auto" and key == "voiceover":
        parts = sorted(f for f in (p / "audio").glob("voiceover_*.*")
                       if f.suffix.lower() in AUDIO_EXT)
        if parts:  # one file per chapter: join them in name order, with a short pause
            joined = p / "build" / "voiceover_joined.wav"
            if not joined.exists() or joined.stat().st_mtime < max(x.stat().st_mtime for x in parts):
                joined.parent.mkdir(exist_ok=True)
                ins = [a for x in parts for a in ("-i", str(x))]
                n = len(parts)
                fc = "".join(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=pad_dur=0.8[a{i}];"
                             for i in range(n)) + "".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[o]"
                run(["ffmpeg", "-y", "-v", "error", *ins, "-filter_complex", fc, "-map", "[o]", str(joined)])
            return joined
    if val == "auto":
        for f in sorted((p / "audio").glob(f"{key}.*")):
            if f.suffix.lower() in AUDIO_EXT or f.suffix.lower() in VIDEO_EXT:
                return f
        return None
    f = p / val
    if not f.exists():
        sys.exit(f"{key} file not found: {f}")
    return f


def clips_in(p, library=True):
    """The project's own clips; if it has none, the shared footage library
    (only the clips the shot plan names, when it names any)."""
    own = sorted(f for f in (p / "clips").iterdir() if f.suffix.lower() in VIDEO_EXT)
    lib = ROOT / "library" / "clips"
    if own or not library or not lib.exists():
        return own
    allc = sorted(f for f in lib.iterdir() if f.suffix.lower() in VIDEO_EXT)
    try:
        lines = yaml.safe_load((p / "project.yaml").read_text()).get("lines") or []
    except Exception:
        lines = []
    named = {(sh if isinstance(sh, str) else sh.get("clip"))
             for l in lines for sh in (l.get("shots") or [])}
    return [c for c in allc if c.name in named] or allc


def norm(w):
    return re.sub(r"[^\w']", "", w.lower())


# ---------------------------------------------------------------- commands
def cmd_new(a):
    p = PROJECTS / a.name
    if p.exists():
        sys.exit(f"project already exists: {p}")
    for sub in ("clips", "audio", "thumbs", "out", "build"):
        (p / sub).mkdir(parents=True)
    (p / "project.yaml").write_text(TEMPLATE.format(title=a.name))
    print(f"created {p}\n  put footage in {p/'clips'}\n  voiceover/music in {p/'audio'}")


HEADERS = {  # labels in the script chat's VIDEO block -> key
    "working title": "title", "title": "title", "type": "type", "vibe": "vibe",
    "length": "length", "script": "script", "source": "sources", "sources": "sources",
    "source(s)": "sources", "shot list": "shots", "shot ideas": "shots",
    "description draft": "description", "description": "description",
}
CHAPTER_RE = re.compile(r"^\s*(?:#+|\*\*)?\s*chapter\s*(\d+)\s*[:.\-–—]\s*(.+?)\s*\**\s*$", re.I)


STOP_RE = re.compile(r"^\W*(what i changed|two alternative|alternative opening|accuracy notes|"
                     r"questions for you|notes for you|changes)\b", re.I)


def parse_block(text):
    """Split the VIDEO block into sections {key: [lines]}."""
    sec, cur = {}, None
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"^\**\s*([A-Za-z() ]+?)\s*(?:\([^)]*\))?\s*\**\s*:\s*\**\s*(.*)$", line)
        key = HEADERS.get(m.group(1).strip().lower()) if m else None
        if key and not CHAPTER_RE.match(line):
            cur = key
            sec.setdefault(cur, [])
            if m.group(2).strip():
                sec[cur].append(m.group(2).strip())
            continue
        if CHAPTER_RE.match(line) and "script" not in sec:
            cur = "script"                      # a draft with no "Script:" header
            sec.setdefault(cur, [])
        elif STOP_RE.match(line):               # the script chat's notes, not the script
            cur = None
            continue
        if cur and line:
            sec[cur].append(line)
    return sec


def cmd_import(a):
    """Create/refresh a project from the script chat's VIDEO block."""
    text = Path(a.file).read_text()
    sec = parse_block(text)
    if not sec.get("script"):
        sys.exit("no 'Script' section found in the block")
    lines, chapter, chapters = [], None, []
    for l in sec["script"]:
        m = CHAPTER_RE.match(l)
        if m:
            chapter = m.group(2).strip().strip("*").strip()
            chapters.append(chapter)
            continue
        t = re.sub(r"^\s*(?:\d+[.)]|[-*•])\s+", "", l).strip().strip('"“”')
        if not t:
            continue
        entry = {"text": t, "shots": []}
        if chapter is not None:
            entry = {"chapter": chapter, **entry}
            chapter = None
        lines.append(entry)
    p = PROJECTS / a.name
    if not p.exists():
        for sub_ in ("clips", "audio", "thumbs", "out", "build"):
            (p / sub_).mkdir(parents=True)
    title = (sec.get("title") or [a.name])[0].strip("*").strip()
    head = TEMPLATE.format(title=title.replace('"', "'")).split("\nlines:")[0].rstrip() + "\n"
    vibe = (sec.get("vibe") or [""])[0].lower().strip(" *")
    if not vibe:  # "Type: blend · Vibe: late night, curious" on one line
        m = re.search(r"vibe\s*:\s*([^\n·|]+)", text, re.I)
        vibe = m.group(1).lower() if m else ""
    vibe = vibe.replace(" ", "-")
    vibe = next((v for v in VIBES if v in vibe), None)
    if vibe:
        head = head.replace("# vibe: old-world        #", f"vibe: {vibe}               #")
    body = yaml.safe_dump({"lines": lines}, sort_keys=False, allow_unicode=True, width=1000)
    (p / "project.yaml").write_text(head + "\n" + body)
    notes = [f"# {title}", ""]
    for key, label in (("title", "Titles"), ("type", "Type"), ("vibe", "Vibe"), ("length", "Length"),
                       ("sources", "Sources"), ("shots", "Shot list"), ("description", "Description draft")):
        if sec.get(key):
            notes += [f"## {label}", *sec[key], ""]
    notes += ["## Original block", "```", text.strip(), "```", ""]
    (p / "notes.md").write_text("\n".join(notes))
    words = sum(len(l["text"].split()) for l in lines)
    print(f"{p}: {len(lines)} lines, {len(chapters)} chapters, {words} words "
          f"(~{words / 130:.1f} min at 130 wpm), vibe: {vibe or 'channel default'}")
    for c in chapters:
        print(f"  chapter: {c}")


def cmd_scan(a):
    p = project_dir(a.name)
    thumbs = p / "thumbs"
    thumbs.mkdir(exist_ok=True)
    report = {}
    for c in clips_in(p):
        info = probe(c)
        n = 5
        dur = max(info["duration"], 0.1)
        # 5 frames spread over the clip, tiled in a row, with timestamps
        times = [dur * (i + 0.5) / n for i in range(n)]
        sel = "+".join(f"lt(prev_t\\,{t:.3f})*gte(t\\,{t:.3f})" for t in times)
        run(["ffmpeg", "-y", "-v", "error", "-i", str(c), "-vf",
             f"select='{sel}',scale=-2:240,"
             f"drawtext=fontfile=/usr/share/fonts/opentype/inter/Inter-Bold.otf:"
             f"text='%{{pts\\:hms}}':x=6:y=6:fontsize=20:fontcolor=white:box=1:boxcolor=black@0.6,"
             f"tile={n}x1",
             "-frames:v", "1", "-vsync", "vfr", str(thumbs / f"{c.stem}.jpg")])
        report[c.name] = info
        orient = "vertical" if info.get("height", 0) > info.get("width", 0) else "horizontal"
        print(f"{c.name:30s} {info['duration']:6.1f}s  {info.get('width')}x{info.get('height')} {orient}")
    (p / "build").mkdir(exist_ok=True)
    (p / "build" / "clips.json").write_text(json.dumps(report, indent=2))
    print(f"\nthumbnail strips in {thumbs}")


VOICE_DIR = ROOT / "voices"
VOICE_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}


MY_VOICE = VOICE_DIR / "me" / "reference.wav"   # the creator's own voice sample: private, never in git
SOFTEN = "highpass=f=70,loudnorm=I=-19:TP=-2:LRA=7,aresample=48000"  # level only: EQ changed the voice


def disguise(cfg):
    """Shift the creator's voice a little (pitch + timbre together), so what is published
    is a softer cousin of their real voice, not an exact copy. style.yaml: voice_shift
    (semitones; -1 = a little lower and calmer, 0 = off)."""
    st = float(cfg.get("voice_shift", 0))
    return f"rubberband=pitch={2 ** (st / 12):.5f}:formant=shifted," if st else ""


def slow_voice(path, tempo=0.88, pause_mult=1.7, thresh_db=-40, min_gap=0.22):
    """Make a voiceover calmer without changing the voice: stretch speech (pitch and
    timbre kept, rubberband) and lengthen the pauses between phrases."""
    import numpy as np
    import soundfile as sf
    tmp = path.with_name("_slow_" + path.name)
    run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-af",
         f"rubberband=tempo={tempo}:formant=preserved:pitchq=quality", str(tmp)])
    x, sr = sf.read(tmp)
    tmp.unlink()
    hop = int(sr * 0.01)
    rms = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2) + 1e-12) for i in range(0, len(x), hop)])
    quiet = 20 * np.log10(rms) < thresh_db
    out, i, n = [], 0, len(quiet)
    while i < n:
        j = i
        while j < n and quiet[j] == quiet[i]:
            j += 1
        seg = x[i * hop:j * hop]
        if quiet[i] and (j - i) * 0.01 >= min_gap and i > 0 and j < n:
            seg = np.concatenate([seg, np.zeros(int(len(seg) * (pause_mult - 1)), dtype=x.dtype)])
        out.append(seg)
        i = j
    sf.write(path, np.concatenate(out), sr)


def cmd_slowvoice(a):
    """Slow down an existing voiceover (keeps a copy of the original)."""
    p, cfg = load(a.name)
    keep = p / "audio" / "before_slow"
    keep.mkdir(exist_ok=True)
    for f in sorted((p / "audio").glob("voiceover_*.wav")) + sorted((p / "audio").glob("voiceover.wav")):
        shutil.copy2(f, keep / f.name)
        before = probe(f)["duration"]
        slow_voice(f, float(a.tempo), float(a.pauses))
        print(f"  {f.name}: {before:.1f}s -> {probe(f)['duration']:.1f}s")
    tim = p / "build" / "timing.json"
    if tim.exists():
        tim.unlink()
    print(f"next: python3 editor.py time {a.name}")


def cmd_myvoice(a):
    """Store a clean sample of the creator's own voice for cloning (voices/me/, gitignored)."""
    src = Path(a.file)
    if not src.exists():
        sys.exit(f"not found: {src}")
    MY_VOICE.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(MY_VOICE.parent, 0o700)
    trim = ["-ss", str(a.start)] if a.start else []
    # NO filtering: denoise/loudnorm/silence-cut on the sample made the clone sound like
    # someone else (speaker similarity 0.72 vs 0.95 unfiltered). Only cut + resample.
    run(["ffmpeg", "-y", "-v", "error", *trim, "-i", str(src), "-t", str(a.seconds),
         "-ac", "1", "-ar", "24000", str(MY_VOICE)])
    print(f"your voice sample: {MY_VOICE} ({probe(MY_VOICE)['duration']:.1f}s). "
          f"Stays on this machine, ignored by git.")
    print("next: python3 editor.py voice <project> --mine")


# how a line is said in the cloned voice (`tone:` on a line); x = expressiveness,
# pace < 1 = slower and more deliberate, db = louder/quieter, pause = pause after it
TONES = {
    "calm":       dict(x=1.0, pace=1.0, db=0, pause=1.0),   # default: soft, even
    "quiet":      dict(x=0.7, pace=0.8, db=-5, pause=1.3),  # almost to herself
    "slow":       dict(x=0.9, pace=0.6, db=-1, pause=1.6),  # let it land
    "warm":       dict(x=1.3, pace=1.0, db=0, pause=1.0),   # smiling, friendly
    "curious":    dict(x=1.5, pace=1.1, db=1, pause=1.0),   # a question, a little lift
    "expressive": dict(x=1.8, pace=1.2, db=2, pause=1.0),   # more feeling, use rarely
    "story":      dict(x=1.43, pace=1.27, db=0, pause=1.1), # storyteller: warmer, a lift (hook, science)
    "diary":      dict(x=0.71, pace=0.67, db=-1, pause=1.8),# diary: slow, quiet, long pauses (personal, closing)
}


def chapter_groups(cfg, full=False):
    groups, cur = [], []
    for l in cfg["lines"]:  # one audio file per chapter
        if l.get("chapter") and cur:
            groups.append(cur); cur = []
        cur.append(l if full else l["text"])
    groups.append(cur)
    return groups


def speakable(t):
    return re.sub(r"(\d+(?:\.\d+)?)%", r"\1 percent", t)  # read "20%" as "20 percent"


def clear_old_voice(p):
    for old in list((p / "audio").glob("voiceover.*")) + list((p / "audio").glob("voiceover_*.*")):
        old.rename(old.with_name("old_" + old.name))  # keep, but out of the way
    tim = p / "build" / "timing.json"
    if tim.exists():
        tim.unlink()


def voice_mine(a, p, cfg):
    """Voiceover in the creator's own cloned voice (Chatterbox, runs locally, MIT licence)."""
    if not MY_VOICE.exists():
        sys.exit("no voice sample yet: python3 editor.py myvoice <recording>")
    import numpy as np
    import soundfile as sf
    import torch
    from chatterbox.tts import ChatterboxTTS
    torch.manual_seed(int(cfg.get("voice_seed", 7)))
    print("loading the voice model (first time downloads ~3 GB) ...")
    m = ChatterboxTTS.from_pretrained(device="cpu")
    m.prepare_conditionals(str(MY_VOICE), exaggeration=float(cfg.get("clone_expression", 0.3)))
    pause = float(cfg.get("voice_pause", 0.45))
    clear_old_voice(p)
    audio_dir = p / "audio"
    groups = chapter_groups(cfg, full=True)
    base_x, base_pace = float(cfg.get("clone_expression", 0.3)), float(cfg.get("clone_pace", 0.6))
    total = sum(len(g) for g in groups); done = 0; t0 = time.time()
    for gi, lines in enumerate(groups, 1):
        parts = []
        for l in lines:
            if l.get("chapter"):
                ch_tone = (cfg.get("chapter_tones") or {}).get(l["chapter"])
            elif l is lines[0]:
                ch_tone = None
            name = l.get("tone") or ch_tone or cfg.get("default_tone", "calm")
            tone = TONES.get(str(name).lower())
            if tone is None:
                sys.exit(f"unknown tone '{l.get('tone')}' (use: {', '.join(TONES)})")
            w = m.generate(speakable(l["text"]), exaggeration=base_x * tone["x"],
                           cfg_weight=base_pace * tone["pace"], temperature=0.7)
            w = w.squeeze(0).numpy() * 10 ** (tone["db"] / 20)
            gap = float(l.get("pause", pause * tone["pause"]))
            parts += [w.astype(np.float32), np.zeros(int(m.sr * gap), dtype=np.float32)]
            done += 1
            print(f"  line {done}/{total}  ({time.time() - t0:.0f}s)", flush=True)
        tmp = audio_dir / f"_raw_{gi:02d}.wav"
        sf.write(tmp, np.concatenate(parts), m.sr)
        out = audio_dir / f"voiceover_{gi:02d}.wav"
        run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp), "-af", disguise(cfg) + SOFTEN, "-ac", "1", str(out)])
        tmp.unlink()
        slow_voice(out, float(cfg.get("voice_tempo", 0.88)), float(cfg.get("pause_stretch", 1.7)))
        print(f"  {out.name}: {len(lines)} lines, {probe(out)['duration']:.1f}s")
    print(f"your voice, {total} lines. Next: python3 editor.py time {a.name}")


def cmd_voice(a):
    """AI voiceover from the script with the free Kokoro voice model, one file per chapter."""
    p, cfg = load(a.name)
    if a.mine:
        return voice_mine(a, p, cfg)
    voice = a.voice or cfg.get("voice", "af_heart")
    speed = float(a.speed or cfg.get("voice_speed", 0.88))
    VOICE_DIR.mkdir(exist_ok=True)
    for fn, url in VOICE_FILES.items():
        if not (VOICE_DIR / fn).exists():
            print(f"downloading voice model {fn} ...")
            run(["curl", "-sSfL", "-o", str(VOICE_DIR / fn), url])
    from kokoro_onnx import Kokoro
    import soundfile as sf
    import numpy as np
    k = Kokoro(str(VOICE_DIR / "kokoro-v1.0.onnx"), str(VOICE_DIR / "voices-v1.0.bin"))
    lang = "en-gb" if voice.startswith("b") else "en-us"
    groups = chapter_groups(cfg)
    audio_dir = p / "audio"
    clear_old_voice(p)
    for gi, lines in enumerate(groups, 1):
        parts = []
        for t in lines:  # sentence by sentence, with a calm pause after each
            wav, sr = k.create(speakable(t), voice=voice, speed=speed, lang=lang)
            parts += [wav, np.zeros(int(sr * float(cfg.get("voice_pause", 0.45))), dtype=wav.dtype)]
        out = audio_dir / f"voiceover_{gi:02d}.wav"
        sf.write(out, np.concatenate(parts), sr)
        print(f"  {out.name}: {len(lines)} lines, {sum(len(x) for x in parts) / sr:.1f}s")
    print(f"voice {voice} at speed {speed}. Next: python3 editor.py time {a.name}")


def cmd_cleanvoice(a):
    """Clean a phone-recorded voiceover: rumble cut, noise reduction, softer 's',
    gentle compression, warm tone, YouTube loudness, long pauses shortened.
    Writes audio/voiceover.wav (original kept as audio/raw_<name>)."""
    p, cfg = load(a.name)
    src = Path(a.file)
    if not src.exists():
        sys.exit(f"not found: {src}")
    raw = p / "audio" / f"raw_{src.name}"
    if src.resolve() != raw.resolve():
        shutil.copy2(src, raw)
    max_pause = float(a.max_pause)
    chain = disguise(cfg) + ",".join([
        "highpass=f=80",                                  # rumble, handling noise
        "afftdn=nr=12:nf=-45:tn=1",                       # steady background noise
        "deesser=i=0.4",                                  # softer harsh 's'
        "equalizer=f=200:t=q:w=1:g=1.5",                  # a little warmth
        "equalizer=f=3500:t=q:w=1.5:g=-1.5",              # less harshness
        "acompressor=threshold=-20dB:ratio=2.5:attack=15:release=200:makeup=2",
        f"silenceremove=stop_periods=-1:stop_duration={max_pause}:stop_threshold=-45dB:"
        f"stop_silence={max_pause}",                      # long pauses -> max_pause
        "loudnorm=I=-16:TP=-1.5:LRA=9",
        "aresample=48000",
    ])
    for old in list((p / "audio").glob("voiceover.*")) + list((p / "audio").glob("voiceover_*.*")):
        old.rename(old.with_name("old_" + old.name))
    out = p / "audio" / "voiceover.wav"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-af", chain, "-ac", "1", str(out)])
    before, after = probe(raw)["duration"], probe(out)["duration"]
    tim = p / "build" / "timing.json"
    if tim.exists():
        tim.unlink()
    print(f"cleaned voiceover: {out}  ({before:.1f}s -> {after:.1f}s, pauses capped at {max_pause}s)")
    print(f"next: python3 editor.py time {a.name}")


def cmd_tts(a):
    p, cfg = load(a.name)
    text = " ".join(l["text"] for l in cfg["lines"])
    out = p / "audio" / "voiceover.wav"
    run(["espeak-ng", "-v", "en-us", "-s", "155", "-w", str(out), text])
    print(f"placeholder voiceover written to {out} (robot voice, for testing only)")


def estimate_timing(cfg):
    t, lines = 0.25, []
    for l in cfg["lines"]:
        words = l["text"].split()
        dur = max(1.6, len(words) / cfg["pace_wps"])
        weights = [len(w) + 2 for w in words]
        tot, cur, wt = sum(weights), t, []
        for w, k in zip(words, weights):
            d = dur * k / tot
            wt.append({"w": w, "s": cur, "e": cur + d})
            cur += d
        lines.append({"start": t, "end": t + dur, "words": wt})
        t += dur + 0.35
    return lines, t + 0.4


def transcribe(vo, model_name):
    from faster_whisper import WhisperModel
    import numpy as np  # decode with ffmpeg: 16 kHz mono float, what whisper expects
    print(f"transcribing {vo.name} with whisper '{model_name}' ...")
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(vo), "-f", "s16le", "-ac", "1",
                          "-ar", "16000", "-"], capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0
    segs, _ = model.transcribe(audio, word_timestamps=True, vad_filter=False)
    return [w for s in segs for w in (s.words or [])]


def cmd_lines(a):
    """Fill project.yaml 'lines' from what the voiceover actually says."""
    p, cfg = load(a.name)
    vo = find_audio(p, cfg, "voiceover")
    if not vo:
        sys.exit(f"no voiceover.* in {p/'audio'}")
    words = [w.word.strip() for w in transcribe(vo, cfg["whisper_model"]) if w.word.strip()]
    merged = []
    for w in words:  # glue stray "%", "," etc. onto the previous word
        if merged and re.fullmatch(r"[%.,!?;:'’]+", w):
            merged[-1] += w
        else:
            merged.append(w)
    words = merged
    lines, cur = [], []
    for w in words:  # break at sentence ends, or commas once a line is long enough
        cur.append(w)
        if re.search(r"[.!?]$", w) or (len(cur) >= 6 and w.endswith(",")) or len(cur) >= 11:
            lines.append(" ".join(cur)); cur = []
    if cur:
        lines.append(" ".join(cur))
    old = {l["text"]: l.get("shots") for l in cfg.get("lines") or []}
    text = (p / "project.yaml").read_text()
    head = text.split("\nlines:")[0].rstrip() + "\n"
    body = yaml.safe_dump({"lines": [{"text": t, "shots": old.get(t) or []} for t in lines]},
                          sort_keys=False, allow_unicode=True, width=1000)
    tail = ""
    if "\ngrade:" in text:  # keep a project grade block if there is one
        tail = "\ngrade:" + text.split("\ngrade:", 1)[1].split("\nlines:")[0]
    (p / "project.yaml").write_text(head + "\n" + body + tail)
    for i, t in enumerate(lines, 1):
        print(f"{i:2d}. {t}")
    print(f"\n{len(lines)} lines written to project.yaml")


def voice_timing(cfg, vo, model_name):
    heard = transcribe(vo, model_name)
    total = probe(vo)["duration"]
    script = [(i, w) for i, l in enumerate(cfg["lines"]) for w in l["text"].split()]
    sw = [norm(w) for _, w in script]
    hw = [norm(w.word) for w in heard]
    times = [None] * len(script)
    sm = difflib.SequenceMatcher(a=sw, b=hw, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                times[i1 + k] = [heard[j1 + k].start, heard[j1 + k].end]
        elif op == "replace":  # e.g. "20%" vs "twenty percent": spread the span
            s, e = heard[j1].start, heard[j2 - 1].end
            n = i2 - i1
            for k in range(n):
                times[i1 + k] = [s + (e - s) * k / n, s + (e - s) * (k + 1) / n]
    matched = sum(t is not None for t in times)
    print(f"matched {matched}/{len(script)} script words to the voiceover")
    # fill gaps by interpolation between known neighbours
    i = 0
    while i < len(times):
        if times[i] is None:
            j = i
            while j < len(times) and times[j] is None:
                j += 1
            s = times[i - 1][1] if i > 0 else 0.1
            e = times[j][0] if j < len(times) else max(s + 0.3 * (j - i), total - 0.2)
            n = j - i
            for k in range(n):
                times[i + k] = [s + (e - s) * k / n, s + (e - s) * (k + 1) / n]
            i = j
        else:
            i += 1
    lines = []
    for li, l in enumerate(cfg["lines"]):
        wt = [{"w": w, "s": times[k][0], "e": times[k][1]}
              for k, (i_, w) in enumerate(script) if i_ == li]
        lines.append({"start": wt[0]["s"], "end": wt[-1]["e"], "words": wt})
    return lines, max(total, lines[-1]["end"]) + 0.5


def compute_timing(p, cfg):
    vo = find_audio(p, cfg, "voiceover")
    if vo:
        lines, total = voice_timing(cfg, vo, cfg["whisper_model"])
    else:
        lines, total = estimate_timing(cfg)
    data = {"voiceover": str(vo) if vo else None, "total": total, "lines": lines,
            "script": [l["text"] for l in cfg["lines"]]}
    (p / "build" / "timing.json").write_text(json.dumps(data, indent=2))
    return data


def fmt_ts(t):
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def chapter_list(cfg, timing):
    """[(title, start_seconds)]; the first chapter always starts at 0:00 (YouTube rule)."""
    ch = [(l["chapter"], 0.0 if i == 0 else timing["lines"][i]["start"])
          for i, l in enumerate(cfg["lines"]) if l.get("chapter")]
    if ch and ch[0][1] > 0:
        ch[0] = (ch[0][0], 0.0)
    return ch


def write_chapters(p, cfg, timing):
    ch = chapter_list(cfg, timing)
    if not ch:
        return None
    txt = "\n".join(f"{fmt_ts(t)} {name}" for name, t in ch)
    (p / "build" / "chapters.txt").write_text(txt + "\n")
    warn = []
    if len(ch) < 3:
        warn.append("YouTube needs at least 3 chapters to show them")
    for (n1, t1), (n2, t2) in zip(ch, ch[1:] + [("end", timing["total"])]):
        if t2 - t1 < 10:
            warn.append(f"chapter '{n1}' is shorter than 10 s (YouTube minimum)")
    return txt, warn


def cmd_time(a):
    p, cfg = load(a.name)
    d = compute_timing(p, cfg)
    for l, txt in zip(d["lines"], d["script"]):
        print(f"{l['start']:6.2f}-{l['end']:6.2f}  {txt}")
    print(f"total {d['total']:.2f}s")
    r = write_chapters(p, cfg, d)
    if r:
        print("\nYouTube chapters (build/chapters.txt):\n" + r[0])
        for w in r[1]:
            print("  note:", w)


def get_timing(p, cfg):
    f = p / "build" / "timing.json"
    if f.exists():
        d = json.loads(f.read_text())
        vo = find_audio(p, cfg, "voiceover")
        if d["script"] == [l["text"] for l in cfg["lines"]] and d["voiceover"] == (str(vo) if vo else None):
            return d
    return compute_timing(p, cfg)


# ---------------------------------------------------------------- captions
def phrase_split(words, max_chars=40):
    """Split a line into as few, evenly sized phrases as fit max_chars, preferring
    to break after punctuation ("Your brain is only 2%" / "of your body weight.")."""
    import math
    text_len = len(" ".join(w["w"] for w in words))
    n = max(1, math.ceil(text_len / max_chars))
    if n == 1:
        return [words]
    out, start = [], 0
    for k in range(1, n):
        ideal = text_len * k / n
        best, best_score, pos = None, 1e9, 0
        for i in range(start, len(words) - 1):
            pos += len(words[i]["w"]) + 1
            score = abs(pos - ideal) - (16 if re.search(r"[,;:.!?]$", words[i]["w"]) else 0)
            if score < best_score:
                best, best_score = i, score
        out.append(words[start:best + 1])
        start = best + 1
        pos = 0
    out.append(words[start:])
    return [c for c in out if c]


def ass_time(t):
    t = max(t, 0)
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def chunk_words(words, max_words=3, max_chars=18):
    chunks, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or len(" ".join(x["w"] for x in cur + [w])) > max_chars):
            chunks.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.,!?;:]$", w["w"]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


# Caption looks. Colours are ASS &HAABBGGRR. size is for a 1920-tall Short.
CAPTION_STYLES = {
    # small clean cream sans, phrase by phrase, soft fade (channel default)
    "minimal":      dict(font="Inter SemiBold", size=76, colour="&H00DCEBF2", shadow=3, spacing=4,
                         back="&HA0000000", fade=180),
    # elegant old-world serif, warm cream: suits the moody reference look
    "serif":        dict(font="Cormorant Garamond Medium", size=108, colour="&H00C8DBEA", shadow=2,
                         spacing=1, back="&H90000000", fade=260),
    "serif-italic": dict(font="Cormorant Garamond Medium Italic", size=112, colour="&H00C8DBEA",
                         shadow=2, spacing=1, back="&H90000000", fade=260, italic=1),
    # diary / inner-voice: small, lowercase, airy, slightly see-through
    "whisper":      dict(font="Inter Light", size=62, colour="&H30E6EEF5", shadow=2, spacing=8,
                         back="&HB0000000", fade=300, case="lower"),
    # big punchy word-by-word pop with yellow highlight (fast/viral feel)
    "bold":         dict(font="Inter ExtraBold", size=124, colour="&H00FFFFFF", outline=7, shadow=2,
                         spacing=0, back="&H80000000", fade=0, words=True),
}
POSITIONS = {"low": 520, "middle": 860, "high": 1250}   # distance from the bottom (Short)

# Named vibes: one word in project.yaml (vibe: quiet-diary) sets these defaults.
VIBES = {
    "old-world":     dict(caption_style="serif", transition="cut", dissolve_seconds=0.6,
                          speed=0.9, fade_in=0.5, fade_out=1.2, music_volume=0.14),
    "quiet-diary":   dict(caption_style="whisper", transition="cut", dissolve_seconds=0.8,
                          speed=0.85, fade_in=0.8, fade_out=1.5, music_volume=0.12),
    "late-night":    dict(caption_style="serif-italic", caption_position="middle",
                          transition="cut", dissolve_seconds=1.0, speed=0.8, fade_in=1.0,
                          fade_out=2.0, music_volume=0.12),
    "curious":       dict(caption_style="minimal", transition="cut", dissolve_seconds=0.3,
                          speed=1.0, fade_in=0.3, fade_out=0.8, music_volume=0.16),
    "punchy":        dict(caption_style="bold", transition="cut", speed=1.0, fade_in=0,
                          fade_out=0.4, music_volume=0.18),
}


def write_ass(path, timing, cfg, W, H):
    name = cfg.get("caption_style", "minimal")
    if name not in CAPTION_STYLES:
        sys.exit(f"unknown caption_style '{name}'. choose: {', '.join(CAPTION_STYLES)}")
    st = CAPTION_STYLES[name]
    short = cfg["format"] == "short"
    k = (1.0 if short else 0.62) * float(cfg.get("caption_size", 1.0))
    size = round(st["size"] * k)
    margin_v = POSITIONS.get(cfg.get("caption_position", "low"), 520) if short else 100
    case = cfg.get("caption_case", "auto")
    if case in (None, "auto"):  # the style's own case (whisper = lowercase)
        case = "upper" if cfg.get("uppercase") else st.get("case", "normal")
    word_mode = st.get("words") and cfg["captions"] == "words"
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Chap,Cormorant Garamond Medium,{round((92 if short else 74) * float(cfg.get("chapter_title_size", 1.0)))},&H00C8DBEA,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,{10 if short else 8},0,1,0,2,5,90,90,0,1
Style: Key,Cormorant Garamond Medium,{round(132 * float(cfg.get("keyword_size", 1.0)))},&H00C8DBEA,&H00FFFFFF,&H00000000,&H70000000,0,0,0,0,100,100,6,0,1,0,3,5,90,90,0,1
Style: Cap,{st["font"]},{size},{st["colour"]},&H00FFFFFF,&H00000000,{st["back"]},0,{st.get("italic", 0)},0,0,100,100,{st["spacing"]},0,1,{st.get("outline", 0)},{st["shadow"]},2,90,90,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    hl = "{\\c&H3DD9FF&}"  # warm yellow highlight (BGR)
    esc = lambda s: s.replace("{", "(").replace("}", ")").replace("\\", "/")
    cs = {"upper": str.upper, "lower": str.lower}.get(case, lambda s: s)
    fade = "{\\fad(%d,%d)}" % (st["fade"], st["fade"]) if st["fade"] else ""
    ev = []
    cl = cfg.get("lines") or []
    for li, line in enumerate(timing["lines"]):
        if li < len(cl) and cl[li].get("caption") is False:  # a keyword title says it instead
            continue
        nxt = timing["lines"][li + 1]["start"] if li + 1 < len(timing["lines"]) else timing["total"]
        line_end = min(line["end"] + 0.35, nxt)
        if cfg["captions"] == "lines" and not word_mode:  # whole line at once
            ev.append((line["start"], line_end, fade + esc(cs(" ".join(w["w"] for w in line["words"])))))
            continue
        if not word_mode:  # phrase by phrase (a few words), soft fades
            chunks = phrase_split(line["words"])
            for ci, ch in enumerate(chunks):
                e = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else line_end
                ev.append((ch[0]["s"], e, fade + esc(cs(" ".join(w["w"] for w in ch)))))
            continue
        chunks = chunk_words(line["words"])
        for ci, ch in enumerate(chunks):
            ch_end = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else line_end
            for wi, w in enumerate(ch):
                s0 = w["s"] if wi else ch[0]["s"]
                e = ch[wi + 1]["s"] if wi + 1 < len(ch) else ch_end
                parts = [(hl + esc(cs(x["w"])) + "{\\c&HFFFFFF&}") if j == wi else esc(cs(x["w"]))
                         for j, x in enumerate(ch)]
                pop = "{\\fscx92\\fscy92\\t(0,80,\\fscx100\\fscy100)}" if wi == 0 else ""
                ev.append((s0, e, pop + " ".join(parts)))
    if fade and not word_mode:  # fade only into/out of silence: back-to-back phrases never dip
        fd = int(cfg.get("caption_fade_ms", 200))
        ev2 = []
        for k, (s0, e, t) in enumerate(ev):
            t = t.replace(fade, "")
            fi = fd if k == 0 or s0 - ev[k - 1][1] > 0.05 else 0
            fo = fd if k == len(ev) - 1 or ev[k + 1][0] - e > 0.05 else 0
            ev2.append((s0, e, ("{\\fad(%d,%d)}" % (fi, fo) if fi or fo else "") + t))
        ev = ev2
    body = "".join(f"Dialogue: 0,{ass_time(s0)},{ass_time(e)},Cap,,0,0,0,,{t}\n"
                   for s0, e, t in ev if e > s0)
    for kw in cfg.get("keywords") or []:  # big centred keyword titles, slow letter-spacing drift
        k0, k1 = float(kw["at"]), float(kw["at"]) + float(kw.get("dur", 2.6))
        ms = int((k1 - k0) * 1000)
        body += (f"Dialogue: 2,{ass_time(k0)},{ass_time(k1)},Key,,0,0,0,,"
                 f"{{\\fad(450,600)\\fsp6\\t(0,{ms},\\fsp18)}}{esc(kw['text'])}\n")
    if cfg.get("chapter_titles", True) and cfg.get("lines"):
        for k, (name, t0) in enumerate(chapter_list(cfg, timing)):
            if k == 0:  # no title card over the opening
                continue
            body += (f"Dialogue: 1,{ass_time(t0 + 0.2)},{ass_time(t0 + 3.4)},Chap,,0,0,0,,"
                     f"{{\\fad(700,700)}}{esc(name.upper())}\n")
    path.write_text(hdr + body)


# ---------------------------------------------------------------- render
def has_audio(clip):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                        "stream=index", "-of", "csv=p=0", str(clip)], capture_output=True, text=True)
    return bool(r.stdout.strip())


def make_room_sound(shots, seg_frames, seg_dir, cfg):
    """The clips' own sound, cut exactly like the picture (slowed with it), one track.
    style.yaml / project.yaml: room_sound: 0 = off, ~0.3-0.6 = quiet room tone under the voice."""
    lvl = float(cfg.get("room_sound", 0) or 0)
    if lvl <= 0:
        return None
    lib = ROOT / "library" / "library.yaml"
    libd = (yaml.safe_load(lib.read_text()) or {}) if lib.exists() else {}
    parts = []
    for i, (sh, nf) in enumerate(zip(shots, seg_frames)):
        d = nf / FPS
        out = seg_dir / f"room{i:03d}.wav"
        muted = sh.get("sound") is False or (libd.get(sh["clip"].name) or {}).get("sound") is False
        if not muted and has_audio(sh["clip"]):
            sp = max(0.5, min(2.0, sh["speed"]))
            run(["ffmpeg", "-y", "-v", "error", "-ss", f"{sh['start']:.3f}", "-i", str(sh["clip"]),
                 "-t", f"{d * sp + 0.2:.3f}", "-map", "0:a:0",
                 "-af", f"aresample=48000,aformat=channel_layouts=stereo,atempo={sp},apad,"
                        f"atrim=0:{d:.4f},volume={sh.get('gain', 1.0)},afade=t=in:d=0.04,afade=t=out:st={max(0, d - 0.06):.4f}:d=0.06",
                 "-ar", "48000", "-ac", "2", str(out)])
        else:
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", f"{d:.4f}", str(out)])
        parts.append(out)
    lst = seg_dir / "room.txt"
    lst.write_text("".join(f"file '{x.name}'\n" for x in parts))
    room = seg_dir / "room.wav"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         # iPhone room tone is ~-50 dB with loud bumps: lift it to a soft bed, cap the bumps
         "-af", "highpass=f=60,acompressor=threshold=-34dB:ratio=6:attack=5:release=200,"
                "volume=14dB,alimiter=limit=0.12:level=disabled", str(room)])
    return room


def plan_edit(p, cfg, timing):
    """Timeline mode: project.yaml `edit:` is the picture in screen order, each shot
    trimmed by hand: {clip, in, out, speed, fx, gain, fade_in, fade_out}. The voice and
    captions run on top; the cuts follow the action, not the sentences."""
    shots, dsp = [], float(cfg.get("edit_speed", 1.0))
    for k, sh in enumerate(cfg["edit"]):
        c = p / "clips" / sh["clip"]
        if not c.exists():
            c = ROOT / "library" / "clips" / sh["clip"]
        if not c.exists():
            sys.exit(f"edit shot {k+1}: clip not found: {sh['clip']}")
        sp = float(sh.get("speed", dsp))
        a, b = float(sh["in"]), float(sh["out"])
        shots.append({"clip": c, "start": a, "dur": (b - a) / sp, "speed": sp, "line": k,
                      "sound": sh.get("sound", True), "fx": sh.get("fx"), "crop": sh.get("crop"),
                      "gain": float(sh.get("gain", 1.0)),
                      "fade_in": float(sh.get("fade_in", 0)), "fade_out": float(sh.get("fade_out", 0))})
    short = timing["total"] - sum(x["dur"] for x in shots)
    if short > 0:
        shots[-1]["dur"] += short
    return shots


def shot_fx(sh, W, H, D):
    """Camera moves on a shot: 'push [amt]' slow zoom in, 'pull [amt]' zoom out,
    'left'/'right [amt]' slow sideways drift. Returns a filter chain (or '')."""
    fx = (sh.get("fx") or "").split()
    if not fx:
        return ""
    kind, amt = fx[0], float(fx[1]) if len(fx) > 1 else 0.07
    n = max(1, round(D * FPS))
    ease = f"(1-cos(PI*min(on/{n},1)))/2"          # ease in and out, never linear
    zp = (f"scale={2*W}:{2*H}:flags=bicubic,fps={FPS},zoompan=d=1:s={W}x{H}:fps={FPS}:")
    if kind in ("push", "pull"):  # zoompan on a double-size frame: sub-pixel smooth
        z = f"1+{amt}*{ease}" if kind == "push" else f"1+{amt}*(1-{ease})"
        return zp + f"z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    if kind in ("left", "right"):  # slow sideways drift at a slight zoom
        sgn = "-" if kind == "left" else "+"
        return (zp + f"z='{1 + amt}':x='(iw-iw/zoom)/2 {sgn} (iw-iw/zoom)/2*(2*{ease}-1)':"
                f"y='ih/2-(ih/zoom/2)'")
    if kind == "breathe":  # tiny organic float on a still tripod shot
        return (zp + f"z='1.02+0.004*sin(on/{FPS}*0.9)':x='iw/2-(iw/zoom/2)+iw*0.002*sin(on/{FPS}*0.6)':"
                f"y='ih/2-(ih/zoom/2)+ih*0.002*sin(on/{FPS}*0.75)'")
    return ""


def shift_timing(timing, off):
    """Start the voice (and captions) `off` seconds later: a cold open with no voice."""
    import copy
    t = copy.deepcopy(timing)
    for l in t["lines"]:
        l["start"] += off
        l["end"] += off
        for w in l.get("words", []):
            w["s"] += off
            w["e"] += off
    t["total"] += off
    return t


def paced_timing(timing, pauses, off=0.0):
    """Timing after designed pauses: `pauses` = {line number (1-based): seconds of
    silence before that line}; `off` = silence before the first word (cold open)."""
    import copy
    t = copy.deepcopy(timing)
    for i, l in enumerate(t["lines"]):
        add = off + sum(v for k, v in pauses.items() if k <= i + 1)
        l["start"] += add
        l["end"] += add
        for w in l.get("words", []):
            w["s"] += add
            w["e"] += add
    t["total"] += off + sum(pauses.values())
    return t


def make_paced_voice(vo, timing, pauses, off, out):
    """Insert the silences of paced_timing() into the voiceover (cut between sentences)."""
    import numpy as np, wave
    sr = 48000
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(vo), "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.float32)
    L = timing["lines"]
    cuts = []
    for n, sec in sorted(pauses.items()):
        i = n - 1
        if 0 < i < len(L):
            cuts.append(((L[i - 1]["end"] + L[i]["start"]) / 2, sec))
        elif i == 0:
            off += sec
    parts, pos = [np.zeros(int(off * sr), np.float32)], 0
    for c, sec in cuts:
        ci = int(c * sr)
        parts += [x[pos:ci], np.zeros(int(sec * sr), np.float32)]
        pos = ci
    parts.append(x[pos:])
    y = np.clip(np.concatenate(parts), -1, 1)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((y * 32767).astype(np.int16).tobytes())
    return out


def plan_shots(p, cfg, timing):
    if cfg.get("edit"):
        return plan_edit(p, cfg, timing)
    clips = clips_in(p)
    if not clips:
        sys.exit(f"no clips in {p/'clips'}")
    info_cache = {}
    def info(c):
        if c not in info_cache:
            info_cache[c] = probe(c)
        return info_cache[c]
    used = {c.name: 0 for c in clips}
    for l in cfg["lines"]:  # count clips the plan already uses
        for sh in (l.get("shots") or []) if isinstance(l.get("shots"), list) else [l.get("shots")] if l.get("shots") else []:
            nm = sh if isinstance(sh, str) else sh.get("clip")
            if nm in used:
                used[nm] += 1
    prev = None
    shots, lines = [], timing["lines"]
    for li, l in enumerate(cfg["lines"]):
        seg_s = 0.0 if li == 0 else lines[li]["start"]
        seg_e = lines[li + 1]["start"] if li + 1 < len(lines) else timing["total"]
        if l.get("hold") and shots:  # keep the previous shot running through this line
            shots[-1]["dur"] += seg_e - seg_s
            continue
        given = l.get("shots") or []
        if isinstance(given, (str, dict)):
            given = [given]
        if not given:  # auto: least-used clip that isn't the previous one
            pick = min((c.name for c in clips if c.name != prev or len(clips) == 1),
                       key=lambda n: used[n])
            used[pick] += 1
            given = [{"clip": pick}]
        n = len(given)
        for k, sh in enumerate(given):
            if isinstance(sh, str):
                sh = {"clip": sh}
            c = p / "clips" / sh["clip"]
            if not c.exists():  # fall back to the shared footage library
                c = ROOT / "library" / "clips" / sh["clip"]
            if not c.exists():
                sys.exit(f"line {li+1}: clip not found: {sh['clip']}")
            dur = (seg_e - seg_s) / n
            cdur = info(c)["duration"]
            start = sh.get("start")
            if start is None:
                start = max(0.0, (cdur - dur) / 2)
            prev = c.name
            shots.append({"clip": c, "start": float(start), "dur": dur,
                          "speed": float(sh.get("speed", cfg.get("speed", 1.0))), "line": li,
                          "sound": sh.get("sound", True)})
    return shots


def cmd_render(a):
    p, cfg = load(a.name)
    W, H = FORMATS[cfg["format"]]
    if a.draft:
        W, H = W // 2, H // 2
    build = p / "build"
    seg_dir = build / "segments"
    shutil.rmtree(seg_dir, ignore_errors=True)
    seg_dir.mkdir(parents=True)
    # final encode: careful; in-between files: fast but near-lossless (they're re-encoded)
    preset = ["-preset", "ultrafast", "-crf", "28"] if a.draft else ["-preset", "medium", "-b:v", "14M", "-maxrate", "20M", "-bufsize", "28M", "-profile:v", "high"]
    inter = ["-preset", "ultrafast", "-crf", "26"] if a.draft else ["-preset", "veryfast", "-crf", "12"]
    import time as _t
    t_start = _t.time()
    def stage(name):
        print(f"[{_t.time() - t_start:6.0f}s] {name}", flush=True)
    timing = get_timing(p, cfg)
    voff = float(cfg.get("voice_offset", 0) or 0)
    pauses = {int(k): float(v) for k, v in (cfg.get("pauses") or {}).items()}
    paced_vo = None
    if voff or pauses:  # designed pauses + cold open, baked into a paced voiceover
        vo0 = find_audio(p, cfg, "voiceover")
        if vo0:
            paced_vo = make_paced_voice(vo0, timing, pauses, voff, build / "voice_paced.wav")
        timing = paced_timing(timing, pauses, voff)
        voff = 0.0
    stage("timing ready")
    shots = plan_shots(p, cfg, timing)

    # 1. cut + reframe every shot to the same size/fps
    # transition: cut (hard cuts) | dissolve (soft cross-fades, dreamy)
    dissolve = cfg.get("transition", "cut") == "dissolve" and len(shots) > 1
    xd = float(cfg.get("dissolve_seconds", 0.6))
    xf = round(xd * FPS) if dissolve else 0  # extra frames each shot carries into the next
    frames_done, seg_frames, jobs = 0, [], []
    for i, sh in enumerate(shots):
        # snap to whole frames so the cuts stay in sync with the voiceover
        end_frame = round(sum(s["dur"] for s in shots[: i + 1]) * FPS)
        nframes = max(1, end_frame - frames_done)
        frames_done = end_frame
        tail = xf if i < len(shots) - 1 else 0
        seg_frames.append(nframes)
        dur = (nframes + tail) / FPS
        sp = sh["speed"]
        gf = clip_grade(sh["clip"], cfg, p)  # builds/caches the clip's LUT (sequential)
        D = nframes / FPS
        mv = shot_fx(sh, W, H, D)
        fades = ""
        if sh.get("fade_in"):
            fades += f",fade=t=in:st=0:d={sh['fade_in']}"
        if sh.get("fade_out"):
            fades += f",fade=t=out:st={max(0, D - sh['fade_out']):.3f}:d={sh['fade_out']}"
        pre = ""
        if sh.get("crop"):  # reframe: [x, y, width] as fractions of the frame (keeps the aspect)
            cx, cy, cw = sh["crop"]
            pre = f"crop=iw*{cw}:ih*{cw}:iw*{cx}:ih*{cy},"
        if sp < 0.8:  # real slow motion: optical-flow in-between frames
            base = (f"{pre}scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                    f"minterpolate=fps={FPS / sp:.3f}:mi_mode=mci:mc_mode=aobmc:vsbmc=1,setpts=PTS/{sp},")
        else:
            base = f"setpts=PTS/{sp},{pre}scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
        vf = (f"{base}{mv + ',' if mv else ''}{gf + ',' if gf else ''}fps={FPS},setsar=1,"
              f"format=yuv420p,tpad=stop_mode=clone:stop_duration={dur:.3f}{fades}")
        jobs.append((["ffmpeg", "-y", "-v", "error", "-ss", f"{sh['start']:.3f}", "-i", str(sh["clip"]),
                      "-vf", vf, "-frames:v", str(nframes + tail), "-an", "-c:v", "libx264", *inter,
                      str(seg_dir / f"{i:03d}.mp4")],
                     f"  shot {i+1}/{len(shots)}  line {sh['line']+1}  {sh['clip'].name} "
                     f"@{sh['start']:.1f}s  {nframes / FPS:.2f}s"))
    stage(f"colour LUTs ready, cutting {len(jobs)} shots")
    from concurrent.futures import ThreadPoolExecutor
    def cut(job):
        run(job[0])
        print(job[1], flush=True)
    with ThreadPoolExecutor(max_workers=2) as ex:  # ffmpeg is multi-threaded already
        list(ex.map(cut, jobs))
    stage("shots cut, joining")
    room = make_room_sound(shots, seg_frames, seg_dir, cfg) if not dissolve else None
    segs = sorted(seg_dir.glob("*.mp4"))
    raw = build / "picture.mp4"
    total = frames_done / FPS
    fin, fout = float(cfg.get("fade_in", 0)), float(cfg.get("fade_out", 0))
    ends = []
    if fin:
        ends.append(f"fade=t=in:st=0:d={fin}")
    if fout:
        ends.append(f"fade=t=out:st={max(0, total - fout):.3f}:d={fout}")
    if dissolve:
        ins = [x for f_ in segs for x in ("-i", str(f_))]
        chain, prev, off = [], "[0:v]", 0
        for i in range(1, len(segs)):
            off += seg_frames[i - 1] / FPS
            lab = f"[x{i}]"
            chain.append(f"{prev}[{i}:v]xfade=transition=fade:duration={xd}:offset={off:.3f}{lab}")
            prev = lab
        chain.append(f"{prev}{','.join(ends) or 'null'},format=yuv420p[v]")
        run(["ffmpeg", "-y", "-v", "error", *ins, "-filter_complex", ";".join(chain), "-map", "[v]",
             "-frames:v", str(frames_done), "-c:v", "libx264", *inter, str(raw)])
    else:
        lst = seg_dir / "list.txt"
        lst.write_text("".join(f"file '{f_.name}'\n" for f_ in segs))
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
             *(["-vf", ",".join(ends), "-c:v", "libx264", *inter] if ends else ["-c", "copy"]),
             str(raw)])

    # 2. captions + audio
    stage("picture joined, adding captions and sound")
    inputs = ["-i", str(raw)]
    vchain = "[0:v]"
    glow = float(cfg.get("glow", 0) or 0)
    if glow:  # soft halation around candles and lamps
        sg = max(4, W / 96)
        vchain = (f"[0:v]format=gbrp,split[gb0][gb1];[gb1]curves=all='0/0 0.55/0 1/1',gblur=sigma={sg:.0f}[gl];"
                  f"[gb0][gl]blend=all_mode=screen:all_opacity={glow}:shortest=1,format=yuv420p,")
    if cfg.get("caption_shade", 0):  # soft dark gradient under the subtitles
        bands, top = 10, 0.30
        for b in range(bands):
            y0 = H * (1 - top * (bands - b) / bands)
            vchain += f"drawbox=x=0:y={y0:.0f}:w=iw:h={H - y0:.0f}:color=black@{float(cfg['caption_shade']) / bands:.3f}:t=fill,"
    lb = float(cfg.get("letterbox", 0) or 0)
    if lb:  # cinema bars (e.g. 2.39); letterbox_ranges limits them to [[from, to], ...]
        bar = max(0, round((H - W / lb) / 2))
        rng = cfg.get("letterbox_ranges")
        en = (":enable='" + "+".join(f"between(t,{a0},{b0})" for a0, b0 in rng) + "'") if rng else ""
        vchain += (f"drawbox=x=0:y=0:w=iw:h={bar}:color=black:t=fill{en},"
                   f"drawbox=x=0:y=ih-{bar}:w=iw:h={bar}:color=black:t=fill{en},")
    if cfg["captions"] != "off":
        ass = build / "captions.ass"
        write_ass(ass, timing, cfg, *FORMATS[cfg["format"]])  # libass scales to output
        vchain += f"ass=filename={ass.as_posix()}:fontsdir={(ROOT / 'fonts').as_posix()}"
    else:
        vchain += "null"
    vchain += "[v]"
    vo = paced_vo or find_audio(p, cfg, "voiceover")
    mu = find_audio(p, cfg, "music")
    af, idx = [], 1
    if vo:
        inputs += ["-i", str(vo)]
        af.append(f"[{idx}:a]aresample=48000,loudnorm=I=-16:TP=-1.5,{f"adelay={int(voff*1000)}|{int(voff*1000)}," if voff else ""}apad,asplit[vo][vk]")
        vi = idx
        idx += 1
    if mu:
        inputs += ["-stream_loop", "-1", "-i", str(mu)]
        mvol = cfg["music_volume"] if vo else 0.8
        dips = cfg.get("music_dips") or []  # [[from, to, level], ...] smooth 0.5 s ramps
        dexpr = "*".join(f"(1-(1-{lv})*clip(min((t-{a0})/0.5,({b0}-t)/0.5),0,1))" for a0, b0, lv in dips)
        dipf = f"volume='{dexpr}':eval=frame," if dips else ""
        af.append(f"[{idx}:a]aresample=48000,volume={mvol},{dipf}"
                  f"afade=t=out:st={max(0, total-1.5):.2f}:d=1.5[mu]")
        idx += 1
    if vo and mu:
        af.append("[vo]asplit[vo1][vo2]")
        af.append("[mu][vo2]sidechaincompress=threshold=0.04:ratio=6:attack=30:release=400[duck]")
        af.append("[vo1][duck]amix=inputs=2:duration=first:normalize=0[a]")
    elif vo:
        af.append("[vo]anull[a]")
    elif mu:
        af.append("[mu]anull[a]")
    else:
        inputs += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        af.append(f"[{idx}:a]anull[a]")
        idx += 1
    if vo and not room:
        af.append("[vk]anullsink")
    if room:  # the clips' own sound (pages, typing, rain) under everything, ducked by the voice
        inputs += ["-i", str(room)]
        af[-1] = af[-1].rsplit("[a]", 1)[0] + "[a0]"
        if vo:
            af.append(f"[{idx}:a]aresample=48000,volume={float(cfg['room_sound'])}[rm0]")
            af.append("[rm0][vk]sidechaincompress=threshold=0.05:ratio=3:attack=40:release=600[rm]")
        else:
            af.append(f"[{idx}:a]aresample=48000,volume={float(cfg['room_sound'])}[rm]")
        af.append("[a0][rm]amix=inputs=2:duration=first:normalize=0[a]")
    ia = max(i for i, x in enumerate(af) if x.endswith("[a]"))
    af[ia] = af[ia][:-3] + "[amain]"
    labs = ["[amain]"]
    for k, cue in enumerate(cfg.get("sfx") or []):  # sound design: {file, at, gain (dB)}
        fp = ROOT / "library" / "sfx" / cue["file"]
        if not fp.exists() or float(cue["at"]) >= total:
            continue
        inputs += ["-i", str(fp)]
        ms = int(float(cue["at"]) * 1000)
        af.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                  f"volume={float(cue.get('gain', -14))}dB,adelay={ms}|{ms}[fx{k}]")
        labs.append(f"[fx{k}]")
        idx += 1
    master = f"aformat=channel_layouts=stereo,loudnorm=I={cfg.get('loudness', -14)}:TP=-1.0:LRA=11"
    if len(labs) > 1:
        af.append(f"{''.join(labs)}amix=inputs={len(labs)}:duration=first:normalize=0,{master},"
                  f"atrim=0:{total:.3f}[a]")
    else:
        af.append(f"[amain]{master},atrim=0:{total:.3f}[a]")  # finite audio: no end-of-stream stall
    out = p / "out" / (f"{a.name}{'-draft' if a.draft else ''}.mp4")
    out.parent.mkdir(exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", *inputs,
         "-filter_complex", ";".join([vchain] + af),
         "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
         "-c:v", "libx264", *preset, "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-ar", "48000", "-b:a", "192k", "-movflags", "+faststart", str(out)])
    stage("done")
    srt = out.with_suffix(".srt")  # subtitles file for YouTube (sentence by sentence)
    def st_(x):
        ms = int(round(x * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    srt.write_text("".join(f"{k}\n{st_(l['start'])} --> {st_(l['end'] + 0.2)}\n{txt}\n\n"
                           for k, (l, txt) in enumerate(zip(timing["lines"],
                                                            [x["text"] for x in cfg["lines"]]), 1)))
    r = write_chapters(p, cfg, timing)
    print(f"\nrendered {out}  ({total:.1f}s, {W}x{H})")
    if r:
        print("YouTube chapters (build/chapters.txt):\n" + r[0])
        for w in r[1]:
            print("  note:", w)


def frame_stats(img):
    """brightness, saturation and colour cast of an image (0-255 scale)."""
    from PIL import Image, ImageStat
    im = Image.open(img).convert("RGB")
    r, g, b = ImageStat.Stat(im).mean
    hsv = ImageStat.Stat(im.convert("HSV")).mean
    hist = im.convert("L").histogram()
    n = sum(hist)
    def pct(q):
        acc = 0
        for v, c in enumerate(hist):
            acc += c
            if acc >= n * q:
                return v
        return 255
    return {"bright": 0.299 * r + 0.587 * g + 0.114 * b, "sat": hsv[1],
            "warm": r - b, "green": g - (r + b) / 2,
            "contrast": pct(.95) - pct(.05)}


def grab(src, t, out, vf_extra=""):
    vf = "scale=360:640:force_original_aspect_ratio=increase,crop=360:640"
    if vf_extra:
        vf += "," + vf_extra
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(src), "-vf", vf,
         "-frames:v", "1", "-q:v", "3", str(out)])


def cmd_compare(a):
    from PIL import Image, ImageDraw
    p, cfg = load(a.name)
    tmp = p / "build" / "compare"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    refs = sorted(f for f in (ROOT / "references").glob("*")
                  if f.suffix.lower() in VIDEO_EXT | {".jpg", ".jpeg", ".png", ".webp"}
                  and not f.stem.endswith(("-frames", "_sheet")))
    if not refs:
        sys.exit(f"no reference videos/images in {ROOT/'references'}")
    ref_imgs, own_imgs = [], []
    for r in refs:
        if r.suffix.lower() in VIDEO_EXT:
            d = probe(r)["duration"]
            for k, frac in enumerate((0.2, 0.5, 0.8)):
                o = tmp / f"ref_{r.stem}_{k}.jpg"; grab(r, d * frac, o); ref_imgs.append(o)
        else:
            o = tmp / f"ref_{r.stem}.jpg"; grab(r, 0, o); ref_imgs.append(o)
    for c in clips_in(p):
        d = probe(c)["duration"]
        o = tmp / f"own_{c.stem}.jpg"; grab(c, d / 2, o, clip_grade(c, cfg, p)); own_imgs.append(o)
        o2 = tmp / f"raw_{c.stem}.jpg"; grab(c, d / 2, o2)
    def avg(imgs):
        st = [frame_stats(i) for i in imgs]
        return {k: sum(s[k] for s in st) / len(st) for k in st[0]}
    ra, oa = avg(ref_imgs), avg(own_imgs)
    raw = avg(sorted(tmp.glob("raw_*.jpg")))
    print(f"{'':12s}{'reference':>10s}{'yours raw':>11s}{'yours graded':>14s}")
    for k, label in [("bright", "brightness"), ("contrast", "contrast"), ("sat", "saturation"),
                     ("warm", "warmth(r-b)"), ("green", "green tint")]:
        print(f"{label:12s}{ra[k]:10.1f}{raw[k]:11.1f}{oa[k]:14.1f}")
    # sheet: references on top, your graded clips below
    cols = max(len(ref_imgs), len(own_imgs))
    tw, th = 180, 320
    sheet = Image.new("RGB", (cols * tw, 2 * th + 60), "black")
    dr = ImageDraw.Draw(sheet)
    dr.text((6, 4), "REFERENCE", fill="white")
    dr.text((6, th + 34), "YOUR CLIPS (graded)", fill="white")
    for row, imgs in ((0, ref_imgs), (1, own_imgs)):
        for i, im in enumerate(imgs):
            sheet.paste(Image.open(im).resize((tw, th)), (i * tw, 26 + row * (th + 30)))
    out = p / "build" / "compare.jpg"
    sheet.save(out, quality=88)
    print(f"\n{out}")


def cmd_frames(a):
    v = Path(a.video)
    dur = probe(v)["duration"]
    n = a.n
    out = v.with_name(v.stem + "-frames.jpg")
    if v.resolve().parent == (ROOT / "references").resolve():  # keep references/ clean
        (ROOT / "build").mkdir(exist_ok=True)
        out = ROOT / "build" / (v.stem + "-frames.jpg")
    times = [dur * (i + 0.5) / n for i in range(n)]
    sel = "+".join(f"lt(prev_t\\,{t:.3f})*gte(t\\,{t:.3f})" for t in times)
    cols = min(n, 4)
    rows = (n + cols - 1) // cols
    run(["ffmpeg", "-y", "-v", "error", "-i", str(v), "-vf",
         f"select='{sel}',scale=-2:480,tile={cols}x{rows}", "-frames:v", "1", "-vsync", "vfr", str(out)])
    print(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("new", "scan", "tts", "time", "lines"):
        s = sub.add_parser(name)
        s.add_argument("name")
    cv = sub.add_parser("cleanvoice", help="clean a phone-recorded voiceover")
    cv.add_argument("name")
    cv.add_argument("file")
    cv.add_argument("--max-pause", default="1.2", help="longest pause kept, seconds")
    vo = sub.add_parser("voice", help="make the AI voiceover from the script (free Kokoro voice)")
    vo.add_argument("name")
    vo.add_argument("--voice")
    vo.add_argument("--speed", type=float)
    vo.add_argument("--mine", action="store_true", help="use the creator's own cloned voice")
    sl = sub.add_parser("slowvoice", help="make an existing voiceover slower and calmer")
    sl.add_argument("name")
    sl.add_argument("--tempo", default="0.88", help="speech speed, 1 = unchanged")
    sl.add_argument("--pauses", default="1.7", help="pause length multiplier")
    mv = sub.add_parser("myvoice", help="store a sample of your own voice for cloning (private)")
    mv.add_argument("file")
    mv.add_argument("--start", type=float, help="seconds into the recording to start from")
    mv.add_argument("--seconds", type=float, default=12)
    im = sub.add_parser("import", help="create a project from the script chat's VIDEO block")
    im.add_argument("name")
    im.add_argument("file")
    r = sub.add_parser("render")
    r.add_argument("name")
    r.add_argument("--draft", action="store_true", help="half resolution, fast")
    f = sub.add_parser("frames")
    f.add_argument("video")
    f.add_argument("-n", type=int, default=8)
    c = sub.add_parser("compare", help="reference look vs your graded clips")
    c.add_argument("name")
    a = ap.parse_args()
    {"slowvoice": cmd_slowvoice, "myvoice": cmd_myvoice, "cleanvoice": cmd_cleanvoice, "voice": cmd_voice, "import": cmd_import, "lines": cmd_lines, "new": cmd_new, "scan": cmd_scan, "tts": cmd_tts, "time": cmd_time,
     "render": cmd_render, "frames": cmd_frames, "compare": cmd_compare}[a.cmd](a)


if __name__ == "__main__":
    main()
