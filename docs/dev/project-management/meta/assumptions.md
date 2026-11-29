# Assumptions ledger: PRD 00158 (empty path setting uses cwd)

## 1: Reject an empty bim path setting (validator + regression tests)

- Tess: `BUVIS_CONFIG_DIR` points at an empty directory `tmp_path/"config"`.
- Tess: the CLI test note is a minimal markdown file with `id` and `title` frontmatter; not confirmed against a successful archive, since the test only asserts the failure path.
- Tess: the ConfigurationError message holds the pydantic field line with the YAML file path, as the contract describes.
- Tess: `BUVIS_DEV_MODE=1` is set in every new test through `_isolate_env`, not only the CLI test.
- Tess: a non-empty value with surrounding spaces is accepted and returned unchanged (added `test_accepts_a_path_variable_that_is_not_empty` as the near-miss accept case).
- Ivan: `str(info.field_name).upper()` because `ValidationInfo.field_name` is typed `str | None`.
