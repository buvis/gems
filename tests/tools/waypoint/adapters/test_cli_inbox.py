from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
import waypoint
from buvis.pybase.manifest import ToolManifest
from waypoint.adapters.cli import cli
from waypoint.adapters.gitrepo import describe
from waypoint.adapters.store import DecisionStore
from waypoint.domain.decisions import TITLE_LIMIT, DecisionError

NO_PROJECT_OBJECT = {"id": "none", "repository": None, "branch": None, "name": None}
ODD_TITLE = "[red]Příliš[/red] :smile: 東京 🚲 [bold]"
IDENTITY = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
LONG_TITLE = ("[red] :smile: žluťoučký kůň " * 10)[: TITLE_LIMIT - 1] + "."


@pytest.fixture(autouse=True)
def no_git_configuration(monkeypatch):
    """Keep the Git configuration of the person away from the code under test."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture
def path(tmp_path, monkeypatch):
    # The name of the folder looks like markup, so a message that names it shows if markup is applied.
    path = tmp_path / "[red]store" / "decisions.sqlite"
    monkeypatch.setenv("BUVIS_WAYPOINT_DECISION_STORE", str(path))
    return path


@pytest.fixture
def store(path):
    return DecisionStore(path)


def make_folder(folder):
    folder.mkdir(parents=True)
    return folder.resolve()


def git(folder, *arguments):
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    environment |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", *IDENTITY, *arguments], cwd=folder, env=environment, check=True, capture_output=True)


def make_repository(folder, branch):
    make_folder(folder)
    git(folder, "init", "-b", branch)
    return folder.resolve()


def add_worktree(repository, folder, branch):
    git(repository, "commit", "--allow-empty", "-m", "first")
    git(repository, "worktree", "add", "-b", branch, str(folder))
    return folder.resolve()


def add_request(store, title, folder=None):
    request_id = store.ask(title, "Red or blue?", terminal=None, project=None if folder is None else str(folder))
    # Two requests of one millisecond have no order of age, so each request gets its own time.
    with closing(sqlite3.connect(os.environ["BUVIS_WAYPOINT_DECISION_STORE"])) as database, database:
        [[number]] = database.execute("SELECT count(*) FROM requests")
        database.execute("UPDATE requests SET created = ? WHERE id = ?", (1000 * number, request_id))
    return request_id


def damage(path):
    path.parent.mkdir()
    path.write_bytes(b"no database" * 100)
    with pytest.raises(DecisionError) as caught:
        DecisionStore(path).pending()
    return str(caught.value)


def run(runner, *args) -> str:
    result = runner.invoke(cli, ["inbox", *args])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    return result.stdout_bytes.decode("utf-8")


def run_in_narrow_terminal(*args):
    # A new process, because a console can read COLUMNS when it is created.
    return subprocess.run(
        [sys.executable, "-m", "waypoint", "inbox", *args],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path), "PYTHONUTF8": "1", "COLUMNS": "20"},
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


def compact_line(value) -> str:
    return json.dumps(value, separators=(",", ":")) + "\n"


def expected_value(request, project):
    item = {
        "id": f"decision:{request.id}",
        "kind": "decision",
        "title": request.title,
        "created": request.created,
        "step": None,
        "project": project["id"],
        "decision": {"id": request.id, "revision": request.revision},
    }
    return {"count": 1, "groups": [{"project": project, "items": [item]}]}


class TestText:
    def test_empty_store_says_nothing_needs_you(self, runner, store):
        store.reply(add_request(store, "Pick a colour"), 1, "Red")
        store.dismiss(add_request(store, "Pick a size"), 1)

        assert run(runner) == "Nothing needs you.\n"

    def test_no_store_file_says_nothing_needs_you_and_creates_no_file(self, runner, path):
        assert run(runner) == "Nothing needs you.\n"
        assert not path.exists()

    def test_text_has_project_headings(self, runner, tmp_path, store):
        alpha = make_repository(tmp_path / "alpha", "feature/one")
        beta = make_repository(tmp_path / "beta", "trunk")
        plain = make_folder(tmp_path / "plain")
        colour = add_request(store, "Pick a colour", alpha)
        size = add_request(store, "Pick a size", plain)
        shape = add_request(store, "Pick a shape")
        plan = add_request(store, "Pick a plan", beta)
        again = add_request(store, "Pick a colour again", alpha)

        assert run(runner) == (
            "alpha (feature/one)\n"
            f"  {colour}  Pick a colour\n"
            f"  {again}  Pick a colour again\n"
            "\n"
            "plain\n"
            f"  {size}  Pick a size\n"
            "\n"
            "beta (trunk)\n"
            f"  {plan}  Pick a plan\n"
            "\n"
            "No project\n"
            f"  {shape}  Pick a shape\n"
        )

    def test_folder_named_like_the_group_without_a_project_is_a_project(self, runner, tmp_path, store):
        named = add_request(store, "Pick a colour", make_folder(tmp_path / "none"))
        without = add_request(store, "Pick a size")

        assert run(runner) == f"none\n  {named}  Pick a colour\n\nNo project\n  {without}  Pick a size\n"

    def test_title_and_heading_are_printed_as_they_are(self, runner, tmp_path, store):
        request_id = add_request(store, ODD_TITLE, make_repository(tmp_path / "[bold]kůň", "feature/one"))

        assert run(runner) == f"[bold]kůň (feature/one)\n  {request_id}  {ODD_TITLE}\n"

    def test_heading_of_a_linked_worktree_names_the_repository_and_not_the_folder(self, runner, tmp_path, store):
        repository = make_repository(tmp_path / "alpha", "trunk")
        linked = add_worktree(repository, tmp_path / "linked", "feature/two")
        request_id = add_request(store, "Pick a colour", linked)

        assert run(runner) == f"alpha (feature/two)\n  {request_id}  Pick a colour\n"

    def test_long_heading_stays_whole_on_one_line(self, runner, tmp_path, store):
        name = "a repository with many words " * 4 + "end"
        branch = "feature/" + "long-" * 10 + "end"
        request_id = add_request(store, "Pick a colour", make_repository(tmp_path / name, branch))
        expected = f"{name} ({branch})\n  {request_id}  Pick a colour\n"

        done = run_in_narrow_terminal()

        assert run(runner) == expected
        assert (done.returncode, done.stdout, done.stderr) == (0, expected, "")

    def test_long_title_stays_on_one_line_in_a_narrow_terminal(self, store):
        request_id = add_request(store, LONG_TITLE)

        done = run_in_narrow_terminal()

        assert (done.returncode, done.stderr) == (0, "")
        assert done.stdout == f"No project\n  {request_id}  {LONG_TITLE}\n"


class TestJson:
    @pytest.mark.parametrize("closed", [True, False], ids=["only closed requests", "no store file"])
    def test_empty_inbox_has_count_zero_and_no_groups(self, runner, store, closed):
        if closed:
            store.dismiss(add_request(store, "Pick a colour"), 1)

        assert run(runner, "--json") == '{"count":0,"groups":[]}\n'

    def test_groups_have_the_project_of_the_folder_of_the_request(self, runner, tmp_path, store):
        alpha = make_repository(tmp_path / "alpha", "feature/one")
        plain = make_folder(tmp_path / "plain")
        for title, folder in [("one", alpha), ("two", None), ("three", plain), ("four", alpha)]:
            add_request(store, title, folder)

        output = run(runner, "--json")
        value = json.loads(output)

        assert output == compact_line(value)
        assert value["count"] == 4
        assert [group["project"] for group in value["groups"]] == [
            describe(alpha).to_dict(),
            describe(plain).to_dict(),
            NO_PROJECT_OBJECT,
        ]
        assert [(group["project"]["repository"], group["project"]["branch"]) for group in value["groups"]] == [
            ("alpha", "feature/one"),
            ("plain", None),
            (None, None),
        ]
        assert [[item["title"] for item in group["items"]] for group in value["groups"]] == [
            ["one", "four"],
            ["three"],
            ["two"],
        ]

    def test_title_with_markup_and_other_letters_is_ascii_json(self, runner, tmp_path, store):
        folder = make_repository(tmp_path / "[bold]kůň", "feature/one")
        request_id = add_request(store, ODD_TITLE, folder)

        output = run(runner, "--json")

        assert output.isascii()
        assert output == compact_line(expected_value(store.read(request_id), describe(folder).to_dict()))
        assert json.loads(output)["groups"][0]["items"][0]["title"] == ODD_TITLE

    def test_json_is_one_line_in_a_narrow_terminal(self, store):
        request_id = add_request(store, LONG_TITLE)

        done = run_in_narrow_terminal("--json")

        assert (done.returncode, done.stderr) == (0, "")
        assert done.stdout == compact_line(expected_value(store.read(request_id), NO_PROJECT_OBJECT))


@pytest.mark.parametrize("args", [(), ("--json",)], ids=["text", "json"])
class TestBothModes:
    def test_new_requests_are_listed_and_stay_pending(self, runner, store, args):
        # These requests keep the time that the store gave them.
        ids = [store.ask(title, "Red?", terminal=None, project=None) for title in ["Pick a colour", "Pick a size"]]
        before = store.pending()

        output = run(runner, *args)

        assert [output.count(request_id) > 0 for request_id in ids] == [True, True]
        assert sorted(request.id for request in before) == sorted(ids)
        assert store.pending() == before

    def test_each_of_many_requests_with_equal_titles_is_listed_in_order(self, runner, store, args):
        ids = [add_request(store, "Pick a colour") for _ in range(60)]

        output = run(runner, *args)

        # index raises for an id that is not in the output.
        positions = [output.index(request_id) for request_id in ids]
        assert positions == sorted(positions)
        assert output.count("Pick a colour") == 60

    def test_damaged_store_exits_one_with_the_sentence_on_stderr(self, runner, path, args):
        sentence = damage(path)

        result = runner.invoke(cli, ["inbox", *args])

        assert result.exit_code == 1
        assert result.stdout_bytes == b""
        assert str(path) in sentence
        assert result.stderr == f" ✘ {sentence}\n"

    def test_error_is_one_line_in_a_narrow_terminal(self, path, args):
        sentence = damage(path)

        done = run_in_narrow_terminal(*args)

        assert (done.returncode, done.stdout, done.stderr) == (1, "", f" ✘ {sentence}\n")

    def test_inbox_imports_no_web_framework(self, store, args):
        add_request(store, "Pick a colour")
        code = """
import sys
from click.testing import CliRunner
from waypoint.adapters.cli import cli

result = CliRunner().invoke(cli, ["inbox", *sys.argv[1:]])
assert result.exit_code == 0, result.output
assert "Pick a colour" in result.stdout
print(sorted({"fastapi", "starlette", "uvicorn"} & set(sys.modules)))
"""
        done = subprocess.run(
            [sys.executable, "-c", code, *args],
            env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

        assert (done.returncode, done.stdout, done.stderr) == (0, "[]\n", "")


class TestHelp:
    def test_help_names_the_command_and_its_option(self, runner):
        of_tool = runner.invoke(cli, ["--help"])
        of_inbox = runner.invoke(cli, ["inbox", "--help"])

        assert (of_tool.exit_code, of_inbox.exit_code) == (0, 0)
        [line] = [line for line in of_tool.stdout.splitlines() if line.split()[:1] == ["inbox"]]
        assert line.split(maxsplit=1)[1] == "List what needs the person"
        assert "List what needs the person" in of_inbox.stdout
        assert "--json" in of_inbox.stdout

    def test_manifest_has_the_inbox_command(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert manifest.commands["inbox"] == "List what needs the person"
