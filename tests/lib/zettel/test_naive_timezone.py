import re
import sys
import types
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import buvis.pybase.zettel as zettel_package
import pytest
from buvis.pybase.zettel import naive_timezone
from buvis.pybase.zettel.naive_timezone import (
    DEFAULT_NAIVE_TIMEZONE,
    get_naive_timezone,
    localize,
    set_naive_timezone,
    to_naive_timezone,
)

CORE_MODULE = "buvis.pybase.zettel._core"
UTC = timezone.utc


def _patch_core_setter(monkeypatch: pytest.MonkeyPatch, setter: Callable[[str], None] | None) -> None:
    monkeypatch.setattr(naive_timezone, "_load_core_setter", lambda: setter)


def _recording_core(rejected: set[str]) -> tuple[Callable[[str], None], list[tuple[str, str]]]:
    """Fake core setter: records (name, Python zone at call time); raises for rejected names."""
    calls: list[tuple[str, str]] = []

    def setter(name: str) -> None:
        calls.append((name, get_naive_timezone().key))
        if name in rejected:
            raise ValueError(f"unknown timezone: {name}")

    return setter, calls


def test_default_zone_is_prague() -> None:
    assert DEFAULT_NAIVE_TIMEZONE == "Europe/Prague"
    zone = get_naive_timezone()
    assert isinstance(zone, ZoneInfo)
    assert zone.key == "Europe/Prague"


def test_package_reexports_set_naive_timezone() -> None:
    from buvis.pybase.zettel import set_naive_timezone as exported

    assert exported is naive_timezone.set_naive_timezone
    assert "set_naive_timezone" in zettel_package.__all__


@pytest.mark.parametrize("zone_name", ["America/Chicago", "Asia/Kolkata"])
def test_naive_timezone_without_core(monkeypatch: pytest.MonkeyPatch, zone_name: str) -> None:
    _patch_core_setter(monkeypatch, None)

    set_naive_timezone(zone_name)

    assert get_naive_timezone().key == zone_name
    assert get_naive_timezone() == ZoneInfo(zone_name)


def test_missing_core_module_makes_setter_python_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(zettel_package, "_core", raising=False)
    monkeypatch.setitem(sys.modules, CORE_MODULE, None)

    assert naive_timezone._load_core_setter() is None
    set_naive_timezone("America/Chicago")

    assert get_naive_timezone().key == "America/Chicago"


def test_naive_timezone_rejected_update_preserves_zone(monkeypatch: pytest.MonkeyPatch) -> None:
    core_setter, calls = _recording_core(rejected={"Asia/Tokyo"})
    _patch_core_setter(monkeypatch, core_setter)
    set_naive_timezone("America/Chicago")
    assert get_naive_timezone().key == "America/Chicago"

    # (a) Python validation rejects before the core sees the name.
    with pytest.raises(ValueError, match=r"^unknown timezone: Mars/Base$"):
        set_naive_timezone("Mars/Base")
    assert get_naive_timezone().key == "America/Chicago"

    # (b) The core rejects a zone Python accepts.
    with pytest.raises(ValueError, match=r"^unknown timezone: Asia/Tokyo$"):
        set_naive_timezone("Asia/Tokyo")
    assert get_naive_timezone().key == "America/Chicago"
    assert localize(datetime(2026, 11, 17, 8, 37, 39)).astimezone(UTC) == datetime(2026, 11, 17, 14, 37, 39, tzinfo=UTC)

    # (c) The core gets the exact name, before Python publishes the new zone.
    set_naive_timezone("Asia/Kolkata")
    assert get_naive_timezone().key == "Asia/Kolkata"
    assert calls == [
        ("America/Chicago", "Europe/Prague"),
        ("Asia/Tokyo", "America/Chicago"),
        ("Asia/Kolkata", "America/Chicago"),
    ]


@pytest.mark.parametrize("bad_name", ["Mars/Base", "", "Europe", "Europe/Pragu"])
def test_unknown_zone_names_raise_value_error_and_keep_zone(monkeypatch: pytest.MonkeyPatch, bad_name: str) -> None:
    core_setter, calls = _recording_core(rejected=set())
    _patch_core_setter(monkeypatch, core_setter)
    set_naive_timezone("Asia/Kolkata")

    with pytest.raises(ValueError, match=f"^{re.escape(f'unknown timezone: {bad_name}')}$"):
        set_naive_timezone(bad_name)

    assert get_naive_timezone().key == "Asia/Kolkata"
    assert [name for name, _ in calls] == ["Asia/Kolkata"]


def test_real_core_accepts_valid_zone_and_python_rejects_unknown() -> None:
    pytest.importorskip(CORE_MODULE)

    set_naive_timezone("America/Chicago")
    assert get_naive_timezone().key == "America/Chicago"

    with pytest.raises(ValueError, match=r"^unknown timezone: Mars/Base$"):
        set_naive_timezone("Mars/Base")
    assert get_naive_timezone().key == "America/Chicago"


def test_stale_core_without_setter_raises_runtime_error(monkeypatch: pytest.MonkeyPatch) -> None:
    stale_core = types.ModuleType(CORE_MODULE)
    monkeypatch.setitem(sys.modules, CORE_MODULE, stale_core)
    monkeypatch.setattr(zettel_package, "_core", stale_core, raising=False)

    with pytest.raises(RuntimeError, match=r"(?i)rebuild"):
        set_naive_timezone("Asia/Tokyo")

    assert get_naive_timezone().key == "Europe/Prague"


def test_localize_reads_naive_value_in_default_zone() -> None:
    result = localize(datetime(2026, 11, 17, 8, 37, 39))

    assert result.tzinfo.key == "Europe/Prague"
    assert result.replace(tzinfo=None) == datetime(2026, 11, 17, 8, 37, 39)
    assert result.astimezone(UTC) == datetime(2026, 11, 17, 7, 37, 39, tzinfo=UTC)


def test_localize_follows_active_zone() -> None:
    set_naive_timezone("America/Chicago")

    result = localize(datetime(2026, 11, 17, 8, 37, 39))

    assert result.tzinfo.key == "America/Chicago"
    assert result.astimezone(UTC) == datetime(2026, 11, 17, 14, 37, 39, tzinfo=UTC)


@pytest.mark.parametrize(
    "aware",
    [
        datetime(2026, 11, 17, 8, 37, 39, tzinfo=timezone(timedelta(hours=-6))),
        datetime(2026, 10, 25, 2, 30, fold=1, tzinfo=ZoneInfo("Europe/Prague")),
    ],
    ids=["fixed-offset", "zoneinfo-second-fold"],
)
def test_localize_returns_aware_value_unchanged(aware: datetime) -> None:
    result = localize(aware)

    assert result == aware
    assert result.tzinfo is aware.tzinfo
    assert result.fold == aware.fold
    assert result.utcoffset() == aware.utcoffset()


@pytest.mark.parametrize(
    ("naive", "expected_utc"),
    [
        (datetime(2026, 10, 25, 2, 30), datetime(2026, 10, 25, 0, 30, tzinfo=UTC)),
        (datetime(2026, 10, 25, 2, 30, fold=1), datetime(2026, 10, 25, 0, 30, tzinfo=UTC)),
        (datetime(2026, 3, 29, 2, 30), datetime(2026, 3, 29, 1, 30, tzinfo=UTC)),
    ],
    ids=["overlap-first-fold", "overlap-input-fold-ignored", "gap"],
)
def test_localize_resolves_dst_edges_with_first_fold(naive: datetime, expected_utc: datetime) -> None:
    result = localize(naive)

    assert result.fold == 0
    assert result.astimezone(UTC) == expected_utc


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (datetime(2026, 11, 30, 23, 0, tzinfo=UTC), "2026-12-01T00:00:00+01:00"),
        (datetime(2026, 7, 1, 12, 0, tzinfo=timezone(timedelta(hours=9))), "2026-07-01T05:00:00+02:00"),
        (datetime(2026, 3, 29, 2, 30), "2026-03-29T03:30:00+02:00"),
    ],
    ids=["utc-crosses-month", "foreign-offset", "naive-gap-projects-through-utc"],
)
def test_to_naive_timezone_shows_same_instant_in_default_zone(value: datetime, expected: str) -> None:
    result = to_naive_timezone(value)

    assert result.isoformat() == expected
    assert result.tzinfo.key == "Europe/Prague"


def test_to_naive_timezone_follows_active_zone() -> None:
    set_naive_timezone("America/Chicago")

    aware_result = to_naive_timezone(datetime(2026, 11, 30, 23, 0, tzinfo=UTC))
    naive_result = to_naive_timezone(datetime(2026, 11, 17, 8, 37, 39))

    assert aware_result.isoformat() == "2026-11-30T17:00:00-06:00"
    assert naive_result.isoformat() == "2026-11-17T08:37:39-06:00"
    assert aware_result.tzinfo.key == "America/Chicago"
