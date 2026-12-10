from __future__ import annotations

import pytest
from bim.shared.edit_helpers import build_edit_changes, check_backmatter, split_pairs


class TestSplitPairs:
    def test_splits_each_item_into_key_and_value(self) -> None:
        assert split_pairs(("web=https://x", "teams=https://y"), "--answer") == {
            "web": "https://x",
            "teams": "https://y",
        }

    def test_returns_empty_dict_for_no_items(self) -> None:
        assert split_pairs((), "--answer") == {}

    def test_splits_at_first_equals_only(self) -> None:
        assert split_pairs(("web=https://x?a=b",), "--answer") == {"web": "https://x?a=b"}

    def test_keeps_empty_value_after_equals(self) -> None:
        assert split_pairs(("web=",), "--answer") == {"web": ""}

    def test_strips_key_but_keeps_value_verbatim(self) -> None:
        assert split_pairs(("  web  =  v  ",), "--answer") == {"web": "  v  "}

    def test_later_duplicate_key_replaces_earlier_value(self) -> None:
        assert split_pairs(("web=one", "teams=t", "web=two"), "--answer") == {
            "web": "two",
            "teams": "t",
        }

    def test_rejects_item_without_equals(self) -> None:
        with pytest.raises(ValueError) as exc:
            split_pairs(("web",), "--answer")
        assert str(exc.value) == "invalid --answer 'web': use key=value"

    def test_rejects_item_without_equals_after_valid_items(self) -> None:
        with pytest.raises(ValueError) as exc:
            split_pairs(("a=1", "webx"), "--set")
        assert str(exc.value) == "invalid --set 'webx': use key=value"

    @pytest.mark.parametrize("item", ["=x", "  =x"])
    def test_rejects_empty_or_blank_key(self, item: str) -> None:
        with pytest.raises(ValueError) as exc:
            split_pairs((item,), "--link")
        assert str(exc.value) == f"invalid --link '{item}': use key=value"


class TestCheckBackmatter:
    def test_returns_empty_dict_for_empty_input(self) -> None:
        assert check_backmatter({}) == {}

    @pytest.mark.parametrize("key", ["web", "teams", "article", "source-2", "9", "a-"])
    def test_accepts_valid_keys(self, key: str) -> None:
        assert check_backmatter({key: "v"}) == {key: "v"}

    @pytest.mark.parametrize("key", ["Web Link", "Web", "my_key", "-web", "", "web link", "web\n", "wéb"])
    def test_rejects_invalid_keys(self, key: str) -> None:
        with pytest.raises(ValueError) as exc:
            check_backmatter({key: "v"})
        assert str(exc.value) == f"invalid backmatter key '{key}': use lowercase letters, digits and '-'"

    def test_returns_new_dict_with_stripped_values(self) -> None:
        entries = {"web": "  https://x  ", "teams": "\thttps://y\t"}
        result = check_backmatter(entries)
        assert result == {"web": "https://x", "teams": "https://y"}
        assert result is not entries
        assert entries == {"web": "  https://x  ", "teams": "\thttps://y\t"}

    @pytest.mark.parametrize("value", [" ", "", "\n", "a\nb", "a\rb"])
    def test_rejects_empty_or_multiline_value(self, value: str) -> None:
        with pytest.raises(ValueError) as exc:
            check_backmatter({"web": value})
        assert str(exc.value) == "backmatter 'web' needs a value on one line"

    def test_names_the_offending_key_in_value_error(self) -> None:
        with pytest.raises(ValueError) as exc:
            check_backmatter({"web": "ok", "teams": "a\nb"})
        assert str(exc.value) == "backmatter 'teams' needs a value on one line"

    def test_allows_trailing_newline_stripped_away(self) -> None:
        assert check_backmatter({"web": "x\n"}) == {"web": "x"}


class TestBuildEditChanges:
    def test_returns_empty_dict_for_no_input(self) -> None:
        assert build_edit_changes({}, ()) == {}

    def test_maps_kwargs_to_note_fields(self) -> None:
        kwargs = {"title": "T", "zettel_type": "project", "processed": True, "publish": False}
        assert build_edit_changes(kwargs, ()) == {
            "title": "T",
            "type": "project",
            "processed": True,
            "publish": False,
        }

    def test_skips_none_values(self) -> None:
        kwargs = {"title": None, "zettel_type": "note", "processed": None, "publish": None}
        assert build_edit_changes(kwargs, ()) == {"type": "note"}

    def test_splits_tags_into_stripped_non_empty_list(self) -> None:
        assert build_edit_changes({"tags": " a, b ,,c "}, ()) == {"tags": ["a", "b", "c"]}

    def test_adds_extra_sets_with_stripped_key_and_verbatim_value(self) -> None:
        result = build_edit_changes({"title": "T"}, (" custom =x=y", "other= v "))
        assert result == {"title": "T", "custom": "x=y", "other": " v "}

    def test_rejects_set_value_without_equals(self) -> None:
        with pytest.raises(ValueError) as exc:
            build_edit_changes({}, ("custom",))
        assert str(exc.value) == "invalid --set 'custom': use key=value"

    def test_rejects_set_value_without_equals_among_valid_ones(self) -> None:
        with pytest.raises(ValueError) as exc:
            build_edit_changes({"title": "T"}, ("a=1", "other"))
        assert str(exc.value) == "invalid --set 'other': use key=value"
