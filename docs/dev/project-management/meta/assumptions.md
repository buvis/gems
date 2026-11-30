# Assumptions ledger (00233-bim-show-nested-and-expression-dates-in-zone-v1)

## 1: Add test_query_expr_sees_dates_in_configured_zone
- The zone reset between tests comes from an existing fixture, so the new test does no reset of its own.
- The new test goes after the rejected-zone test (the PRD named only the class).

## 2: Add test_query_converts_nested_datetimes_to_configured_zone
- The Zettel is built inline in the test (the `_zettel` helper takes only a title and one date) and run through the existing `_run` helper.

## 3-6
- none
