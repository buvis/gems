---
default_model: opus
model_tier_rationale: Model ranking, process measurements and machine-local config writes need independent validation.
eligibility: "git cat-file -e origin/master:docs/dev/project-management/prds/done/00198-engram-port-cutover-v1.md && git cat-file -e origin/master:docs/dev/project-management/prds/done/00122-config-machine-local-layer-v1.md && git show origin/master:docs/dev/project-management/meta/engram-cutover-verification.md | grep -qx 'production_cutover: passed'"
---

# Engram port Phase 5: per-machine embedding benchmark

Source: [Engram port plan](../../discovery/00163-engram-port-plan.md#phases-dependency-order) (Phase 5), [Phase 4](00198-engram-port-cutover-v1.md) and [PRD 00122](../done/00122-config-machine-local-layer-v1.md).

## Overview

### Problem Statement

Hardware affects embedding throughput and memory fit. Operators need a repeatable way to evaluate candidates and choose a scored model for one machine.

### Target Users

Engram operators running the same tool on machines with different hardware.

### Success Metrics

- Bench emits one TSV row per requested candidate with load result, peak resident memory, throughput and p95 latency. The default invocation writes no config or store data.
- Apply chooses the highest-quality scored candidate that meets both configured machine budgets. It changes only the machine-local Engram YAML and reports when a rebuild is required.
- Every scored row in the quality table comes from one archived stage, run and metric, and from the same embedding path that production uses. Today only bge-m3 qualifies.
- An attended real bench run on the primary machine records the currently pinned bge-m3 as loaded, with the `real_machine_bench: passed` line. Fake-server tests cover all selection and write cases.

## Functional Decomposition

### Capability: Quality evidence

#### Feature: Offline quality inputs

- **Description**: Seed a table from the standalone archive and ship a synthetic workload in the wheel.
- **Inputs**: Standalone eval/models.toml and archived results cited by filename and run date.
- **Outputs**: Rows with model ID, score, metric and provenance and a bundled synthetic corpus.
- **Behavior**: Carry only scores backed by archived evidence. Keep candidates without comparable evidence unscored and out of automatic selection. Quality refresh remains an archive job. Include the bench runtime data in the installed wheel.
- **Comparable means all of these** (checked against eval/results-2026-11-02.json at buvis/engram ddae2e3):
  - **One stage and run.** The archive has a `screen` stage (`max_chars` 4000, all nine candidates) and a `full` stage (`max_chars` 8000, only bge-m3, embeddinggemma-2, jina-v5-small and Qwen3-Embedding-8B). Scores from different stages or runs are not comparable.
  - **One metric.** Each result carries several metrics (file_rr, passage_rr, file_hit5, passage_hit5, per corpus), and they rank the models differently. Pick one metric for the whole table, record why, and give the table one `metric` and one `source` at the top instead of per row.
  - **Same embedding path as production.** The eval added a per-model query style (buvis/engram eval/compare_models.py lines 38-56: Qwen instruct prefix, gemma, jina and f2 formats) and pooling (buvis/engram eval/models.toml). Production Engram embeds raw text and passes no pooling flag (`client.ensure_served`). Only candidates whose eval style is `raw`, with pooling that matches the server default production gets, are comparable. Today that is bge-m3 only. Every other candidate stays unscored until production supports its style, or a new archive run measures it the production way.
  - **No rerankers.** Rows in the results file whose spec is a reranker are not embedding candidates.

### Capability: Fit measurement

#### Feature: Measure candidate fit

- **Description**: Measure candidate load, resource fit and embedding speed.
- **Inputs**: Requested model IDs or the archived candidate list, the synthetic corpus and the existing llama-server launch behavior.
- **Outputs**: One TSV row per model with ID, load result, peak RSS, throughput and p95 latency.
- **Behavior**: Use the same launch flags as Engram. Isolate bench-owned server processes and clean them up on success or failure. Keep other models measurable after a candidate fails. Use the fake server for unattended tests.

### Capability: Machine-local selection

#### Feature: Apply the qualified pick

- **Description**: Choose the best scored model that loaded and meets the machine limits.
- **Inputs**: Measured rows, recorded quality and bench.min_chunks_per_second and bench.max_rss_mb.
- **Outputs**: Updated pinned_id and embedding entry in ~/.local/.config/buvis/buvis-engram.yaml.
- **Behavior**: Respect configured budgets. Leave YAML unchanged if no candidate qualifies. Use atomic persistence and preserve unrelated YAML keys and embeddings. A changed pin reports that engram index --rebuild is required. Never invoke rebuild or change shared configuration.
- **List merge**: The config loader replaces a list from a lower layer unless the key is written as `key+` (`loader._deep_merge`). Writing `embedding: [one entry]` to the machine-local file would hide the shared shortlist on that machine. So add the chosen entry with `embedding+:`, and only when the effective list lacks its id. Write `pinned_id` as a scalar. A test asserts that the effective shortlist after `--apply` is the shared list plus the new entry.
- **Real-machine evidence**: The headless build never runs the real bench and never creates `meta/engram-benchmark-verification.md`. Running `engram bench` on the primary machine, after the release that carries it, is an attended step in the tool docs. That step writes the file with the dated TSV and, only when bge-m3 loaded and the pin and store hash are unchanged, the exact line `real_machine_bench: passed`. Engram PRD 00028 gates on that line.

## Structural Decomposition

### Repository Structure

```text
src/tools/engram/model_quality.toml  # Quality evidence
src/tools/engram/bench_corpus.txt  # Quality evidence
pyproject.toml  # Quality evidence
tests/tools/engram/test_bench.py  # Quality evidence
src/tools/engram/bench.py  # Fit measurement
src/tools/engram/cli.py  # Fit measurement
src/tools/engram/client.py  # Fit measurement
tests/tools/engram/test_bench_cli.py  # Fit measurement
src/tools/engram/settings.py  # Machine-local selection
src/tools/engram/bench.py  # Machine-local selection
tests/tools/engram/test_bench.py  # Machine-local selection
tests/tools/engram/test_bench_cli.py  # Machine-local selection
docs/source/tools/engram.rst  # Machine-local selection
CHANGELOG.md  # Machine-local selection
```

### Module: Quality evidence

- **Maps to capability**: Quality evidence
- **Responsibility**: Bundle sourced quality rows and a stable synthetic workload.
- **Exports**: Quality table and synthetic text corpus.
- New symbols: `model_quality.toml`, `bench_corpus.txt`, `test_bench.py`

### Module: Fit measurement

- **Maps to capability**: Fit measurement
- **Responsibility**: Measure real candidate fit without private data or changing the existing server.
- **Exports**: `engram bench` and `engram bench --models ID...`.
- New symbols: `bench.py`, `test_bench_cli.py`

### Module: Machine-local selection

- **Maps to capability**: Machine-local selection
- **Responsibility**: Select a model within configured machine limits and record validation.
- **Exports**: `engram bench --apply` and machine-local YAML.
- The attended step, not this build, creates `meta/engram-benchmark-verification.md`.

## Dependency Graph

### Foundation Layer (Phase 0)

- **Quality evidence**: Depends on verified Phase 4 cutover and PRD 00122.

### Core Layer (Phase 1)

- **Fit measurement**: Depends on Quality evidence and the Phase 3 adapter.

### Integration Layer (Phase 2)

- **Machine-local selection**: Depends on Fit measurement and Quality evidence.

## Implementation Phases

### Phase 0: Foundation

**Goal**: Bundle a reproducible workload and attributed model quality.

**Tasks**:

- [ ] Add the table and corpus (no deps) - Acceptance: `pytest tests/tools/engram/test_bench.py -k quality` checks scoring evidence, unknown candidates and wheel resource access. It also rejects a table with mixed stages, runs or metrics, and a scored row whose eval style is not `raw`.

**Exit Criteria**: Bench tests can read reproducible inputs without the private eval corpus.

### Phase 1: Core

**Goal**: Measure fit and expose the command.

**Tasks**:

- [ ] Build measurement and wire the command (depends on: Phase 0) - Acceptance: `pytest tests/tools/engram/test_bench_cli.py` checks TSV rows, failed loads, requested candidates, measurements and process ownership.

**Exit Criteria**: Bench output is deterministic against a fake server and config stays unchanged.

### Phase 2: Integration

**Goal**: Apply a fit-aware pick to one machine.

**Tasks**:

- [ ] Implement and document bench --apply with the existing settings layer and atomic writer (depends on: Phase 1) - Acceptance: `pytest tests/tools/engram/test_bench.py -k apply` checks constraints, unscored/no-eligible cases, preserved config, the `embedding+` list merge and no rebuild.
- [ ] Document the attended real-machine bench step (depends on: Phase 1) - Acceptance: `docs/source/tools/engram.rst` gives the numbered hand-off: release, run `engram bench` without `--apply`, check that bge-m3 loaded, that the pin is unchanged and that the store hash is unchanged, then write `meta/engram-benchmark-verification.md` with the TSV, date and `real_machine_bench: passed`. `git ls-files` on the PRD branch shows no such meta file.

**Exit Criteria**: Run the Engram pytest suite with a temporary home and store, Ruff lint and format on the changed Python paths, mypy on src/lib and src/tools, and the affected development checks once. Require the Gems Ubuntu/macOS Engram matrix (Python 3.11–3.15). The attended benchmark evidence, with its marker line, is required before standalone retirement.

## Test Strategy

### Critical Scenarios

- **Happy path**: Two scored models load and meet both budgets → Expected: apply chooses the higher-quality model.
- **Edge case**: A faster model is unscored → Expected: it is measured and cannot win automatic selection.
- **Error case**: No model meets the limits → Expected: no YAML change and no database writes.

## Risks

- Wrong model/store pair: preserve the model mismatch check and report rebuild guidance without running it.
- Existing embedding server: track process ownership and shut down only benchmark-owned processes.
- Transferring eval scores to production: a score measured with a query prefix or a pooling mode that production does not use says nothing about production quality. Keep such candidates unscored.
- Review record: [Engram port backlog review 2026-11-29](../../reviews/engram-port-backlog-review-2026-11-29.md) (H2, M11, L2).
