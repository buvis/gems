"""Read-only drift reporting and fail-clean state writes (PRD 00014).

Found by an agoge run on 2026-08-31 and recorded as strict xfail tests until the
defects were fixed. They stay as the regression tests for those fixes.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from braid.domain import engine
from braid.domain.engine import BraidError, Mode, Result, Settings, run

from tests.tools.braid.helpers import enroll, kiro_root, make_skill, read_state, settings


def test_check_reports_a_managed_link_the_state_file_no_longer_records(tmp_path: Path) -> None:
    source = tmp_path / "personal"
    skill = make_skill(source, "temporary")
    make_skill(source, "kept")
    config = settings(tmp_path, source)
    run(config)

    (config.agents_root / ".braid-state.json").unlink()
    shutil.rmtree(skill)
    run(config)

    result = run(config.with_mode(Mode.CHECK))

    dangling = config.agents_root / "skills" / "temporary"
    assert os.path.lexists(dangling) and not dangling.exists()
    assert result.drift > 0


@pytest.mark.parametrize("mode", [Mode.DRY_RUN, Mode.CHECK])
def test_check_leaves_the_orphan_link_it_reports_on_disk(tmp_path: Path, mode: Mode) -> None:
    source = tmp_path / "personal"
    skill = make_skill(source, "temporary")
    make_skill(source, "kept")
    config = settings(tmp_path, source)
    run(config)
    (config.agents_root / ".braid-state.json").unlink()
    shutil.rmtree(skill)
    synced: list[str] = []
    run(config, emit=synced.append)
    reported: list[str] = []

    run(config.with_mode(mode), emit=reported.append)

    orphans = [root / "skills" / "temporary" for root in (config.agents_root, config.claude_root)]
    assert reported == [f"MISMATCH ORPHAN {orphan}" for orphan in orphans]
    assert all(os.path.lexists(orphan) for orphan in orphans)
    assert not (config.agents_root / "backups").exists()
    assert not any("ORPHAN" in line for line in synced)


def test_check_ignores_a_link_pointing_outside_every_source_root(tmp_path: Path) -> None:
    source = tmp_path / "personal"
    make_skill(source, "portable")
    config = settings(tmp_path, source)
    run(config)
    own_skill = tmp_path / "own-skill"
    own_skill.mkdir()
    planted = config.agents_root / "skills" / "own"
    planted.symlink_to(own_skill, target_is_directory=True)

    result = run(config.with_mode(Mode.CHECK))

    assert result.drift == 0
    assert planted.is_symlink()


def test_check_after_a_lost_state_file_reports_the_state_not_the_wanted_links(
    tmp_path: Path,
) -> None:
    source = tmp_path / "personal"
    make_skill(source, "portable")
    make_skill(source, "plugin-owned")
    policy = source / ".braidignore"
    policy.write_text("plugin-owned\n")
    config = enroll(settings(tmp_path, source, policy_files=(policy,)))
    run(config)
    state_path = config.agents_root / ".braid-state.json"
    state_path.unlink()
    reported: list[str] = []

    run(config.with_mode(Mode.CHECK), emit=reported.append)

    assert reported == [f"MISMATCH STATE {state_path}"]


def test_check_reports_a_state_file_that_no_longer_records_a_managed_link(tmp_path: Path) -> None:
    source = tmp_path / "personal"
    make_skill(source, "portable")
    config = settings(tmp_path, source)
    run(config)
    state_path = config.agents_root / ".braid-state.json"
    stale_state = json.loads(state_path.read_text())
    del stale_state["hosts"]["claude"]["portable"]
    state_path.write_text(json.dumps(stale_state))
    reported: list[str] = []

    result = run(config.with_mode(Mode.CHECK), emit=reported.append)

    assert reported == [f"MISMATCH STATE {state_path}"]
    assert result.drift == 1


def test_check_reports_a_kiro_link_the_state_does_not_record(tmp_path: Path) -> None:
    source = tmp_path / "personal"
    make_skill(source, "portable")
    config = enroll(settings(tmp_path, source))
    run(config)
    stray = kiro_root(config) / "skills" / "stray"
    stray.symlink_to(config.agents_root / "skills" / "portable", target_is_directory=True)
    reported: list[str] = []

    result = run(config.with_mode(Mode.CHECK), emit=reported.append)

    assert reported == [f"MISMATCH ORPHAN {stray}"]
    assert result.drift == 1
    assert stray.is_symlink()


def test_an_unreadable_link_stops_the_orphan_scan_with_a_braid_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "skills"
    root.mkdir()
    (root / "stray").symlink_to(tmp_path, target_is_directory=True)

    def vanished(path: object, *args: object, **kwargs: object) -> str:
        raise OSError(f"{path} vanished")

    monkeypatch.setattr(os, "readlink", vanished)

    with pytest.raises(BraidError, match="cannot scan"):
        engine._report_orphan_links(root, [tmp_path], set(), Result(), print)


def change_a_managed_path_by_hand(tmp_path: Path) -> tuple[Settings, Path]:
    source = tmp_path / "personal"
    skill = make_skill(source, "temporary")
    make_skill(source, "kept")
    config = settings(tmp_path, source)
    run(config)
    shutil.rmtree(skill)
    stale = config.agents_root / "skills" / "temporary"
    stale.unlink()
    stale.mkdir()
    return config, stale


def test_check_reports_a_hand_changed_managed_path_instead_of_aborting(tmp_path: Path) -> None:
    config, _stale = change_a_managed_path_by_hand(tmp_path)

    result = run(config.with_mode(Mode.CHECK))

    assert result.drift > 0


@pytest.mark.parametrize("mode", [Mode.DRY_RUN, Mode.CHECK])
def test_read_only_run_names_the_hand_changed_path_and_finishes_the_report(tmp_path: Path, mode: Mode) -> None:
    config, stale = change_a_managed_path_by_hand(tmp_path)
    reported: list[str] = []

    run(config.with_mode(mode), emit=reported.append)

    # The Claude projection of the same skill comes after it and is still reported.
    verb = {Mode.CHECK: "MISMATCH STALE", Mode.DRY_RUN: "WOULD REMOVE"}[mode]
    assert reported == [
        f"MISMATCH CHANGED {stale}",
        f"{verb} {config.claude_root / 'skills' / 'temporary'}",
    ]


def test_sync_refuses_to_remove_a_hand_changed_managed_path(tmp_path: Path) -> None:
    config, stale = change_a_managed_path_by_hand(tmp_path)

    with pytest.raises(BraidError, match="refusing to clean changed managed path"):
        run(config)

    assert stale.is_dir()


@pytest.mark.parametrize("changed_host", ["union", "claude"])
def test_sync_records_a_removal_before_refusing_a_later_changed_path(tmp_path: Path, changed_host: str) -> None:
    source = tmp_path / "personal"
    first = make_skill(source, "first")
    second = make_skill(source, "second")
    make_skill(source, "kept")
    config = enroll(settings(tmp_path, source))
    run(config)
    previous = read_state(config)
    shutil.rmtree(first)
    shutil.rmtree(second)
    changed_root = config.claude_root if changed_host == "claude" else config.agents_root
    changed = changed_root / "skills" / "second"
    changed.unlink()
    changed.mkdir()
    (changed / "keep").write_text("user data")

    with pytest.raises(BraidError, match="refusing to clean changed managed path") as exc:
        run(config)

    assert str(changed) in str(exc.value)
    assert (changed / "keep").read_text() == "user data"
    assert not os.path.lexists(config.agents_root / "skills" / "first")
    if changed_host == "claude":
        assert not os.path.lexists(config.agents_root / "skills" / "second")
        assert not os.path.lexists(config.claude_root / "skills" / "first")
        del previous["union"]["second"]
        del previous["hosts"]["claude"]["first"]
    del previous["union"]["first"]
    assert read_state(config) == previous


def test_unchanged_sync_does_not_attempt_to_write_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "personal"
    make_skill(source, "portable")
    config = enroll(settings(tmp_path, source))
    run(config)
    state_path = config.agents_root / ".braid-state.json"
    previous = state_path.read_bytes()

    def refuse_write(path: Path, _contents: str) -> None:
        raise PermissionError(f"read-only: {path}")

    monkeypatch.setattr(engine, "atomic_write_text", refuse_write)

    assert run(config).drift == 0
    assert state_path.read_bytes() == previous


def test_first_sync_initializes_empty_state(tmp_path: Path) -> None:
    source = tmp_path / "personal"
    (source / "skills").mkdir(parents=True)
    config = replace(settings(tmp_path, source), project_claude=False)

    run(config)

    assert read_state(config) == {"version": engine.STATE_VERSION, "union": {}, "hosts": {}}


def test_sync_writes_host_and_kiro_metadata_without_link_changes(tmp_path: Path) -> None:
    source = tmp_path / "personal"
    (source / "skills").mkdir(parents=True)
    config = settings(tmp_path, source)
    run(replace(config, project_claude=False))
    config = enroll(config)

    result = run(config)

    assert result.linked == result.removed == 0
    assert read_state(config)["hosts"] == {"claude": {}, "kiro": {}}
    assert read_state(config)["kiro"] == {"root": str(kiro_root(config)), "agents": []}


def test_a_failed_state_write_reports_a_braid_error_and_leaves_no_temp_file(
    tmp_path: Path,
) -> None:
    source = tmp_path / "personal"
    make_skill(source, "portable")
    config = settings(tmp_path, source)
    state_path = config.agents_root / ".braid-state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.mkdir()

    with pytest.raises(BraidError):
        run(config)

    assert {path.name for path in state_path.parent.iterdir()} == {".braid-state.json", "skills"}


def test_a_state_write_that_cannot_land_keeps_the_previous_state_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "personal"
    make_skill(source, "portable")
    config = settings(tmp_path, source)
    run(config)
    state_path = config.agents_root / ".braid-state.json"
    previous = state_path.read_bytes()
    make_skill(source, "added-later")

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise OSError("no space left on device")

    monkeypatch.setattr(os, "replace", refuse)

    with pytest.raises(BraidError, match="cannot write Braid state"):
        run(config)

    assert state_path.read_bytes() == previous
    assert {path.name for path in state_path.parent.iterdir()} == {".braid-state.json", "skills"}
