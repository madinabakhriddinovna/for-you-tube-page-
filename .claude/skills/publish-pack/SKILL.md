---
name: publish-pack
description: Prepare everything to upload a finished video to YouTube: title options, description with chapters and sources, tags, hashtags, pinned comment and a thumbnail in the channel style. Use when a video is rendered/final, or when the creator asks for a title, description, thumbnail, tags, chapters or "what do I write when I upload".
---

# Publish pack

Run after the final render. Write everything into
`projects/<slug>/publish.md` and make the thumbnail(s), then send the creator
the thumbnails and the text (title + description ready to paste).

## Inputs
- `projects/<slug>/notes.md`: titles from the script chat, sources, description draft.
- `projects/<slug>/build/chapters.txt`: YouTube chapter timestamps (written by
  `editor.py time`/`render`; first is always 0:00). If it printed notes (fewer
  than 3 chapters, a chapter under 10 s), leave chapters out or merge chapters.
- Music credit if the track needs one (e.g. Incompetech/Kevin MacLeod).

## Title (give 3 options, recommend one)
- ≤ 60 characters, calm curiosity, sentence case. Promise what the video answers.
- The channel voice: soft, a little poetic, never clickbait or ALL CAPS.
- Good: "Why your brain loves quiet evenings" · "What one slow morning did to my
  brain" · "The quiet hour your brain is waiting for".
- Bad: "SHOCKING brain fact!!!" · "You won't believe…" · "Top 5…".

## Description
```
<1–2 sentences that continue the title's question, in the video's voice>

<2–3 sentences: what the video covers, plainly>

Chapters
0:00 Opening
0:42 ...

Sources
- <author, year, journal/outlet: what it supports> (+ link if known)

Music: <title, artist, licence/credit if required>

#brainscience #slowliving #<one topic tag>
```
- Only sources actually used in the script; never invent a citation. If one
  is "to verify" in notes.md, tell the creator before they publish.
- Exactly 3 hashtags (YouTube shows the first three above the title).

## Tags (YouTube Studio → "Show more")
8–15 short tags: the topic (e.g. "sleep and memory"), "brain science",
"neuroscience explained", "slow living", "calm video essay", "cozy", the
creator's channel name once it exists.

## Pinned comment
One gentle question that invites a reply, tied to the video
("What's the quietest moment of your day?").

## Thumbnail (1280x720)
```bash
python3 .claude/skills/publish-pack/scripts/thumbnail.py projects/<slug>/out/<slug>.mp4 \
    --title "<2–5 words>" [--sub "<tiny italic line>"] --times <t1>,<t2>,<t3> [--align left|right|center]
```
- Pick 3 candidate moments: dark, warm, uncluttered, with empty space on the
  text side (a lamp, hands, a window, fabric); no faces looking at the camera.
- Thumbnail text ≠ title: 2–5 words that add to it ("the quiet hour",
  "your tired brain"). Put text on the emptier side (`--align`).
- **Look at all three**, choose the clearest at phone size, send all three to
  the creator with your pick. Files go next to the video (`*_thumb_N.jpg`).

## publish.md
Titles (with your pick) · description (ready to paste) · tags · pinned
comment · thumbnail file names · upload settings reminder: audience "not
made for kids", category "Education" (science) or "People & Blogs" (life),
language, add chapters check, end screen with the previous video once there is
one. Commit `publish.md` and `notes.md`.
