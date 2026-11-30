# Project Capsule: buvis-gems

Generated: 2026-11-29 (catchup: feature/bim-naive-timezone, autopilot batch 202611290950)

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

### feature/bim-naive-timezone (this worktree, `~/git/src/worktrees/gems/feature-bim-utc-ids`), batch 202611290950
- [x] 00165-bim-naive-timezone-v1.md (2 cycles): naive front-matter dates read in a configured IANA zone (default Europe/Prague) in both Python and Rust; chrono-tz in Rust, `ZoneInfo` in Python; cache `CACHE_VERSION` 5 -> 6 with zone in header; query/serve show local dates; closes 00161 review R6-R8. 4 findings deferred (`autopilot/deferred/202611290950-deferred.json`); all are owned by follow-ups 00229 (parity) and 00232 (midnight offset), so the 3 hold stubs `mint-stubs` made were dropped and their ledger keys recorded in 00232.
- [x] 00222-rust-unit-tests-in-ci-v1.md (1 cycle, fast-track lane): CI lint job now runs `cargo test` for the `_core` crate; follow-up 00238 (CI rust step hardening) in backlog.
- [x] 00223-bim-frontend-tests-in-ci-v1.md (1 cycle, fast-track lane): BIM frontend tests run in the CI frontend job; follow-up 00239 (frontend test pin hardening) in backlog.
- [x] 00224-bim-doc-writer-exact-asserts-v1.md (1 cycle): bim doc writer tests assert one exact outcome each; test-only.
- [x] 00225-zettel-extract-reference-split-v1.md (1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip; follow-up 00240 in backlog): split `extract_reference` under 50 lines into `_merge_reference_items`; pin two untested error paths first.
- [x] 00226-python-filename-title-digits-v1.md (1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip): anchor `DATETIME_PATTERN` in `zettel_file_parser.py` so only a leading date is stripped from a file-name title, like Rust.
- [x] 00227-rust-front-matter-trailing-empty-key-v1.md (1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip): the existing Rust parser reads terminal bare keys as null and matches PyYAML's literal/folded block scalar line breaks for the PRD's cases. noyalib is a direct dep with `default-features = false, features = ["std"]` (no itoa/ryu/serde_ignored in the lock).
- [x] 00228-rust-filename-unicode-digits-v1.md (1 cycle, full lane, design: skip; done 2026-11-30): Rust `date_from_filename` maps Unicode Nd digits to values (run-walk modulo 10) like Python `int(c)`; `CACHE_VERSION` stays 6.
- [x] 00229-zettel-date-text-parity-v1.md (1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: run; done 2026-11-30; fix commit cf1ca9e7, tree byte-identical to reviewed ab0e5054; follow-up 00241): one strict date-text regex shared by Rust `string_to_yaml_value` and Python `parse_date_text`; Python drops PyYAML's timestamp resolver; back matter stays text in both. Must run before 00232 (same date-only branch).
- [x] 00230-zettel-string-date-leaves-id-unset-v1.md (1 cycle, done 2026-11-30, full lane via `_AUTOPILOT_LANES=off`, design: skip): Python `set_default_id` returns instead of raising on a non-datetime `date`, like Rust.
- [x] 00231-bim-save-dates-in-configured-zone-v1.md (1 cycle, done 2026-11-30, full lane via `_AUTOPILOT_LANES=off`, design: skip; follow-up 00242): `_datetime_text` saves in the configured zone (`to_naive_timezone`) instead of the host zone; 00232 owns the double-call cleanup.
- [x] 00232-zettel-date-only-origin-v1.md (1 cycle, done 2026-11-30, full lane via `_AUTOPILOT_LANES=off`, design: run; fix commit 090d8ed1; full suite 9872 passed, 16 skipped, 1 xfailed): `CalendarDate` datetime subclass marks date-only text in both parsers (Rust variant crosses the bridge); formatter writes only `CalendarDate` as a bare date.
- [x] 00233-bim-show-nested-and-expression-dates-in-zone-v1.md (done 2026-11-30, 1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip; follow-up 00243): `_show_in_zone` in the query use case and `_serialize_value` in serve routes convert nested and expression dates to the configured zone.
- [x] 00234-bim-daily-log-in-configured-zone-v1.md (done 2026-11-30, 1 cycle, full lane via `_AUTOPILOT_LANES=off`, design: skip; follow-up 00244): `create_note.py` daily log, dry-run entry and article archive folder use `to_naive_timezone` instead of the host zone.
- [ ] 00235-bim-cache-records-tzdb-release-v1.md (in wip, build 2026-11-30, full lane via `_AUTOPILOT_LANES=off`, design: skip): Rust cache body gains `tzdb` (chrono-tz `IANA_TZDB_VERSION`) next to zone; `CACHE_VERSION` stays 6; tests in `cache_zone_tests` of `src/rust/src/scanner.rs`.
- [ ] Ship gate: follow-up PRDs 00225-00235, then 00238, then 00239, then 00240 (non-string back-matter key, from the 00225 review), then 00241 (explicit `!!timestamp` tag follows the date-text rule, from the 00229 review), then 00242 (meeting-minutes title and project log-line dates in the configured zone, from the 00231 review), then 00243 (expression filters, expand filters, lookup match and lookup-note dates in the configured zone, plus the naive `now()` docs example, from the 00233 review), then 00244 (bim.rst daily-log zone wording and the archive folder zone, from the 00234 review), then any newly generated follow-ups, all run on this branch (00223 done) (decided 2026-11-29; a move of 00224-00226 to master was reverted, master 0fef7af5). Also gating: agent-plugins 00104. Gated PRDs carry `eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py` (00238 has none). Merge origin/master, then run each by explicit filename.
- Backlog holds a second `00165-` file (square-brackets crash), unrelated; this worktree handles only the timezone PRD and its follow-ups.

Observations: `mint-stubs` numbers from this branch's PRD dirs only, so before master is merged it reuses numbers master already holds (it picked 00207-00209). Merge master before minting.

### feature/bim-utc-ids (batch 202611231043, then batch 202611242230)
- [x] 00161-bim-utc-ids-v1.md (1 cycle): ids are UTC digits of `date`; same-second collisions take seconds `60`-`99`, no sleep. Python and Rust changed together; parity tests pin them.
- [x] 00162-bim-migrate-ids-to-utc-v1.md (3 cycles, batch 202611242230; cycle 3 capped, R1/R2 fixed outside the cap, 24 findings deferred and 12 hold stubs 00166-00177 minted, several duplicates of each other): standalone script in `docs/dev/project-management/spikes/bim-migrate-ids/`, no bim import, no CHANGELOG; gate is `uv run pytest docs/dev/project-management/spikes/bim-migrate-ids`. It restates the 00161 UTC rule instead of importing it.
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

2026-11-29: topic `bim naive timezone configured zone front matter dates`, portfolio only (repo index not run). Hits: `tests/tools/bim/doc/test_audit_models.py:117-119` (0.0156, existing naive-datetime rejection test in bim doc, separate path) and the 00162/00118 PRDs (0.016, the UTC-id and local-time-id history this PRD builds on). No prior zone-config code exists.

2026-11-24: topic `bim migrate ids to utc one-off script`. Portfolio hits are the PRD itself (`prds/backlog/00162-bim-migrate-ids-to-utc-v1.md:6-21`, ~0.016) and the 00161 PRD (`:121-129`); no prior migration code exists. Repo index not run (worktree unregistered). GitHub: 2 open issues (#272, #273), PR #275 (config layer) open; master CI green 2026-11-24.

2026-11-23: topic `bim utc ids note id collision suffix`. Portfolio hits are the PRD itself (`prds/backlog/00161-bim-utc-ids-v1.md:6`, `:38`, ~0.016) and transcripts of the feature/improve-bim-from-skill-experience sessions (PRD 00118, the local-time rule this PRD reverses). Repo-scope index and status were not run (worktree unregistered, as before).
2026-11-25: topic `engram port core library`, portfolio query (repo scope not indexed for this worktree):
- `gems/docs/dev/project-management/discovery/00161-engram-port-plan.md:179-189` — 0.0164, phase ordering of the port.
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
