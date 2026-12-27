---
head_sha: c7e67edc8257b023a591629f9fa872d56ca3a144
reviewers: fanout, blake, eve, bob
---

## Fanout

**00281-doc-rules-test-match-output-markup-v1-c1**
[alice] ✅ No issues found
R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

**00281-doc-rules-test-match-output-markup-v1-c1**
[Blake] 🟡 Emoji codes such as :ab: in the match output are still rewritten after escape | File: src/tools/bim/doc_rules_cli.py:113

## Eve

**00281-doc-rules-test-match-output-markup-v1-c1**
[EVE] ✅ No issues found
Known, out of scope: emoji codes still rewritten; `rules list` and `rules backtest` print output unescaped; the "file not found" PDF path is unescaped.
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Bob

**00281-doc-rules-test-match-output-markup-v1-c1**
[BOB] 🟡 Nested MagicMocks in the test could be patch() defaults | File: tests/tools/bim/doc/test_doc_rules_cli_exit_code.py:187
R13 reported fail; refuted, the files are 158 and 266 lines.

Verdict: 2 findings
Tests: 12088 passed, 0 failed, 17 skipped (fast-track batch suite)
codex_rung_guard: not fired
