from __future__ import annotations

import os
import sys
from collections.abc import Iterator

import pytest

# Snapshot tests render SVG via Rich/Textual and are sensitive to OS-specific
# glyph metrics and font handling. Baselines are generated in one canonical
# environment (Linux + Python 3.12) via the `update-snapshots` GitHub workflow.
# Everywhere else, snapshot tests are skipped to keep the matrix green.
SNAPSHOT_CANONICAL_PYTHON = (3, 12)
SNAPSHOT_CANONICAL_PLATFORM = "linux"


def _snapshot_env_is_canonical() -> bool:
    if os.environ.get("BUVIS_SNAPSHOT_CANONICAL") == "1":
        return True
    return sys.platform.startswith(SNAPSHOT_CANONICAL_PLATFORM) and sys.version_info[:2] == SNAPSHOT_CANONICAL_PYTHON


@pytest.fixture(autouse=True)
def _no_real_auto_update(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep CLI tests from running the real auto-update against the dev venv.

    Updater tests that need the guard off clear the environment themselves.
    """
    monkeypatch.setenv("BUVIS_DEV_MODE", "1")


@pytest.fixture(autouse=True)
def _isolated_git_config(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep git in every test off the host's global and system config.

    A host that signs commits would otherwise ask its signing agent to sign
    test commits. A test or fixture that sets its own `GIT_CONFIG_GLOBAL` or
    `GIT_CONFIG_COUNT` still wins, because its `setenv` runs after this one.
    """
    path = tmp_path_factory.mktemp("gitconfig") / "config"
    path.write_text(
        "[user]\n"
        "\tname = Test User\n"
        "\temail = test@example.invalid\n"
        "[commit]\n"
        "\tgpgsign = false\n"
        "[tag]\n"
        "\tgpgsign = false\n"
        "[init]\n"
        "\tdefaultBranch = master\n"
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(path))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Auto-apply tool/lib markers by path and gate snapshot tests to canonical env."""
    canonical = _snapshot_env_is_canonical()
    skip_snapshot = pytest.mark.skip(
        reason=(
            f"snapshot baselines are canonical on {SNAPSHOT_CANONICAL_PLATFORM} + "
            f"Python {SNAPSHOT_CANONICAL_PYTHON[0]}.{SNAPSHOT_CANONICAL_PYTHON[1]}; "
            "run the update-snapshots workflow to regenerate"
        ),
    )
    for item in items:
        rel = item.path.as_posix()
        if "/tests/tools/" in rel:
            parts = rel.split("/tests/tools/")[1].split("/")
            if parts:
                tool_name = parts[0]
                item.add_marker(getattr(pytest.mark, tool_name))
        elif "/tests/lib/" in rel:
            item.add_marker(pytest.mark.lib)

        if not canonical and "snapshot" in item.keywords:
            item.add_marker(skip_snapshot)


@pytest.fixture(autouse=True)
def restore_naive_timezone() -> Iterator[None]:
    """Start every test on the default naive zone (Python and Rust).

    Reset at setup, not teardown: the autouse `_no_real_auto_update` holds
    `monkeypatch`, which is undone only after this fixture's teardown, so a
    teardown reset would run against a test's patched core setter.
    """
    from buvis.pybase.zettel.naive_timezone import DEFAULT_NAIVE_TIMEZONE, set_naive_timezone

    set_naive_timezone(DEFAULT_NAIVE_TIMEZONE)
    yield
