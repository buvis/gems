---
default_model: opus
model_tier_rationale: Model ranking, process measurements and machine-local config writes need independent validation.
eligibility: "git cat-file -e origin/master:docs/dev/project-management/prds/done/00198-engram-port-cutover-v1.md && git cat-file -e origin/master:docs/dev/project-management/prds/done/00122-config-machine-local-layer-v1.md && git cat-file -e origin/master:docs/dev/project-management/meta/engram-cutover-verification.md"
---

# Engram port Phase 5: per-machine embedding benchmark

Source: [Engram port plan](../../discovery/00161-engram-port-plan.md#phases-dependency-order) (Phase 5), [Phase 4](00198-engram-port-cutover-v1.md) and [PRD 00122](../done/00122-config-machine-local-layer-v1.md).

## Overview

### Problem Statement

Hardware affects embedding throughput and memory fit. Operators need a repeatable way to evaluate candidates and choose a scored model for one machine.

### Target Users

Engram operators running the same tool on machines with different hardware.

### Success Metrics

- Bench emits one TSV row per requested candidate with load result, peak resident memory, throughput and p95 latency. The default invocation writes no config or store data.
- Apply chooses the highest-quality scored candidate that meets both configured machine budgets. It changes only the machine-local Engram YAML and reports when a rebuild is required.
- A real bench run on the primary machine records the currently pinned bge-m3 as loaded. Fake-server tests cover all selection and write cases.

## Functional Decomposition

### Capability: Quality evidence

#### Feature: Offline quality inputs

- **Description**: Seed a table from the standalone archive and ship a synthetic workload in the wheel.
- **Inputs**: Standalone eval/models.toml and archived results cited by filename and run date.
- **Outputs**: Rows with model ID, score, metric and provenance and a bundled synthetic corpus.
- **Behavior**: Carry only scores backed by archived evidence. Keep candidates without comparable evidence unscored and out of automatic selection. Quality refresh remains an archive job. Include the bench runtime data in the installed wheel.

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
- **Behavior**: Respect configured budgets. Leave YAML unchanged if no candidate qualifies. Use atomic persistence and preserve unrelated YAML keys and embeddings. A changed pin reports that engram index --rebuild is required. Never invoke rebuild or change shared configuration. A real validation run uses bench without apply and records the loaded bge-m3 result.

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
docs/dev/project-management/meta/engram-benchmark-verification.md  # Machine-local selection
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
- New symbols: `engram-benchmark-verification.md`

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

- [ ] Add the table and corpus (no deps) - Acceptance: `pytest tests/tools/engram/test_bench.py -k quality` checks scoring evidence, unknown candidates and wheel resource access.

**Exit Criteria**: Bench tests can read reproducible inputs without the private eval corpus.

### Phase 1: Core

**Goal**: Measure fit and expose the command.

**Tasks**:

- [ ] Build measurement and wire the command (depends on: Phase 0) - Acceptance: `pytest tests/tools/engram/test_bench_cli.py` checks TSV rows, failed loads, requested candidates, measurements and process ownership.

**Exit Criteria**: Bench output is deterministic against a fake server and config stays unchanged.

### Phase 2: Integration

**Goal**: Apply a fit-aware pick to one machine.

**Tasks**:

- [ ] Implement and document bench --apply with the existing settings layer and atomic writer (depends on: Phase 1) - Acceptance: `pytest tests/tools/engram/test_bench.py -k apply` checks constraints, unscored/no-eligible cases, preserved config and no rebuild.
- [ ] Record the read-only real-machine smoke result when available (depends on: bench release) - Acceptance: `engram bench` records a loaded bge-m3 row and existing pin/store remain unchanged. Store the dated result in the named verification file. Keep this operational check separate from the headless build.

**Exit Criteria**: Run the Engram pytest suite with a temporary home and store, Ruff lint and format on the changed Python paths, mypy on src/lib and src/tools, and the affected development checks once. Require the Gems Ubuntu/macOS Engram matrix (Python 3.11–3.15). The operational benchmark evidence is required before standalone retirement.

## Test Strategy

### Critical Scenarios

- **Happy path**: Two scored models load and meet both budgets → Expected: apply chooses the higher-quality model.
- **Edge case**: A faster model is unscored → Expected: it is measured and cannot win automatic selection.
- **Error case**: No model meets the limits → Expected: no YAML change and no database writes.

## Risks

- Wrong model/store pair: preserve the model mismatch check and report rebuild guidance without running it.
- Existing embedding server: track process ownership and shut down only benchmark-owned processes.
