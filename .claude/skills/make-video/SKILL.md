---
name: make-video
description: Make a finished YouTube video (long-form 16:9 by default, or a Short) from the creator's script, AI voiceover and own footage, in the channel style. Use when the creator says to make/edit/render a video, sends a voiceover for a video, asks for a draft or changes to a draft ("cut faster", "captions bigger", "use another shot"). Runs the whole pipeline with editor.py and the other skills.
---

# Make a video

Pipeline: **script → voiceover → shots → colour → draft → feedback → final**.
`editor.py` does the mechanical work; you make the creative decisions and
check every result by looking at it. Always run from the repo root.

## 1. Project and script
- The creator usually brings a **VIDEO block** from the script chat. Save it to a
  file and run `python3 editor.py import <slug> <file>` (slug short, lowercase,
  e.g. `quiet-evenings`): it writes `project.yaml` (lines, chapters, vibe,
  title) and `notes.md` (titles, sources, shot list, description draft). Check
  the printed word count (3–4 min ≈ 400–520 words) and chapters.
- Without a block: `python3 editor.py new <slug>`.
- Script lines come from the **write-script** skill. If the creator only sent a
  voiceover, `python3 editor.py lines <slug>` writes the lines from the audio;
  then fix spelling/numbers without changing the spoken words.

## 2. Voiceover and music
- **The creator's own voice is the preferred voiceover** (most authentic). They
  record on the phone and send the file: `python3 editor.py cleanvoice <slug>
  <file>` cleans it (noise, harsh "s", level, pauses capped at 1.2 s; original
  kept as `audio/raw_*`). Then `time`. If they flubbed and re-said a sentence,
  the matched-words count drops: listen to that spot, cut the bad take with
  ffmpeg (`atrim`) and re-run `time`.
- **Cloned own voice (the creator's choice for video 1):** the creator doesn't
  record each script, so their voice is cloned locally with Chatterbox (MIT
  licence, runs here, adds an inaudible watermark). Once: `python3 editor.py
  myvoice <their sample>` (cleans it and keeps 25 s in `voices/me/`, which is
  **gitignored and private: never commit, upload or share it**; `--start N` to
  pick a clean part). Per video: `python3 editor.py voice <slug> --mine` (about
  7x real time on CPU: a 3.5 min script takes ~25 min, so run it in the
  background). Same soft finish as the Kokoro voice they liked. Knobs in
  `project.yaml`/`style.yaml`: `clone_expression` (0.35, lower = flatter, calmer),
  `clone_pace` (0.3, lower = slower), `voice_seed` (another take). Only ever
  clone the creator's own voice, never anyone else's.
- **Tones (the creator wants a mix):** in `project.yaml` set
  `chapter_tones:` per chapter title, `story` for the hook/opening and science
  chapters, `diary` for personal chapters and the closing. Then give single lines a
  `tone:` where it helps: `curious` for questions, `slow` for the line that should
  land ("It's your brain."), `quiet` for intimate lines. Don't overdo it: most
  lines follow their chapter.
- Either the creator sends a voiceover (ElevenLabs, their own voice…), or make it
  here for free: `python3 editor.py voice <slug>` (Kokoro, voice/speed from
  `style.yaml` → `voice`, `voice_speed`; one file per chapter; "20%" is read as
  "20 percent"). Listen-check is the creator's job: send them the files.
- Voiceover → `projects/<slug>/audio/voiceover.<ext>`, or one file per chapter
  as `voiceover_01.<ext>`, `voiceover_02.<ext>`… (joined in order with a short
  pause); music (optional,
  royalty-free) → `audio/music.<ext>`. Music is ducked under the voice.
- `python3 editor.py time <slug>`: check "matched X/Y words" ≈ Y. A low match
  means the yaml lines differ from what was said: fix the lines.

**Before `time`:** give the video a 1.5 s lead-in (picture and room sound before the
first word): `ffmpeg -i voiceover_01.wav -af adelay=1500:all=1 ...`, keeping the
original in `audio/before_leadin/`. Pad the last file's end with about 2.5 s of silence
so the end card has time. Editing rules: see "Editing rules from research" in mood-vibe.

## 3. Shot plan
- Long-form is the main format (`format: long`, 1920x1080). Vertical clips get
  cropped hard in 16:9: prefer horizontal footage and tell the creator if a
  key shot is vertical. A 3–4 min video at 3–6 s per shot needs ~40–60 shots
  (~25–40 different clips); reuse library clips with different `start` moments.
- Footage comes from the **footage-library** skill (`library.py find …`) and/or
  the project's own `clips/`.
- For each line choose 1–2 shots in `project.yaml` (`clip`, optional `start`
  = a best moment, optional `speed: 0.5` for slow motion). The line's time is
  split evenly across its shots.
- Channel pacing is slow: 3–6 s per shot; don't cut faster than the voice.
  Match the words literally when possible, otherwise the mood. Don't repeat a
  clip back to back. No talking-to-camera shots.
- If footage is missing for a line, tell the creator exactly what to film.

## 4. Colour
- The **color-grade** skill: every clip is auto-matched to `references/` during
  render (`style.yaml`). `python3 editor.py compare <slug>`, then look at
  `projects/<slug>/build/compare.jpg`; lower `match_strength` if a clip looks
  forced.

## 4b. Captions and vibe
- Pick a vibe for the video with the **mood-vibe** skill (`vibe:` in
  project.yaml; default `old-world`) and say which one in one line.
- The caption look comes with the vibe; adjust with the **captions** skill
  (preview sheet before changing a style).

## 5. Draft → check → final
- `python3 editor.py render <slug> --draft` →
  `python3 editor.py frames projects/<slug>/out/<slug>-draft.mp4 -n 8` and
  **look at the sheet**: captions readable and not over a face or a bright
  spot, no black/frozen frames, shots fit the words, colour consistent from
  shot to shot.
- Send the draft to the creator (SendUserFile). Apply feedback, re-render.
- Final: `python3 editor.py render <slug>` → `projects/<slug>/out/<slug>.mp4`,
  send it, then run **publish-pack** (title, description with chapters,
  thumbnail).
- Chapters: lines with `chapter:` get an on-screen title card (not the
  opening; `chapter_titles: false` turns them off) and timestamps in
  `build/chapters.txt`. Heed the printed YouTube notes (≥3 chapters, ≥10 s each).

Render times here (4 CPU cores): a 3-minute video with ~45 shots and dissolves
takes ~13 min at full quality (prints a timer per stage); drafts are much
faster. Run the final render in the background and tell the creator it's going.

## 6. Learn
- Feedback that should apply to future videos goes into `CLAUDE.md` →
  "Creator preferences" (dated, in the creator's words) and, if it's a
  setting, into `style.yaml` or the project template.
- Add the slug to `used_in` for each library clip used. Commit and push
  (`git push`) yaml/notes/rules: media never goes to git.

## Settings reference (`project.yaml`)
`format: short|long` · `captions: words|lines|off` ·
`vibe` · `caption_style` · `caption_position` · `caption_size` · `caption_case` ·
`transition` · `speed` · `fade_in` · `fade_out` · `music_volume` ·
`pace_wps` (reading speed without voiceover) · `whisper_model` ·
`grade:` block to override the channel look for this video.
