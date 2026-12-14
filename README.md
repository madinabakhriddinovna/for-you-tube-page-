# Brain Editor

Editing agent for a faceless brain-science YouTube channel: real footage + script
(+ optional voiceover and music) → finished Short with word-by-word captions.

Needs `ffmpeg` and `pip install -r requirements.txt`. Open the folder in Claude Code;
`CLAUDE.md` holds the workflow and style rules the agent follows.

```
python3 editor.py new <name>             # start a video
python3 editor.py scan <name>            # look at the clips
python3 editor.py time <name>            # sync captions to the voiceover
python3 editor.py render <name> --draft  # fast preview
python3 editor.py render <name>          # final 1080x1920
```
