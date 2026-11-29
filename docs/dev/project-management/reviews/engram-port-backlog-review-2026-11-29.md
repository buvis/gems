# Engram port backlog review, 2026-11-29

Scope: Gems PRDs 00196–00199 at `26e18227`, buvis/engram PRD 00028 at `ddae2e3`,
against the [port plan](../discovery/00161-engram-port-plan.md), the
[QA handoff](../discovery/00161-engram-qa-handoff.md) and PRD 00174 with its review.
This was an independent read-only review. The PRD changes listed in the dispositions below came afterwards.

## Evidence

- Autopilot selection: `agent-plugins/plugins/autopilot/controller/autopilot_state/lifecycle.py`.
  - `select` takes `wip/` first, then the lowest backlog number.
  - `evaluate` runs the `eligibility:` value through `/bin/sh -c` from the repo root with a 30 s timeout. Any non-zero exit skips the PRD.
  - `frontmatter._pairs` strips only the outer quotes and does not unescape. So an eligibility value must not contain escaped double quotes.
- Nothing in Autopilot runs `git fetch`, so the gates read the last fetched `origin/master`. A stale ref keeps a gate closed. It never opens one early.
- The 00196 gate exits 0. Test run 46196836735 (push, master, `4ab0e4f8`) concluded success, and every job passed.
- The new CI gates were checked with `/bin/sh -c`. Against `done/00174` the gate exits 0. Against the not-yet-done 00196 it exits 1.
- The new marker gate for 00028 was checked with `gh api -H 'Accept: application/vnd.github.raw'`: a known file returns 0, and the missing verification file returns 404 and exit 1.
- uv 0.13.10, in a scratch tool dir:
  - Tool `alpha` owns the executable `clash`.
  - Tool `beta` 0.1.0 is installed unpinned, then `uv tool upgrade beta` picks up 0.2.0, which adds `clash`.
  - The upgrade exits 0, prints `Installed 2 executables: beta, clash`, and relinks `clash` to beta. `uv tool list` then shows both tools claiming `clash`. Running `clash` prints `beta 2`.
- Production `~/.local/share/engram/config.toml` has `[transcripts] error_patterns`. Its values equal the in-code defaults.
- The installed standalone tool has engram 0.1.0, sqlite-vec 0.1.9, tree-sitter 0.26.1 and tree-sitter-language-pack 1.25.2, on Python 3.15.
- buvis/engram master pins tree-sitter-language-pack 1.28.0 since `b9efd5a`. `src` and `tests` are unchanged since e413696.
- Archived eval `eval/results-2026-11-02.json`:
  - `screen` stage: `max_chars` 4000, all nine embedding candidates.
  - `full` stage: `max_chars` 8000, only bge-m3, embeddinggemma-2, jina-v5-small and Qwen3-Embedding-8B.
  - Query styles and pooling differ per model (`eval/compare_models.py:38-56`, `eval/models.toml`). Production embeds raw text with no pooling flag.

## Findings and dispositions

| Ref | Sev | PRD | Finding | Disposition |
|---|---|---|---|---|
| H1 | High | 00198 | The script lands on master before the attended swap. The Gems auto-updater plus uv's silent relink then turn any release into an unattended install swap. | Fixed in 00198: the script goes on an unmerged `feature/engram-cutover-script` branch, the runbook order uninstalls the standalone before the release, the rehearsal proves both orders, and a risk entry covers other machines. |
| H2 | High | 00199, 00028 | The gates only check that an evidence file exists. Build-created or placeholder files would open them. | Fixed: the rehearsal goes to a separate file. Attended steps write `production_cutover: passed` and `real_machine_bench: passed`, and the gates `grep -qx` those lines. |
| H3 | High | 00196 | `transcripts.error_patterns` is not modelled. The parity test compares only `EngramConfig`, and `test_transcripts.py` is not in the file list. | Fixed in 00196 (inputs, behavior, file list, acceptance) and in the plan's settings row. |
| H4 | High | 00197 | `buvis_options` auto-update runs inside `nudge` and `mcp`: network, `uv tool upgrade`, `execvp`. Failed upgrades get no back-off. | Fixed in 00197: no auto-update on engram's machine-read commands, plus a contract test with a fake updater. |
| M1 | Med | 00197 | Nothing proves the golden fixtures came from e413696. | Fixed: a committed capture script, a provenance header, a test of the header SHA, and two captures that must match. |
| M2 | Med | 00197 | Known byte differences: MCP `serverInfo.version` (`0.1.0` against `unknown`), and config-path error text after Phase 2. | Fixed: listed as parity exceptions with separate assertions. |
| M3 | Med | 00197 | The call matrix was not listed. | Fixed: "Required calls" mirrors the 00028 checklist and the exact Autopilot 0.10.0 and catchup calls. |
| M4 | Med | 00196 | R7 live-store exposure lasted through 00196 and 00197, because Autopilot gate runs use the real HOME. | Fixed: 00196 owns an autouse tripwire with a fail-first run and closes 00175. 00198 only confirms the closure. |
| M5 | Med | 00197, 00198 | No CI gate after 00196. | Fixed: both gate on the Test run of the commit that moved the previous PRD to `done/`. |
| M6 | Med | 00198 | Rollback was not defined. A standalone reinstall from master would pull tree-sitter-language-pack 1.28.0, and auto-update would undo the rollback. | Fixed: a rehearsed rollback with e413696 pins and auto-update off. |
| M7 | Med | 00028 | The runnable revision was checked only with `git cat-file`. | Fixed in buvis/engram 00028: tag e413696 and run its locked suite once. |
| M8 | Med | 00198 | No owner for the post-cutover QA checkpoint. | Fixed: runbook step 11, in the plan and the handoff. |
| M9 | Med | 00197 | Promoted QA PRDs would sort before 00198 and run before the cutover. | Fixed: a post-cutover `eligibility:` line, or a recorded exemption. |
| M10 | Med | 00196 | The legacy-TOML check could break `nudge` (must exit 0) and the `mcp` stream. | Fixed: limited to operator commands, with tests for `nudge` and `mcp`. |
| M11 | Med | 00199 | Quality scores are not comparable across stages, metrics and query styles. | Fixed: comparability rules and a rejecting test. Consequence: only bge-m3 is scorable today, so `--apply` can only confirm it until production supports other styles or a new archive run measures them the production way. |
| L1 | Low | — | `feature/bim-utc-ids` has `done/00175-triage-the-fence-fix…`, which collides with master's 00175. Its tree also has two 00174s and two 00177s. | Fixed on that branch (PR #306): the seven colliding triage stubs moved to 00200–00206. Until #306 merges, a stub minted on master would also take 00200 or later. Merge #306 before the next batch mints stubs. |
| L2 | Low | 00199 | Lists replace across config layers, so `--apply` would hide the shared shortlist. | Fixed: `embedding+:` with a test. |
| L3 | Low | 00028 | Two checklist rows cannot pass if read literally (DB hash before Phase 4, "current reference"). | Fixed in 00028: the evidence for each row is named. |
| L4 | Low | 00198 | Cross-repo doc edits from an unattended build; the README has no install line yet. | Fixed: patches recorded for runbook step 9; the README line gets added. |
| L5 | Low | all | Gates read an unfetched `origin/master`. | Accepted: it can only delay a gate. Fetch before a drain. |
| L6 | Low | 00197 | "Both adapters" contradicted the replacement of argparse. | Fixed: the Click adapter is compared alone. |
| L7 | Low | 00198 | Concurrent catchup writes break the hash check. | Fixed: runbook step 1 pauses writers. |

- bge-m3 pooling (M11): the cached `ggml-org/bge-m3-Q8_0-GGUF` file sets `bert.pooling_type = 2`, which is CLS in llama.cpp's pooling enum. Production passes no pooling flag, so llama-server uses CLS, the same as the eval's `cls` (read from the GGUF header, 2026-11-29).

## Assumptions not verified

- Autopilot numbers new hold stubs as the local maximum plus one (L1 renumbering targets).
- Which machines other than this one still have a standalone `engram` (H1 risk entry).
- Whether pack output contains timestamps that make fixtures unstable (M1 capture repeatability will show it).
