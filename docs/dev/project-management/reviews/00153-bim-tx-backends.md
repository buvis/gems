# 00153 bim tx backend qualification

Generated: 2026-12-10T22:35:30+00:00
Result: PASS
Limits: {"max_body_lines": 60, "max_sources": 10, "settle_minutes": 10, "timeout_seconds": 600}

## claude

- model: claude-sonnet-5-5
- version: 2.1.345 (Claude Code)
- settings: {"kind": "claude", "model": "claude-sonnet-5-5"}
- runs passed: 3/3
- run 1: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 2: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 3: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok

## llamacpp

- model: unsloth/gemma-4-31B-it-GGUF:UD-Q4_K_XL
- version: b12977-1579b0254
- settings: {"endpoint": "http://127.0.0.1:8080", "kind": "llamacpp", "model": "unsloth/gemma-4-31B-it-GGUF:UD-Q4_K_XL"}
- runs passed: 3/3
- run 1: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 2: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
- run 3: conflict-aporia-doubt=ok, conflict-refine=ok, conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok
