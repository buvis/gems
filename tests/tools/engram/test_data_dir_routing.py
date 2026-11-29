import argparse
import json
import os
import shutil
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from engram import cli, store
from engram.client import EmbeddingEntry, EngramConfig, Vector
from engram.findings import FINDINGS_CORPUS
from engram.settings import EngramSettings, EngramSettingsError

from tests.tools.engram import conftest as tripwire

_MISSING = "no-such-entry-for-tripwire-test"


def _live(*parts):
    return os.path.join(tripwire.REAL_ENGRAM_DIR, *parts)


def _write_yaml(text):
    config = Path.home() / ".config" / "buvis" / "buvis-engram.yaml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(text)


def _set_data_dir(data_dir):
    data_dir.mkdir(parents=True, exist_ok=True)
    _write_yaml(f"data_dir: {json.dumps(str(data_dir))}\n")
    return data_dir


def _default_data_dir():
    return Path.home() / ".local" / "share" / "engram"


# --- tripwire: blocks and records access to the real store ---


@pytest.fixture
def synthetic_store(tmp_path, monkeypatch):
    """Aim the tripwire at a temp directory, so its own tests never touch the real store."""
    store_dir = tmp_path / "watched-store"
    store_dir.mkdir()
    monkeypatch.setattr(tripwire, "REAL_ENGRAM_DIR", os.path.realpath(store_dir))


def test_tripwire_watches_the_real_store_of_the_real_home():
    # expanduser reads $HOME, which the autouse fixture leaves alone.
    assert tripwire.REAL_ENGRAM_DIR == os.path.realpath(os.path.expanduser("~/.local/share/engram"))


_BLOCKED_OPS = {
    "open-str": ("open", lambda: open(_live(_MISSING))),
    "open-bytes": ("open", lambda: open(os.fsencode(_live(_MISSING)))),
    "open-pathlike": ("open", lambda: open(Path(_live(_MISSING)))),
    "listdir-store-root": ("os.listdir", lambda: os.listdir(tripwire.REAL_ENGRAM_DIR)),
    "remove": ("os.remove", lambda: os.remove(_live(_MISSING))),
    "rmtree": ("shutil.rmtree", lambda: shutil.rmtree(_live(_MISSING))),
    "sqlite-connect": ("sqlite3.connect", lambda: sqlite3.connect(Path(_live(_MISSING, "engram.db")))),
}


@pytest.mark.usefixtures("synthetic_store")
@pytest.mark.parametrize("event,op", list(_BLOCKED_OPS.values()), ids=list(_BLOCKED_OPS))
def test_tripwire_blocks_and_records_access_under_the_real_store(event, op):
    try:
        with pytest.raises(PermissionError):
            op()
        assert len(tripwire._violations) == 1
        assert tripwire._violations[0].startswith(f"{event}: ")
        assert tripwire.REAL_ENGRAM_DIR in tripwire._violations[0]
    finally:
        tripwire._violations.clear()


@pytest.mark.usefixtures("synthetic_store")
def test_tripwire_blocks_a_rename_whose_destination_is_in_the_real_store(tmp_path):
    source = tmp_path / "staging.db"
    source.write_text("x")
    destination = _live(_MISSING, "engram.db")
    try:
        with pytest.raises(PermissionError):
            os.rename(source, destination)
        assert tripwire._violations == [f"os.rename: {destination}"]
        assert source.exists()
    finally:
        tripwire._violations.clear()


@pytest.mark.usefixtures("synthetic_store")
def test_tripwire_ignores_a_path_that_only_shares_the_store_prefix():
    near_miss = tripwire.REAL_ENGRAM_DIR + "-other/x"

    with pytest.raises(FileNotFoundError):
        open(near_miss)

    assert tripwire._violations == []


@pytest.mark.usefixtures("synthetic_store")
def test_tripwire_records_access_even_when_the_error_is_swallowed():
    target = _live(_MISSING)
    try:
        try:
            open(target)
        except PermissionError:
            pass
        assert tripwire._violations == [f"open: {target}"]
    finally:
        tripwire._violations.clear()


@pytest.mark.usefixtures("synthetic_store")
def test_tripwire_is_inert_while_disarmed():
    tripwire._armed = False
    try:
        with pytest.raises(FileNotFoundError):
            open(_live(_MISSING))
        assert tripwire._violations == []
    finally:
        tripwire._armed = True


# --- the autouse fixture isolates home and environment ---


@pytest.fixture(scope="module")
def _outer_engram_env(tmp_path_factory):
    leaked = str(tmp_path_factory.mktemp("leaked-data-dir"))
    values = {
        "BUVIS_ENGRAM_DATA_DIR": leaked,
        "buvis_engram_pinned_id": "leaked-model",
        "BUVIS_CONFIG_DIR": leaked,
        "BUVIS_ENGRAMX_KEEP": "kept",
    }
    saved = {name: os.environ.get(name) for name in values}
    os.environ.update(values)
    yield values
    for name, value in saved.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def test_fixture_points_home_away_from_the_real_home():
    home = Path.home()

    assert tripwire._armed is True
    assert os.path.realpath(home / ".local" / "share" / "engram") != tripwire.REAL_ENGRAM_DIR
    assert EngramSettings().data_dir == home / ".local" / "share" / "engram"
    assert EngramSettings().data_dir.is_relative_to(home)


def test_fixture_hides_engram_env_vars_set_before_the_test(_outer_engram_env):
    visible = [name for name in os.environ if name.upper().startswith("BUVIS_ENGRAM_")]

    assert visible == []
    assert "BUVIS_CONFIG_DIR" not in os.environ
    assert os.environ["BUVIS_ENGRAMX_KEEP"] == "kept"
    assert EngramSettings().data_dir == _default_data_dir()


# --- cli._db_path follows the settings data_dir ---


def test_db_path_defaults_under_the_home_data_dir():
    assert cli._db_path() == _default_data_dir() / "engram.db"


def test_db_path_follows_the_yaml_data_dir_on_each_call(tmp_path):
    first = _set_data_dir(tmp_path / "store-a")
    first_db = cli._db_path()
    second = _set_data_dir(tmp_path / "store-ab")
    second_db = cli._db_path()

    assert first_db == first / "engram.db"
    assert second_db == second / "engram.db"
    assert first_db != second_db


def test_db_path_follows_the_env_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("BUVIS_ENGRAM_DATA_DIR", str(tmp_path / "env-store"))

    assert cli._db_path() == tmp_path / "env-store" / "engram.db"


def test_db_path_surfaces_a_misspelled_data_dir_key(tmp_path):
    _write_yaml(f"data_dirr: {json.dumps(str(tmp_path / 'typo'))}\n")

    with pytest.raises(EngramSettingsError):
        cli._db_path()


# --- store.open_store with no argument ---


@pytest.mark.parametrize("configured", [False, True], ids=["default", "yaml"])
def test_open_store_without_argument_creates_db_in_data_dir(tmp_path, configured):
    if configured:
        data_dir = _set_data_dir(tmp_path / "custom-store")
    else:
        data_dir = _default_data_dir()
        data_dir.mkdir(parents=True)

    opened = store.open_store()
    opened.conn.close()

    assert (data_dir / "engram.db").is_file()
    assert sorted(p.name for p in data_dir.iterdir() if p.name.endswith(".db")) == ["engram.db"]


def test_open_store_without_argument_follows_a_data_dir_change_between_calls(tmp_path):
    first = _set_data_dir(tmp_path / "store-a")
    store.open_store().conn.close()
    second = _set_data_dir(tmp_path / "store-b")
    store.open_store().conn.close()

    assert (first / "engram.db").is_file()
    assert (second / "engram.db").is_file()
    assert not _default_data_dir().exists()


# --- harvest takes the lock and opens the store under data_dir ---


def _patch_harvest(monkeypatch):
    calls = {"open_store": [], "harvest": []}
    config, opened = object(), object()

    def fake_open_store(*args, **kwargs):
        calls["open_store"].append([*args, *kwargs.values()])
        return opened

    def fake_harvest(store_arg, config_arg, paths):
        calls["harvest"].append((store_arg, config_arg, list(paths)))
        return SimpleNamespace(results=[], any_failed=False)

    monkeypatch.setattr("engram.cli.load_config", lambda *a, **k: config)
    monkeypatch.setattr("engram.cli.open_store", fake_open_store)
    monkeypatch.setattr("engram.cli.harvest", fake_harvest)
    return calls, config, opened


@pytest.mark.parametrize("name", ["store-a", "store-b"])
@pytest.mark.parametrize("paths", [[], ["/repo/a/notes.md", "/repo/b/log.md"]], ids=["none", "two"])
def test_harvest_locks_and_opens_the_store_in_the_yaml_data_dir(tmp_path, monkeypatch, name, paths):
    data_dir = _set_data_dir(tmp_path / name)
    calls, config, opened = _patch_harvest(monkeypatch)

    code = cli._run_harvest(argparse.Namespace(paths=paths))

    assert code == 0
    assert calls["open_store"] == [[data_dir / "engram.db"]]
    assert calls["harvest"] == [(opened, config, paths)]
    assert (data_dir / "engram.db.lock").exists()
    assert not (_default_data_dir() / "engram.db.lock").exists()


def test_harvest_without_config_locks_the_default_data_dir(monkeypatch):
    _default_data_dir().mkdir(parents=True)
    calls, _, _ = _patch_harvest(monkeypatch)

    code = cli._run_harvest(argparse.Namespace(paths=[]))

    assert code == 0
    assert (Path.home() / ".local" / "share" / "engram" / "engram.db.lock").exists()
    assert calls["open_store"] == [[Path.home() / ".local" / "share" / "engram" / "engram.db"]]


# --- rebuild stages, locks and replaces under data_dir ---


def _read_rebuild_marker(db):
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT tag FROM rebuild_marker").fetchall()
    finally:
        conn.close()


@pytest.mark.parametrize("name", ["store-a", "store-b"])
def test_rebuild_stages_locks_and_replaces_in_the_yaml_data_dir(tmp_path, monkeypatch, name):
    data_dir = _set_data_dir(tmp_path / name)
    db = data_dir / "engram.db"
    staging = Path(str(db) + ".rebuild-tmp")
    config = object()
    preserved = []

    def fake_preserve(*args):
        preserved.append((args[1], args[2], staging.exists(), db.exists()))

    def fake_index(indexed_store, *a, **k):
        # Mark the store rebuild indexed, so the final db must be that very file.
        indexed_store.conn.execute("CREATE TABLE rebuild_marker (tag TEXT)")
        indexed_store.conn.execute("INSERT INTO rebuild_marker VALUES (?)", (name,))
        indexed_store.conn.commit()
        return SimpleNamespace(corpora_missing=[], failed_sources=[])

    monkeypatch.setattr("engram.cli.load_config", lambda *a, **k: config)
    monkeypatch.setattr("engram.cli.index", fake_index)
    monkeypatch.setattr("engram.cli._preserve_findings", fake_preserve)

    code = cli._run_rebuild()

    assert code == 0
    assert preserved == [(config, db, True, False)]
    assert _read_rebuild_marker(db) == [(name,)]
    assert not staging.exists()
    assert Path(str(db) + ".lock").exists()
    assert not _default_data_dir().exists()


def _seed_finding(db):
    finding = store.Chunk(
        corpus=FINDINGS_CORPUS,
        repo="repoA",
        doc_type="finding",
        path="reviews/a.md",
        heading="Finding A",
        body="finding-a-body",
        line_start=1,
        line_end=1,
        content_hash="ha",
        chunk_ordinal=0,
    )
    seeded = store.open_store(db)
    old_vector = Vector([0.1, 0.2, 0.3, 0.4], "old-model", 4)
    seeded.upsert_chunks([store.ChunkWithVector(chunk=finding, vector=old_vector)])
    seeded.conn.close()


def test_preserve_findings_copies_from_the_given_db_not_the_default_data_dir(tmp_path, monkeypatch):
    db = tmp_path / "custom-store" / "engram.db"
    db.parent.mkdir()
    _seed_finding(db)
    staging = Path(str(db) + ".rebuild-tmp")
    config = EngramConfig(
        embeddings=[EmbeddingEntry(id="new-model", endpoint="http://127.0.0.1:8081")],
        pinned_id="new-model",
        config_path=tmp_path / "config.toml",
    )
    monkeypatch.setattr("engram.cli.embed", lambda texts, entry: [Vector([9.0] * 4, entry.id, 4) for _ in texts])

    tmp_store = store.open_store(staging)
    try:
        cli._preserve_findings(tmp_store, config, db)
    finally:
        tmp_store.conn.close()

    rebuilt = store.open_store(staging)
    copied = rebuilt.chunks_for_corpus(FINDINGS_CORPUS)
    rebuilt.conn.close()
    assert [(c.heading, c.body, c.path) for c in copied] == [("Finding A", "finding-a-body", "reviews/a.md")]
    assert not _default_data_dir().exists()


# --- the import-time constant is gone ---


@pytest.mark.parametrize("module", [store, cli], ids=["store", "cli"])
def test_default_db_path_constant_is_removed(module):
    assert not hasattr(module, "DEFAULT_DB_PATH")
