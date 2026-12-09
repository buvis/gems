from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath

import pytest
import yaml
from bim.settings import BimSettings
from bim.shared.mirrors import (
    DEFAULT_ARTICLES_ROOT,
    EXPORTER_OWNED_FOLDERS,
    LOCAL_CONFIG_HINT,
    MIRROR_PREFIX,
    ROOT_NAME_PATTERN,
    MirrorCitation,
    MirrorCitationError,
    MirrorResolution,
    MirrorRootError,
    MirrorRoots,
    MirrorStatus,
    build_mirror_roots,
    check_root_name,
    check_root_path,
    parse_citation,
)
from buvis.pybase.configuration import ConfigurationError
from buvis.pybase.configuration.resolver import ConfigResolver


def _name_message(name: str) -> str:
    return re.escape(
        f"mirror root name {name!r} must start with a letter or digit, "
        "hold only letters, digits, '-' or '_', and not end with '-'"
    )


_BAD_ROOT_NAMES = ["", "git-", "-git", "_git", "gi t", "git/a", "git.old", "git\n", "gït"]


def _citation_message(value: str) -> str:
    return re.escape(f"{value!r} must be mirror:<root>/<relative path> without '..'")


def _not_on_host_message(name: str) -> str:
    return re.escape(f"mirror root {name!r} is not on this host; set mirrors.{name} in {LOCAL_CONFIG_HINT}")


def _write_yaml(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data), encoding="utf-8")


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    work = tmp_path / "work"
    home.mkdir()
    work.mkdir()
    git_config = tmp_path / "gitconfig"
    git_config.write_text("", encoding="utf-8")
    for name in [name for name in os.environ if name.upper().startswith("BUVIS_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(git_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.chdir(work)
    return home


@pytest.fixture
def mirror(tmp_path: Path) -> Path:
    root = tmp_path / "mirror"
    (root / "articles").mkdir(parents=True)
    (root / "articles" / "a.md").write_text("article", encoding="utf-8")
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "secret.md").write_text("secret", encoding="utf-8")
    (tmp_path / "mirror-sibling").mkdir()
    (tmp_path / "mirror-sibling" / "x.md").write_text("sibling", encoding="utf-8")
    return root


class TestMirrorContract:
    def test_pins_the_prefix_default_root_hint_and_exporter_folders(self) -> None:
        assert MIRROR_PREFIX == "mirror:"
        assert DEFAULT_ARTICLES_ROOT == "git"
        assert LOCAL_CONFIG_HINT == "~/.local/.config/buvis/buvis-bim.yaml"
        assert frozenset({"clippings", "pocket", "readwise", "readwise-unofficial"}) == EXPORTER_OWNED_FOLDERS

    def test_status_values_are_the_report_strings(self) -> None:
        assert [status.value for status in MirrorStatus] == ["found", "missing", "not-on-host"]
        assert MirrorStatus.NOT_ON_HOST == "not-on-host"

    def test_both_errors_are_distinct_value_errors(self) -> None:
        assert issubclass(MirrorCitationError, ValueError)
        assert issubclass(MirrorRootError, ValueError)
        assert not issubclass(MirrorCitationError, MirrorRootError)
        assert not issubclass(MirrorRootError, MirrorCitationError)


class TestCheckRootName:
    @pytest.mark.parametrize(
        "name",
        ["git", "scans", "a", "9", "Photos2", "my_root-2", "x_", "documents2", "my-photo-archive_2026", "a" * 40],
    )
    def test_accepts_a_name_and_returns_it_unchanged(self, name: str) -> None:
        assert check_root_name(name) == name
        assert ROOT_NAME_PATTERN.fullmatch(name)

    @pytest.mark.parametrize("name", _BAD_ROOT_NAMES)
    def test_rejects_a_name_with_the_pinned_message(self, name: str) -> None:
        with pytest.raises(ValueError, match=_name_message(name)):
            check_root_name(name)
        assert not ROOT_NAME_PATTERN.fullmatch(name)


class TestCheckRootPath:
    def test_null_declares_the_name_without_a_path(self) -> None:
        assert check_root_path("git", None) is None

    @pytest.mark.parametrize(("name", "value"), [("git", "/srv/mirror"), ("scans", "~/Scans"), ("git", "~")])
    def test_accepts_an_absolute_or_home_path_unchanged(self, name: str, value: str) -> None:
        assert check_root_path(name, value) == value

    @pytest.mark.parametrize("name", ["git", "scans"])
    def test_rejects_an_empty_path(self, name: str) -> None:
        with pytest.raises(ValueError, match=re.escape(f"mirrors.{name} must be a path or null")):
            check_root_path(name, "")

    def test_rejects_a_whitespace_only_path(self) -> None:
        with pytest.raises(ValueError, match=r"^mirrors\.git must be "):
            check_root_path("git", "   ")

    @pytest.mark.parametrize(
        ("name", "value"), [("git", "mirror"), ("scans", "./Scans"), ("git", "../srv/mirror"), ("git", "srv/mirror")]
    )
    def test_rejects_a_relative_path(self, name: str, value: str) -> None:
        message = re.escape(f"mirrors.{name} must be an absolute path or start with ~: {value!r}")
        with pytest.raises(ValueError, match=message):
            check_root_path(name, value)


class TestParseCitation:
    @pytest.mark.parametrize(
        ("value", "root", "rel"),
        [
            ("mirror:git/articles/2026/20261100/Title.md", "git", "articles/2026/20261100/Title.md"),
            ("mirror:scans/a b.pdf", "scans", "a b.pdf"),
            ("mirror:Photos_2/..hidden/a..b.jpg", "Photos_2", "..hidden/a..b.jpg"),
        ],
    )
    def test_reads_the_root_and_relative_path(self, value: str, root: str, rel: str) -> None:
        citation = parse_citation(value)

        assert (citation.root, citation.rel) == (root, PurePosixPath(rel))
        assert str(citation) == value

    def test_citation_string_joins_prefix_root_and_path(self) -> None:
        assert str(MirrorCitation("scans", PurePosixPath("2026/a.pdf"))) == "mirror:scans/2026/a.pdf"
        assert str(MirrorCitation("git", PurePosixPath("b.md"))) == "mirror:git/b.md"

    @pytest.mark.parametrize(
        "value",
        [
            "",
            "git/a.md",
            "Mirror:git/a.md",
            "mirrors:git/a.md",
            "mirror:git",
            "mirror:git/",
            "mirror:/a.md",
            "mirror:-git/a.md",
            "mirror:git-/a.md",
            "mirror:gi t/a.md",
            "mirror:git//etc/passwd",
            "mirror:git/../a.md",
            "mirror:git/a/../b.md",
            "mirror:git/a/../../b.md",
            "mirror:git/a/..",
            "mirror:git/.",
            "mirror:git/a\x00.md",
        ],
    )
    def test_rejects_a_bad_citation_with_the_pinned_message(self, value: str) -> None:
        with pytest.raises(MirrorCitationError, match=_citation_message(value)):
            parse_citation(value)

    @pytest.mark.parametrize("root", [name for name in _BAD_ROOT_NAMES if "/" not in name])
    def test_rejects_a_citation_whose_root_is_not_a_valid_root_name(self, root: str) -> None:
        value = f"mirror:{root}/a.md"

        with pytest.raises(MirrorCitationError, match=_citation_message(value)):
            parse_citation(value)


class TestMirrorRootsLookup:
    def test_names_are_sorted_and_include_absent_roots(self, tmp_path: Path) -> None:
        roots = build_mirror_roots({"scans": None, "git": str(tmp_path / "git"), "archive": str(tmp_path / "gone")})

        assert roots.names() == ("archive", "git", "scans")

    def test_no_roots_have_no_names(self) -> None:
        assert build_mirror_roots({}).names() == ()
        assert MirrorRoots({}).names() == ()

    def test_root_path_returns_each_configured_directory(self, tmp_path: Path) -> None:
        git = tmp_path / "git"
        scans = tmp_path / "Scans"
        git.mkdir()
        scans.mkdir()

        roots = build_mirror_roots({"git": str(git), "scans": str(scans)})
        direct = MirrorRoots({"git": scans, "scans": None})

        assert (roots.root_path("git"), roots.root_path("scans")) == (git, scans)
        assert (direct.root_path("git"), direct.root_path("scans")) == (scans, None)

    def test_root_path_expands_the_home_directory(self, home: Path) -> None:
        (home / "mirror").mkdir()

        assert build_mirror_roots({"git": "~/mirror"}).root_path("git") == home / "mirror"

    def test_root_path_checks_the_directory_at_call_time(self, tmp_path: Path) -> None:
        later = tmp_path / "later"
        roots = build_mirror_roots({"git": str(later)})

        assert roots.root_path("git") is None
        later.mkdir()
        assert roots.root_path("git") == later

    @pytest.mark.parametrize("name", ["scans", "old", "file", "gi", "gitx", "GIT"])
    def test_root_path_is_none_when_the_root_is_not_on_this_host(self, tmp_path: Path, name: str) -> None:
        git = tmp_path / "git"
        git.mkdir()
        file = tmp_path / "file.txt"
        file.write_text("not a directory", encoding="utf-8")
        mirrors = {"git": str(git), "scans": None, "old": str(tmp_path / "gone"), "file": str(file)}

        roots = build_mirror_roots(mirrors)

        assert roots.root_path(name) is None
        assert roots.root_path("git") == git

    def test_root_path_is_none_when_the_directory_cannot_be_inspected(self, tmp_path: Path) -> None:
        if os.geteuid() == 0:
            pytest.skip("root ignores directory permissions")
        locked = tmp_path / "locked"
        (locked / "mirror").mkdir(parents=True)
        roots = MirrorRoots({"git": locked / "mirror"})
        locked.chmod(0)
        try:
            assert roots.root_path("git") is None
            with pytest.raises(MirrorRootError, match=_not_on_host_message("git")):
                roots.require_root("git")
        finally:
            locked.chmod(0o700)


class TestRequireRoot:
    def test_returns_the_root_directory(self, tmp_path: Path) -> None:
        git = tmp_path / "git"
        scans = tmp_path / "scans"
        git.mkdir()
        scans.mkdir()
        roots = build_mirror_roots({"git": str(git), "scans": str(scans)})

        assert (roots.require_root("git"), roots.require_root("scans")) == (git, scans)

    @pytest.mark.parametrize("name", ["scans", "old", "nope"])
    def test_names_the_local_config_file_when_the_root_is_not_on_this_host(self, tmp_path: Path, name: str) -> None:
        roots = build_mirror_roots({"scans": None, "old": str(tmp_path / "gone")})

        with pytest.raises(MirrorRootError, match=_not_on_host_message(name)):
            roots.require_root(name)


class TestResolve:
    def test_found_file_keeps_the_configured_unresolved_path(self, tmp_path: Path, mirror: Path) -> None:
        link = tmp_path / "mirror-link"
        link.symlink_to(mirror, target_is_directory=True)
        roots = build_mirror_roots({"git": str(link), "real": str(mirror)})
        citation = parse_citation("mirror:git/articles/a.md")

        resolution = roots.resolve(citation)
        real = roots.resolve(parse_citation("mirror:real/articles/a.md"))

        assert type(resolution) is MirrorResolution
        assert (resolution.citation, resolution.status) == (citation, MirrorStatus.FOUND)
        assert resolution.path == link / "articles" / "a.md"
        assert (real.status, real.path) == (MirrorStatus.FOUND, mirror / "articles" / "a.md")

    @pytest.mark.parametrize("rel", ["articles/b.md", "articles", "new/deep/c.md", "articles/a.md.bak"])
    def test_absent_file_is_missing_with_its_path(self, mirror: Path, rel: str) -> None:
        roots = build_mirror_roots({"git": str(mirror)})
        citation = MirrorCitation("git", PurePosixPath(rel))

        resolution = roots.resolve(citation)

        assert (resolution.citation, resolution.status, resolution.path) == (
            citation,
            MirrorStatus.MISSING,
            mirror / rel,
        )

    @pytest.mark.parametrize("root", ["nope", "scans", "gone", "gi"])
    def test_root_not_on_this_host_is_not_on_host_without_a_path(self, tmp_path: Path, mirror: Path, root: str) -> None:
        roots = build_mirror_roots({"git": str(mirror), "scans": None, "gone": str(tmp_path / "gone")})
        citation = MirrorCitation(root, PurePosixPath("articles/a.md"))

        resolution = roots.resolve(citation)

        assert (resolution.citation, resolution.status, resolution.path) == (citation, MirrorStatus.NOT_ON_HOST, None)

    def test_symlinks_that_stay_inside_the_root_resolve(self, mirror: Path) -> None:
        (mirror / "latest.md").symlink_to(mirror / "articles" / "a.md")
        (mirror / "alias").symlink_to(mirror / "articles", target_is_directory=True)
        roots = build_mirror_roots({"git": str(mirror)})

        latest = roots.resolve(parse_citation("mirror:git/latest.md"))
        alias = roots.resolve(parse_citation("mirror:git/alias/a.md"))

        assert (latest.status, latest.path) == (MirrorStatus.FOUND, mirror / "latest.md")
        assert (alias.status, alias.path) == (MirrorStatus.FOUND, mirror / "alias" / "a.md")

    @pytest.mark.parametrize("value", ["mirror:git/articles/leak.md", "mirror:git/sib.md"])
    def test_file_symlink_that_leaves_the_root_is_an_escape(self, tmp_path: Path, mirror: Path, value: str) -> None:
        (mirror / "articles" / "leak.md").symlink_to(tmp_path / "outside" / "secret.md")
        (mirror / "sib.md").symlink_to(tmp_path / "mirror-sibling" / "x.md")
        roots = build_mirror_roots({"git": str(mirror)})

        with pytest.raises(MirrorCitationError, match=re.escape(f"{value} escapes mirror root 'git'")):
            roots.resolve(parse_citation(value))

    @pytest.mark.parametrize("value", ["mirror:git/out/secret.md", "mirror:git/out/absent.md"])
    def test_directory_symlink_that_leaves_the_root_is_an_escape(
        self, tmp_path: Path, mirror: Path, value: str
    ) -> None:
        (mirror / "out").symlink_to(tmp_path / "outside", target_is_directory=True)
        roots = build_mirror_roots({"git": str(mirror)})

        with pytest.raises(MirrorCitationError, match=re.escape(f"{value} escapes mirror root 'git'")):
            roots.resolve(parse_citation(value))

    @pytest.mark.parametrize(
        "rel", ["../outside/secret.md", "articles/../../outside/secret.md", "../mirror-sibling/x.md", "ABSOLUTE"]
    )
    def test_dotdot_or_absolute_relative_path_is_an_escape(self, tmp_path: Path, mirror: Path, rel: str) -> None:
        if rel == "ABSOLUTE":
            rel = (tmp_path / "outside" / "secret.md").as_posix()
        citation = MirrorCitation("git", PurePosixPath(rel))
        roots = build_mirror_roots({"git": str(mirror)})

        with pytest.raises(MirrorCitationError, match=re.escape(f"{citation} escapes mirror root 'git'")):
            roots.resolve(citation)

    @pytest.mark.parametrize("error", [OSError(62, "Too many levels of symbolic links"), RuntimeError("Symlink loop")])
    def test_unresolvable_candidate_counts_as_an_escape(
        self, monkeypatch: pytest.MonkeyPatch, mirror: Path, error: Exception
    ) -> None:
        original = Path.resolve

        def resolve(self: Path, strict: bool = False) -> Path:
            if self.name == "trap.md":
                raise error
            return original(self, strict=strict)

        monkeypatch.setattr(Path, "resolve", resolve)
        roots = build_mirror_roots({"git": str(mirror)})

        with pytest.raises(
            MirrorCitationError, match=re.escape("mirror:git/articles/trap.md escapes mirror root 'git'")
        ):
            roots.resolve(parse_citation("mirror:git/articles/trap.md"))
        assert roots.resolve(parse_citation("mirror:git/articles/a.md")).status is MirrorStatus.FOUND


class TestWriteTarget:
    @pytest.mark.parametrize(
        "rel",
        [
            "articles/2026/20261100/Title.md",
            "articles/readwise/a.md",
            "readwise-old/a.md",
            "pocketbook/a.md",
            "Clipping/a.md",
            "READWISE-archive/a.md",
        ],
    )
    def test_returns_the_path_under_the_named_root(self, tmp_path: Path, mirror: Path, rel: str) -> None:
        other = tmp_path / "other"
        other.mkdir()
        roots = build_mirror_roots({"git": str(mirror), "other": str(other)})

        assert roots.write_target("git", PurePosixPath(rel)) == mirror / rel
        assert roots.write_target("other", PurePosixPath(rel)) == other / rel

    @pytest.mark.parametrize("folder", ["clippings", "pocket", "readwise", "readwise-unofficial"])
    def test_refuses_an_exporter_owned_folder(self, mirror: Path, folder: str) -> None:
        roots = build_mirror_roots({"git": str(mirror)})
        message = re.escape(f"{folder}/2026/a.md is in exporter-owned folder {folder!r}; bim never writes there")

        with pytest.raises(MirrorRootError, match=message):
            roots.write_target("git", PurePosixPath(folder) / "2026" / "a.md")

    @pytest.mark.parametrize("rel", ["inbox/a.md", "articles/rw/a.md", "articles/rw/2026/a.md"])
    def test_refuses_a_symlink_into_an_exporter_folder(self, mirror: Path, rel: str) -> None:
        (mirror / "readwise").mkdir()
        (mirror / "inbox").symlink_to(mirror / "readwise", target_is_directory=True)
        (mirror / "articles" / "rw").symlink_to(mirror / "readwise", target_is_directory=True)
        roots = build_mirror_roots({"git": str(mirror)})
        message = re.escape(f"{rel} is in exporter-owned folder 'readwise'; bim never writes there")

        with pytest.raises(MirrorRootError, match=message):
            roots.write_target("git", PurePosixPath(rel))

    @pytest.mark.parametrize("folder", ["Readwise", "POCKET", "Readwise-Unofficial"])
    def test_refuses_an_exporter_folder_in_another_case(self, mirror: Path, folder: str) -> None:
        roots = build_mirror_roots({"git": str(mirror)})
        part = f"({re.escape(repr(folder))}|{re.escape(repr(folder.casefold()))})"
        message = f"{re.escape(folder)}/a\\.md is in exporter-owned folder {part}; bim never writes there"

        with pytest.raises(MirrorRootError, match=message):
            roots.write_target("git", PurePosixPath(folder) / "a.md")

    @pytest.mark.parametrize("rel", ["/etc/a.md", "../a.md", "articles/../../a.md", "..", "articles/../a.md", "a/.."])
    def test_refuses_an_absolute_or_dotdot_path(self, mirror: Path, rel: str) -> None:
        roots = build_mirror_roots({"git": str(mirror)})
        message = re.escape(f"{PurePosixPath(rel).as_posix()!r} must be a relative path without '..'")

        with pytest.raises(MirrorRootError, match=message):
            roots.write_target("git", PurePosixPath(rel))

    @pytest.mark.parametrize("rel", ["out/a.md", "sib/a.md", "articles/out/a.md", "articles/out/2026/a.md"])
    def test_refuses_a_symlink_that_leaves_the_root(self, tmp_path: Path, mirror: Path, rel: str) -> None:
        (mirror / "out").symlink_to(tmp_path / "outside", target_is_directory=True)
        (mirror / "sib").symlink_to(tmp_path / "mirror-sibling", target_is_directory=True)
        (mirror / "articles" / "out").symlink_to(tmp_path / "outside", target_is_directory=True)
        roots = build_mirror_roots({"git": str(mirror)})

        with pytest.raises(MirrorRootError, match=re.escape(f"{rel} escapes mirror root 'git'")):
            roots.write_target("git", PurePosixPath(rel))

    def test_accepts_a_symlink_that_stays_inside_the_root(self, mirror: Path) -> None:
        (mirror / "alias").symlink_to(mirror / "articles", target_is_directory=True)
        roots = build_mirror_roots({"git": str(mirror)})

        assert roots.write_target("git", PurePosixPath("alias/new.md")) == mirror / "alias" / "new.md"

    @pytest.mark.parametrize("name", ["scans", "old", "nope"])
    def test_refuses_a_root_not_on_this_host(self, tmp_path: Path, mirror: Path, name: str) -> None:
        roots = build_mirror_roots({"git": str(mirror), "scans": None, "old": str(tmp_path / "gone")})

        with pytest.raises(MirrorRootError, match=_not_on_host_message(name)):
            roots.write_target(name, PurePosixPath("articles/a.md"))

    @pytest.mark.parametrize("rel", ["", "."])
    def test_refuses_an_empty_path_that_names_the_root_itself(self, mirror: Path, rel: str) -> None:
        roots = build_mirror_roots({"git": str(mirror)})

        with pytest.raises(MirrorRootError, match="must be a relative path without '..'"):
            roots.write_target("git", PurePosixPath(rel))


class TestUnknownUserHome:
    def test_rejects_an_unknown_user_home_as_a_config_error(self) -> None:
        value = "~nosuchuser-bim-test/mirror"

        with pytest.raises(ValueError, match=re.escape(f"must be an absolute path or start with ~: {value!r}")):
            check_root_path("git", value)

    def test_reads_an_unknown_user_home_as_not_on_this_host(self, mirror: Path) -> None:
        roots = build_mirror_roots({"git": str(mirror), "far": "~nosuchuser-bim-test/mirror"})

        assert roots.root_path("far") is None
        assert roots.root_path("git") == mirror


class TestMirrorSettingsLoad:
    def test_machine_file_overrides_one_root_and_keeps_the_others(self, home: Path, tmp_path: Path) -> None:
        shared = {"mirror_articles_root": "git", "mirrors": {"git": None, "scans": "/x"}}
        _write_yaml(home / ".config" / "buvis" / "buvis-bim.yaml", shared)
        machine = Path(LOCAL_CONFIG_HINT).expanduser()
        _write_yaml(machine, {"mirrors": {"git": str(tmp_path / "mirror"), "photos": "~/Photos"}})

        settings = ConfigResolver().resolve(BimSettings)

        assert machine == home / ".local" / ".config" / "buvis" / "buvis-bim.yaml"
        assert settings.mirrors == {"git": str(tmp_path / "mirror"), "scans": "/x", "photos": "~/Photos"}
        assert settings.mirror_articles_root == "git"

    def test_shared_file_alone_declares_roots_without_paths(self, home: Path) -> None:
        shared = {"mirror_articles_root": "scans", "mirrors": {"git": None}}
        _write_yaml(home / ".config" / "buvis" / "buvis-bim.yaml", shared)

        settings = ConfigResolver().resolve(BimSettings)

        assert settings.mirrors == {"git": None}
        assert settings.mirror_articles_root == "scans"
        assert build_mirror_roots(settings.mirrors).root_path("git") is None

    def test_no_config_has_no_roots_and_the_git_articles_root(self) -> None:
        settings = ConfigResolver().resolve(BimSettings)

        assert (settings.mirrors, settings.mirror_articles_root) == ({}, "git")

    def test_environment_overrides_one_mirror_root_and_keeps_the_others(
        self, home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_yaml(home / ".config" / "buvis" / "buvis-bim.yaml", {"mirrors": {"git": None, "scans": "/x"}})
        _write_yaml(Path(LOCAL_CONFIG_HINT).expanduser(), {"mirrors": {"git": "/machine/mirror"}})
        monkeypatch.setenv("BUVIS_BIM_MIRRORS__GIT", str(tmp_path / "env-mirror"))

        settings = ConfigResolver().resolve(BimSettings)

        assert settings.mirrors == {"git": str(tmp_path / "env-mirror"), "scans": "/x"}

    def test_loaded_roots_drive_the_resolver(self, home: Path) -> None:
        (home / "mirror" / "articles").mkdir(parents=True)
        (home / "mirror" / "articles" / "a.md").write_text("article", encoding="utf-8")
        _write_yaml(home / ".config" / "buvis" / "buvis-bim.yaml", {"mirrors": {"git": None, "scans": None}})
        _write_yaml(Path(LOCAL_CONFIG_HINT).expanduser(), {"mirrors": {"git": "~/mirror"}})

        roots = build_mirror_roots(ConfigResolver().resolve(BimSettings).mirrors)

        assert roots.names() == ("git", "scans")
        assert roots.resolve(parse_citation("mirror:git/articles/a.md")).path == home / "mirror" / "articles" / "a.md"
        assert roots.resolve(parse_citation("mirror:scans/a.pdf")).status is MirrorStatus.NOT_ON_HOST

    @pytest.mark.parametrize(
        ("mirrors", "message"),
        [
            ({"git": "/srv/git", "-bad": "/x"}, _name_message("-bad")),
            (
                {"git": "/srv/git", "scans": "Scans"},
                re.escape("mirrors.scans must be an absolute path or start with ~"),
            ),
            ({"git": ""}, re.escape("mirrors.git must be a path or null")),
        ],
    )
    def test_bad_root_fails_load(self, home: Path, mirrors: dict[str, str], message: str) -> None:
        _write_yaml(Path(LOCAL_CONFIG_HINT).expanduser(), {"mirrors": mirrors})

        with pytest.raises(ConfigurationError, match=message):
            ConfigResolver().resolve(BimSettings)
