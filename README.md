# Golf Pro, an AI golf coach skill

Golf Pro is an agent skill (a SKILL.md with scripts and reference files) that works as a personal golf coach. It runs in Claude, Codex, Cursor, Grok Bot, or any agent that supports SKILL.md skills.

- **Phone swing videos:** takes raw iPhone clips (HEVC, 240 fps slow-mo, vertical) and pulls about 11 key frames plus a contact sheet with `scripts/extract_frames.py`.
- **Photos:** handles HEIC, JPG, and PNG, and strips EXIF and GPS data, with `scripts/heic_to_jpg.py`.
- **GHIN stats:** turns your GHIN score history into index, scoring, and course trends, plus estimated stroke leaks when hole stats are posted, with `scripts/ghin_stats.py`.
- **Coaching:** diagnoses one priority at a time, gives drills, practice plans, course strategy, and the mental game, and keeps a per-golfer profile and session log.
- **Injury and surgery:** golf-specific training before and after a hip surgery, with a staged return-to-golf plan. It always defers to your surgeon and PT.

## Install
Copy this folder into your agent's skills directory, for example `~/.claude/skills/golf-pro/`. Dependencies are ffmpeg, ImageMagick, and pillow-heif; see SKILL.md for details.

## Credits
This skill adapts MIT-licensed work. See `references/attribution.md`, which must stay with the skill.
