---
name: captions
description: Choose, preview and adjust the on-screen captions of the creator's videos: style (font, size, colour), position, case, phrase breaks, spelling and timing. Use when the creator mentions captions, subtitles, text on screen, font, "make the text bigger/smaller/prettier", or picks a caption look for the channel or a video.
---

# Captions

Captions are timed to the voiceover word by word (`editor.py time`) and drawn by
`editor.py render`. The look is set by a few keys: channel default in
`style.yaml` → `video:`, overridable per video in `project.yaml`.

## Styles (`caption_style`)

| style | look | fits |
|---|---|---|
| `serif` (**channel default**) | elegant Cormorant Garamond, warm cream, soft fade | old-world, moody, the reference look |
| `serif-italic` | same, italic: more poetic / intimate | late-night thoughts, quotes, feelings |
| `minimal` | small clean Inter sans, cream, letter-spaced | science facts, clear and modern |
| `whisper` | small, light, lowercase, airy, see-through | diary, personal life, inner voice |
| `bold` | big ExtraBold, word-by-word yellow pop | fast/viral style (not the channel's usual) |

Other keys: `caption_position: low|middle|high` · `caption_size: 1.0`
(1.2 = 20% bigger) · `caption_case: auto|normal|lower|upper` (auto = the style's own) ·
`captions: words` (phrase by phrase, the default) `| lines` (whole line) `| off`.
Fonts live in `fonts/` (OFL licensed, `fonts/OFL.txt`); add a new font file
there and a new entry in `CAPTION_STYLES` in `editor.py` to make another style.

## Preview before choosing

```bash
python3 .claude/skills/captions/scripts/preview.py --bg <clip-or-reference> --t <seconds> \
    --text "<a real line from the script>" [--styles serif,whisper] [--position middle] [--size 1.1]
```
Writes `build/caption-styles.jpg`, every style side by side on that frame.
**Look at it**, then send it to the creator (SendUserFile) when they're choosing.

## Rules that keep captions good

- Captions use the script's spelling (yaml lines), timed by the voice. If
  a word looks wrong, fix the line text, not the timing.
- Long lines split into balanced phrases at commas/full stops (≤ ~40 chars);
  if a split still reads badly, break the sentence into two yaml lines.
- Never over a face or a bright lamp: check the draft frame sheet; move with
  `caption_position` for that video if needed.
- Readability on a phone: if text disappears on a busy/bright shot, raise
  `caption_size` to 1.1–1.2 rather than switching to a heavy style.
- One style per video. The channel stays consistent: change the default in
  `style.yaml` only when the creator decides to, and note it in `CLAUDE.md`.
