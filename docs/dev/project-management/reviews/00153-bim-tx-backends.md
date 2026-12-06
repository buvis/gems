# 00153 bim tx backend qualification

Generated: 2026-12-06T10:45:54+00:00
Result: PASS

## claude

- model: sonnet
- version: 2.1.337 (Claude Code)
- settings: {"kind": "claude", "model": "sonnet"}
- runs passed: 3/3
- run 1: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 2: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 3: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok

## llamacpp

- model: unsloth/gemma-4-31B-it-GGUF:UD-Q4_K_XL
- version: b12774-171527522
- settings: {"endpoint": "http://127.0.0.1:8080", "kind": "llamacpp", "model": "unsloth/gemma-4-31B-it-GGUF:UD-Q4_K_XL"}
- runs passed: 3/3
- run 1: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 2: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 3: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
