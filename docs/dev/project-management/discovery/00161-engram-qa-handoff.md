# Engram QA handoff to the Gems port

Status: Gems owns PRDs 00185-00195 in hold. No port or product fix has been implemented by this handoff.

Renumbered 2026-11-26: these PRDs were 00163-00173 until gems PRDs
00163-00169 from #275 reached master on the same numbers. Add 22 to an old
number to find the new one (00164 is now 00186).

## How readiness becomes visible

The port agent must perform the
[required QA release checkpoints](00161-engram-port-plan.md#required-qa-release-checkpoints)
at Phase 3 and Phase 4 closeout, then after each relevant QA dependency completes.
It moves verified-ready PRDs into the executable backlog and reports the promoted
IDs. It records an exact blocker for each PRD still held. The user does not need
to inspect the directories or remember to release them. These are workflow
requirements for the future port job; no watcher has been started.

## Original continuation status, checked 2026-11-24

Source: `docs/dev/tmp/00161-handoff-20261116-1427.md` in Gems. This tracked
summary preserves the remaining work so it does not depend on keeping that
temporary file. Observed source HEAD: engram e413696; target HEAD: Gems 61707c50.
Steps 2-5 updated 2026-11-24 against Gems cbf87c4b.

| Original step | Status and next action |
|---|---|
| 1. Verify standalone 00014-00016 and completion reviews | Completed check: all three are in the completed PRD directory and have cycle-2 completion-review records. This is not a claim that every historical check passed. |
| 2. Run main and evaluation suites | Done 2026-11-24 at engram `e413696`: main 1402 passed, 0 failed, 0 skipped; eval 53 passed. Same counts in the checkout `.venv` (Python 3.13, 7 packages behind `uv.lock`) and in a scratch venv built from `uv.lock` (Python 3.15). Details in the [port plan inventory refresh](00161-engram-port-plan.md#inventory-refresh-2026-11-24). |
| 3. Pin source and refresh inventory | Done 2026-11-24: source pinned to `e413696`; the plan freshness line, inventory rows and Phase 1 text are refreshed. |
| 4. Reinstall standalone; optional backfill | Checked read-only 2026-11-24, no reinstall needed: the installed tool's source files are identical to `src/engram/` at `e413696`. `uv tool list` could not run in the sandbox (read-only tools directory). No reinstall, backfill, rebuild or model repin was performed. Backfill stays optional and still requires the stated backup and explicit authorization. |
| 5. Create port Phase 1 PRD | Done 2026-11-24: [00174](../prds/done/00174-engram-port-core-library-v1.md). Implemented 2026-11-28 on `feature/engram-port` (PR #302). QA PRDs 00185-00195 stay in hold; Phase 1 releases none of them. |
| Later phases | Gems PRDs 00196–00199 and standalone Engram PRD 00028 are queued in dependency order. Each phase checks readiness before selection. Phase 5 also depends on Gems PRD 00122, which is done. See the [phase list](00161-engram-port-plan.md#phases-dependency-order). |

The older instruction to ask approval for every phase PRD is superseded by the
user's current standing authorization for routine work. Explicit production
data, install-tool permissions, release and retirement restrictions still apply.

The next port session starts PRD 00196 after the Phase 1 Test workflow passes on master. The QA release checkpoints control when held PRDs enter the backlog.

Review of 2026-11-29 ([record](../reviews/engram-port-backlog-review-2026-11-29.md)):
- PRD 00196 now fixes R7 and closes hold stub 00175.
- The Phase 4 checkpoint that can release 00186 and 00195 runs as the last step of the attended cutover runbook, not in the unattended 00198 build.
- QA PRDs promoted at Phase 3 get a post-cutover `eligibility:` line unless an exemption is recorded here.

The Phase 1 Test run passed (run 46196836735 on `4ab0e4f8`).

To start 00196: branch from master, then move the PRD to `prds/wip/`. Autopilot picks `wip/` first, and ungated backlog PRDs 00150–00157 sort ahead of it.

Authority: user decision of 2026-11-16 in
[the port plan](00161-engram-port-plan.md), reaffirmed on 2026-11-23.
Ship Engram inside buvis-gems after standalone PRDs 00014-00016 finish.
The recommendation to execute a new standalone QA backlog was an agent error.

## Source evidence

Repository: buvis/engram. All paths below are relative to that repository:

- `docs/dev/project-management/audit-results/agoge-2026-11-16.md`: 31 packets.
- `docs/dev/project-management/audit-results/agoge-2026-11-15-2.md`: 16 earlier packets.
- `docs/dev/project-management/audit-results/agoge-triage-2026-11-23.md`: all
  47 dispositions, duplicates, evidence limits and deferral conditions.
- Former source PRDs 00017-00027 were transferred to Gems on 2026-11-24; no duplicate source copies remain. The ownership table below links their replacements.

Observed 2026-11-23 before this routing edit: Engram HEAD
`4ef8965d270eacdaae52872f97237b28a740c229`; Gems HEAD
`4b4b8ab685b7f7b861b3508f4110e1d60750378b`. All three source prerequisite PRDs
were in the completed lifecycle directory. Gems had no `src/tools/engram` or
`tests/tools/engram` tree. Recheck these facts before target implementation.

## Target ownership

The table maps former source numbers to their current Gems PRDs. The Gems PRDs remain on hold until their port prerequisites are met.
Use the port's existing phases and preserve dependencies when splitting target
work. Both HIGH findings are listed first.

| Former source / Gems owner | Accepted correction | Port phase and adaptation |
|---|---|---|
| 00017 / [00185](../prds/hold/00185-engram-verify-embedding-model-identity-v1.md) | Verify served model identity; reject malformed endpoints; check store identity before work | Core client in Phase 1; YAML settings in Phase 2; CLI/status diagnostics in Phase 3. Keep mocked observations labeled. |
| 00018 / [00186](../prds/hold/00186-engram-index-chunks-by-source-v1.md) | Index source lookups by corpus/path | Store in Phase 1. An additive index changes database bytes; reconcile with the no-change cutover checks before applying it. |
| 00019 / [00187](../prds/hold/00187-engram-validate-repository-registry-v1.md) | Validate/canonicalize registration; prevent empty-registry pruning; snapshot harvest registry | Corpora and harvest in Phase 1, command errors in Phase 3. Preserve legacy memory attribution. |
| 00020 / [00188](../prds/hold/00188-engram-bound-indexing-to-repositories-v1.md) | Read NUL-delimited tracked paths; contain source reads; filter scope before enumeration | Enumeration in Phase 1; direct pack inputs in Phase 3. Keep existing independent memory/transcript roots. |
| 00021 / [00189](../prds/hold/00189-engram-unify-worktree-source-identity-v1.md) | Verify worktree membership; canonicalize lookup and harvested source identity | Core in Phase 1 and command mapping in Phase 3. Retain differing historical findings. |
| 00022 / [00190](../prds/hold/00190-engram-exclude-worktree-self-matches-v1.md) | Exclude shifted worktree symbols; bound path resolution; use physical diff lines | Pack/diff core in Phase 1. Capture deliberate result changes in Phase 3 contract tests. |
| 00023 / [00191](../prds/hold/00191-engram-protect-store-write-lifecycle-v1.md) | Hold writer locks; clean interrupted rebuilds; explicit recoverable corruption handling | Windows-safe locking in Phase 1; explicit recovery CLI in Phase 3. Adapt the source's POSIX-specific details. |
| 00024 / [00192](../prds/hold/00192-engram-sanitize-retrieved-context-v1.md) | Redact published context; fence excerpts; filter controls; create private artifacts | Core formatting/storage in Phase 1; machine-output adapters and consumer checks in Phase 3. Preserve existing data by default. |
| 00025 / [00193](../prds/hold/00193-engram-isolate-malformed-input-failures-v1.md) | Isolate parser failures; clarify config and missing-directory diagnostics | Parsers in Phase 1, YAML/config errors in Phase 2, Click/CommandResult output in Phase 3. Do not port obsolete TOML handling literally. |
| 00026 / [00194](../prds/hold/00194-engram-reject-imports-in-migrated-memory-v1.md) | Reject path imports/control bytes in migrated memory metadata | Memory migration in Phase 1, CLI outcomes in Phase 3. Downstream import effects remain unverified. |
| 00027 / [00195](../prds/hold/00195-engram-correct-operating-documentation-v1.md) | Correct lifecycle, downloads, corpus coverage and upgrade guidance | Target tool documentation and cutover in Phase 4. Do not spend work reorganizing the retired standalone changelog. |

## Compatibility decisions required in target specifications

The transferred specifications cannot execute until their target prerequisites are verified. The port promises
byte-identical output, exit codes, unchanged chunking/cache behavior and no
production DB mutation during cutover. Some accepted fixes intentionally change
those properties. Before releasing the target PRDs from hold:

1. Refresh the inventory at the selected post-00016 source commit.
2. Classify each QA correction as a port-phase fix or a target follow-up.
3. For each behavioral change, record the precise parity exception and affected consumer calls.
4. Preserve unaffected golden output and add separate regression fixtures for each approved correction.
5. Resolve database schema/data migrations against the cutover hash checks; do not silently weaken either requirement.
6. Use Gems paths, Python support, settings, platform locks and test gates in executable PRDs.

These are hold-release obligations for Gems, not a request for another standalone build.
The existing per-machine benchmark requirement and retirement criteria remain.
The research eval stays in the source archive; its suite is not a Gems runtime gate.

## Retained deferrals

Keep the source disposition's closure conditions for preflight caching,
unchanged-harvest caching, name-miss lookup optimization, vector partition
layout, differing historical findings, and expanded top-level language coverage.
Do not turn these into port blockers without new evidence.

The historical install/upgrade and live-server QA gaps remain recorded.
This handoff performs no runtime tests, new QA lanes, installation, rebuild,
release, retirement or production-data change.

## Transfer validation: 2026-11-24

The user requested target ownership now. PRDs 00185-00195 replace source PRDs
00017-00027. Evidence blocks are unchanged; dependency links use Gems IDs.
Expected implementation paths and tests use the target layout. YAML settings,
Click/CommandResult boundaries, platform locks and the Gems CI gates replace
standalone assumptions. The target module map still requires grounding after
the prerequisite port lands; these PRDs are deliberately outside the executable
backlog. PRD 00186 also waits until the initial cutover DB checks finish.

The obsolete standalone changelog cleanup is not a Gems task. PRD 00195 covers
Gems installation/configuration docs instead, while retaining the original
finding as historical evidence. The existing pre-port discovery filename 00161
is not an Engram executable PRD number; Gems PRD 00161 belongs to BIM.

Validation passed: 11 unique target IDs, template order, dependency and report links, all 47 packet dispositions, and unchanged QA evidence blocks. Source grounding reported 0 blocking and 0 unverified references; this does not verify the absent target modules. Runtime tests were not run for this document transfer. Both repository diffs passed git diff --check.
