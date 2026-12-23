# Golf Pro, an AI golf coach skill

Golf Pro is an agent skill (a SKILL.md with scripts and reference files) that works as a personal golf coach. It works with whatever agent and model you use, including OpenAI, Claude, Gemini and Grok. If your agent can run scripts, send it raw phone video. If it is chat only, send still pictures and screenshots.

- **Phone swing videos:** takes raw iPhone clips (HEVC, 240 fps slow-mo, vertical) and pulls about 11 key frames plus a contact sheet with `scripts/extract_frames.py`.
- **Photos:** handles HEIC, JPG, and PNG, and strips EXIF and GPS data, with `scripts/heic_to_jpg.py`.
- **GHIN stats:** turns your GHIN score history into index, scoring, and course trends, plus estimated stroke leaks when hole stats are posted, with `scripts/ghin_stats.py`.
- **Coaching:** diagnoses one priority at a time, gives drills, practice plans, course strategy, and the mental game, and keeps a per-golfer profile and session log.
- **Injury and surgery:** golf-specific training before and after a hip surgery, with a staged return-to-golf plan. It always defers to your surgeon and PT.

## Install
Steps for each app are in [INSTALL.md](INSTALL.md). For most coding agents it is one command:

```bash
git clone https://github.com/davewright5897/golf-pro-skill.git ~/.agents/skills/golf-pro
```

For Claude Code, use `~/.claude/skills/golf-pro` instead. To upload it to an app, run `sh scripts/package_skill.sh` to build the zips.

## What it needs
- **Scores:** Python 3.8+ and nothing else.
- **Video:** ffmpeg, or `pip install imageio-ffmpeg`, or OpenCV.
- **Photos:** Pillow and pillow-heif. macOS can manage without them.
- **Chat only:** nothing. See `references/no-shell.md`.

Your clips, scores and profile stay out of this folder. Do not commit them.

## Credits
This skill adapts MIT-licensed work. See `references/attribution.md`, which must stay with the skill.
