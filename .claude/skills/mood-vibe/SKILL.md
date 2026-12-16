---
name: mood-vibe
description: Set the mood and vibe of a video: pacing, slow motion, transitions (cuts vs soft dissolves), fades, music choice and level, and which kind of shots to pick, so it feels like the channel (calm, dreamy, old-world, authentic). Use when the creator talks about mood, vibe, feeling, aesthetic, "make it calmer/dreamier/cozier", music, transitions, pacing or speed.
---

# Mood & vibe

The channel feel (from the reference reels): **calm, dreamy, old-world,
unhurried.** Long gentle shots, warm lamp light in dark rooms, almost no text,
nothing that shouts. Colour is the **color-grade** skill and text is the
**captions** skill; this skill is about everything around them.

> **Creator feedback (2026-12-16): dissolves between shots looked "messy".** All
> vibes use clean cuts; calm comes from long shots and slow motion, not cross-fades.
> Only use `transition: dissolve` if the creator asks for it.

## Vibes (one word in `project.yaml`: `vibe: <name>`)

| vibe | captions | motion | transitions | music |
|---|---|---|---|---|
| `old-world` (**channel default**, in `style.yaml`) | serif | slow-mo 0.9 | clean cuts, fade in/out | soft piano, strings, cello |
| `quiet-diary` (personal life) | whisper, lowercase | slow-mo 0.85 | clean cuts, long fades | lo-fi, ambient, room tone / rain |
| `late-night` (thoughts, feelings) | serif-italic, middle | slow-mo 0.8 | clean cuts, 2 s fade out | ambient drone, felt piano |
| `curious` (brain facts, lighter) | minimal | real time | clean cuts | light piano, plucks, music box |
| `punchy` (only if asked) | bold word-pop | real time | hard cuts | upbeat |

Any single key can still be set by hand in the project (it wins over the vibe):
`transition: cut|dissolve` · `dissolve_seconds` · `speed` (per shot too:
`speed: 0.5` on one shot) · `fade_in` · `fade_out` · `music_volume`.

## Pick the vibe from the script

- Science fact, curious tone → `curious` (or channel default).
- The creator's own day, routine, small moments → `quiet-diary`.
- Emotions, loneliness, overthinking, night, rest → `late-night`.
- Everything else → leave the channel default (`old-world`).
Tell the creator which vibe you chose and why, in one line.

## Shots that carry the vibe

Prefer (footage-library tags/light): warm lamps, dusk/night windows, candles,
fabric, wood, books, hands doing slow things, steam from a cup, plants, rain,
slow walking from behind. Avoid: bright flat daylight next to dark shots, fast
shaky movement, screens with readable text, faces looking into the lens.
Slow motion (`speed` < 1) needs footage with real motion; on a static shot it
does nothing, so use it on movement (hair, fabric, walking, pouring).

## Music

- The creator supplies music, or you suggest where to get it. **Safe for YouTube:**
  YouTube Audio Library (in YouTube Studio → Audio library, filter by mood
  "Calm"/"Dramatic"/"Romantic"/"Sad", genre "Ambient"/"Classical"/"Cinematic"),
  Pixabay Music. Incompetech (Kevin MacLeod) is fine but needs a credit line
  in the description. Never use commercial songs.
- Save as `projects/<slug>/audio/music.<ext>`; it's ducked under the voice
  automatically and fades out with the video.
- Tempo: slow (60–80 BPM), few instruments, no vocals under a voiceover.
- Level: 0.12–0.16 under voice. Without a voiceover the music plays at full level.

## Check the vibe

After a draft, watch the frame sheet *and* think about the rhythm: do shots
change roughly with the sentences? Is anything jarring (a bright shot, a
fast cut, a loud music start)? Fix that before showing the creator. Their
reactions ("too slow", "dreamier") go into `CLAUDE.md` → Creator preferences,
and if it's a lasting change, into `style.yaml` → `video:`.
