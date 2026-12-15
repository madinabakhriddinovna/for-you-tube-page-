---
name: write-script
description: Turn the creator's posts, notes or ideas into a voiceover script for a long-form YouTube video or a Short (brain science or personal life video). Use when the creator shares a post, a fact, a topic or an idea for a video, asks for a script, a hook, video ideas, or wants a script checked or shortened. Writes the lines into a project and a notes.md with sources.
---

# Write a script

The creator writes posts; scripts are adapted from them and then turned into an
AI voiceover. Two kinds of video, often blended:

- **Brain science**: one surprising, well-established idea about the brain in
  everyday life (focus, sleep, habits, emotions, energy, memory).
- **Personal life**: the creator's days, routines, thoughts, what they are
  learning and feeling. Honest and calm. Keep their own words and tone; don't
  turn it into a fact video or add science they didn't say.

## Shape: long-form video (the main format, **3–4 min**)

Slow AI voice ≈ 130 words/min: 3 min ≈ 400 words, 4 min ≈ 520 words.
1. **Opening (first 15–20 s).** Start inside the idea or a small moment, not with
   "Hi, welcome to my channel". Raise the question the video answers and hint at
   the payoff, so people stay.
2. **2–3 chapters** after the opening, each with a short title (YouTube
   chapters: at least 3 including the opening, each 10 s or longer).
   Each chapter: one idea → what the science says (simply) → what it looks
   like in real life (often the creator's own life) → a small takeaway.
   Short sentences, one idea per sentence (one caption + one shot each).
3. **Gentle re-hooks** between chapters ("But that's not the strange part.").
4. **Payoff / closing**: answer the opening question, one calm takeaway, a
   soft invitation ("If this felt familiar, stay a while.").
5. Mark chapters in the yaml with a comment line (`# Chapter 2: ...`) above
   their first line, and list them with timestamps in `notes.md` after timing.

## Shape: Short (only when asked, 30–45 s, 80–110 words)

1. **Hook (first line, under 2 s to say).** A surprising claim, a question
   the viewer feels, or a tiny personal moment. No "Did you know", "Today I want
   to", "In this video". Examples: "Your brain is quietly deleting today." /
   "I stopped checking my phone in the morning. Here's what my brain did."
2. **Body.** Short sentences, **one idea per sentence**: each sentence becomes
   one caption line and one shot. Concrete, visual words help pick footage
   (cup, window, notebook, lamp, walk).
3. **Payoff.** Answer the hook or land the feeling. Then an optional soft close
   ("Follow for more brain things." / nothing at all for personal videos).
- Spoken style: contractions, plain words, no lists, no brackets, no emojis.
- Write numbers as they should appear in captions ("20%", "90 minutes").
- Tone: calm, warm, curious; never clickbait-scary or preachy.

## Accuracy (science claims only)

- Only well-established findings. Hedge where the science hedges ("about",
  "studies suggest", "for many people").
- Never invent or round up a number. If unsure of a figure, say so to the
  creator and either look it up or drop it.
- Watch for popular myths: "we use 10% of our brain", "left-brain/right-brain
  people", "learning styles", fixed "21 days to form a habit", "dopamine
  detox" as literal dopamine depletion, "goldfish 8-second attention span".
  Don't repeat them as fact; flag them if the post contains one.
- Record the source (paper, review, textbook, reputable science outlet) in
  `notes.md`; when browsing isn't available, name the well-known study or
  review and mark it "to verify".

## Output

1. Show the creator: the script (as lines), word count, estimated length
   (~2.6 words/s), 2 alternative hooks, and any accuracy flags. Wait for an OK
   or edits.
2. Once agreed: `python3 editor.py new <slug>` (if not existing) and write the
   lines into `projects/<slug>/project.yaml` (`lines:` with `text:`; leave
   `shots:` empty), plus `projects/<slug>/notes.md`:
   ```
   # <working title>
   Type: science | life | blend
   Source(s): ...
   Original post: <the creator's text>
   Shot ideas: <per line, what footage would fit / needs filming>
   ```
3. Remind the creator: generate the AI voiceover from exactly these lines
   (calm, warm, slightly slow voice, no music in the file) and send it.
