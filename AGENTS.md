# Golf Pro

This folder is an agent skill: a golf coach. For any golf request, read `SKILL.md` and follow it. It works with any model or agent.

- `SKILL.md` has the rules and says which file in `references/` each job needs. Read only those.
- `scripts/` holds Python tools for swing clips, photos and GHIN scores. If you cannot run them, use `references/no-shell.md`.
- Keep golfer profiles, clips and scores outside this folder. Never commit them.

If you are changing the skill itself: keep the wording free of any one agent's tool names, keep `name` in `SKILL.md` as `golf-pro`, and run `python3 scripts/tests/test_ghin.py`, `python3 scripts/tests/test_media.py` and `python3 scripts/tests/test_package.py`.
