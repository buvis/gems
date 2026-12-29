from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest
from waypoint.domain.inbox import NO_PROJECT, InboxItem, ProjectRef, group_inbox, project_id

ALPHA = ProjectRef(id="aaaa", repository="alpha-main", branch="master", name="alpha")
BETA = ProjectRef(id="bbbb", repository="beta-main", branch="feature/one", name="beta")
GAMMA = ProjectRef(id="cccc", repository=None, branch=None, name="gamma")
# Its id starts with the id of the group without a project.
NONE_LIKE = ProjectRef(id="none-a", repository="none-main", branch=None, name="none")
PROJECTS = {project.id: project for project in (NO_PROJECT, NONE_LIKE, GAMMA, BETA, ALPHA)}


def item(name, created, project):
    return InboxItem(
        id=f"decision:{name}",
        kind="decision",
        title=f"Title {name}",
        created=created,
        project=project.id,
        details={"id": name, "revision": 1},
    )


def names_by_project(groups):
    return [(project.id, [entry.details["id"] for entry in entries]) for project, entries in groups]


class TestGroupInbox:
    @pytest.mark.parametrize(
        ("first", "second", "third"), [(GAMMA, ALPHA, BETA), (BETA, GAMMA, ALPHA)], ids=["gamma first", "beta first"]
    )
    def test_groups_follow_oldest_decision(self, first, second, third):
        # The order of the store, of the newest decisions and of the ids each give another result.
        items = [
            item("third-new", 40, third),
            item("first-new", 90, first),
            item("second", 20, second),
            item("third-old", 30, third),
            item("first-old", 10, first),
        ]

        assert names_by_project(group_inbox(items, PROJECTS)) == [
            (first.id, ["first-old", "first-new"]),
            (second.id, ["second"]),
            (third.id, ["third-old", "third-new"]),
        ]

    @pytest.mark.parametrize("project", [ALPHA, NO_PROJECT], ids=["project", "no project"])
    def test_items_are_oldest_first(self, project):
        at_zero = item("z", 0, project)
        at_nine = item("m", 9, project)
        at_ten = item("k", 10, project)
        newest = item("a", 1700000000001, project)
        items = [at_ten, newest, at_zero, at_nine]

        assert group_inbox(items, PROJECTS) == [(project, [at_zero, at_nine, at_ten, newest])]
        assert items == [at_ten, newest, at_zero, at_nine]

    def test_time_zero_makes_the_first_group(self):
        items = [item("a", 5, ALPHA), item("b", 10, BETA), item("zero", 0, BETA)]

        assert names_by_project(group_inbox(items, PROJECTS)) == [("bbbb", ["zero", "b"]), ("aaaa", ["a"])]

    def test_keeps_every_group_and_every_item(self):
        items = [
            item("b4", 70, BETA),
            item("n2", 45, NO_PROJECT),
            item("a1", 60, ALPHA),
            item("b1", 20, BETA),
            item("g1", 10, GAMMA),
            item("n1", 5, NO_PROJECT),
            item("b5", 80, BETA),
            item("l1", 30, NONE_LIKE),
            item("b3", 55, BETA),
            item("n4", 95, NO_PROJECT),
            item("b2", 25, BETA),
            item("n3", 50, NO_PROJECT),
        ]

        assert names_by_project(group_inbox(items, PROJECTS)) == [
            ("cccc", ["g1"]),
            ("bbbb", ["b1", "b2", "b3", "b4", "b5"]),
            ("none-a", ["l1"]),
            ("aaaa", ["a1"]),
            ("none", ["n1", "n2", "n3", "n4"]),
        ]

    def test_items_of_another_kind_are_grouped_with_the_decisions(self):
        old = item("old", 10, ALPHA)
        new = item("new", 30, ALPHA)
        between = InboxItem(
            id="sample:x", kind="sample", title="Sample x", created=20, project=ALPHA.id, details={"value": "x"}
        )
        alone = InboxItem(
            id="sample:y", kind="sample", title="Sample y", created=5, project=BETA.id, details={"value": "y"}
        )

        assert group_inbox([new, between, old, alone], PROJECTS) == [(BETA, [alone]), (ALPHA, [old, between, new])]

    def test_equal_times_keep_the_order_of_the_store(self):
        items = [
            item("z", 50, BETA),
            item("y", 50, ALPHA),
            item("a", 50, BETA),
            item("m", 50, ALPHA),
            item("n", 50, BETA),
        ]

        assert names_by_project(group_inbox(items, PROJECTS)) == [("bbbb", ["z", "a", "n"]), ("aaaa", ["y", "m"])]
        assert names_by_project(group_inbox(items[::-1], PROJECTS)) == [("bbbb", ["n", "a", "z"]), ("aaaa", ["m", "y"])]
        # Without its first item, the store starts with the other project.
        assert names_by_project(group_inbox(items[1:], PROJECTS)) == [("aaaa", ["y", "m"]), ("bbbb", ["a", "n"])]

    @pytest.mark.parametrize("created", [1, 25, 99], ids=["oldest", "between", "newest"])
    def test_decision_without_project_is_in_group_none_and_last(self, created):
        items = [item("loose", created, NO_PROJECT), item("b", 30, BETA), item("a", 20, ALPHA)]

        groups = group_inbox(items, PROJECTS)

        assert names_by_project(groups) == [("aaaa", ["a"]), ("bbbb", ["b"]), ("none", ["loose"])]
        assert groups[-1][0] == ProjectRef(id="none", repository=None, branch=None, name=None)

    def test_only_the_exact_id_none_moves_a_group_to_the_end(self):
        items = [item("loose", 1, NO_PROJECT), item("like", 2, NONE_LIKE), item("a", 3, ALPHA)]

        assert names_by_project(group_inbox(items, PROJECTS)) == [
            ("none-a", ["like"]),
            ("aaaa", ["a"]),
            ("none", ["loose"]),
        ]

    def test_gives_the_record_that_projects_holds(self):
        renamed = ProjectRef(id="aaaa", repository="other-main", branch="bugfix/two", name="other")
        entry = item("a", 1, ALPHA)

        for held in (ALPHA, renamed):
            [(project, entries)] = group_inbox([entry], {"aaaa": held})

            assert project is held
            assert entries == [entry]

    def test_makes_no_group_without_an_item(self):
        assert group_inbox([], PROJECTS) == []
        assert group_inbox([], {}) == []

    def test_reads_an_iterator_of_items(self):
        items = [item("b", 2, BETA), item("a", 1, ALPHA)]

        assert names_by_project(group_inbox(iter(items), PROJECTS)) == [("aaaa", ["a"]), ("bbbb", ["b"])]


class TestProjectId:
    # The first 16 digits of `printf %s PATH | shasum -a 256`.
    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            ("/work/project-a", "dd78e2bf4691a816"),
            ("/work/project-ab", "16fca779dd46dcd0"),
            ("/other/project-a", "e697b3e95760af8b"),
            ("project-a", "0e3ffbf31db2e5b4"),
            ("/work/Project-A", "b224a7d9afbbee38"),
            ("/work/project-\u00e9", "788b1997fd4fc98f"),
            # The byte 0xff, which is not UTF-8, as Python holds it in a path.
            ("/work/project-\udcff", "902c81a941778dd1"),
        ],
        ids=ascii,
    )
    def test_project_id_is_16_hex_of_sha256(self, path, expected):
        assert project_id(Path(path)) == expected


class TestProjectRef:
    @pytest.mark.parametrize(
        ("project", "expected"),
        [
            (ALPHA, [("id", "aaaa"), ("repository", "alpha-main"), ("branch", "master"), ("name", "alpha")]),
            (BETA, [("id", "bbbb"), ("repository", "beta-main"), ("branch", "feature/one"), ("name", "beta")]),
            (GAMMA, [("id", "cccc"), ("repository", None), ("branch", None), ("name", "gamma")]),
            (NONE_LIKE, [("id", "none-a"), ("repository", "none-main"), ("branch", None), ("name", "none")]),
            (NO_PROJECT, [("id", "none"), ("repository", None), ("branch", None), ("name", None)]),
        ],
        ids=["alpha", "beta", "only a name", "no branch", "no project"],
    )
    def test_to_dict_gives_the_four_keys_in_order(self, project, expected):
        assert list(project.to_dict().items()) == expected

    @pytest.mark.parametrize("field", ["id", "repository", "branch", "name"])
    def test_records_that_differ_in_one_field_are_not_equal(self, field):
        assert replace(ALPHA, **{field: "changed"}) != ALPHA
        assert replace(ALPHA, **{field: getattr(ALPHA, field)}) == ALPHA

    @pytest.mark.parametrize("field", ["id", "repository", "branch", "name"])
    def test_refuses_a_change_after_creation(self, field):
        with pytest.raises(FrozenInstanceError):
            setattr(ALPHA, field, "changed")


class TestInboxItem:
    @pytest.mark.parametrize(
        "fields",
        [
            ("decision:uuid-a", "decision", "First title", 1700000000001, "aaaa", {"id": "uuid-a", "revision": 1}),
            ("decision:uuid-b", "decision", "Second title", 0, "none", {"id": "uuid-b", "revision": 7}),
            # The key of the details is the kind, not a fixed word.
            ("sample:c", "sample", "Third title", 5, "bbbb", {"value": "c"}),
        ],
        ids=["decision", "decision without project", "another kind"],
    )
    def test_to_dict_gives_the_exact_dictionary_in_order(self, fields):
        name, kind, title, created, project, details = fields
        entry = InboxItem(id=name, kind=kind, title=title, created=created, project=project, details=details)

        assert list(entry.to_dict().items()) == [
            ("id", name),
            ("kind", kind),
            ("title", title),
            ("created", created),
            ("step", None),
            ("project", project),
            (kind, details),
        ]

    @pytest.mark.parametrize("field", ["id", "kind", "title", "created", "project", "details"])
    def test_refuses_a_change_after_creation(self, field):
        entry = item("a", 1, ALPHA)

        with pytest.raises(FrozenInstanceError):
            setattr(entry, field, "changed")
