---
name: color-grade
description: Colour-grade the creator's footage to the channel look (dark, moody, teal/green shadows, warm amber light, rich warm reds, deep blacks), learned from the reference videos in references/. Use whenever the creator asks to colour grade, colour correct, "make it look like my references", match a clip's colours, fix footage that looks flat/washed-out/too bright/too cool, export a LUT, or add/replace reference videos for the look.
---

# Colour grading

The channel look comes from the creator's reference videos in `references/`
(currently 5 reels from a fashion brand, used for the look only: never put their
footage in a video, never commit them). Measured look: very dark overall
(~80% of the frame in shadow), deep green/teal walls and shadows, warm amber
practical lamps, warm skin and rich red/rust tones against the teal, deep blacks,
soft contrast, little on-screen text.

The script is `.claude/skills/color-grade/scripts/grade.py` (run from the repo root).

## Grade a clip (main use)

```bash
python3 .claude/skills/color-grade/scripts/grade.py match <clip> --finish
```

- Measures the clip and the references in Lab colour space and bakes a
  colour-transfer 3D LUT (`<clip>_graded.cube`) that moves brightness, contrast,
  colour cast and colourfulness toward the references; `--finish` adds the
  vignette and grain from `style.yaml`.
- Writes `<clip>_graded.mp4` (audio kept) and `<clip>_graded_sheet.jpg`
  (BEFORE / AFTER / REFERENCE rows) and prints the numbers.
- **Always look at the sheet** before handing it over. Check: skin still looks
  like skin (not grey/orange), blacks deep but not crushed into a flat blob,
  no strong magenta or green cast, the AFTER row reads as the same world as
  the REFERENCE row.
- Too strong / too dark → `--strength 0.6`. Too weak → `--strength 0.9`.
  Default 0.8. Strength 1.0 can look forced on footage shot in very different
  light (e.g. bright daylight outdoors).

Other commands:
- `apply <clip>`: the fixed channel grade from `style.yaml` (same for every clip).
  The auto-match usually works better on real footage; use this only when the
  creator wants identical settings everywhere.
- `lut <clip> -o look.cube`: only the LUT, to use in CapCut / Premiere / DaVinci.
- `sheet <clip> <graded>`: comparison sheet for any two versions.

## In the editor

`style.yaml` → `grade: match: true` (the default) makes `editor.py render` colour-match
every clip on its own (LUTs cached in `projects/<name>/build/luts/`), then add
vignette + grain. `match_strength` sets the strength. A project's `grade:` block
overrides this for one video. `python3 editor.py compare <name>` shows references
vs. graded clips.

## When the creator sends new reference videos

1. Uploads arrive under `/root/.claude/uploads/...`; Instagram links can be fetched
   with `yt-dlp` into `references/` (Instagram video hosts vary; a blocked host
   needs adding to the environment).
2. Copy them into `references/` (check with `md5sum` that it isn't a duplicate).
3. Look at them: `python3 editor.py frames references/<file> -n 8` (sheet goes to
   `build/`), and describe the look in `CLAUDE.md` → "Creator preferences".
4. Re-grade a test clip with `match` and compare the sheet against before.
   References that are very different from each other average into a muddy
   look: tell the creator if one doesn't fit the rest.

## Tips for the creator (to get closer in camera)

Film indoors with warm lamps on and the main ceiling light off, near dark green,
wood or deep red; avoid mixing daylight and lamp light in one shot; slightly
underexpose (darker is easier to grade than blown-out); move slowly.
