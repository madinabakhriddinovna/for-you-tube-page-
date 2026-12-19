"""Edit decision list for "The thing listening to you right now" (first video).

Follows EDITOR_BRIEF (Brain and Beyond): designed pauses, shots cut on the word,
3-5 s shots with motion on every one, keyword titles, sound design, 20 s end card.
Everything is anchored to line numbers, so when the final voice arrives:
    python3 editor.py time thing-listening && python3 projects/thing-listening/plan.py
rebuilds the whole edit on the new word timings. Writes project.yaml and EDL.md.
"""
import json, sys
from pathlib import Path

P = Path(__file__).resolve().parent
sys.path.insert(0, str(P.parent.parent))
import yaml
import editor  # noqa: E402

OFF = 0.0  # the voiceover already has its 1.5 s lead-in
PAUSES = {  # silence (s) BEFORE line n
    3: 0.8,    # after "And it's not your ears." music drops out
    5: 1.0,    # after "complete darkness"
    10: 1.2,   # riser stops -> silence -> "It's your brain."
    11: 0.8,   # let the reveal land
    13: 2.0,   # "Think about that for a moment." -> 2 s, room tone + one piano note
    21: 0.8,   # before "And here's the strange part."
    23: 1.2,   # section break -> dip to black
    30: 1.0,   # section break
    32: 0.6, 33: 0.6, 34: 0.6, 35: 0.6,   # a breath after each question
    41: 1.0,   # after "kinder to yourself"
    44: 0.8,   # teaser
    45: 0.6,
}
KEYWORDS = {3: "1.4 KG", 4: "COMPLETE DARKNESS", 10: "IT'S YOUR BRAIN.", 31: "WHY DO WE DREAM?"}
HIDE_CAPTION = {4, 10, 31}   # the keyword title says the same words

# shot groups: (first line, [(clip, in, out, opts), ...]); each group runs until the next
# group's first word, its shots fitted to that span (cut on the word).
G = [
    (1, [("IMG_5590.MOV", 2.6, 6.6, dict(gain=3, fade_in=1.0, fx="push 0.04")),           # match strike
         ("IMG_5590.MOV", 7.0, 10.5, dict(gain=2, fx="push 0.06"))]),                     # candle catches
    (3, [("IMG_5593.MOV", 10.5, 15.5, dict(fx="push 0.05")),                              # wide: she walks in
         ("IMG_5595.MOV", 2.0, 5.0, dict(fx="left 0.04"))]),
    (4, [("IMG_5590.MOV", 19.0, 24.0, dict(fx="push 0.07", fade_out=0.9))]),              # candles dip to dark
    (5, [("IMG_5589.MOV", 19.0, 23.0, dict(crop=[0.22, 0.28, 0.36], fx="push 0.05", fade_in=0.5))]),  # macro flame
    (6, [("IMG_5598.MOV", 4.0, 8.0, dict(fx="breathe", gain=0.25))]),                     # sound fades away
    (7, [("IMG_5599.MOV", 3.5, 8.3, dict(fx="right 0.03"))]),                             # loved
    (8, [("IMG_5603.MOV", 27.0, 29.6, dict(gain=2, fx="push 0.04"))]),                    # feared
    (9, [("IMG_5605.MOV", 10.6, 13.2, dict(speed=0.6, gain=1.5, fx="push 0.05"))]),       # remember (slow-mo)
    (10, [("IMG_5593.MOV", 1.0, 4.5, dict(crop=[0.12, 0.12, 0.6], fx="push 0.07"))]),     # IT'S YOUR BRAIN.
    (11, [("IMG_5599.MOV", 18.5, 23.3, dict(gain=1.5, fx="left 0.03"))]),
    (12, [("IMG_5604.mov", 131.0, 137.0, dict(gain=2, fx="push 0.05"))]),                 # think about that
    (13, [("IMG_5625.MOV", 12.0, 15.6, dict(gain=2, fx="push 0.04"))]),                   # light of a lamp
    (14, [("IMG_5605.MOV", 20.0, 23.0, dict(gain=2.5, fx="right 0.03"))]),                # rain on the window
    (15, [("IMG_5603.MOV", 40.0, 44.0, dict(gain=1.5, fx="push 0.04"))]),                 # never touches
    (16, [("IMG_5606.MOV", 0.0, 1.8, dict(fx="right 0.05")),                              # tiny signals
          ("IMG_5611.MOV", 0.0, 2.2, dict(fx="push 0.05"))]),
    (17, [("IMG_5606.MOV", 43.5, 48.5, dict(fx="pull 0.14"))]),                           # builds your whole world
    (18, [("IMG_5594.MOV", 0.0, 2.6, dict(fx="push 0.05"))]),                             # the warm light
    (19, [("IMG_5630.MOV", 15.5, 18.4, dict(fx="push 0.04"))]),                           # the taste
    (20, [("IMG_5594.MOV", 9.0, 12.2, dict(fx="breathe"))]),                              # the voice: her silhouette
    (21, [("IMG_5603.MOV", 9.0, 12.2, dict(gain=1.5))]),                                  # the strange part
    (22, [("IMG_5606.MOV", 23.0, 28.5, dict(fx="push 0.06", fade_out=0.6))]),             # never stop to ask
    (23, [("IMG_5611.MOV", 2.5, 7.0, dict(fade_in=0.6, fx="push 0.03")),                  # Hi, I'm Madina
          ("IMG_5611.MOV", 11.0, 15.0, dict(fx="right 0.03")),
          ("IMG_5614.MOV", 42.0, 46.5, dict(crop=[0.15, 0.5, 0.5], gain=1.5, fx="push 0.03")),  # label cropped out
          ("IMG_5616.MOV", 3.0, 6.2, dict(speed=0.6, fx="push 0.04")),                    # blueberry, slow-mo
          ("IMG_5616.MOV", 40.5, 44.5, dict(fx="left 0.03")),
          ("IMG_5617.MOV", 3.0, 7.5, dict(fx="push 0.03")),
          ("IMG_5619.MOV", 2.5, 9.9, dict(gain=1.5, fade_out=0.6))]),                     # leaves with the plate
    (30, [("IMG_5629.MOV", 0.5, 5.5, dict(fade_in=0.6, fx="push 0.03"))]),               # at the desk (no mirror face)
    (31, [("IMG_5625.MOV", 12.4, 15.6, dict(gain=2, fx="push 0.05"))]),                   # dream: first light
    (32, [("IMG_5625.MOV", 19.0, 22.6, dict(gain=2, fx="left 0.03"))]),
    (33, [("IMG_5627.MOV", 2.5, 6.2, dict(fx="push 0.04"))]),                             # tired: plate down
    (34, [("IMG_5631-crop.mov", 9.5, 13.8, dict(gain=1.5, fx="push 0.03"))]),             # plan: laptop opens
    (35, [("IMG_5630.MOV", 0.0, 3.0, dict(fx="push 0.05"))]),
    (36, [("IMG_5630.MOV", 9.5, 12.5, dict(fx="right 0.03"))]),                           # sleep
    (37, [("IMG_5630.MOV", 15.5, 17.8, {})]),                                             # mood
    (38, [("IMG_5630.MOV", 19.5, 22.4, dict(fx="push 0.03"))]),                           # habits
    (39, [("IMG_5628.MOV", 0.5, 3.6, dict(fx="pull 0.06"))]),                             # ordinary day
    (40, [("IMG_5625.MOV", 26.0, 30.5, dict(fx="push 0.05")),                             # kinder to yourself
          ("IMG_5628.MOV", 3.6, 8.6, dict(fx="breathe"))]),
    (41, [("IMG_5631-crop.mov", 0.0, 3.6, dict(fx="push 0.04"))]),                        # where it begins
    (42, [("IMG_5590.MOV", 19.0, 24.5, dict(fx="push 0.06"))]),                           # start with tonight
    (43, [("IMG_5589.MOV", 19.5, 23.0, dict(crop=[0.22, 0.28, 0.36], fx="push 0.05", fade_out=1.0))]),  # close your eyes
    (44, [("IMG_5593.MOV", 1.0, 5.5, dict(fade_in=0.8, fx="push 0.05"))]),                # next time
    (45, [("IMG_5630.MOV", 23.0, 28.0, dict(fx="push 0.04", fade_out=0.8))]),             # stay a while
]
END_CARD = ("endcard.mp4", 0.0, 20.0, dict(fade_in=0.8, sound=False))


def main():
    p, cfg = editor.load("thing-listening")
    timing = json.loads((P / "build" / "timing.json").read_text())
    t = editor.paced_timing(timing, PAUSES, OFF)
    L = t["lines"]
    st = lambda n: L[n - 1]["start"]          # paced start of line n (1-based)
    en = lambda n: L[n - 1]["end"]
    nlines = len(L)
    voice_end = en(nlines) + 0.6
    bounds = [0.0] + [max(0.0, st(a) - 0.04) for a, _ in G[1:]] + [voice_end]

    edit, rows = [], []
    for gi, (a, shots) in enumerate(G):
        span = bounds[gi + 1] - bounds[gi]
        nat = sum((o - i) / x.get("speed", 1.0) for _, i, o, x in shots)
        f = span / nat
        t0 = bounds[gi]
        for clip, i, o, x in shots:
            o2 = i + (o - i) * f
            d = dict(clip=clip, **{"in": round(i, 3), "out": round(o2, 3)})
            d.update(x)
            edit.append(d)
            dur = (o2 - i) / x.get("speed", 1.0)
            rows.append((t0, dur, clip, i, o2, x, a))
            t0 += dur
        if f < 0.7 or f > 1.35:
            print(f"  note: group at line {a} stretched x{f:.2f}")
    c, i, o, x = END_CARD
    edit.append(dict(clip=c, **{"in": i, "out": o}, **x))
    rows.append((voice_end, o - i, c, i, o, x, None))
    total = voice_end + (o - i)

    kw = [dict(text=v, at=round(st(n) + 0.15, 2), dur=2.8 if n != 10 else 3.4) for n, v in KEYWORDS.items()]
    sfx = [dict(file="drone.wav", at=0.0, gain=-15)]
    sfx += [dict(file="shimmer.wav", at=k["at"], gain=-24) for k in kw]
    sfx += [dict(file="boom.wav", at=round(st(3) + 0.1, 2), gain=-20),
            dict(file="riser.wav", at=round(st(10) - PAUSES[10] - 2.2, 2), gain=-15),
            dict(file="boom.wav", at=round(st(10), 2), gain=-7),
            dict(file="piano.wav", at=round(st(13) - PAUSES[13] + 0.2, 2), gain=-13),
            dict(file="ping.wav", at=round(st(16) + 1.6, 2), gain=-17),
            dict(file="ping.wav", at=round(st(16) + 2.3, 2), gain=-22),
            dict(file="swell.wav", at=round(st(23) - 5.0, 2), gain=-18),
            dict(file="whoosh.wav", at=round(st(23) - 0.7, 2), gain=-16),
            dict(file="boom.wav", at=round(st(30), 2), gain=-20),
            dict(file="whoosh.wav", at=round(st(30) - 0.7, 2), gain=-18),
            dict(file="piano.wav", at=round(st(40) + 0.3, 2), gain=-16),
            dict(file="whoosh.wav", at=round(st(42) - 0.6, 2), gain=-20),
            dict(file="boom.wav", at=round(st(44), 2), gain=-21),
            dict(file="drone.wav", at=round(voice_end - 2, 2), gain=-20)]
    dips = [[round(st(3) - PAUSES[3] - 0.2, 2), round(st(3) + 0.4, 2), 0.0],     # "not your ears" -> out
            [round(st(6), 2), round(en(6), 2), 0.15],                           # never heard a sound
            [round(st(10) - PAUSES[10] - 0.1, 2), round(en(10) + 0.5, 2), 0.0],  # the reveal
            [round(st(13) - PAUSES[13], 2), round(st(13), 2), 0.12]]            # think about that

    y = yaml.safe_load((P / "project.yaml").read_text())
    for k, l in enumerate(y["lines"]):
        l.pop("caption", None)
        if k + 1 in HIDE_CAPTION:
            l["caption"] = False
    y.update(edit=edit, voice_offset=OFF, pauses=PAUSES, keywords=kw, sfx=sfx, music_dips=dips,
             letterbox=2.39, letterbox_ranges=[[0, round(st(12) - 0.04, 2)], [round(st(42) - 0.04, 2), round(total, 2)]],
             glow=0.25, caption_size=1.3, caption_shade=0.35, loudness=-14)
    (P / "project.yaml").write_text(yaml.safe_dump(y, sort_keys=False, allow_unicode=True, width=200))

    script = [l["text"] for l in y["lines"]]
    md = ["# Edit decision list: The thing listening to you right now", "",
          f"Total {total:.1f} s ({int(total // 60)}:{total % 60:04.1f}), {len(edit)} shots, "
          f"{len(PAUSES)} designed pauses, {len(kw)} keyword titles, {len(sfx)} sound cues.", "",
          "| # | Time | Length | Line | Shot (clip @ in-out) | Move | Notes |", "|---|---|---|---|---|---|---|"]
    for k, (t0, dur, clip, i, o, x, a) in enumerate(rows, 1):
        line = script[a - 1][:48] if a else "END CARD (20 s, end-screen space)"
        notes = []
        if x.get("speed", 1) < 1: notes.append(f"slow-mo {x['speed']}")
        if x.get("crop"): notes.append("reframed")
        if x.get("fade_in"): notes.append("from black")
        if x.get("fade_out"): notes.append("to black")
        if x.get("gain", 1) > 1: notes.append("own sound up")
        md.append(f"| {k} | {editor.fmt_ts(t0)} | {dur:.1f}s | {line} | {clip.replace('.MOV','').replace('.mov','')} @{i:.1f}-{o:.1f} | {x.get('fx','-')} | {', '.join(notes)} |")
    md += ["", "## Pauses (silence before the line)", ""]
    md += [f"- {editor.fmt_ts(st(n))} {PAUSES[n]} s before \"{script[n-1]}\"" for n in sorted(PAUSES)]
    md += ["", "## Keyword titles", ""] + [f"- {editor.fmt_ts(k['at'])} {k['text']}" for k in kw]
    md += ["", "## Sound cues", ""] + [f"- {editor.fmt_ts(s_['at'])} {s_['file']} ({s_['gain']} dB)" for s_ in sfx]
    (P / "EDL.md").write_text("\n".join(md) + "\n")
    print(f"{len(edit)} shots, total {total:.1f}s; wrote project.yaml and EDL.md")


if __name__ == "__main__":
    main()
