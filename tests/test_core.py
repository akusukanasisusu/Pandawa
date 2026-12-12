from datetime import date, timedelta

import pytest

from pandawa.models import Plan, Shot
from pandawa.money import format_amount, parse_amount
from pandawa.schedule import build_schedule
from pandawa.sun import compute, get_tz


# ------------------------------------------------------------------- money

@pytest.mark.parametrize(
    "text,expected",
    [
        ("300k", 300_000),
        ("300K", 300_000),
        ("1.5jt", 1_500_000),
        ("1,5jt", 1_500_000),
        ("2m", 2_000_000),
        ("Rp 2.500.000", 2_500_000),
        ("2500000", 2_500_000),
        ("1.500.000", 1_500_000),
        ("750rb", 750_000),
    ],
)
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "1.5", "12k5", "-300k"])
def test_parse_amount_rejects_garbage(text):
    with pytest.raises(ValueError):
        parse_amount(text)


def test_format_amount():
    assert format_amount(1_500_000) == "Rp 1.500.000"
    assert format_amount(-300_000) == "-Rp 300.000"
    assert format_amount(25_000, "USD") == "USD 25,000"


# --------------------------------------------------------------------- sun

def test_jakarta_equinox_times_are_plausible():
    times = compute(date(2027, 3, 21), -6.2088, 106.8456, get_tz("Asia/Jakarta"))
    assert times.sunrise.strftime("%H:%M") in {"05:55", "05:56", "05:57", "05:58", "05:59", "06:00", "06:01"}
    assert times.sunset.strftime("%H:%M") in {"18:03", "18:04", "18:05", "18:06", "18:07", "18:08", "18:09"}
    assert 11 <= times.solar_noon.hour <= 12


def test_golden_hour_surrounds_sunset():
    times = compute(date(2027, 1, 16), -6.9175, 107.6191, get_tz("WIB"))
    start, end = times.golden_evening
    assert start < times.sunset < end
    assert timedelta(minutes=30) < end - start < timedelta(hours=1, minutes=30)
    blue_start, blue_end = times.blue_evening
    assert blue_start == end and blue_end > blue_start


def test_morning_comes_before_evening():
    times = compute(date(2027, 6, 1), -7.7956, 110.3695, get_tz("Asia/Jakarta"))
    assert times.blue_morning[1] == times.golden_morning[0]
    assert times.golden_morning[1] < times.solar_noon < times.golden_evening[0]


def test_polar_day_has_no_sunset():
    times = compute(date(2027, 6, 21), 80.0, 0.0, get_tz("UTC"))
    assert times.sunset is None and times.golden_evening is None


@pytest.mark.parametrize("name,hours", [("WIB", 7), ("WITA", 8), ("WIT", 9), ("+07:00", 7), ("UTC-5", -5)])
def test_get_tz_accepts_friendly_names(name, hours):
    assert get_tz(name).utcoffset(None) == timedelta(hours=hours)


def test_indonesian_zones_work_without_a_system_tz_database(monkeypatch):
    from zoneinfo import ZoneInfoNotFoundError

    import pandawa.sun as sun_module

    def no_database(name):
        raise ZoneInfoNotFoundError(name)

    monkeypatch.setattr(sun_module, "ZoneInfo", no_database)
    assert get_tz("Asia/Jakarta").utcoffset(None) == timedelta(hours=7)
    assert get_tz("Asia/Makassar").utcoffset(None) == timedelta(hours=8)
    with pytest.raises(ValueError):
        get_tz("Europe/Paris")


def test_get_tz_rejects_unknown():
    with pytest.raises(ValueError):
        get_tz("Mars/Olympus")


def test_compute_rejects_bad_coordinates():
    with pytest.raises(ValueError):
        compute(date(2027, 1, 1), 95, 0, get_tz("UTC"))


# ---------------------------------------------------------------- schedule

def make_plan(*shots):
    plan = Plan("Test", "2027-01-16", "Bandung", -6.9175, 107.6191, "Asia/Jakarta")
    plan.shots = list(shots)
    return plan


def sun_for(plan):
    return compute(plan.day, plan.lat, plan.lon, get_tz(plan.tz))


def test_golden_shots_start_at_golden_hour_and_prep_comes_first():
    plan = make_plan(Shot(1, "Hero", minutes=15, light="golden"))
    sun = sun_for(plan)
    slots, warnings = build_schedule(plan, sun, prep=60, wrap=20)
    shoot = next(s for s in slots if s.kind == "shoot")
    assert shoot.start == sun.golden_evening[0]
    prep = next(s for s in slots if s.kind == "prep")
    assert prep.end == shoot.start and prep.minutes == 60
    wrap = next(s for s in slots if s.kind == "wrap")
    assert wrap.start == shoot.end and wrap.minutes == 20
    assert warnings == []
    assert slots == sorted(slots, key=lambda s: s.start)


def test_any_light_shots_end_before_golden_hour():
    plan = make_plan(Shot(1, "Detail", minutes=20), Shot(2, "Hero", minutes=15, light="golden"))
    sun = sun_for(plan)
    slots, _ = build_schedule(plan, sun, buffer=10)
    detail = next(s for s in slots if "Detail" in s.label)
    hero = next(s for s in slots if "Hero" in s.label)
    assert detail.end == sun.golden_evening[0] - timedelta(minutes=10)
    assert hero.start == sun.golden_evening[0]


def test_blue_shots_follow_golden_shots():
    plan = make_plan(Shot(1, "Hero", minutes=15, light="golden"), Shot(2, "Silhouette", minutes=5, light="blue"))
    slots, _ = build_schedule(plan, sun_for(plan))
    hero = next(s for s in slots if "Hero" in s.label)
    sil = next(s for s in slots if "Silhouette" in s.label)
    assert sil.start >= hero.end


def test_overrunning_golden_hour_warns():
    plan = make_plan(Shot(1, "Long", minutes=120, light="golden"))
    _, warnings = build_schedule(plan, sun_for(plan))
    assert any("golden" in w for w in warnings)


def test_morning_session_orders_blue_golden_any():
    plan = make_plan(
        Shot(1, "Any", minutes=10),
        Shot(2, "Golden", minutes=10, light="golden"),
        Shot(3, "Blue", minutes=5, light="blue"),
    )
    sun = sun_for(plan)
    slots, _ = build_schedule(plan, sun, session="morning")
    labels = [s.label for s in slots if s.kind == "shoot"]
    assert [l.split()[1] for l in labels] == ["Blue", "Golden", "Any"]
    assert slots[1].start >= sun.blue_morning[0] - timedelta(hours=3)


def test_travel_slot_added_only_when_requested():
    plan = make_plan(Shot(1, "Hero", light="golden"))
    sun = sun_for(plan)
    with_travel, _ = build_schedule(plan, sun, travel=45)
    without, _ = build_schedule(plan, sun)
    assert any(s.kind == "travel" and s.minutes == 45 for s in with_travel)
    assert not any(s.kind == "travel" for s in without)


def test_done_shots_are_skipped_and_empty_plan_errors():
    plan = make_plan(Shot(1, "Done already", done=True))
    with pytest.raises(ValueError, match="no pending shots"):
        build_schedule(plan, sun_for(plan))


def test_bad_session_errors():
    plan = make_plan(Shot(1, "Hero"))
    with pytest.raises(ValueError):
        build_schedule(plan, sun_for(plan), session="noon")


# ------------------------------------------------------------------- models

def test_plan_round_trip_ignores_unknown_fields():
    plan = make_plan(Shot(1, "Hero"))
    data = plan.to_dict()
    data["future_field"] = "ignored"
    data["shots"][0]["future_field"] = 1
    again = Plan.from_dict(data)
    assert again.shots[0].title == "Hero" and again.name == "Test"
    assert again.next_id(again.shots) == 2
