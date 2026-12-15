---
name: footage-library
description: Catalogue and search the creator's own footage. Use whenever the creator sends or uploads video clips (b-roll, phone footage, "my footages"), asks what footage they have, or when picking shots for a video. Every clip is added once to library/, described from its thumbnails (what it shows, light, mood, best moments, tags) and reused across videos.
---

# Footage library

All of the creator's own clips live in one library so any video can use them.
Script: `.claude/skills/footage-library/scripts/library.py` (run from the repo root).

## When clips arrive

1. Uploads land in `/root/.claude/uploads/...`. Add them (files or folders):
   ```bash
   python3 .claude/skills/footage-library/scripts/library.py add <paths...>
   ```
   Duplicates are skipped (by checksum); long random upload names become
   `clip_<id>.mp4`.
2. **Look at every new strip** in `library/thumbs/<clip>.jpg` (5 moments with
   timestamps) and fill in its entry in `library/library.yaml`:
   - `shows`: what is literally in frame, plainly ("hands writing in a notebook
     by a lamp", "window with rain, dusk").
   - `light`: warm-lamp / daylight / dusk / mixed / dark.
   - `mood`: calm, cozy, busy, melancholic, dreamy, focused…
   - `best_moments`: timestamps worth using ("0:02–0:06 slow pan to the cup").
   - `tags`: short words for search (sleep, study, coffee, hands, window,
     nature, city, reading, plants, night, morning, texture…).
   Optionally rename a clip to something readable (rename the file in
   `library/clips/`, its strip in `library/thumbs/`, and the yaml key together).
3. Tell the creator in one short list what each clip is and flag problems:
   too shaky, too dark to recover, a face looking into the camera (the channel
   never has talking-to-camera), visible private info (addresses, screens),
   very short (<2 s).
4. Commit `library/library.yaml` (clips themselves never go to git).

## When picking shots for a video

- `library.py find <words>` (e.g. `find sleep`, `find warm hands`) and
  `library.py list`.
- Prefer warm-lit, darker, textured clips (matches the channel look), clips
  not used recently (`used_in`), and the `best_moments` times as `start:`.
- After a video is rendered, add its slug to `used_in` of each clip used.
- If a line has no fitting clip, say which shot is missing ("a shot of someone
  lying awake at night") so the creator can film it, instead of forcing a bad match.

In a project's `project.yaml`, a shot `clip: <name>` is found in the project's own
`clips/` first, then in `library/clips/`.
