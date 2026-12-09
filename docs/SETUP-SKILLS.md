# Design skills: installation and review

Goal: a clean, non-generic interface. These are installed **from Claude Code**, after reviewing them. Information verified on 2026-12-08 against each repository's README.

## 0. Before installing any third-party skill

A skill is text that Claude will follow, and some ship scripts that run on your machine. Star count is not a guarantee.

- Read the plugin manifest (`.claude-plugin/`) and the `SKILL.md` files.
- Read the scripts that run (`scripts/`, `install.sh`).
- Check the license (both are MIT).
- Prefer installing as a plugin: it updates and uninstalls through the plugin manager.
- After installing or updating, **start a new session**: skills load at session start.

## 1. taste-skill (art direction and in-browser review)

Repository: https://github.com/Leonxlnx/taste-skill · MIT license.

Inside Claude Code:

```
/plugin marketplace add Leonxlnx/taste-skill
/plugin install taste-skill@taste-skill
```

- Update: `/plugin update`.
- It is namespaced with the `taste-skill:` prefix, so it does not collide with other skills.
- Requirements: **Node 22 or later** and Chrome, Edge or Chromium (if the browser is at another path, set `CHROME_PATH`). ffmpeg is optional.
- No API keys needed. Photos, icons and extra fonts need network access.
- Alternative not specific to Claude: `npx skills add https://github.com/Leonxlnx/taste-skill --skill "design-taste-frontend"`.
- From a clone: `./install.sh` creates a symlink into Claude Code (and updates with `git pull`).

## 2. anti-slop (filter against generic UI and copy)

Repository: https://github.com/miqdadbadjuber/anti-slop · MIT license.

Inside Claude Code:

```
/plugin marketplace add https://github.com/miqdadbadjuber/anti-slop
/plugin install antislop@anti-slop
```

- Alternative recommended by its README: `npx antislop-ai` (asks which skills to install and where).
- **Careful:** `npx antislop` (without `-ai`) is a **different package**, not this project.
- It ships six skills: `antislop` (core, always loaded), `antislop-ui`, `antislop-copywriting`, `antislop-human`, `antislop-layoutmobile` and `antislop-code`.
- It is a **filter, not a style guide**: for an interface that will be published it needs a `DESIGN.md` with the direction. That is why in this project `DESIGN.md` comes before writing components.
- It does not update itself; plugins update through their manager.

## 3. Already available

- `frontend-design`: guidance for intentional visual decisions rather than default templates. If you do not have it in Claude Code, install the corresponding plugin.

## 4. Optional, to evaluate later

- `plugin87/ux-ui-agent-skills` (https://github.com/plugin87/ux-ui-agent-skills, MIT): design tokens and WCAG accessibility gates that fail the build. Useful for auditing more than for styling.

## 5. Site audit (standard CI tools)

These are not skills; they are tools that run in the pipeline:

- Lighthouse: performance, accessibility, SEO.
- axe-core or pa11y: accessibility.
- Playwright: end-to-end tests and screenshots.
- gitleaks: secrets, before publishing and on every commit.
- Dependency audit and license compatibility with PolyForm Noncommercial.
- An AI-assisted code review as a complement, not a replacement.
