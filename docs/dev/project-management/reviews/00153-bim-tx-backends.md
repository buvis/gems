# 00153 bim tx backend qualification

Generated: 2026-11-30T10:08:43+00:00
Result: FAIL

## claude

- model: sonnet
- version: 2.1.332 (Claude Code)
- settings: {"kind": "claude", "model": "sonnet"}
- runs passed: 3/3
- run 1: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 2: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 3: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok

## llamacpp

- model: unsloth/Qwen3.8-27B-GGUF:UD-Q6_K_XL
- version: b1-62acc89
- settings: {"endpoint": "http://127.0.0.1:8080", "kind": "llamacpp", "model": "unsloth/Qwen3.8-27B-GGUF:UD-Q6_K_XL"}
- runs passed: 0/3
- run 1: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=FAIL (ingest failed: 1 source(s) failed; mirror:git/conflict-supersede.md: notes/tiromex/20261130100228.md: claims-required: concept-type 'thesis' requires a non-empty claims list), conflict-rejected-target=ok, conflict-aporia-note=ok
- run 2: conflict-aporia-doubt=FAIL (ingest failed: 1 source(s) failed; mirror:git/conflict-aporia-doubt.md: notes/tiromex/20261130100338.md: claims-required: concept-type 'thesis' requires a non-empty claims list), conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 3: conflict-aporia-doubt=FAIL (conflict shapes observed ('aporia', 'aporia') expected ('aporia',)), conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=FAIL (no note cites mirror:git/conflict-rejected-target.md), conflict-aporia-note=ok
