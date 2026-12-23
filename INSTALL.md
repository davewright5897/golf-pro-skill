# Install Golf Pro in your agent

Golf Pro is a plain folder in the open [Agent Skills format](https://agentskills.io/specification). Any capable model can use it.

**About these steps.** They were read in each product's official documentation on December 23, 2026, and are linked. They were not clicked through in every app, and menus move. Anything the official docs did not settle is marked **Not confirmed**.

## Which one do I want?

| You use | Go to | Runs the scripts? |
|---|---|---|
| Codex, Cursor, Grok Build, Antigravity, Gemini CLI, Copilot | [Coding agents](#coding-agents) | Yes, on your computer |
| Claude Code | [Coding agents](#coding-agents) | Yes, on your computer |
| Claude app or website | [Claude](#claude-app-and-website) | Yes, in its own sandbox. See the video note there |
| ChatGPT | [ChatGPT](#chatgpt) | Desktop app yes. Projects: count on chat only |
| Gemini app | [Gemini](#gemini-app) | Has code tools, but video tools not confirmed |
| Grok app or website, Grok Bot | [Grok](#grok) | Grok Bot can. Others: count on chat only |
| Anything else | [Any other assistant](#any-other-assistant) | Depends |

Coaching works in all of them. Without scripts, you send still pictures from your swing video instead of the video. `references/no-shell.md` shows how to save them on a phone.

## Get the files

This repo is private, so you need an invitation from its owner on GitHub, or a copy of the files.

- **With git:** use the clone commands below.
- **In a browser:** Code > Download ZIP. Unzip it and **rename the folder to `golf-pro`**. The folder name has to match the skill's name.
- **Upload copies:** `sh scripts/package_skill.sh` builds these (needs Python 3):

| File | For |
|---|---|
| `golf-pro.zip` | Claude. The `golf-pro` folder is inside the zip |
| `golf-pro-flat.zip` | Gemini app. `SKILL.md` is at the top of the zip |
| `golf-pro-one-file.md` | Chat-only assistants. All the coaching text in one file, no scripts |

## Coding agents

One folder serves Codex, Cursor, Grok Build, Gemini CLI and Antigravity:

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/davewright5897/golf-pro-skill.git ~/.agents/skills/golf-pro
```

Claude Code looks in its own folder:

```bash
mkdir -p ~/.claude/skills
git clone https://github.com/davewright5897/golf-pro-skill.git ~/.claude/skills/golf-pro
```

Then install the video and photo tools listed under Setup in `SKILL.md`. To update later, run `git pull` in that folder.

| Agent | Personal folder | One project only | Start it with | Docs |
|---|---|---|---|---|
| Claude Code | `~/.claude/skills/` | `.claude/skills/` | `/golf-pro`, or just ask | [link](https://code.claude.com/docs/en/skills) |
| Codex (CLI, IDE extension, ChatGPT desktop app) | `~/.agents/skills/` | `.agents/skills/` | `$golf-pro` or `/skills`. Restart if it is missing | [link](https://developers.openai.com/codex/skills) |
| Cursor and Grok Build's Agents Window | `~/.agents/skills/` or `~/.cursor/skills/` | `.agents/skills/` or `.cursor/skills/` | Type `/` in chat | [link](https://cursor.com/docs/context/skills) |
| Grok Build in the terminal | `~/.agents/skills/` or `~/.grok/skills/` | `.grok/skills/` | Just ask | [link](https://x.ai/docs/build/features/skills-plugins-marketplaces) |
| Gemini CLI | `~/.agents/skills/` or `~/.gemini/skills/` | `.agents/skills/` or `.gemini/skills/` | Just ask | [link](https://geminicli.com/docs/cli/skills/) |
| Antigravity | `~/.agents/skills/` or `~/.gemini/config/skills/` | `.agents/skills/` | Just ask | [link](https://antigravity.google/docs/skills.md) |
| GitHub Copilot in VS Code | `~/.copilot/skills/` | `.github/skills/` | Just ask | [link](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference.md) |

**Gemini CLI:** since June 18, 2026 it no longer serves free, AI Pro or AI Ultra personal accounts. It still works with an API key or an enterprise license ([notice](https://github.com/google-gemini/gemini-cli/discussions/28017)). Otherwise use Antigravity or the Gemini app.

**Agents that read an instruction file instead of skills:** `AGENTS.md` in this repo is that pointer, and is picked up when you open this folder. To use Golf Pro from another project, add this to that project's `AGENTS.md`, `CLAUDE.md` or `GEMINI.md`:

```
For any golf request, read ~/.agents/skills/golf-pro/SKILL.md and follow it.
```

Codex reads [AGENTS.md](https://developers.openai.com/codex/guides/agents-md). Gemini CLI reads [GEMINI.md](https://geminicli.com/docs/cli/gemini-md/).

## Claude app and website

**As a skill** (all plans, including Free; [docs](https://support.claude.com/en/articles/12512180-use-skills-in-claude)):

1. Settings > Capabilities: turn on code execution and file creation.
2. Open **Plugins** in the sidebar, then Add > Upload plugin, and choose `golf-pro.zip`. If your sidebar says **Customize** instead: Customize > Skills > + > Create skill > Upload a skill.
3. Start a new chat and ask a golf question.

**Swing video:** the [supported upload list](https://support.claude.com/en/articles/8241126-upload-files-to-claude) does not include video, and its image types are JPEG, PNG, GIF and WebP, not HEIC. Send stills or screenshots here. For raw clips use Claude Code.

**In a Project instead** ([docs](https://support.claude.com/en/articles/9519177-how-can-i-create-and-manage-projects)): create a project, add `golf-pro-one-file.md` to its files, and paste the [starter instructions](#starter-instructions) into the project instructions.

## ChatGPT

**Desktop app:** install as for Codex above. OpenAI's [skills page](https://developers.openai.com/codex/skills) covers the desktop app, the CLI and the IDE extension.

**Website, on eligible Business, Enterprise, Healthcare and Edu plans** ([docs](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)): Plugins > Skills > Add > Upload from your computer. **Not confirmed:** which zip layout it wants. Try `golf-pro.zip` first.

**Website or phone on a personal plan: use a Project** ([docs](https://help.openai.com/en/articles/10169521-projects-in-chatgpt)):

1. Create a project and add `golf-pro-one-file.md` to its files.
2. Open ••• > Project settings, and paste the [starter instructions](#starter-instructions) into Instructions.

**Custom GPTs:** not an option any more for most people. OpenAI [retired them](https://help.openai.com/en/articles/8554397-creating-and-editing-gpts) on December 11, 2026, except in some Enterprise workspaces until February 28, 2027.

**Running the scripts in a chat:** ChatGPT can run Python on uploaded files but [cannot reach outside websites](https://help.openai.com/en/articles/8437071-data-analysis-with-chatgpt), so `--fetch` will not work. **Not confirmed:** whether ffmpeg, OpenCV or pillow-heif is there. You can upload `extract_frames.py` with a clip and ask it to try. It says what is missing.

## Gemini app

**As a skill** (age 18 and over; [docs](https://support.google.com/gemini/answer/17094296)):

1. On a computer, open gemini.google.com > Customize > Skills > Create > Upload.
2. Choose `golf-pro-flat.zip`, or an unzipped `golf-pro` folder holding only `SKILL.md`, `references`, `scripts` and `assets`. Google wants `SKILL.md` at the top level, so `golf-pro.zip` may be refused.

Gemini accepts [video attachments](https://support.google.com/gemini/answer/14903178). Still send stills of anything you want judged. Its skill scripts cannot reach other websites, so `--fetch` will not work. **Not confirmed:** whether ffmpeg or OpenCV is there.

**Gems:** Google has been [replacing Gems with skills](https://workspaceupdates.googleblog.com/2026/09/skills-gemini-app-workspace.html). Reports say personal accounts lost them on December 17, 2026. That date is **not confirmed** against Google's own page. If you still have Gems, paste the starter instructions and attach `golf-pro-one-file.md`.

## Grok

**Grok website and phone apps:** xAI says you can add a skill by describing it in chat, uploading a file or writing it from scratch ([announcement](https://grok.com/news/grok-skills)). **Not confirmed:** the exact buttons and file types. One [third-party guide](https://skills.whatiflabs.ai/guides/grok) gives Settings > Skills, then Upload with a zip, or New Skill with pasted text. If Upload is there, try `golf-pro.zip`. If not, attach `golf-pro-one-file.md` to a chat with the starter instructions.

**Grok Projects or custom instructions:** **not confirmed.** No official steps were found. If you have them, use the starter instructions and attach the one-file version.

**Grok Bot:** send your Bot `golf-pro.zip` or this repo's link (if it has access), and ask it to save the skill as `golf-pro` with its scripts and reference files. Saved skills are shared by all your Bots. Turn it on for a Bot under Connect apps > the connected count > Private skills ([docs](https://x.ai/docs/grok-bot/skills-routines-and-automations)). **Not confirmed:** the docs describe asking a Bot to save a skill, but not handing it a zip.

**Grok Build:** see [Coding agents](#coding-agents).

## Any other assistant

- **It can read files and run commands:** put the folder where it can reach it and say "Read SKILL.md in this folder and follow it."
- **It is chat only:** attach `golf-pro-one-file.md` and paste the starter instructions as the system prompt or first message. If attachments are not allowed, paste the text of `SKILL.md` and `references/no-shell.md`, then other reference files as they come up.

It works best with a model that can see images.

### Starter instructions

```
You are Golf Pro, a golf coach. Follow the SKILL.md section of the attached
golf-pro-one-file.md. Open the other sections only when a job needs them.
If you cannot run scripts, use the references/no-shell.md section: ask me for
still pictures of my swing and screenshots of my GHIN scores.
Judge only what the pictures show. Never say you watched a swing.
At the end of each session, give me my updated profile and log entry to save.
```

## Check it works

Ask: "Use Golf Pro. I shoot about 90 and slice my driver. What do you need from me?" It should ask for a clip or stills, scores and any injuries, not hand you a list of ten tips.

On a computer you can also run the tests. They use made-up data:

```bash
python3 scripts/tests/test_ghin.py
python3 scripts/tests/test_package.py
python3 scripts/tests/test_media.py      # needs ffmpeg, Pillow and pillow-heif
```
