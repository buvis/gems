# Ruff baseline for plan step 8, 2026-12-29

Command: `ruff check --no-cache --output-format concise`, ruff 0.17.7 for both trees.

| Tree | Commit | Exit | Errors |
|---|---|---|---|
| Branch worktree | 97fdd4cf | 1 | 352 |
| `git archive` of origin/master | 0e9c5ef8 | 1 | 352 |

The sorted outputs are identical. The branch causes none of these errors.

## Diagnostics

```text
docs/dev/project-management/autopilot/reports/00105-verification-runner.py:22:121: E501 Line too long (128 > 120)
docs/dev/project-management/autopilot/reports/release_gate_order_00210.py:4:5: ANN201 Missing return type annotation for public function `pytest_terminal_summary`
docs/dev/project-management/autopilot/reports/release_gate_order_00210.py:4:29: ANN001 Missing type annotation for function parameter `terminalreporter`
docs/dev/project-management/autopilot/reports/release_gate_order_00210.py:4:47: ANN001 Missing type annotation for function parameter `exitstatus`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:45:1: E402 Module level import not at top of file
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:145:5: PLR0911 Too many return statements (7 > 6)
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:540:1: SLF001 Private member accessed: `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:22:15: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:23:15: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:24:18: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:25:14: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:26:7: SLF001 Private member accessed: `_Op`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:26:7: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:27:12: SLF001 Private member accessed: `_execute`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:27:12: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:28:15: SLF001 Private member accessed: `_read_inbox`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:28:15: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:29:15: SLF001 Private member accessed: `_read_notes`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:29:15: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:30:12: SLF001 Private member accessed: `_reverse`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:30:12: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:31:13: SLF001 Private member accessed: `_rewriter`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:31:13: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:32:8: SLF001 Private member accessed: `_sha`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:32:8: F821 Undefined name `_m`
docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:117:5: PLR0911 Too many return statements (7 > 6)
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:49:12: ANN001 Missing type annotation for function parameter `plan`
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:61:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:62:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:82:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:83:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:88:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:89:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:111:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:118:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:119:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:120:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:122:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:126:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:127:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:128:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:143:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:148:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:149:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:150:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:151:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:152:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:153:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:157:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:159:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:160:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:172:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:173:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:175:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:184:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:185:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:201:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:202:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:203:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:208:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:209:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:214:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:215:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:237:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:244:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:245:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:246:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:259:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:288:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:292:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:293:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:315:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:316:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:317:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:321:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:322:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:323:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:336:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:342:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:343:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:365:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:366:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:367:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:368:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:369:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:371:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:373:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:394:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:402:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:406:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:407:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:415:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:416:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:417:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:467:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:468:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:469:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:470:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:471:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:481:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:483:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:484:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:497:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:498:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:508:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:509:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:510:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:520:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:521:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:522:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:523:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:536:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:545:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:546:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:547:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:549:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:550:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:558:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:560:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:561:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:565:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:567:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:569:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:571:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:572:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:573:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:576:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:577:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:579:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:582:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:583:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:584:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:585:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:586:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:587:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:588:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:592:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:594:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:595:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids.py:596:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:118:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:135:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:137:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:138:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:139:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:141:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:142:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:143:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:145:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:152:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:190:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:196:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:197:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:211:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:212:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:221:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:222:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:236:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:242:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:243:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:244:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:245:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:247:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:249:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:250:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:273:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:274:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:281:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:282:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:322:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:326:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:327:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:328:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:329:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:330:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:347:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:354:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:358:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:359:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:368:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:369:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:388:13: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:393:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:422:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:423:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:424:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:425:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:426:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:427:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:430:13: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:431:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:432:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:433:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:434:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:467:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:468:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:469:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:473:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:474:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:506:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:507:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:511:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:512:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:513:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:528:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:538:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:549:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:550:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:551:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:562:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:567:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:569:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:570:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:590:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:598:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:600:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:601:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:602:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:603:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:617:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:619:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:622:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:623:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:625:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:626:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:629:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:633:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py:635:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:110:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:117:13: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:159:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:163:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:164:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:167:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:168:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:169:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:187:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:188:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:189:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:196:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:197:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:198:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:199:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:245:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:246:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:247:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:252:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:253:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:286:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:287:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:303:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:310:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:311:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:319:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:320:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:321:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:337:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:338:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:339:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:340:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:343:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:347:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:348:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:387:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:388:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:389:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:390:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:392:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:394:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:396:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:415:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:416:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:417:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:418:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:420:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:435:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:436:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:437:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:459:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:460:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:490:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:491:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:493:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:494:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:497:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:516:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:518:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:522:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:523:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:524:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:526:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:528:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:529:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:131:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:138:13: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:156:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:157:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:158:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:165:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:166:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:167:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:168:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:203:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:204:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:206:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:207:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:208:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:243:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:244:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:245:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:246:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:248:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:250:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:252:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:273:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:274:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:275:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:276:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:283:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:284:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:286:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:316:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:325:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:326:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:331:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:332:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:351:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:352:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:353:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:354:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:355:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:362:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:363:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:393:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:394:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:417:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:419:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:420:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:429:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:430:5: S101 Use of `assert` detected
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:3:1: I001 [*] Import block is un-sorted or un-formatted
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:17:5: PLR0915 Too many statements (126 > 50)
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:40:9: S101 Use of `assert` detected
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:45:121: E501 Line too long (122 > 120)
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:73:121: E501 Line too long (144 > 120)
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:75:121: E501 Line too long (165 > 120)
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:140:17: S101 Use of `assert` detected
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:143:17: S101 Use of `assert` detected
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:148:17: S101 Use of `assert` detected
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:149:17: S101 Use of `assert` detected
docs/dev/project-management/spikes/herdr-update-bridge/native_probe.py:167:121: E501 Line too long (133 > 120)
hatch_build.py:27:26: ARG002 Unused method parameter: `version`
Found 352 errors.
[*] 1 fixable with `--fix` (1 unsafe fix available with `--fix --unsafe-fixes`).
```
