import re
import sys
import types
from collections.abc import Callable
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import buvis.pybase.zettel as zettel_package
import pytest
from buvis.pybase.zettel import naive_timezone
from buvis.pybase.zettel.naive_timezone import (
    DEFAULT_NAIVE_TIMEZONE,
    CalendarDate,
    calendar_date,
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


def _assert_local_midnight(result: datetime, day: date, zone_name: str) -> None:
    """Check plain values only, so a CalendarDate that overrides comparison cannot fake a match."""
    assert type(result) is CalendarDate
    assert result.tzinfo is get_naive_timezone()
    assert isinstance(result.tzinfo, ZoneInfo)
    assert result.tzinfo.key == zone_name
    assert result.date() == day
    assert result.time() == time(0)
    assert result.fold == 0
    assert result.utcoffset() == ZoneInfo(zone_name).utcoffset(datetime(day.year, day.month, day.day))
    # No side effect: the call leaves the active zone as it was.
    assert get_naive_timezone().key == zone_name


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


def test_real_core_accepts_valid_zone_and_python_rejects_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    core = pytest.importorskip(CORE_MODULE)
    assert naive_timezone._load_core_setter() is core.set_naive_timezone

    real_setter = core.set_naive_timezone
    core_calls: list[str] = []

    def spy(name: str) -> None:
        core_calls.append(name)
        real_setter(name)

    monkeypatch.setattr(core, "set_naive_timezone", spy)

    set_naive_timezone("America/Chicago")
    assert get_naive_timezone().key == "America/Chicago"
    assert core_calls == ["America/Chicago"]

    with pytest.raises(ValueError, match=r"^unknown timezone: Mars/Base$"):
        set_naive_timezone("Mars/Base")
    assert get_naive_timezone().key == "America/Chicago"
    assert core_calls == ["America/Chicago"]


def test_repeated_set_of_current_zone_still_reaches_core(monkeypatch: pytest.MonkeyPatch) -> None:
    core_setter, calls = _recording_core(rejected=set())
    _patch_core_setter(monkeypatch, core_setter)

    set_naive_timezone("Europe/Prague")

    assert [name for name, _ in calls] == ["Europe/Prague"]
    assert get_naive_timezone().key == "Europe/Prague"


@pytest.mark.parametrize("zone_name", ["UTC", "Europe/London", "Australia/Lord_Howe"])
def test_any_valid_iana_zone_is_accepted(monkeypatch: pytest.MonkeyPatch, zone_name: str) -> None:
    core_setter, calls = _recording_core(rejected=set())
    _patch_core_setter(monkeypatch, core_setter)

    set_naive_timezone(zone_name)

    assert get_naive_timezone().key == zone_name
    assert [name for name, _ in calls] == [zone_name]


def test_stale_core_without_setter_raises_runtime_error(monkeypatch: pytest.MonkeyPatch) -> None:
    stale_core = types.ModuleType(CORE_MODULE)
    monkeypatch.setitem(sys.modules, CORE_MODULE, stale_core)
    monkeypatch.setattr(zettel_package, "_core", stale_core, raising=False)

    with pytest.raises(RuntimeError, match=r"(?i)rebuild"):
        set_naive_timezone("Asia/Tokyo")

    assert get_naive_timezone().key == "Europe/Prague"


def test_localize_reads_naive_value_in_default_zone() -> None:
    naive = datetime(2026, 11, 17, 8, 37, 39, 123456)

    result = localize(naive)

    assert result.tzinfo.key == "Europe/Prague"
    assert result.replace(tzinfo=None) == naive
    assert result.astimezone(UTC) == datetime(2026, 11, 17, 7, 37, 39, 123456, tzinfo=UTC)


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
        datetime(2026, 11, 17, 8, 37, 39, tzinfo=UTC),
    ],
    ids=["fixed-offset", "zoneinfo-second-fold", "utc"],
)
def test_localize_returns_aware_value_unchanged(aware: datetime) -> None:
    result = localize(aware)

    assert result == aware
    assert result.tzinfo is aware.tzinfo
    assert result.fold == aware.fold
    assert result.utcoffset() == aware.utcoffset()


@pytest.mark.parametrize(
    ("zone_name", "naive", "expected_utc"),
    [
        ("Europe/Prague", datetime(2026, 10, 25, 2, 30), datetime(2026, 10, 25, 0, 30, tzinfo=UTC)),
        ("Europe/Prague", datetime(2026, 10, 25, 2, 30, fold=1), datetime(2026, 10, 25, 0, 30, tzinfo=UTC)),
        ("Europe/Prague", datetime(2026, 3, 29, 2, 30), datetime(2026, 3, 29, 1, 30, tzinfo=UTC)),
        ("America/Chicago", datetime(2026, 11, 1, 1, 30), datetime(2026, 11, 1, 6, 30, tzinfo=UTC)),
        ("America/Chicago", datetime(2026, 11, 1, 1, 30, fold=1), datetime(2026, 11, 1, 6, 30, tzinfo=UTC)),
        ("America/Chicago", datetime(2026, 3, 8, 2, 30), datetime(2026, 3, 8, 8, 30, tzinfo=UTC)),
    ],
    ids=[
        "prague-overlap-first-fold",
        "prague-overlap-input-fold-ignored",
        "prague-gap",
        "chicago-overlap-first-fold",
        "chicago-overlap-input-fold-ignored",
        "chicago-gap",
    ],
)
def test_localize_resolves_dst_edges_with_first_fold(zone_name: str, naive: datetime, expected_utc: datetime) -> None:
    set_naive_timezone(zone_name)

    result = localize(naive)

    assert result.tzinfo.key == zone_name
    assert result.fold == 0
    assert result.astimezone(UTC) == expected_utc


@pytest.mark.parametrize(
    ("value", "expected", "expected_utc"),
    [
        (
            datetime(2026, 11, 30, 23, 0, tzinfo=UTC),
            "2026-12-01T00:00:00+01:00",
            datetime(2026, 11, 30, 23, 0, tzinfo=UTC),
        ),
        (
            datetime(2026, 7, 1, 12, 0, tzinfo=timezone(timedelta(hours=9))),
            "2026-07-01T05:00:00+02:00",
            datetime(2026, 7, 1, 3, 0, tzinfo=UTC),
        ),
        (
            datetime(2026, 11, 30, 23, 0, 17, 250000, tzinfo=UTC),
            "2026-12-01T00:00:17.250000+01:00",
            datetime(2026, 11, 30, 23, 0, 17, 250000, tzinfo=UTC),
        ),
        (
            datetime(2026, 3, 29, 2, 30),
            "2026-03-29T03:30:00+02:00",
            datetime(2026, 3, 29, 1, 30, tzinfo=UTC),
        ),
    ],
    ids=["utc-crosses-month", "foreign-offset", "utc-seconds-and-microseconds", "naive-gap-projects-through-utc"],
)
def test_to_naive_timezone_shows_same_instant_in_default_zone(
    value: datetime, expected: str, expected_utc: datetime
) -> None:
    result = to_naive_timezone(value)

    assert result.isoformat() == expected
    assert result.tzinfo.key == "Europe/Prague"
    assert result.astimezone(UTC) == expected_utc


def test_to_naive_timezone_follows_active_zone() -> None:
    set_naive_timezone("America/Chicago")

    aware_result = to_naive_timezone(datetime(2026, 11, 30, 23, 0, tzinfo=UTC))
    naive_result = to_naive_timezone(datetime(2026, 11, 17, 8, 37, 39))

    assert aware_result.isoformat() == "2026-11-30T17:00:00-06:00"
    assert naive_result.isoformat() == "2026-11-17T08:37:39-06:00"
    assert aware_result.tzinfo.key == "America/Chicago"


@pytest.mark.parametrize(
    "value",
    [datetime(2026, 12, 1), datetime(2026, 11, 30, 23, 0, tzinfo=UTC)],
    ids=["naive-midnight", "aware-local-midnight"],
)
def test_to_naive_timezone_does_not_mark_plain_datetime_as_date_only(value: datetime) -> None:
    result = to_naive_timezone(value)

    assert type(result) is datetime
    assert result.isoformat() == "2026-12-01T00:00:00+01:00"


def test_calendar_date_is_local_midnight_in_active_zone() -> None:
    assert issubclass(CalendarDate, datetime)
    assert CalendarDate is not datetime
    # A marker only: comparison, hashing and readers are datetime's own.
    for name in ("__eq__", "__ne__", "__lt__", "__hash__", "date", "time", "utcoffset", "isoformat", "timestamp"):
        assert getattr(CalendarDate, name) is getattr(datetime, name), name
    assert {"CalendarDate", "calendar_date"} <= set(naive_timezone.__all__)
    # A plain localized datetime is not marked as date-only.
    assert not isinstance(localize(datetime(2026, 12, 1)), CalendarDate)

    winter = calendar_date(date(2026, 12, 1))
    _assert_local_midnight(winter, date(2026, 12, 1), "Europe/Prague")
    assert winter.isoformat() == "2026-12-01T00:00:00+01:00"
    assert winter.timestamp() == datetime(2026, 11, 30, 23, 0, tzinfo=UTC).timestamp()
    # The tzinfo is the real zone, not a fixed offset: half a year later the offset follows DST.
    assert (winter + timedelta(days=182)).utcoffset() == timedelta(hours=2)

    summer = calendar_date(date(2026, 7, 1))
    _assert_local_midnight(summer, date(2026, 7, 1), "Europe/Prague")
    assert summer.isoformat() == "2026-07-01T00:00:00+02:00"
    assert summer.timestamp() == datetime(2026, 6, 30, 22, 0, tzinfo=UTC).timestamp()

    set_naive_timezone("America/Chicago")
    chicago = calendar_date(date(2026, 12, 1))
    _assert_local_midnight(chicago, date(2026, 12, 1), "America/Chicago")
    assert chicago.isoformat() == "2026-12-01T00:00:00-06:00"
    assert chicago.timestamp() == datetime(2026, 12, 1, 6, 0, tzinfo=UTC).timestamp()

    # Havana falls back 01:00 -> 00:00 on 2026-11-01, so midnight is ambiguous: fold 0 is the -04:00 reading.
    set_naive_timezone("America/Havana")
    ambiguous = calendar_date(date(2026, 11, 1))
    _assert_local_midnight(ambiguous, date(2026, 11, 1), "America/Havana")
    assert ambiguous.isoformat() == "2026-11-01T00:00:00-04:00"
    assert ambiguous.timestamp() == datetime(2026, 11, 1, 4, 0, tzinfo=UTC).timestamp()


@pytest.mark.parametrize(
    "zone_name",
    ["Europe/Prague", "America/Chicago", "Asia/Kolkata", "Australia/Lord_Howe", "America/Havana", "America/Santiago"],
)
def test_calendar_date_is_local_midnight_for_every_day_of_the_year(zone_name: str) -> None:
    set_naive_timezone(zone_name)
    first = date(2026, 1, 1)

    for offset in range(366):
        day = first + timedelta(days=offset)
        _assert_local_midnight(calendar_date(day), day, zone_name)


def test_calendar_date_keeps_midnight_that_does_not_exist() -> None:
    set_naive_timezone("America/Havana")
    havana = get_naive_timezone()
    # Precondition: Havana skips 00:00 on 2026-03-08 (clocks jump 00:00 -> 01:00).
    assert datetime(2026, 3, 8, tzinfo=havana).astimezone(UTC).astimezone(havana).hour == 1

    result = calendar_date(date(2026, 3, 8))

    _assert_local_midnight(result, date(2026, 3, 8), "America/Havana")
    assert (result.year, result.month, result.day, result.hour, result.minute) == (2026, 3, 8, 0, 0)
    assert result.isoformat() == "2026-03-08T00:00:00-05:00"


def test_calendar_date_drops_time_of_day_from_datetime_argument() -> None:
    result = calendar_date(datetime(2026, 12, 1, 15, 30))

    _assert_local_midnight(result, date(2026, 12, 1), "Europe/Prague")
    assert result.isoformat() == "2026-12-01T00:00:00+01:00"


@pytest.mark.parametrize(
    ("zone_name", "value", "inside", "inside_local"),
    [
        (
            "Europe/Prague",
            datetime(9999, 12, 31, 23, 59, 59, tzinfo=UTC),
            datetime(9999, 12, 31, 22, 59, 59, 123456, tzinfo=UTC),
            "9999-12-31T23:59:59.123456+01:00",
        ),
        (
            "America/Chicago",
            datetime(1, 1, 1, tzinfo=UTC),
            datetime(1, 1, 1, 6, 0, 0, 123456, tzinfo=UTC),
            "0001-01-01T00:09:24.123456-05:50:36",
        ),
        (
            "Europe/Prague",
            datetime(9999, 12, 31, 23, 30, tzinfo=UTC),
            datetime(9999, 12, 31, 22, 30, tzinfo=UTC),
            "9999-12-31T23:30:00+01:00",
        ),
        # Naive input is read in the active zone; Prague LMT (+00:57:44) pushes the UTC step below year 1.
        (
            "Europe/Prague",
            datetime(1, 1, 1),
            datetime(1, 1, 1, tzinfo=UTC),
            "0001-01-01T00:57:44+00:57:44",
        ),
        (
            "Europe/Prague",
            datetime(1, 1, 1, 0, 30, tzinfo=ZoneInfo("Europe/Prague")),
            datetime(1, 1, 1, 0, 57, 44, tzinfo=ZoneInfo("Europe/Prague")),
            "0001-01-01T00:57:44+00:57:44",
        ),
    ],
    ids=["prague-upper", "chicago-lower", "prague-upper-half-hour", "prague-naive-lower", "prague-zoned-lower"],
)
def test_zoned_date_outside_calendar_range_reports_value_and_zone(
    zone_name: str, value: datetime, inside: datetime, inside_local: str
) -> None:
    set_naive_timezone(zone_name)
    # The message names the input as given, not a converted reading.
    expected = f"date {value.isoformat()} is outside the calendar range of time zone {zone_name}"

    with pytest.raises(ValueError, match=f"^{re.escape(expected)}$") as excinfo:
        to_naive_timezone(value)

    assert type(excinfo.value) is ValueError
    assert isinstance(excinfo.value.__cause__, OverflowError)
    # The cause is the overflow that was actually raised, not a fresh instance.
    assert excinfo.value.__cause__.__traceback__ is not None
    assert get_naive_timezone().key == zone_name

    # Near miss: an instant just inside the range converts in the same zone.
    near = to_naive_timezone(inside)
    assert type(near) is datetime
    assert near.isoformat() == inside_local
    assert near.microsecond == inside.microsecond
    assert near.tzinfo.key == zone_name
    assert near.astimezone(UTC) == inside
    assert get_naive_timezone().key == zone_name


def test_utc_date_boundaries_still_convert() -> None:
    prague_day = calendar_date(date(2026, 12, 1))  # made under the default zone, Europe/Prague
    set_naive_timezone("UTC")
    upper = datetime(9999, 12, 31, 23, 59, 59, tzinfo=UTC)
    lower = datetime(1, 1, 1, tzinfo=UTC)

    upper_result = to_naive_timezone(upper)
    lower_result = to_naive_timezone(lower)

    assert type(upper_result) is datetime
    assert upper_result == upper
    assert upper_result.year == 9999
    assert upper_result.replace(tzinfo=None) == datetime(9999, 12, 31, 23, 59, 59)
    assert upper_result.tzinfo.key == "UTC"
    assert type(lower_result) is datetime
    assert lower_result == lower
    assert lower_result.year == 1
    assert lower_result.replace(tzinfo=None) == datetime(1, 1, 1)
    assert lower_result.tzinfo.key == "UTC"

    # A naive edge is read in the active zone (UTC); a non-zero offset is really converted.
    for value, expected_iso in (
        (datetime(9999, 12, 31, 23, 59, 59, 123456), "9999-12-31T23:59:59.123456+00:00"),
        (datetime(2026, 12, 1, 1, tzinfo=ZoneInfo("Europe/Prague")), "2026-12-01T00:00:00+00:00"),
    ):
        result = to_naive_timezone(value)
        assert type(result) is datetime
        assert result.isoformat() == expected_iso
        assert get_naive_timezone().key == "UTC"
    # A CalendarDate made in Prague shows its instant in the new active zone.
    moved = to_naive_timezone(prague_day)
    assert moved.isoformat() == "2026-11-30T23:00:00+00:00"
    assert moved.astimezone(UTC) == datetime(2026, 11, 30, 23, 0, tzinfo=UTC)
    assert get_naive_timezone().key == "UTC"

    for zone_name, expected_iso in (
        ("UTC", "2026-12-01T00:00:00+00:00"),
        ("Europe/Prague", "2026-12-01T00:00:00+01:00"),
    ):
        set_naive_timezone(zone_name)
        day = calendar_date(date(2026, 12, 1))

        converted = to_naive_timezone(day)

        assert type(converted) is CalendarDate
        assert converted == day
        assert converted.isoformat() == expected_iso
        assert converted.fold == 0
        assert get_naive_timezone().key == zone_name
