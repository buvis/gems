# Assumptions ledger: PRD 00247 bim-date-range-errors

## 1: Report zone conversion overflow as a contextual ValueError in to_naive_timezone

- Tess: near-miss instants just inside the range give the same result as stdlib `astimezone(ZoneInfo(zone))` (follows from "successful return value unchanged").
- Tess: in the CalendarDate guard, `calendar_date` is built after setting each zone, so the input is local midnight in that zone.
- Tess: the `{zone IANA name}` in the message equals the name passed to `set_naive_timezone`.
- Tess (strengthen): a chained `OverflowError` that the module itself raised has a non-None `__traceback__`.
- Tess (strengthen): `prague_day` is made before `set_naive_timezone("UTC")` and relies on the conftest autouse reset to Europe/Prague.
- Ivan: none.

## 2: Map the date-range ValueError to a failed CommandResult in bim query and HTTP 422 in serve reads

- Tess: the serve query regression also covers the ad-hoc route (`/api/queries/_adhoc`), because `exec_adhoc` must also answer 422.
- Tess: created `tests/tools/bim/date_range_cases.py` (shared cases) and moved the query test to `tests/tools/bim/test_query_date_range.py` to keep `test_query.py` under 800 lines.
- Tess: near misses are Prague 9999-12-31T22:00Z and Chicago 0001-01-01T12:00Z; each boundary instant is in range in the other zone.
- Tess: the real-use-case source uses `QuerySpec(source=QuerySource(directory=None))` so the route fills the vault default, with `get_evaluator` patched to `python_eval`.
- Tess (strengthen): `CommandResult.warnings` exists and is falsy on a failed result; use-case rows may come back in any order, so rows are compared by title.
- Ivan: none.

## 3: Keep note bytes on an out-of-range save and report the error from CommandEditNote

- Tess: `output` lists each updated note by `path.name`; only membership is asserted.
- Tess: a one-path failure leaves `warnings` exactly `[f"{path.name}: {msg}"]`.
- Tess (strengthen): the join test compares warnings with `sorted()` (order unpinned) but requires `error == "\n".join(warnings)` exactly.
- Tess (strengthen): a failed result keeps default `output` and `metadata` (asserted falsy, no truthy `updated_count`).
- Tess (strengthen): propagation tests patch `MarkdownZettelRepository` methods with `patch.object`.
- Ivan: none.

## 4: Document the configured-zone date-range error in bim.rst and CHANGELOG

- Ivan: zone names written as RST literals, like the other literals in the section.
- Orchestrator: the CHANGELOG entry landed with task 1's fix commit (9f0719cd) so every `fix` commit carried it; task 4 only added the docs paragraph.
