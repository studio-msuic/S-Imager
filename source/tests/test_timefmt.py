import time

from simager.gui.bench_tab import parse_workers
from simager.timefmt import fmt_finish, fmt_hms


def test_hms_goes_past_24_hours_and_never_raises():
    assert fmt_hms(90061) == "25:01:01" and fmt_hms(59.9) == "0:00:59"
    assert fmt_hms(-5) == "0:00:00"
    for bad in (float("inf"), float("nan"), None, "x"):
        assert fmt_hms(bad) == "-"
    assert fmt_hms(1e18).count(":") == 2


def test_finish_clock_adds_the_date_when_not_today_and_survives_absurd_values():
    now = time.mktime((2026, 12, 18, 10, 0, 0, 0, 0, -1))
    assert fmt_finish(3600, now) == "11:00:00"
    assert fmt_finish(86400 * 2, now) == "2026-12-20 10:00:00"
    assert fmt_finish(-100, now) == "10:00:00"
    for bad in (1e300, float("inf"), float("nan"), None):
        assert fmt_finish(bad, now) == "-"


def test_benchmark_worker_counts_must_be_at_least_one():
    assert parse_workers("1,2,4,8") == [1, 2, 4, 8] and parse_workers("") == [4] and parse_workers("2、3") == [2, 3]
    for bad in ("0", "-1,2", "a", "1.5"):
        assert parse_workers(bad) is None
