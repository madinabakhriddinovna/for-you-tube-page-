#!/usr/bin/env python3
"""Brain Editor: turns real footage + a script (+ optional voiceover/music)
into a finished YouTube Short or long-form video.

Commands:
  new <name>              create projects/<name>/ with a project.yaml template
  scan <name>             probe clips and make thumbnail strips (thumbs/)
  tts <name>              placeholder robot voiceover from the script (testing only)
  lines <name>            write the script lines from the voiceover (no script needed)
  time <name>             compute line/word timings (from voiceover if present)
  render <name> [--draft] build the video into projects/<name>/out/
  frames <video>          make a still-frame sheet of a finished video for review
  compare <name>          reference videos (references/) vs your graded clips
"""
import argparse, difflib, json, random, re, shutil, subprocess, sys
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
format: short          # short = 1080x1920 vertical, long = 1920x1080
voiceover: auto        # auto = first audio file named voiceover.* in audio/, or none
music: auto            # auto = first audio file named music.* in audio/, or none
music_volume: 0.15     # music level under a voiceover (0-1)
captions: words        # words = 2-3 word pop captions, lines = whole line, off
caption_style: minimal # minimal = small cream text, fades (channel default); bold = big yellow pop
uppercase: false
pace_wps: 2.6          # reading speed (words/sec) when there is no voiceover
whisper_model: small   # speech-to-text model for timing the voiceover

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
    cfg.setdefault("format", "short")
    cfg.setdefault("captions", "words")
    cfg.setdefault("music_volume", 0.15)
    cfg.setdefault("pace_wps", 2.6)
    cfg.setdefault("whisper_model", "small")
    cfg.setdefault("uppercase", False)
    style = ROOT / "style.yaml"
    base = (yaml.safe_load(style.read_text()) or {}).get("grade", {}) if style.exists() else {}
    cfg["grade"] = {**(base or {}), **(cfg.get("grade") or {})}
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
    if val == "auto":
        for f in sorted((p / "audio").glob(f"{key}.*")):
            if f.suffix.lower() in AUDIO_EXT or f.suffix.lower() in VIDEO_EXT:
                return f
        return None
    f = p / val
    if not f.exists():
        sys.exit(f"{key} file not found: {f}")
    return f


def clips_in(p):
    return sorted(f for f in (p / "clips").iterdir() if f.suffix.lower() in VIDEO_EXT)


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


def cmd_time(a):
    p, cfg = load(a.name)
    d = compute_timing(p, cfg)
    for l, txt in zip(d["lines"], d["script"]):
        print(f"{l['start']:6.2f}-{l['end']:6.2f}  {txt}")
    print(f"total {d['total']:.2f}s")


def get_timing(p, cfg):
    f = p / "build" / "timing.json"
    if f.exists():
        d = json.loads(f.read_text())
        vo = find_audio(p, cfg, "voiceover")
        if d["script"] == [l["text"] for l in cfg["lines"]] and d["voiceover"] == (str(vo) if vo else None):
            return d
    return compute_timing(p, cfg)


# ---------------------------------------------------------------- captions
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


def write_ass(path, timing, cfg, W, H):
    short = cfg["format"] == "short"
    minimal = cfg.get("caption_style", "minimal") == "minimal"
    size = (76 if minimal else 124) if short else (48 if minimal else 76)
    margin_v = (520 if minimal else 600) if short else 100
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{"Inter SemiBold" if minimal else "Inter ExtraBold"},{size},{"&H00DCEBF2" if minimal else "&H00FFFFFF"},&H00FFFFFF,&H00000000,{"&HA0000000" if minimal else "&H80000000"},0,0,0,0,100,100,{4 if minimal else 0},0,1,{0 if minimal else 7},{3 if minimal else 2},2,90,90,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    hl = "{\\c&H3DD9FF&}"  # warm yellow highlight (BGR)
    if minimal:  # quiet captions: whole phrase in cream, no word highlight, soft fade
        cfg = {**cfg, "captions": "lines" if cfg["captions"] != "off" else "off"}
    esc = lambda s: s.replace("{", "(").replace("}", ")").replace("\\", "/")
    up = (lambda s: s.upper()) if cfg["uppercase"] else (lambda s: s)
    ev = []
    for li, line in enumerate(timing["lines"]):
        nxt = timing["lines"][li + 1]["start"] if li + 1 < len(timing["lines"]) else timing["total"]
        line_end = min(line["end"] + 0.35, nxt)
        if cfg["captions"] == "lines":
            txt = esc(up(" ".join(w["w"] for w in line["words"])))
            if minimal:
                txt = "{\\fad(180,180)}" + txt
            ev.append((line["start"], line_end, txt))
            continue
        chunks = chunk_words(line["words"])
        for ci, ch in enumerate(chunks):
            ch_end = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else line_end
            for wi, w in enumerate(ch):
                s = w["s"] if wi else ch[0]["s"]
                e = ch[wi + 1]["s"] if wi + 1 < len(ch) else ch_end
                parts = [(hl + esc(up(x["w"])) + "{\\c&HFFFFFF&}") if k == wi else esc(up(x["w"]))
                         for k, x in enumerate(ch)]
                pop = "{\\fscx92\\fscy92\\t(0,80,\\fscx100\\fscy100)}" if wi == 0 else ""
                ev.append((s, e, pop + " ".join(parts)))
    body = "".join(f"Dialogue: 0,{ass_time(s)},{ass_time(e)},Cap,,0,0,0,,{t}\n"
                   for s, e, t in ev if e > s)
    path.write_text(hdr + body)


# ---------------------------------------------------------------- render
def plan_shots(p, cfg, timing):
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
            if not c.exists():
                sys.exit(f"line {li+1}: clip not found: {sh['clip']}")
            dur = (seg_e - seg_s) / n
            cdur = info(c)["duration"]
            start = sh.get("start")
            if start is None:
                start = max(0.0, (cdur - dur) / 2)
            prev = c.name
            shots.append({"clip": c, "start": float(start), "dur": dur,
                          "speed": float(sh.get("speed", 1.0)), "line": li})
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
    timing = get_timing(p, cfg)
    shots = plan_shots(p, cfg, timing)
    preset = ["-preset", "ultrafast", "-crf", "28"] if a.draft else ["-preset", "medium", "-crf", "18"]

    # 1. cut + reframe every shot to the same size/fps
    frames_done = 0
    for i, sh in enumerate(shots):
        # snap to whole frames so the cuts stay in sync with the voiceover
        end_frame = round(sum(s["dur"] for s in shots[: i + 1]) * FPS)
        nframes = max(1, end_frame - frames_done)
        frames_done = end_frame
        dur = nframes / FPS
        sp = sh["speed"]
        gf = clip_grade(sh["clip"], cfg, p)
        vf = (f"setpts=PTS/{sp},scale={W}:{H}:force_original_aspect_ratio=increase,"
              f"crop={W}:{H},{gf + ',' if gf else ''}fps={FPS},setsar=1,format=yuv420p,"
              f"tpad=stop_mode=clone:stop_duration={dur:.3f}")
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{sh['start']:.3f}", "-i", str(sh["clip"]),
             "-vf", vf, "-frames:v", str(nframes), "-an", "-c:v", "libx264", *preset,
             str(seg_dir / f"{i:03d}.mp4")])
        print(f"  shot {i+1}/{len(shots)}  line {sh['line']+1}  {sh['clip'].name} "
              f"@{sh['start']:.1f}s  {dur:.2f}s")
    lst = seg_dir / "list.txt"
    lst.write_text("".join(f"file '{f.name}'\n" for f in sorted(seg_dir.glob("*.mp4"))))
    raw = build / "picture.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c", "copy", str(raw)])

    # 2. captions + audio
    total = frames_done / FPS
    inputs = ["-i", str(raw)]
    vchain = "[0:v]"
    if cfg["captions"] != "off":
        ass = build / "captions.ass"
        write_ass(ass, timing, cfg, *FORMATS[cfg["format"]])  # libass scales to output
        vchain += f"ass={ass.as_posix()}"
    else:
        vchain += "null"
    vchain += "[v]"
    vo = find_audio(p, cfg, "voiceover")
    mu = find_audio(p, cfg, "music")
    af, idx = [], 1
    if vo:
        inputs += ["-i", str(vo)]
        af.append(f"[{idx}:a]aresample=48000,loudnorm=I=-16:TP=-1.5,apad[vo]")
        vi = idx
        idx += 1
    if mu:
        inputs += ["-stream_loop", "-1", "-i", str(mu)]
        mvol = cfg["music_volume"] if vo else 0.8
        af.append(f"[{idx}:a]aresample=48000,volume={mvol},"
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
    out = p / "out" / (f"{a.name}{'-draft' if a.draft else ''}.mp4")
    out.parent.mkdir(exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", *inputs,
         "-filter_complex", ";".join([vchain] + af),
         "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
         "-c:v", "libx264", *preset, "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-ar", "48000", "-b:a", "192k", "-movflags", "+faststart", str(out)])
    print(f"\nrendered {out}  ({total:.1f}s, {W}x{H})")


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
    r = sub.add_parser("render")
    r.add_argument("name")
    r.add_argument("--draft", action="store_true", help="half resolution, fast")
    f = sub.add_parser("frames")
    f.add_argument("video")
    f.add_argument("-n", type=int, default=8)
    c = sub.add_parser("compare", help="reference look vs your graded clips")
    c.add_argument("name")
    a = ap.parse_args()
    {"lines": cmd_lines, "new": cmd_new, "scan": cmd_scan, "tts": cmd_tts, "time": cmd_time,
     "render": cmd_render, "frames": cmd_frames, "compare": cmd_compare}[a.cmd](a)


if __name__ == "__main__":
    main()
