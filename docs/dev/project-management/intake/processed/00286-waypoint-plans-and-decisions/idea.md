# Waypoint: worktree plans and decisions as a gems tool with a web view

Status: processed, specced as PRD 00286, 00287, 00288, 00289, 00290, 00291, 00292, 00293, 00294, 00295, 00296. Recorded 2026-12-27.

## Idea (from the user)

> so we have plan panel in herdr. It helps a lot, but only when I'm at my computer. We need to extract all the logic of this mod into separate CLI shipped through buvis/gems and add serve command which will make the plans of all worktrees available through Svelte web interface. This will allow me with oversight of running sessions when I'm remote. The latest enabler was the addition to provide answers back to the agents needing decisions - this is exactly what limits me when I'm on the go... it wasn't easy to read and answer all these blockers and then agents were just waiting.

Given 2026-12-27 in a session in `~/.config/herdr-app` (the Herdr app home, tracked in the
buvis dotfiles repo).

## Addition (from the user, same day)

> make sure to consider the fact the webui will be mostly accessed through iPhone for the form factor. Also, I'd like to make it closer to how project manager would like to oversee many running projects. Meaning it should be very actionable, almost inbox like view. And speaking of views, make it easy to orinet itself in it. This means not jumping between unrelated sessions, because this contributes greatly to fatigue

## Where the logic is today

All paths are below `~/.config/herdr-app`.

| Part | File | Size |
|---|---|---|
| Plan format: parser, lint, edits, waits, wait checks | `mods/tab-notes/plan.js` (byte copy in `mods/pager/plan.js`) | 653 lines |
| Plan panel: view, safe write, commit, wait check clicks | `mods/tab-notes/main.js` | 740 lines |
| Plan command for agents | `bin/plan.mjs` | 127 lines |
| Decision inbox: store and command | `bin/decision-inbox.mjs` | 111 lines |
| Decision dialog | `mods/my-agents/decisions.js` | 179 lines |
| Plan and other panels for the phone, over SSH | `bin/pocket.mjs`, drawn by `~/bin/wicket` | 576 lines |
| Plan runner (interim until OVCAQ PRD 00071) | `bin/plan-run.mjs`, `lib/plan-runner/` | about 2,000 lines |
| Format rules for agents | `docs/worktree-plan.md` | 319 lines |
| Tests | `mods/tab-notes/*.test.mjs`, `bin/plan.test.mjs`, `bin/pocket.test.mjs`, `tests/decision-inbox.test.mjs` | 218 tests |
