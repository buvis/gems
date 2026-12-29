# Project Capsule: buvis-gems

Generated: 2026-12-29 (feature/waypoint-web, Autopilot batch 202612291502, PRD 00292)

## Key Invariants
- Commands return `CommandResult`; only `cli.py`/adapters render via `console`. No print/click.echo/logging.
- Persist with `pybase.filesystem.atomic_write`, never bare `write_text`.
- dot: one action, one implementation across CLI/TUI (`DotGitService` is the seam, PRD 00053). TUI must call the same command classes as CLI.
- Lazy imports inside Click handlers.
- Every CLI change updates `docs/source/tools/<tool>.rst` and `README.md`.
- sysup: a string step or refresh command runs as `bash -eo pipefail -c <line>`; an argv list runs without a shell; either may be `{argv, env}` with `env` merged over the parent for that step only. Two expansion layers: the loader expands `${VAR}` first, bash second; `$${...}` passes through to bash. Sudo priming triggers on `sudo` as a word anywhere in the line, not only argv[0].
- sysup spawn seam is `_run` in `runner.py` (tests mock `sysup.runner._run`, never `subprocess.run`). Only a captured step with a timeout runs in its own process group: the timeout SIGKILLs the group and Ctrl-C forwards SIGINT to it, because a background group never sees the terminal's SIGINT and cannot read the tty (a prompt stops it until the timeout). Everything else stays in the terminal's group: interactive steps must read the tty for sudo and brew prompts, and a step without a timeout has nothing to kill. Residuals (#252): an interactive step's timeout kills bash alone, and a command running as root through sudo cannot be signaled by sysup at all (`sudo -n kill -- -<pgid>` off the primed ticket is the upgrade path, `ponytail:` note in `_run`). `start_new_session` is wrong here: it drops the controlling tty and sudo's tty-keyed ticket. No bundled entry sets `timeout`.
- Never `git init`/`git clone` inside the checkout under the Seatbelt profile: `.git/hooks/` creation is denied, the half-made repo falls through to gems' own `.git`, and commits land in gems as `Test User` (dot's fixture identity). `dev/local/` is gitignored since d314a3bf for the same incident.

## Architecture Decisions
- Single PyPI package `buvis-gems`; tools are top-level packages in the wheel.
- dot works against a bare dotfiles repo (`cfg` wrapper, work-tree `$HOME`); `dotfiles_root` is resolved in `cli.py` (`DOTFILES_ROOT` env).
- sysup steps are shell lines (v0.16.0, PR #253). This reverses decision #2 of PRD 00079 (argv lists, no shell): the user config had already grown `sh -ec` script steps, so "no shell" had only moved the shell into the data. `-e` stops a multi-command step at its first failure; `pipefail` fails the step on any failing pipe member.
- The bundled `brew` step runs interactively with `--no-ask` and `HOMEBREW_NO_UPGRADE_AUTO_UPDATES_CASKS=1`: interactive so cask sudo prompts are visible (0.15.2), `--no-ask` so the proceed prompt cannot stall the run (0.15.3), the env var so self-updating casks are left alone (0.16.0). Three patch releases in two days came from that one step; change it with all three constraints in mind.
- postup ships its committed SvelteKit build; the hatch hook rebuilds it only for release wheels (41bcbcbb). A Renovate bump of the postup frontend lock merges green with stale assets until someone runs `npm ci` + `npm run build` and commits `chore(postup): rebuild web frontend assets`.

## Component Boundaries
- `src/tools/dot/`: `cli.py` -> `commands/<name>/` -> `git/service.py` (`DotGitService`); TUI (`tui/app.py`, `tui/screens/main.py`, `tui/widgets/status_bar.py`) drives the same commands.
- dot's host-filter surface lives in `src/tools/dot/git/filter_driver.py` as `FilterDriverMixin` (split out of `service.py` at 861 lines, over the 800 max); `_literal` moved there and `service.py` imports it from there.
- sysup capabilities yield `StepResult`; config validates their `inputs` against `with:` and the runner owns dry-run, error conversion, command stamping, and run-log markers. Registering a capability therefore exposes it through the existing shared runner without another interface implementation.
- sysup step shape normalization (string/list/object -> argv + `label`) is a config-layer concern (`StepSpec`); `runner.py` only sees resolved argv, the child env and the label used for dry-run and the run log. The timeout ceiling above lives in the runner because that is where the spawn seam is.

## Active Work

### feature/waypoint-web, batch 202612291502
- [x] 00291-waypoint-plan-library-v1.md (2 cycles). All 1,072 recorded calls cover 31 pure Herdr exports. The [second review](../reviews/00291-waypoint-plan-library-v1-review-2.md) records 15,871 passes, 16 skips and one expected failure at 9cce869d. No deferred items.
- [ ] 00292-waypoint-plan-read-v1.md (in progress). Herdr prints faults to stdout. A clean check emits no bytes.
- [ ] 00293-waypoint-plan-edits-v1.md
- [ ] 00294-waypoint-projects-v1.md
- [ ] 00295-waypoint-serve-projects-v1.md
- [ ] 00296-waypoint-web-projects-v1.md

Follow the [worktree plan](../plans/next-feature-waypoint-web.md) by filename. The repository backlog also contains unrelated PRDs.
Keep real plan comparisons local. Herdr's `probe` can run a check. Only 00293 implements check execution.
The batch report labels the second doubt review `fable`. Kiro served Claude Opus 5.5 for that review.

### feature/waypoint-web (worktree `~/git/src/worktrees/gems/feature-waypoint-web`), batch 202612281434
- [x] 00287-waypoint-serve-access-v1.md (done 2026-12-28, 2 cycles, lane full, design run, default_model opus): `waypoint serve` with the sandbox rule, token login, host and origin rules, and app files. No data routes. The last review gate recorded 14,015 passed, 22 skipped and 0 failed at f63a25cd. No deferred items.
- [x] 00288-waypoint-serve-decisions-v1.md (done 2026-12-28, 2 cycles, lane full, design run, default_model opus): `waypoint inbox`, `GET /api/inbox`, `GET /api/decisions/<id>`, the actions `decision_reply` and `decision_dismiss`, and `GET /api/events`. Its shapes are the contract of 00290, 00294 and 00295 (the item `kind`, `step`, `decision`; the registry `ACTION_HANDLERS`; `notify(topics)`). The last review gate recorded 14,359 passed, 22 skipped and 0 failed at 3b3929e0. No deferred items.
- [x] 00289-waypoint-web-shell-v1.md (done 2026-12-28, 1 cycle, lane full, design run, default_model opus): the Svelte app in `src/tools/waypoint/adapters/web/frontend/` with the login page, the session check in `+layout.svelte`, the home screen icons and the WebKit layout test. 00290 builds on it: `api.get`, `api.post` and `api.action(name, args)` in `src/lib/api.ts` (they throw `ApiError` with `status`, null without a connection; a 401 goes to the login page), the components `PageHeader` and `Busy`, the tap rule `tapFaults` in `src/lib/touch-targets.ts`, and the layout check in `e2e/layout.ts`. The last review gate recorded 14,436 passed, 22 skipped and 0 failed at 6563110f. No deferred items. Not run: the workflow on GitHub (nothing is pushed), svelte-check, a real iPhone.
- [x] 00290-waypoint-web-inbox-v1.md (done 2026-12-29, 2 cycles, lane full, design run, default_model opus), the last PRD of this scope: the inbox page, the decision page with reply and dismiss, the event stream, drafts and safe Markdown. The last review gate recorded 14,436 passed, 22 skipped and 0 failed at a8512cc8; at 4bcfccbf 677 app unit tests and 44 WebKit layout tests passed. No deferred items. Not run: the workflow on GitHub (nothing is pushed), svelte-check, a real iPhone. The space at the edges of the screen (notch, home bar, connection note) is one system in `src/app.css`, `InboxGroup.svelte`, `DecisionForm.svelte` and `ConnectionNote.svelte`: change them together and run `e2e/layout.spec.ts`. The store answers a reply to a decision that is no longer pending with the same sentence as a changed one (`_resolve` in `adapters/store.py`), so the page must read the decision again before it says what happened.
- Observations: the Gemini reviewer (Carl) cannot run, copilot no longer offers his pinned model; codex works with an inlined prompt; `sonnet-run.sh` fails on its login here, so use the native reviewer agents with model sonnet.
- Scope (the person's words, 2026-12-28): this worktree only, PRDs 00287, 00288, 00289, 00290 in dependency order, by explicit filename, never auto-select. Stop after 00290. No release, merge, live service, access changes or real inbox writes.

### bugfix/backlog-small-fixes, batch 202612270031
- [x] 00163-missing-input-stops-whole-batch-v1 (1 cycle, fast-track): a missing input path warns and the rest goes on (e480a92b). Suite 11820 passed, 16 skipped. Eve and Gemini did not report (quota). The [review](../reviews/00163-missing-input-stops-whole-batch-v1-review-1.md) lists 7 medium/low findings, none fixed.
- [x] 00164-terminal-escape-bytes-reach-terminal-v1 (1 cycle, fast-track): console status messages replace terminal control characters (cd863e2e). Eve and Carl did not report (quota). `console.confirm` and the status spinner still pass them; deferred in `autopilot/deferred/202612270031-deferred.json`, needs a backlog PRD after the loop ends.
- [x] 00167-debug-flag-shows-no-tool-records-v1 (1 cycle, fast-track): `--debug` logs config files read and shell commands (c7a20511). Eve and Gemini did not run. A URL with a token can print under `--debug`; deferred in the same JSON.
- [x] 00168-log-record-path-hard-wrapped-v1 (1 cycle, fast-track): `--debug` log records stay on one line (20875aa5). Suite 11855 passed, 16 skipped. Eve and Gemini did not report. The [review](../reviews/00168-log-record-path-hard-wrapped-v1-review-1.md) lists 8 medium/low test and comment findings, none fixed.
- [x] 00208-changelog-omits-nohup-sighup-change-v1 (1 cycle, solo lane): the `bim serve` SIGHUP changelog entry now says a server under `nohup` keeps running (e5e8852c).
- [x] 00209-bim-docs-stale-exit-rule-v1 (1 cycle, solo lane): `bim.rst` now states the current exit rule for `doc ingest --strict` and `doc promote --strict` (e9b63510, f612c7b2).
- [x] 00211-jira-sync-failure-dumps-traceback-v1 (1 cycle, fast-track): jira sync failures are reported as a failed result, not a traceback (08cbc185, 067fff65).
- [x] 00212-interactive-import-failure-exits-zero-v1 (1 cycle, fast-track): a failed interactive import exits 1 (a232159b, 77053b21, 22fe11e3). The unreadable-note case is follow-up PRD 00280.
- [x] 00213-doc-rules-validate-mangled-error-v1 (1 cycle, fast-track): doc rules errors with square brackets print in full (dd531d4b). Eve and Carl did not report. Follow-up PRD 00281.
- [x] 00216-square-brackets-crash-failure-message-v1 (1 cycle, fast-track): square brackets in result messages print as written (57376a92). Suite 11890 passed, 16 skipped. Eve and Gemini did not report.
- [x] 00236-full-suite-order-dependent-failures-v1 (1 cycle, solo lane): diagnosis only, in `audit-results/00236-order-dependent-failures.md`.
- [x] 00268-bim-body-summary-file-errors-name-file-v1 (1 cycle, fast-track): `bim create` body and summary file read errors name the file (f3082c18, ea59bda7). Follow-up PRD 00282 (brackets in the name).
- [x] 00270-bim-unreadable-note-guard-gaps-v1 (2 cycles, full lane): unreadable or unsearchable notes are skipped with their error in import and migrate-layout. Review converged; single-voice medium/low rows discarded (see the batch report).
- 00271-bim-import-force-keeps-skipped-input-v1: undone on 2026-12-27 and the PRD deleted. PR 378 fixed its main problem on `master`, and PRD 00285 changes the same function.
- [x] 00274-bim-scanner-cache-refresh-counts-unparseable-v1 (2 cycles, full lane): the cache refresh counts an unparseable note once, as an error, and no longer rewrites the cache each run; cache version 7. Gate at c9fa76b2: 12085 passed, 0 failed, 17 skipped.
- [x] 00279-ci-audit-covers-docs-group-v1 (1 cycle, fast-track): the CI dependency audit now covers the docs group; docutils upgraded (187323bc). Gate at 187323bc: 12086 passed, 0 failed, 17 skipped.
- [x] 00280-interactive-import-unreadable-note-exits-zero-v1 (1 cycle, fast-track): an interactive import that cannot read or format a note exits 1 (83c2e6e4, 2ec9a8a5). Gate at 2ec9a8a5: 12086 passed, 0 failed, 17 skipped.
- [x] 00281-doc-rules-test-match-output-markup-v1 (1 cycle, fast-track): `bim doc rules test` prints match output literally (c7e67edc). Gate at c7e67edc: 12088 passed, 0 failed, 17 skipped. Medium/low review rows not fixed.
- [x] 00282-bim-create-error-output-markup-v1 (1 cycle, full lane): `bim create` errors print square brackets literally (tail at d35db0a3). Full suite 12091 passed, 0 failed, 17 skipped. Per-task reviews ran on native pat because `sonnet-run.sh` could not authenticate.
- 2026-12-27 catchup: open issues #349, #347, #308; no PR for this branch; 109 unreleased master commits since `gems-v0.21.0`; last master Test failure 51883662244 was `TOOLS_RESULT: abandoned` (runner), no failures on this branch. Engram topic `bim create error output square brackets markup` (repo scope only): bracket tests in `test_interactive_import_unreadable.py:370-403`.
- [ ] 00252-00255 (wait on `eligibility:`)

Observations: the 00269 code was undone on 2026-12-27, because it could delete the last copy of a note. The PRD is in `prds/hold/` with constraints for a new design; it owns the findings of the deleted stubs 00283 and 00284. The older archive code on `master` (PR 374, not in 0.21.0) also loses the note when the source unlink takes effect and then raises: `_rollback_copy` does not check the source.

### feature/waypoint (worktree `~/git/src/worktrees/gems/feature-waypoint`), batch 202612271713
- [x] 00286-waypoint-decisions-v1.md (done 2026-12-28, 2 cycles, lane full, design run, default_model opus): first of eleven waypoint PRDs (00286 to 00296, one chain, in number order). New gems tool `waypoint`, CLI only: the decision store of the Herdr script `~/.config/herdr-app/bin/decision-inbox.mjs` ported to Python on the same SQLite file. The reference script keeps working on that store, so columns are only added (`project`, `answered`) and each sentence, limit and state must match it.
- Source of the chain: `intake/processed/00286-waypoint-plans-and-decisions/discovery.md` (D1 to D5 are this PRD). gems is public: no text of the person's plans, decisions or repository names in a fixture, test or document.
- The branch starts at origin/master 0a856227. Review converged, no deferred items, no follow-up PRDs. 00287 to 00296 are not part of this batch.

### bugfix/dot-root-shell-quoting, batch 202612201530
- [x] 00275-dot-run-root-unquoted-v1.md (done 2026-12-22, 1 cycle, fast-track lane): quotes the dotfiles root in the `dot run` alias so a path with spaces or shell metacharacters passes through unexpanded; follow-up 00276 covers the shell adapter's `CommandRun` path (now in backlog, see 00276).

### bugfix/dot-root-shell-quoting, batch 202612202043
- [x] 00160-dotfiles-root-runs-extra-commands-v1.md (done 2026-12-20, 1 cycle, fast-track lane): dot quotes the dotfiles root in shell commands and skips git setup outside a repository (7f438062, tests 51205b16).

### feature/bim-source-links, batch 202612202151

- [x] 00272-bim-serve-patch-input-errors-v1 (1 cycle, fast-track). Invalid patch fields, missing keys and invalid create backmatter now return HTTP 422. The [review](../reviews/00272-bim-serve-patch-input-errors-v1-review-1.md) records 11,442 passed, 16 skipped and 1 xfailed.
- [x] 00273-bim-rust-parser-error-parity-and-pins-v1 (1 cycle, fast-track). Both parsers reject malformed backmatter. BIM checks formatted notes before writing. The [review](../reviews/00273-bim-rust-parser-error-parity-and-pins-v1-review-1.md) records both stops resolved, 128 Rust tests passed and 11,539 Python tests passed, 16 skipped and 1 xfailed.

Open the pull request at step 26 of the [branch plan](../plans/next-feature-bim-source-links.md). After merge, run these PRDs from master by filename in order.

- [ ] 00263-zettel-last-heading-without-newline-v1
- [ ] 00268-bim-body-summary-file-errors-name-file-v1
- [ ] 00270-bim-unreadable-note-guard-gaps-v1
- [ ] 00271-bim-import-force-keeps-skipped-input-v1
- [ ] 00274-bim-scanner-cache-refresh-counts-unparseable-v1

The fast-track run has no batch convergence row. The [report](../autopilot/reports/202612202151-report.md) uses the build resume time from the dispatch ledger because the renderer treated the local batch ID as UTC.

### feature/bim-source-links, batch 202612110007 (follow-ups, by explicit filename)
- [x] 00256-bim-backmatter-operations-v1 (done 2026-12-12, 2 cycles, lane full, design skip, default_model opus): list values written one line per item in `format_reference` (`formatting/markdown_zettel_formatter/helpers.py:165`), `reference_extend`/`reference_delete` targets in `UpdateZettelUseCase`, `collect_pairs`/`build_backmatter_edits` in `edit_helpers`, `bim edit --backmatter-add/--backmatter-del`, one kind of change per call. Cycle 1 swept a HIGH (falsy `0`/`False` list items lost on save); cycle 2 tail-swept a medium (lone `0`/`False` scalar also preserved now, deviating from the PRD's "non-list value written exactly as today" for that one case, commit ab1c6590). Full gate green: 4759 passed, ruff/mypy clean. 1 item deferred (serve `patch` with `reference_extend` skips `check_backmatter`, pre-existing gap, owned by 00261). Branch pushed to origin 2026-12-11, no PR yet.
- [x] 00257-bim-create-sections-and-resources-v1 (done 2026-12-13, 1 cycle, lane full, design skip): `bim create --section NAME=FILE`, `resources` key in the create JSON, documented `extends:` config-template recipe. Fitted into the shipped helper `_split_create_pairs` via `_parse_create_options` (`src/tools/bim/note_write_cli.py`). Review converged in cycle 1: 0 critical/high, 14 single-voice rows, 3 deferred (R1 project notes lose section indentation, R4 `--section` file errors: `RuntimeError` from `expanduser` and non-UTF-8 error lacks the file name, R13 docs say contact links cover the body only), all owned by backlog PRD 00262; 11 discarded.
- [x] 00260-bim-unreadable-note-stops-batch-v1 (done 2026-12-13, 1 cycle, lane fast-track): an unreadable note is skipped in edit, archive, delete and show batches (commits d71306d9, 58b3dbd7). Review: 13 rows, none CRITICAL/HIGH; follow-ups filed as backlog PRDs 00264 (read sites, UnicodeError arm), 00265 (data loss: Rust parser rewrites a note with malformed front matter), 00266 (write/remove failures); R8 tracked by 00216.
- [x] 00264-bim-unreadable-note-remaining-read-sites-v1 (done 2026-12-13, 1 cycle, lane full): the 00260 `except (OSError, UnicodeError)` guard repeated in `bim format`/`import`/`sync`, interactive import and the edit/query TUI read sites, plus pure-Python-parser tests for all seven commands. Review converged, no CRITICAL; one HIGH deferred (`bim import --force` can overwrite a skipped input), hold stub 00267, owned by plan step 14.
- [x] 00261-bim-serve-patch-validates-backmatter-v1 (done 2026-12-13, 1 cycle, lane fast-track): serve `patch` runs `check_backmatter` / `_check_key` for the `reference`, `reference_extend` and `reference_delete` targets (commits 53c755ba tests, a165759b fix). Review converged, no CRITICAL or HIGH; LOW follow-ups (non-string `field` gives 500, missing tests, serve `create_note` 500 on null backmatter) go to a backlog PRD, plan step 18.
- [x] 00265-bim-malformed-front-matter-note-rewritten-v1 (done 2026-12-17, 1 cycle, full lane, 8/8 tasks). BIM skips notes when front matter parsing fails. The gate at 3bb6f730 recorded 11,409 passed, 17 skipped and 0 failed. The manual review converged with Alice, Blake and Bob. Carl's model was unavailable. See the cycle 1 review for evidence because the batch report lacks a review_converged event. PRD 00267 owns the forced import overwrite risk. Plan step 19 tracks the other follow-ups.
- [x] 00266-bim-unwritable-note-stops-batch-v1 (done 2026-12-18, manual PRD, build and fresh-session reviews). Edit, archive, undo and delete continue after per-note write or removal failures. Archive preserves existing destination notes and checks identity and content before removing its own copy during rollback. The review records the hard-link compatibility and concurrent source-edit follow-ups.
- [x] 00262-bim-project-indentation-and-section-file-errors-v1 (done 2026-12-20, 1 cycle, lane full, 4/4 tasks). Both project fixers keep list indentation (`rstrip` / `trim_end`), `bim create --section` names the file on an unreadable or non-UTF-8 file, and the contact-link docs cover section texts. Review converged in cycle 1: 0 critical/high, 4 single-voice low discarded. `_core` rebuilt locally (the `.so` is untracked).

Observations (2026-12-12): the branch is 69 ahead of and 6 behind origin/master. Master commit 6a4ec3f1 edited `prds/backlog/00256-…` (line citations, plus the instruction to change 00250's two-kind message assertions) after this branch built 00256 and moved it to `done/`; both acceptance greps that edit added already exit 1 here, so the content is met, but the next merge of origin/master meets a rename/modify on that file: keep the `done/` location and take master's text. A bare `autopilot select` picks 00160 (unrelated master backlog), so `autopilot/pause-requested` stays in place to stop any loop from draining onto this branch.

### feature/bim-source-links (worktree `~/git/src/worktrees/gems/feature-bim-source-links`), batch 202612102115
- [x] 00249-bim-skill-source-links-v1 (1 cycle, lane solo, design skip): docs-only — amends the `manage-bim` skill to require source links in note backmatter and to document that `bim format` prints unless `-o` is given; test pins the skill's source-link/format rules and `bim format`'s batch `-o` behaviour. Review converged (lane_reviewed), nothing deferred.
- [x] 00250-bim-backmatter-flags-v1 (1 cycle, lane full): review converged, 26 findings (0 critical/high), 25 single-voice discarded, 1 medium swept via Tail sweep; nothing deferred.

Observations: solo lane (docs/test-only PRD) ran one zero-context review pass per PRD 00205 routing; no production/security diff, so no escalation to the full gate. 00250 ran the full lane/cycle with a Tail sweep for the one swept medium finding.
- [ ] Ship gate: follow-up PRDs 00256 (bim backmatter operations; eligibility waits for 00250 in done/), 00257 (bim create sections and resources; waits for 00256) and 00260 (an unreadable note stops a bim edit/archive/delete/show batch half done; 00250 review row R3, reproduced 2026-12-11; waits for 00250 in done/) and 00261 (the serve `patch` action checks backmatter like the CLI; 00256 review row R1, deferred 2026-12-11; waits for 00256 in done/) run on this branch by explicit filename before the PR opens. 00250 review row R16 (a repeated `--backmatter` key keeps the last value) is owned by 00256 Problem item 1.
### bugfix/bim-note-safety, batch 202612202359
- [x] 00210-archive-deletes-already-archived-note-v2.md (done 2026-12-25, 4 review cycles; full suite 11347 passed, 17 skipped at e0788d79): `bim archive`, `--undo` and `bim import` no longer delete or overwrite a note that is its own destination or another listed input. Cargo tests, parity and `pre-commit --all-files` were not rerun at finalize.

Observations: Carl (Gemini) failed in cycles 3 and 4 (copilot reports `gemini-3.8-flash` not available). `sonnet-run.sh` cannot refresh OAuth in the sandbox; the native `autopilot:pat` agent worked.

### feature/bim-naive-timezone, batch 202612062238 (PR #334 closure)
- [x] 00247-bim-date-range-errors-v1.md (done 2026-12-08, 1 cycle, lane full, design run; suite 10370 passed, 17 skipped at f0efcd21): closes PR 334 closure-audit R3. `to_naive_timezone` raises a contextual ValueError (date + zone) instead of a raw OverflowError when a UTC instant leaves the zone's year 1-9999 range; query returns a failed `CommandResult`, serve read routes raise `HTTPException(422)`, failed saves keep note bytes. Source: `reviews/pr-334-review-2026-12-06.md`.
- [x] 00248-bim-date-range-remaining-surfaces-v1.md (batch 202612080032, done 2026-12-10, 1 cycle, lane full, design run; suite 10565 passed, 17 skipped at 7cfffc00 after the merge of origin/master): closes the 2 deferred 00247 items. show/format/archive/import/sync, interactive import, `-Q`/`-q` selection, the query refresh and the edit/create TUI previews report an out-of-range date instead of a traceback. Guards catch only `ValueError`, only around the format/save/query call; archive fails before the delete and sync before a Jira create or update. Review: 10 findings, none blocking; 3 fixed (unknown `-Q` name traceback, two TUI cancel tests without an assertion), 7 discarded to the review ledger. No deferred items. Open question for the owner (review file, build open item 4): a failed `-Q`/`-q` selection prints a failure and exits 0, as the PRD specifies.
- Batch 202611290950 (24 PRDs, all done) was never archived by its loop; its state is now `autopilot/reports/202611290950-state-final.json` (22634dde).

### feature/bim-naive-timezone (this worktree, `~/git/src/worktrees/gems/feature-bim-utc-ids`), batch 202611290950
- [x] 00165-bim-naive-timezone-v1.md (2 cycles): naive front-matter dates read in a configured IANA zone (default Europe/Prague) in both Python and Rust; chrono-tz in Rust, `ZoneInfo` in Python; cache `CACHE_VERSION` 5 -> 6 with zone in header; query/serve show local dates; closes 00161 review R6-R8. 4 findings deferred (`autopilot/deferred/202611290950-deferred.json`); all are owned by follow-ups 00229 (parity) and 00232 (midnight offset), so the 3 hold stubs `mint-stubs` made were dropped and their ledger keys recorded in 00232.
- [x] 00222-rust-unit-tests-in-ci-v1.md (1 cycle, fast-track lane): CI lint job now runs `cargo test` for the `_core` crate; follow-up 00238 (CI rust step hardening) in backlog.
- [x] 00223-bim-frontend-tests-in-ci-v1.md (1 cycle, fast-track lane): BIM frontend tests run in the CI frontend job; follow-up 00239 (frontend test pin hardening) in backlog.
- [x] 00244-bim-docs-create-zone-wording-v1.md (done 2026-11-30, full lane via `_AUTOPILOT_LANES=off`, design: skip): two `docs/source/tools/bim.rst` wording edits for the daily log and article archive zone; no code.
- [x] 00245-bim-lookup-note-data-dates-in-zone-v1.md (done 2026-11-30, 1 cycle, full lane via `_AUTOPILOT_LANES=off`): `_ZonedZettel` returns zoned copies for `.data` and `get_data()`; stored note untouched. 4 low single-voice findings discarded to the review ledger; follow-up 00246 (primary note `data` variable in zone) in backlog.
- [x] 00246-bim-primary-note-data-variable-in-zone-v1.md (done 2026-11-30, 1 cycle, full lane via `_AUTOPILOT_LANES=off`; 4 low single-voice findings discarded to the review ledger): `_zoned_variables` in `query_zettels_use_case.py` swaps a `ZettelData` for `_zoned_data(value)`; `field: data` columns stay raw.
- [x] 00239-bim-frontend-test-pin-hardening-v1.md (done 2026-11-30, 1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip): one test in `TestFrontendJob` pins the BIM `scripts.test` value and that a `*.test.mjs` file exists; scratch mutations (script value, widget renamed) each fail it. After push the outer controller checks the `frontend (bim)` "Test frontend" log: tests 2, pass 2, fail 0.
- [x] 00224-bim-doc-writer-exact-asserts-v1.md (1 cycle): bim doc writer tests assert one exact outcome each; test-only.
- [x] 00225-zettel-extract-reference-split-v1.md (1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip; follow-up 00240 in backlog): split `extract_reference` under 50 lines into `_merge_reference_items`; pin two untested error paths first.
- [x] 00226-python-filename-title-digits-v1.md (1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip): anchor `DATETIME_PATTERN` in `zettel_file_parser.py` so only a leading date is stripped from a file-name title, like Rust.
- [x] 00227-rust-front-matter-trailing-empty-key-v1.md (1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip): the existing Rust parser reads terminal bare keys as null and matches PyYAML's literal/folded block scalar line breaks for the PRD's cases. noyalib is a direct dep with `default-features = false, features = ["std"]` (no itoa/ryu/serde_ignored in the lock).
- [x] 00241-zettel-timestamp-tag-follows-date-text-rule-v1.md (1 cycle, done 2026-11-30, full lane via `_AUTOPILOT_LANES=off`, design: skip): register a `!!timestamp` constructor returning the text on `_ZettelSafeLoader` so the shared date-text rule decides tagged dates.
- [x] 00228-rust-filename-unicode-digits-v1.md (1 cycle, full lane, design: skip; done 2026-11-30): Rust `date_from_filename` maps Unicode Nd digits to values (run-walk modulo 10) like Python `int(c)`; `CACHE_VERSION` stays 6.
- [x] 00229-zettel-date-text-parity-v1.md (1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: run; done 2026-11-30; fix commit cf1ca9e7, tree byte-identical to reviewed ab0e5054; follow-up 00241): one strict date-text regex shared by Rust `string_to_yaml_value` and Python `parse_date_text`; Python drops PyYAML's timestamp resolver; back matter stays text in both. Must run before 00232 (same date-only branch).
- [x] 00230-zettel-string-date-leaves-id-unset-v1.md (1 cycle, done 2026-11-30, full lane via `_AUTOPILOT_LANES=off`, design: skip): Python `set_default_id` returns instead of raising on a non-datetime `date`, like Rust.
- [x] 00231-bim-save-dates-in-configured-zone-v1.md (1 cycle, done 2026-11-30, full lane via `_AUTOPILOT_LANES=off`, design: skip; follow-up 00242): `_datetime_text` saves in the configured zone (`to_naive_timezone`) instead of the host zone; 00232 owns the double-call cleanup.
- [x] 00232-zettel-date-only-origin-v1.md (1 cycle, done 2026-11-30, full lane via `_AUTOPILOT_LANES=off`, design: run; fix commit 090d8ed1; full suite 9872 passed, 16 skipped, 1 xfailed): `CalendarDate` datetime subclass marks date-only text in both parsers (Rust variant crosses the bridge); formatter writes only `CalendarDate` as a bare date.
- [x] 00233-bim-show-nested-and-expression-dates-in-zone-v1.md (done 2026-11-30, 1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip; follow-up 00243): `_show_in_zone` in the query use case and `_serialize_value` in serve routes convert nested and expression dates to the configured zone.
- [x] 00234-bim-daily-log-in-configured-zone-v1.md (done 2026-11-30, 1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip; follow-up 00244): `create_note.py` daily log, dry-run entry and article archive folder use `to_naive_timezone` instead of the host zone.
- [x] 00235-bim-cache-records-tzdb-release-v1.md (done 2026-11-30, 1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip): Rust cache body gains `tzdb` (chrono-tz `IANA_TZDB_VERSION`) next to zone; `CACHE_VERSION` stays 6; tests in `cache_zone_tests` of `src/rust/src/scanner.rs`.
- [x] 00238-ci-rust-step-hardening-v1.md (done 2026-11-30, 1 cycle, full lane, design: skip): `Run Rust unit tests` moved before `Install dependencies` in job `lint`; pin test compares the whole step dict and bans job `if`/`continue-on-error`, `defaults`, `env`, `container`; `cargo fmt` ban is its own test over every workflow. Five Problem item 2 mutations plus wrong order each fail the pin test on scratch copies (`docs/dev/tmp/replay_00238.py`). Rust suite has 104 tests, so the post-push Linux CI must print 104 passed, not 81.
- [x] 00240-zettel-reference-non-string-key-v1.md (done 2026-11-30, 1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip): `_merge_reference_items` rejects a non-string back-matter key with `Failed to parse reference:` ValueError; param typed `object`, `cast` dropped in `extract_reference`.
- [x] 00242-bim-template-dates-in-configured-zone-v1.md (done 2026-11-30, 1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip; full suite 9955 passed, 16 skipped, 1 xfailed): meeting-minutes and project templates take `now` via `to_naive_timezone`; docs state the title date follows `id_naive_timezone`. Next: 00244.
- [x] 00243-bim-expression-filters-and-lookups-in-zone-v1.md (done 2026-11-30, review converged, 2 rework tasks passed, full lane via `_AUTOPILOT_LANES=off`, design: run; `_ZonedZettel` proxy and `_zoned_variables` in `query_zettels_use_case.py`; full rooted gate 9977 passed, 16 skipped, 1 xfailed, exit 0; history-only fold at 03938127, final tree identical to reviewed 6781fe1e; follow-up 00245 in backlog: lookup note `.data`/`get_data()` dates still UTC).
- [ ] Ship gate: follow-up PRDs 00225-00235, then 00238, then 00239, then 00240 (non-string back-matter key, from the 00225 review), then 00241 (explicit `!!timestamp` tag follows the date-text rule, from the 00229 review), then 00242 (meeting-minutes title and project log-line dates in the configured zone, from the 00231 review), then 00243 (expression filters, expand filters, lookup match and lookup-note dates in the configured zone, plus the naive `now()` docs example, from the 00233 review), then 00244 (bim.rst daily-log zone wording and the archive folder zone, from the 00234 review), then 00245 (lookup note `.data` and `get_data()` dates in the configured zone, from the 00243 build), then any newly generated follow-ups, all run on this branch (00223 done) (decided 2026-11-29; a move of 00224-00226 to master was reverted, master 0fef7af5). Also gating: agent-plugins 00104. Gated PRDs carry `eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py` (00238 has none). Merge origin/master, then run each by explicit filename.
- Backlog holds a second `00165-` file (square-brackets crash), unrelated; this worktree handles only the timezone PRD and its follow-ups.

Observations: `mint-stubs` numbers from this branch's PRD dirs only, so before master is merged it reuses numbers master already holds (it picked 00207-00209). Merge master before minting.

### bugfix/empty-path-setting (worktree `~/git/src/worktrees/gems/bugfix-empty-path-setting`), batch 202611291445
- [x] 00158-empty-path-setting-uses-cwd-v1 (1 cycle, lane full, design skip): `BimSettings` rejects an empty/whitespace `path_*` value (env, YAML, direct) with `must not be empty; give a directory, or unset BUVIS_BIM_<FIELD>`. fctracker `transactions_dir` deliberately unchanged (empty default means "not configured"). Branch forked from master `dd7acbf5`. Review converged, 0 critical/high, 8 medium/low discarded (ledger in `reviews/00158-…-ledger.json`); nothing deferred. Suite 9269 passed, 17 skipped at 2d86b01d.

- [x] 00237-bim-empty-path-test-gaps-v1 (batch 202612051216, 1 cycle, lane full, design skip): tests only, closes 00158 review rows R2/R3 (direct `BimSettings` construction, exact CLI diagnostics, YAML case through the CLI). No `src/` change. Review converged; 4 single-voice Bob M/L findings discarded; nothing deferred. Gate 9510 passed, 17 skipped at c006edb5. Follow-ups done, so draft PR #313 can go to review.

Observations: batch scoped to this worktree's one PRD; Eve (fable) lens lost, codex probe unhealthy (`~/.codex/codex-hook` missing), Bob ran on codex anyway.
- Backlog has duplicate sequence numbers (two 00157, 00158, 00160, 00161, 00162): select by full filename, never by number.

### feature/engram-port-settings (worktree `~/git/src/worktrees/gems/engram-port`), batch 202611290908
- [x] 00196-engram-port-settings-v1 (2 cycles; 9 single-voice medium/low review findings fixed in c7ab24e1, cherry-picked from `bugfix/engram-settings-review-followups`; PR #316) (port Phase 2): `EngramSettings(GlobalSettings)` replaces `config.toml` reads; legacy-only TOML prints YAML and exits 1 for operator commands only (`nudge`/`mcp` keep their contracts); autouse conftest tripwire keeps every engram test off the real `~/.local/share/engram` and closes hold stub 00175 (R7). Phase 1 (00174) merged to master as #302 (4ab0e4f8).
- Branch is master + the PRD-start and catchup commits; origin/master a4724231 (bim UTC ids, unrelated) merged in on 2026-11-29.
- #297 (2397ef56) runs every test with auto-update disabled, so `BUVIS_DEV_MODE=1` is no longer needed for the full suite on this branch.
- Next phases queued in backlog: 00197 (Click CLI + contract tests), 00198 (release/cutover); both eligibility-gated on the previous phase landing on master.

### feature/bim-utc-ids (batch 202611231043, then batch 202611242230)
- [x] 00161-bim-utc-ids-v1.md (1 cycle): ids are UTC digits of `date`; same-second collisions take seconds `60`-`99`, no sleep. Python and Rust changed together; parity tests pin them.
- [x] 00162-bim-migrate-ids-to-utc-v1.md (3 cycles, batch 202611242230; cycle 3 capped, R1/R2 fixed outside the cap, 24 findings deferred and 12 hold stubs 00166-00177 minted, several duplicates of each other; on 2026-11-29 the seven whose numbers master already used moved to 00200-00206): standalone script in `docs/dev/project-management/spikes/bim-migrate-ids/`, no bim import, no CHANGELOG; gate is `uv run pytest docs/dev/project-management/spikes/bim-migrate-ids`. It restates the 00161 UTC rule instead of importing it.
- [ ] 00165 intake (Prague rule: naive dates read in a configured zone) carries verified findings R6/R7/R8 from the 00161 review ledger.
- [ ] 00122, 00123, 00156-00160 in backlog (other features).

Observations: the dot two-host pull tests error in the agent sandbox (fixture git commit exits 128); deferred in `deferred/202611231043-deferred.json`. Rebuild and sign the `_core` `.so` before parity tests.

### feature/engram-port (worktree `~/git/src/worktrees/gems/engram-port`), batch 202611250726
- [x] 00174-engram-port-core-library-v1 (1 cycle; 10 tasks; 1356 ported tests + Windows lock tests, coverage 96.65%). 3 deferred items in `autopilot/deferred/202611250726-deferred.json`; hold stub 00175 (rebuild test touches the live user store dir). Full suite needs `BUVIS_DEV_MODE=1` while this branch's version trails PyPI (auto-updater execvp's pytest).
- Was: 00174 (port Phase 1: copy buvis/engram e413696 `src/engram` -> `src/tools/engram`, tests -> `tests/tools/engram`, `engram` extra with exact pins, deferred console script in `check_tool_wiring.py`). Behavior parity is the contract: no string/SQL/cache-key/default-path change; tree-sitter pinned 0.26.1 because chunk output keys the production cache.
- Held QA PRDs 00185-00195 (renumbered from 00163-00173 on master, ac1d372e) change behavior on purpose and must NOT leak into this port.
- Premise re-checked 2026-11-25: `git -C ~/git/src/github.com/buvis/engram diff --quiet e413696 HEAD -- src tests` exits 0.
- Merged origin/master (0.21.0) into the branch on 2026-11-28 for PR #302.
- No `engram` console script until Phase 4: a gems release would otherwise take `~/.local/bin/engram` from the standalone install.

### Batch 202611250933 (feature/00177-update-fails-on-stale-uv-index worktree)
- [x] 00177-update-fails-on-stale-uv-index-v1.md (1 cycle, fast-track lane): the updater runs `uv cache clean --force buvis-gems` before a uv-backed upgrade so a stale cached index no longer blocks the update. 4 findings deferred (1 HIGH pre-existing: 49 tests in `tests/lib/pybase/configuration/test_click_integration.py` reach the real updater, measured 2026-11-25; fixed by PR #297 with a root `tests/conftest.py` guard; stub 00178 closed, and 00169 cut down to backup `HOME` isolation there). PR #296.

Observations: batch scoped to this worktree's one PRD; the deferred JSON records lacked `issue`/`reason` fields, so `render report` exited 12 until they were added.

### Batch 202611131903 (feature/config-local-layer-braid worktree, PR #275 open)
- [x] 00136-sysup-plan-config-errors-raw-v1.md (1 cycle, lane full): sysup `load_config` now projects the merged layers onto its own plan keys before validation (shared keys like `debug` no longer trip `extra="forbid"`), rejects unknown keys only in `buvis-sysup*.yaml`, and renders validation/merge errors as one `FatalError` line naming the file and field, never a raw traceback or pydantic URL. backup confirmed on the same shared-key cases. Review cycle 1 converged (no CRITICAL/HIGH); tail sweep (tasks 4-5) caught `ConfigurationError` escaping `_merge_layer`'s load handler in both sysup and backup, and fixed sysup's error attribution to track by nested field path instead of last-writer-wins per entry.
- 00137-yaml-auto-update-ignored-v1.md stalled at the rework cap (`site: cap_regression`, cycle 2 of 2): the cycle-1 rework introduced a regression (R1, `click_integration.py:210` - the global `BUVIS_AUTO_UPDATE` fallback flips the `enabled` decision but the settings object handed to `check_and_update` still carries `auto_update=False`, dead branch in production). Moved to `prds/hold/`; four unresolved findings recorded in the batch deferred JSON; three triage stubs minted (00141, 00142, 00143, also in `hold/`, never auto-selected). Per-PRD reset ran; a human must resolve it.
- [x] 00138-failed-commands-exit-zero-v1.md (2 cycles, lane full): added opt-in `exit_on_failure` to `console.report_result`, converted `dot`/`postup` and the remaining tool CLIs' terminal `report_result` calls so a failed `CommandResult` now exits non-zero, with `muc tidy`'s per-step loop and `bim doc triage --approve` recorded as deliberate exit-0 exceptions. Cycle 1 rework closed two CRITICALs (postup brief, 16 unconverted dot/postup callers) plus the dot-pull rescue-plan bypass; cycle 2 converged with one tail-sweep fix (real `RescuePlan` error in the pull-failure tests). Five pre-existing untouched-test findings deferred; two triage stubs minted (00144, 00145, in `hold/`, never auto-selected).
- [x] 00139-shared-config-typos-invisible-v1.md (2 cycles, lane full): replaced the `config.yaml`/`buvis.yaml` full-exemption-by-filename branch with a warn-only check (unknown top-level key warns naming file+key unless it matches the resolving tool's own fields/deferred keys or a registered tool's `buvis.config_settings` entry-point name), added `registry.py`'s `known_tool_names()` entry-point discovery, docs + CHANGELOG. Cycle-1 rework fixed a `GlobalSettings` false-positive, a 60-line/5-deep `_load_yaml`, a leaking `lru_cache` in tests, and a missing real-entry-point integration test. Cycle 2 capped with no CRITICAL: 2 cap-overflow deferrals (R1 high - the GlobalSettings fix is unpinned by tests; R2 medium - `self._own_fields` instance state instead of the specified `_load_yaml` keyword arg), 6 other findings discarded/settled; 3 triage stubs minted (00146-00148, in `hold/`, never auto-selected).
- [x] 00140-library-warnings-lack-marker-v1.md (1 cycle, lane full): library config warnings print as bare log lines without the console's ` ⚠ ` marker; bridged `logging` records from the configuration loggers to `console.warning` in the CLI wrapper, deduped per process. Review cycle 1 converged (no CRITICAL/HIGH); tail sweep (task 3) added via micro lane after Pat's per-task review failed twice on runner errors (`oauth_token_revoked`, then a session-id collision) — recorded fail-loud, no CRITICAL/HIGH outstanding since the PRD-level lenses had already converged. Full suite green: 7708 passed, 16 skipped, 1 xfailed, 10 pre-existing unrelated env errors (`tests/tools/dot/test_pull_divergence_two_hosts.py`). 00141-00148 are triage stubs in `hold/`, never selected.
- Pre-existing CI gap on this branch: the `tools` matrix job (`Test` workflow, run 43489852990, 2026-11-13) fails with `TOOLS_RESULT: failure` even though the shown zseq sub-job passed 25/25; root tool among the many changed (backup, bim, braid, dot, fctracker, fren, klyreon, morph, muc, netscan, outlookctl, pinger, postup, puc, readerctl, sysup, vuc, zseq) is not yet isolated. Pre-existing, not caused by 00136-00140 - investigate only if it blocks a future PRD's own tool tests.

### Batch 202611101200 (feat/config-local-layer-braid worktree, `~/git/src/worktrees/gems/feat-config-local-layer-braid`)
- [x] 00122-config-machine-local-layer-v1.md (1 cycle, fast-track lane): dropped `local.yaml` sibling twins for a `~/.local/.config/buvis` machine-local config layer, per `~/.claude/AGENTS.md`'s "machine-local config never sits loose beside tracked config" rule.
- [x] 00123-braid-config-in-buvis-yaml-v1.md (1 cycle, lane: full): braid drops `~/.config/braid/sources.d` and `--config-root`/`BUVIS_BRAID_CONFIG_ROOT` for `sources`/`policies` lists in `buvis-braid.yaml`, read through the shared loader so 00122's machine-local layer composes them via `sources+:`. Depends on 00122 (done). Source: gems#272; sibling issue #273 (config loader machine-local read path) is a separate PRD, not in scope here. Review cycle 1 converged: 12 autonomous-decision findings all single-voice [1/4], discarded to the audit ledger, no CRITICAL/HIGH.

Observations: batch 202611131903 drained (4 PRDs done: 00136, 00138, 00139, 00140; 00137 stalled to `hold/` at the rework cap, a human must resolve it); batch 202611101200 drained earlier (both PRDs done); `docs/dev/project-management/prds/backlog/` was missing in this worktree (recreated via mkdir -p — the Phase 0 lifecycle-dir step should have created it).

### feature/muc-tidy-reporting
- Implemented intake `00121-muc-tidy-report-through-console/idea.md`: all five helpers return actions and recoverable warnings through `CommandResult`, aggregated by `DirTree` and `CommandTidy`. No logging remains in muc.
- Decisions: show every action, continue after individual failures, keep warnings at exit status 0. CLI selects literal console rendering while programmatic results retain plain text. Case-only extension changes compare names rather than Windows case-insensitive Path equality.
- Created from master at `7cae3a37` on 2026-11-10 00:12 CET; no PR or wip PRD. Implementation verified with the muc suite, ruff and mypy.
- Independent native Claude Sonnet 5.5 review at high effort found no blockers; follow-up fixes passed re-review with no remaining actionable findings. Evidence and deferred pre-existing risks: `reviews/muc-tidy-reporting-independent-review.md`.
- The older BIM progress notes below are historical: PRDs 00118–00120 landed in #269, the branch's starting commit.

### feature/improve-bim-from-skill-experience
- PRD 00118 has committed local-time identity, collision-safe allocation, and shared scripted command/body/source/dry-run behavior. Original tasks 1–2 are complete; task 3 has passing tests but lacks Pat review because its assembled review exceeded the 50 KB dispatch cap. CLI scripting flags, failure exits and documentation remain unfinished.
- Replan attempt 1 has a hard 75,000-token per-task budget. A file-boundary split still leaves the required CHANGELOG.md task at 81,132 tokens under the installed full-file estimator (80,696 before any requirement or plan text). The canonical oversized_task stall parks 00118; see autopilot/reports/00118-replan-1-budget.md and its JSON evidence. No implementation or completion review ran in this replan session.
- Preserve d8692476 as the original work_start_sha in the archived state and retain all contributing Sol/Astra metadata and raw worker logs. The branch also contains large retained transcripts and PM evidence.
- Preserve Path return type, shared five-candidate allocation budget, no-write dry run, formatter injection across CLI/TUI/WebUI, and JSON payload exception to console output.
- PRDs 00119 and 00120 remain dependent follow-ons and must await completion reviews.

### Batch 202611042342 (feat/braid worktree, `~/git/src/worktrees/gems/braid`)
- [x] 00115-braid-port-skills-parity-v1.md (2 cycles): braid ported into `src/tools/braid/`; two deliberate parity breaks fixed in cycle 1 (Windows junction via `_winapi`, not cmd.exe; non-UTF-8 inputs exit 2). The cmd.exe junction injection still lives upstream in agent-skills braid.
- [x] 00116-braid-rules-kind-v1.md (2 cycles): rules as a second kind (`domain/rules.py`), generated single-file host instructions, `UNMANAGED` host links. Cycle-2 rework: Windows instruction-file ownership judged by pre-write identity, `sync_rules` emit taken positionally.
- The worktree's `wip/` also held a stale copy of 00117, which belonged to the master checkout's batch 202611040755 and was never selected there; the 2026-11-08 merge into master kept master's `done/` move.
- Pre-merge branch review (2026-11-08, `reviews/feat-braid-branch-review-1.md`): 4 single-voice Lows, no rework; full suite 6824 passed at b27b48b5.
- New tool gotcha: `src/tools/` now holds 17 tools (backup, klyreon, postup not in the AGENTS.md tree), so the README "15 -> 16" count in 00115 must be checked against the real README count.

### Batch 202611040755
- [x] 00117-backup-bundle-out-under-source-v1.md (2 cycles)

Observations: Batch drained; all four tasks completed, including the cycle-2 Tail sweep. Both provider rosters and the original and companion implementation audits passed the host evidence gate. Final isolated suite: 6654 passed, 16 skipped, 1 xfailed; backup ruff and mypy passed. Earlier host-dependent test isolation failures remain in the deferred ledger. Evidence: `autopilot/reports/202611040755-report.md` and `autopilot/reports/00117-tail-sweep-work.md`.

## Related context

2026-12-29, repo and portfolio returned the same hits for `waypoint web Waypoint 7 of 11: read-only plan commands`.
- 00292:7 (0.0164) sets the scope.
- 00292:102 (0.0161) lists the read commands.
- 00293:7 (0.0159) owns edits.
- 00292:49 (0.0156) specifies the output.
- 00291:7 (0.0154) supplies the parser.

Portfolio status at the task 4 refresh exited 1 with 5 stale and 1111 dead PRDs.

2026-12-29, repo and portfolio returned the same gems PRDs for `waypoint web Waypoint 6 of 11: plan format library`.
- 00291:7 (0.0164) defines parity.
- 00296:7 (0.0161) consumes plan details.
- 00293:7 (0.0159) owns file writes and checks.
- 00290:7 (0.0156) supplies the web inbox.
- 00288:7 (0.0154) defines the HTTP action contract.

Portfolio status exited 1 (5 stale PRDs, 1093 dead). Some older reviews lack frontmatter and did not index.

2026-12-28: topic `waypoint web / Waypoint 5 of 11: web app, inbox and decisions`. The portfolio query returned only the waypoint PRDs of this chain (00290 0.0328, 00296 0.0161, 00289 0.0159, 00288 0.0156, 00295 0.0154). Repo index not run (this worktree is not registered). Review harvest upserted 00288 (98, 80) and 00289 (119). Staleness (`engram status --scope portfolio`, exit 1): memory stale=21; transcripts stale=1 dead=28110; prd stale=5 dead=1697; code stale=184 dead=718.

2026-12-28: topic `waypoint web / Waypoint 4 of 11: web app shell and login on an iPhone`. Repo and portfolio queries returned only the waypoint PRDs of this chain (00289 0.0328, 00296 0.0161, 00290 0.0159). Repo index and review harvest not run (this worktree is not registered). Staleness (`engram status --scope portfolio`, exit 1): memory stale=21; transcripts stale=1 dead=28110; prd stale=5 dead=1683; code stale=182 dead=718.

2026-12-28: topic `waypoint web / Waypoint 3 of 11: decisions over HTTP`. The portfolio query returned only the waypoint PRDs of this chain (00288 0.0164, 00295 0.0161, 00287 0.0156, 00296 0.0154). Repo index and review harvest not run (this worktree is not registered). Staleness (`engram status --scope portfolio`, exit 1): memory stale=22; prd stale=5 dead=1683; code stale=193 dead=718.

2026-12-28: topic `waypoint web / Waypoint 2 of 11: server and its access rules`. Repo and portfolio queries returned only the waypoint PRDs of this chain (00287 0.0328, 00288 0.0161, 00295 0.0159). Review harvest not run: no new review files on this branch. Staleness (`engram status --scope portfolio`, exit 1): memory stale=21; prd stale=5 dead=1668; code stale=180 dead=718.

2026-12-27: topic `waypoint / Waypoint 1 of 11: decisions`. Repo and portfolio queries returned only unrelated "Decision gate" sections of old review files (00109, 00098, doogat/ddb 00200, agent-skills 00131; 0.0154-0.0164), so no related prior work is indexed. The word "decisions" matches the review format, not the inbox. Review harvest not run: this branch has no new review files. Staleness (`engram status --scope portfolio`, exit 1): memory stale=20 dead=1; transcripts stale=1 dead=28110; prd stale=9 dead=901; code stale=189 dead=747, skipped=3860, excluded=12710.

2026-12-12: topic `bim source links / bim create: fill named sections and report the resources folder`. Repo and portfolio queries returned the PRD itself, indexed from the master checkout (`prds/backlog/00257-…:8-11`, `:124-181`, `:68-69`, `:48-49`, 0.0156-0.0164), plus:
- `prds/done/00120-bim-create-vault-links-v1.md:81-105` — 0.0154, the PRD that added contact links and the daily log to `bim create`; `_link_contacts` and `vault_links.link_contacts` come from it.
- one cellar transcript of a gems session (0.0164, portfolio only), not opened.
Review harvest upserted the 00256 review files (134, 142) and audit (12); files without review frontmatter are rejected as before. Staleness (`engram status --scope portfolio`, exit 1): memory stale=14 dead=1; transcripts stale=8 dead=25031; prd stale=108 dead=977; code stale=261 dead=691, skipped=2638, excluded=6795.

2026-12-11: topic `bim source links / bim: several backmatter values, add a value, delete a field`. Repo and portfolio queries returned the same hits, all PRD text indexed from the master checkout:
- `prds/backlog/00256-bim-backmatter-operations-v1.md:8-11`, `:62-67`, `:54-59`, `:14-33` — 0.0154-0.0164, this PRD (title, add-a-value, repeat-a-key, problem statement).
- `prds/backlog/00250-bim-backmatter-flags-v1.md:8-11` — 0.0156, the parent PRD (now in `done/` on this branch).
Review harvest upserted the 00249 (22) and 00250 (145) review files. Staleness (`engram status --scope portfolio`, exit 1): memory stale=12; transcripts dead=24408; prd stale=98 dead=956; code stale=112 dead=690, skipped=2634, excluded=6762.

2026-12-08: topic `bim naive timezone / bim: report the configured-zone date-range error on every remaining surface`. Engram query skipped (stat-only catchup, branch diff output 1.2 MB); no hits, no staleness stamp. Source evidence: PRD 00247 deferred items in `autopilot/deferred/202612062238-deferred.json` and `reviews/pr-334-review-2026-12-06.md`.

2026-12-06: topic `bim naive timezone / BIM reports dates outside the configured zone's calendar range`. Engram query skipped (stat-only catchup on a 27-file, 2341-line branch diff); no hits, no staleness stamp. The source evidence is `reviews/pr-334-review-2026-12-06.md:149-278`.

2026-11-29: topic `bim naive timezone configured zone front matter dates`, portfolio only (repo index not run). Hits: `tests/tools/bim/doc/test_audit_models.py:117-119` (0.0156, existing naive-datetime rejection test in bim doc, separate path) and the 00162/00118 PRDs (0.016, the UTC-id and local-time-id history this PRD builds on). No prior zone-config code exists.

2026-12-05: topic "bim empty path test gaps". Portfolio query only (worktree repo index not run): hits are the PRD itself (master copy `prds/backlog/00237-…:7-10`, 0.033) and its parent `00158-empty-path-setting-uses-cwd-v1.md:81-86` (0.016); two unrelated cellar transcripts. No staleness stamp taken.

2026-11-29: topic "empty path setting / An empty BUVIS_BIM_PATH_* variable makes bim act on the working directory". engram skipped per `autopilot catchup-probe` (skip list: engram); no query, no hits, no staleness stamp. Source evidence: `audit-results/agoge-2026-11-23.md` finding 11.

2026-11-29: topic `engram port settings Gems settings`. Repo and portfolio queries returned the same hits:
- `gems/.../prds/backlog/00196-engram-port-settings-v1.md:7-10` — 0.0328, this PRD (indexed from the master checkout).
- `gems/.../prds/hold/00195-engram-correct-operating-documentation-v1.md:48-53` — 0.0317, held QA PRD on install/config docs; overlaps the configuration.rst edit here, do not pull its behavior changes in.
- `gems/.../prds/done/00174-engram-port-core-library-v1.md:31-34` — 0.0161, Phase 1 library port contract.
- `gems/.../prds/backlog/00197-engram-port-click-cli-v1.md:1-6` — 0.0156, next phase.
Staleness (`engram status --scope portfolio`, exit 1): memory stale=5; transcripts dead=13848; prd stale=1 dead=83; code stale=29 dead=66, skipped=2464, excluded=6273. Review harvest skipped: no new review files on this branch.

2026-11-24: topic `bim migrate ids to utc one-off script`. Portfolio hits are the PRD itself (`prds/backlog/00162-bim-migrate-ids-to-utc-v1.md:6-21`, ~0.016) and the 00161 PRD (`:121-129`); no prior migration code exists. Repo index not run (worktree unregistered). GitHub: 2 open issues (#272, #273), PR #275 (config layer) open; master CI green 2026-11-24.

2026-11-23: topic `bim utc ids note id collision suffix`. Portfolio hits are the PRD itself (`prds/backlog/00161-bim-utc-ids-v1.md:6`, `:38`, ~0.016) and transcripts of the feature/improve-bim-from-skill-experience sessions (PRD 00118, the local-time rule this PRD reverses). Repo-scope index and status were not run (worktree unregistered, as before).

2026-11-25: topic `engram port core library`, portfolio query (repo scope not indexed for this worktree):
- `gems/docs/dev/project-management/discovery/00163-engram-port-plan.md:179-189` — 0.0164, phase ordering of the port.
- `engram/src/engram/cli.py:1-42` — 0.0164, the source CLI module context being ported.
- `gems/docs/dev/project-management/prds/hold/00166-engram-bound-indexing-to-repositories-v1.md:74-80` (now 00188) — 0.0161, a held QA correction (do not apply here).
- Two cellar transcript hits, unrelated.
Staleness (`engram status --scope portfolio`, exit 1): memory stale=5; transcripts dead=9088; prd dead=56; code stale=23, skipped=2463, excluded=6459. Review harvest skipped (no new review files on this branch).

2026-11-13: topic "config local layer braid / sysup crashes or dumps raw pydantic errors on valid-looking config". engram skipped per `autopilot catchup-probe` (skip list: engram); no query, no hits, no staleness stamp. Source evidence: `audit-results/agoge-2026-11-10-2.md` finding 8 and `agoge-2026-11-12.md`. Task restore: `no_tasks_dir`.

2026-11-10: topic `muc tidy reporting`. Repo indexing/query and review harvest could not resolve this unregistered worktree. Portfolio hit: `gems/src/tools/muc/cli.py:60-86` — 0.0164, the existing tidy renderer. Other returned hits were unrelated. Portfolio status reported stale/dead rows (exit 1), including code stale=34/dead=133; results are not a fresh repo index. Task restore returned `no_project_data`.

2026-11-09: engram review harvest, indexing and related queries skipped per catchup probe; engram unavailable/unregistered. Topic: "improve bim from skill experience — bim create: scripting contract for agents". No query or portfolio staleness stamp was obtained. Source rationale is the 2026-11-08 create-note comparison recorded in PRD 00118; no discovery document was created.

2026-11-05 (topic "braid" / "braid: add rules as a second composed kind"): engram skipped by `autopilot catchup-probe` (unregistered), no query ran, no hits. Source discovery: `~/.claude/docs/dev/project-management/discovery/00182-layer-agent-rules-across-hosts.md`.

2026-11-04 (topic "braid" / "braid: port the skill composer into gems at parity"): engram skipped by `autopilot catchup-probe`, so no query ran and no hits are recorded. Reference code lives at `~/git/src/github.com/buvis/agent-skills/src/agent_skills_braid/cli.py` and `tests/test_braid*.py`.

Previous (2026-10-29): No topic this session: catchup ran on master with no `prds/wip/` directory, so no engram query was made. Review harvest ran: 13 review files upserted, the rest (audits, task logs, backlog reviews, `docs/dev/tmp` scratch) rejected for missing or incomplete frontmatter, which is expected for those formats. `engram status --scope portfolio` (exit 1, 2026-10-29): memory 192/stale 24/dead 1; prd 11485/dead 3063; discovery 554/dead 50; transcripts 17713/dead 17604; code 62674/stale 69/dead 1466, skipped 5840; findings 49747; decision 29. The dead rows are the staleness stamp any later portfolio hit should be read against.

## GitHub State
- 2026-12-29 22:11 UTC. PR #386 at e4a813b4 had two checks running, two successful and one neutral. Auto-merge was off. Used branch statistics for 192 changed files.
- 2026-12-29 21:35 UTC. PR #386 has auto-merge off, no reviews and no unsuccessful checks. Issues #349, #347 and #308 remain open. Used branch statistics for 182 changed files.
- 2026-12-29 (00291 resume catchup): 3 open issues, unchanged. PR #386 open with no reviews, its Test run queued, no failed runs on this branch. origin/master moved to 6fe94977 (Python 3.11 floor). Last master Test failure 52299600931 is `LIB_RESULT: abandoned`, a runner cancel. The recorded plan corpus is 100 MB in the tree and 2 MB packed.
- 2026-12-29 14:04 UTC, PR #386 tracks 00287 to 00296. Auto-merge off, 22 successful checks, 16 pending. Open issues #349, #347 and #308 are outside Waypoint. Catchup used the diff statistics for 150 files and 27,230 additions.
- 2026-12-28 (00290 catchup): no change in the 3 open issues. 14 open PRs, none touches waypoint; #381 (Renovate, all non-major) can touch a frontend lock. Master is 1 commit ahead of this branch's base (ee0ad21a, PRDs only). Last master failure is still 52299600931, a runner cancel. No runs on this branch.
- 2026-12-28 (00289 catchup): 3 open issues, unchanged (#349, #347, #308). PR #384 (bim last heading) and the dependency PRs are open. Master has `@sveltejs/kit` 3.7.0 (#379), the version of the postup frontend here too.
- 2026-12-28 (00288 catchup): no change in the open issues and PRs. 116 unreleased master commits since `gems-v0.21.0`; master is 1 commit ahead of this branch's base (ee0ad21a, PRDs only). Last master Test failure 52299600931 (f3949ad2, PR #383): `LIB_RESULT: abandoned`, a runner cancel. No runs on this branch.
- 2026-12-28 (00287 catchup): 3 open issues, unchanged (#349, #347, #308). Open PRs: #384 (bim last heading), #382 (dot quoting) and the dependency PRs, one of them security (#357 soupsieve 4) and one for FastAPI (#369); a change of `uv.lock` here can conflict with them. 115 unreleased master commits since `gems-v0.21.0`. Last master Test failure 52125947850: `TOOLS_RESULT: abandoned`, a runner cancel. No runs on this branch.
- 2026-12-27 (00286 catchup): 3 open issues (#349 engram tree-sitter-language-pack v2, #347 pre-commit ruff hook vs lock, #308 bim tests). Open PRs: #382 (dot quoting follow-ups) and 12 dependency PRs, one of them security (#357 soupsieve 4, CVE-2026-126190); none touches waypoint. A lock or `pyproject.toml` change here can conflict with the dependency PRs. 114 unreleased master commits since `gems-v0.21.0`. Last two master Test failures (51883662244, 51821881628): the read log of 51883662244 says `TOOLS_RESULT: abandoned`, a runner cancel, not a test failure. A master Test run is queued. No runs on this branch.
- 2026-12-12 (00257 catchup): 4 open issues, unchanged (#349, #347, #327, #308). Open PRs: #354, #353, #352, #351 (Dependabot), #346, #336 (Renovate), #332 (draft, backup #327); none touches bim create. No PR for this branch yet (ship gate: 00257, 00260, 00261 first). 88 unreleased master commits since `gems-v0.21.0`. Master failures are four Dependabot updater runs (2026-12-11/12, the updater job, not the Test workflow) and the known Deploy Documentation race 48646260611. No failed runs on this branch.
- 2026-12-11 (00256 catchup): 4 open issues (#349 engram tree-sitter-language-pack v2, blocks #336; #347 pre-commit ruff hook v0.16.3 vs lock 0.17.6; #327; #308). Open PRs: #346, #342 (walkdir 3), #340, #336, #322 (deps), #332 (draft, backup #327). No PR for this branch yet. 82 unreleased master commits since `gems-v0.21.0`. Latest master failure is Deploy Documentation 48646260611 (gh-pages push rejected, fetch first: a race, not a build failure); a master Test run is queued. No failed runs on this branch.
- 2026-12-08 (00248 catchup): 2 open issues (#327, #308). Open PRs: #334 (this branch), #332 (draft), #336, #322, #340, #341 (deps). 54 unreleased master commits since `gems-v0.21.0`. Master Test 47938342735 (7b4949f0) failed with `TOOLS_RESULT: abandoned`, a runner cancel, not a test failure. No failures on this branch; a run is queued.
- 2026-12-06 (00247 catchup): 2 open issues (#327 backup bracketed labels, #308 pre-existing bim tests). Open PRs: #334 (this branch), #332 (draft, backup #327), #336 and #322 (Renovate). 47 unreleased master commits since `gems-v0.21.0`. Branch CI green at a12c3763; a new run is queued after ae02ec50. Last master failure 46744752400 (2026-12-01) was `LIB_RESULT: abandoned`, a runner cancel, not a test failure.
- 2026-12-05: 2 open issues (#325 sysup bracketed labels lost to Rich markup, #308 pre-existing bim tests). Open PRs: #313 (this branch, draft), #316 (engram settings), #322 (Renovate cryptography 51). 39 unreleased master commits since `gems-v0.21.0`. Latest master Test green; no failures on this branch.
- 2026-11-29: 1 open issue (#308, three bim regression tests fail on macOS 3.13 for source frontmatter and a missing notes directory, pre-existing); 0 open PRs. Latest release `gems-v0.21.0` (2026-11-25), 20 unreleased master commits. Latest Test on master green.
- 2026-11-29: 1 open issue (#308 bim: three regression tests fail, pre-existing on macOS 3.13); 1 open PR #306 (bim UTC ids, now merged to master as a4724231). Latest release `gems-v0.21.0` (2026-11-25), 17 unreleased master commits. Last master Test failure 45572023833 (2026-11-25, tools matrix); later master runs green; a new master Test is queued. No runs failed on feature/engram-port-settings.
- 2026-11-30 (00235 catchup): 1 open issue (#308); PRs #313 (draft) and #316 (engram), no scanner.rs overlap. Master Test green; no failures on this branch. Engram query skipped (stat-only catchup).
- 2026-11-30 (00232 catchup): unchanged: 1 open issue (#308); PRs #313, #316, no zettel overlap. Master Test green; no failures on this branch. Engram query skipped (stat-only catchup).
- 2026-11-30 (00231 catchup): 1 open issue (#308); PRs #313 (draft, bim settings) and #316 (engram settings), neither touches the zettel formatter. Master Test green; no failures on this branch. Engram query skipped (stat-only catchup).
- 2026-11-30 (00229 catchup): 1 open issue (#308); PRs #313 (draft, bim settings) and #316 (engram settings), neither touches zettel parsers. Master Test green; no failures on this branch. Engram query skipped (stat-only catchup, branch diff 41 src/test files/3569 lines).
- 2026-11-30 (00228 catchup): 1 open issue (#308); PR #313 (draft, bugfix/empty-path-setting, no zettel overlap). gems-v0.21.0 latest, 27 unreleased master commits. Master Test green 2026-11-30; no failures on this branch. Engram query skipped (stat-only catchup).
- 2026-11-29 (00225 catchup): 1 open issue (#308); 1 open PR #313 (`bugfix/empty-path-setting`, PRD 00158, bim settings, no overlap with zettel helpers). gems-v0.21.0 latest, 25 unreleased master commits. Master Test green; no failures on this branch. Engram related-context query skipped this run (stat-only catchup, branch diff 71 files/5251 lines).
- 2026-11-29: 1 open issue (#308 bim: three regression tests fail for source frontmatter and a missing notes directory, pre-existing on 992d60e1); 0 open PRs. Latest release `gems-v0.21.0` (2026-11-25), 17 unreleased master commits. Latest Test on master green.
- 2026-11-23: 2 open issues (#272 braid config in buvis yaml, #273 config reads `~/.local/.config/buvis`), both covered by open PR #275 (`feature/config-local-layer-braid`, PRDs 00122-00135). Latest release `gems-v0.20.0` (2026-11-10), 26 unreleased master commits. Latest master Test run green; no failures on this branch. PR #275 brings parity test `test_id_cut_from_the_file_creation_time_is_local_wall_clock`, which 00161 must flip to UTC if it lands first.
- 2026-11-25: 2 open issues (#272 braid config in buvis yaml, #273 loader reads `~/.local/.config/buvis`); 0 open PRs. Latest release `gems-v0.20.0` (2026-11-10), 29 unreleased master commits. Latest Test on master green. No runs on feature/engram-port.
- 2026-11-13: 2 open issues (#272 braid config, #273 loader machine-local read path, both addressed on this branch). Open PR #275 (this branch -> master), no reviews; its Test run was queued at catchup. Latest release `gems-v0.20.0` (2026-11-10); 8 master commits since (Renovate frontend bumps #276-#278, muc #274). Master Test green. Remote branches: renovate/patch-all-non-major-dependencies, renovate/lock-file-maintenance, claude/python-3.15-wheels.
- 2026-11-09: 0 open issues; 1 open PR, #267 (`renovate/jsdom-31.x`, jsdom 30.1.3 -> 31.0.0). All listed checks pass. It touches only postup frontend package manifests/lock, with no bim overlap.
- Latest GitHub release: `gems-v0.19.2` (2026-11-08); two master commits follow it.
- Current master `a087e05e`: latest Test and documentation deployment completed successfully (2026-11-09 catchup). Latest completed Test, 42519713815 at `4876cad1`, succeeded, as did `f64f21a4`.
- Most recent historical failure: run 42519342178 (`ad421654`), lint Type check. Fix `f64f21a4` records Linux mypy treating darwin-only `_libc` as undefined and failing to narrow `hasattr(os, "setxattr")`; selecting the backend by `sys.platform` fixed it. Retrieved error: `src/tools/muc/shared/dir_tree/merge_mac_metadata.py:97: error: Name "_libc" is not defined [name-defined]` (1 error, 570 source files checked). No failing runs exist for this feature branch.
- Remote branches seen: master, gh-pages, renovate/jsdom-31.x, renovate/lock-file-maintenance, claude/python-3.15-wheels. Local `agoge/authored-tests-2026-10-26` remains; cleanup eligibility was not established.

## Project Health
- Latest master CI is green; this feature branch has committed production changes but no completion review. This catchup ran no tests and implemented no code. PRDs 00119 and 00120 remain blocked on 00118's implementation and completion review.
- Current dependency PR has green checks. Preserve the existing postup committed-build constraint when assessing its lockfile update.
- Local tests historically need isolated Cargo/config/state directories and removal of `GIT_AUTHOR_*`/`GIT_COMMITTER_*` noise. Re-evaluate those environment workarounds against the active host before applying them; prior capsule counts are historical evidence, not a baseline for this branch.
- Capability gaps: engram skipped per probe; memory loader returned no files; task-session listing returned `no_tasks_dir`, so no tasks were restored. `TaskCreate`/`TaskUpdate` are not available in this host. No `agent_docs/`, project decisions/troubleshooting keepers, or global `~/.claude/decisions.md` were found.
- PRD 00118 has meaningful external behavior changes (local-time ids and nonzero failure exits); keep release notes and all-interface tests aligned. Muc console-output debt is already recorded in intake 00121, outside this batch.

## Project Memories
- Release: verify PyPI moved after every release (`release-publish-gotcha`).
- CI: three green/red traps (`gems-ci-green-traps`); run mypy locally after any lock refresh.
- Git: `~/.buvis` bare-repo empty-output traps; agoge probe spoofed `origin/master` once, so `git fetch` before trusting ahead/behind.
- Env: Seatbelt profile, not Claude's sandbox, decides writable paths (`local-test-env-traps`).
- Deps: bincode v3 dead, serde_yml 0.0.13 is a terminal shim, ruff pins must move together, frozendict rejected for config until requires-python reaches 3.15.
