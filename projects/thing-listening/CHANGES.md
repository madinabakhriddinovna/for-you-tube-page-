# Change log: "The thing listening to you right now" (edit 2, following EDITOR_BRIEF)

Fixes, numbered as in the brief's review table:

1. **Resolution:** 1920x1080, 30 fps, H.264 High, about 14 Mbps (was 960x540).
2. **Pauses:** 15 designed pauses (0.6–2 s), baked into the voice. The biggest is 1.2 s before "It's your brain."
   "Think about that for a moment" gets 2 s with one piano note. The final mix is stereo, -14.3 LUFS, peak -1.0 dB.
3. **Rhythm:** 49 shots (was 17), mostly 3–5 s. Every shot has an eased move: push-in, pull-out, drift or a
   tiny "breathe". Two short slow-motion shots use optical-flow in-between frames (blueberries).
4. **Picture matches the words:**
   - "light of a lamp" → the house lamp being lit
   - "rain on the window" → water pouring over the berries
   - "never touches" → hands under the water
   - "tiny signals" → the glowing globe lights
   - "builds your whole world" → a pull-out over the berries
   - "taste" → a strawberry lifted
   - "the voice" → your silhouette
   - "plan, and never start?" → the laptop opening
   - Each question gets a new shot.
5. **Text:**
   - Subtitles are 30% bigger, with a soft dark shade under them. They only fade into or out of silence, so they
     never dip between phrases.
   - Four keyword titles: 1.4 KG, COMPLETE DARKNESS, IT'S YOUR BRAIN., WHY DO WE DREAM?
6. **Sound design:**
   - A low drone opens the video.
   - A riser leads into the reveal, then silence, then a deep hit.
   - Soft whooshes and a reverse swell mark the section changes.
   - A neural "ping" sits on "signals".
   - A shimmer plays when each keyword appears.
   - The footage's own sound (match strike, water, lighter) is lifted.
   - The music drops out at four moments.
   - All effects were made locally, so there are no copyright issues.
7. **The reveal:** riser → 1.2 s silence → IT'S YOUR BRAIN. → sub-boom, with a slow push-in on the candles.
8. **Faces:**
   - The desk sit-down shot was removed (your face was in the mirror behind the hood).
   - The door shot ends before you turn round.
   - The laptop shot is cropped so your face is out of frame.
9. **Clumsy moments:** the yogurt shot is reframed so the brand label is out of frame, and every shot is trimmed
   to its action.
10. **End card:** 20 s "Brain and Beyond / Every thought lights a path." over your blurred desk houses, with the
    lower half left free for YouTube end-screen elements.

Finishing layer (the grade itself is unchanged):
- soft candle glow
- film grain and vignette
- 2.39:1 cinema bars on the hook and the ending only

Still a placeholder: the voice (old clone). When the Higgsfield voice arrives, run
`python3 editor.py time thing-listening`, then `python3 projects/thing-listening/plan.py`, then render.
The whole edit re-times itself to the new words.

## Shorts suggestions (vertical 9:16)

1. **0:00–0:44 "Something is listening to you"**: the hook through the reveal "It's your brain." (strongest).
2. **0:45–1:25 "Your brain never touches the world"**: from "Think about that" to "never stop to ask how".
3. **1:56–2:38 "Why do we dream?"**: the four questions, then "kinder to yourself".
