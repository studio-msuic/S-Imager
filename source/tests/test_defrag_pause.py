import datetime
import json
import subprocess

import pytest

from simager.device import defrag_pause as dp
from simager.device.removable_read import STATE_KEY

UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


class Reg:
    def __init__(self):
        self.v = {}

    def get(self, key, name):
        return self.v.get((key, name))

    def set(self, key, name, value):
        self.v[(key, name)] = value

    def delete(self, key, name):
        self.v.pop((key, name), None)


class Tasks:
    def __init__(self, enabled=True, fail=None, out=None):
        self.enabled, self.fail, self.calls, self.out = enabled, fail, [], out

    def __call__(self, args, **kw):
        self.calls.append(args)
        if args[0] == "powershell.exe":
            return subprocess.CompletedProcess(args, 0, self.out or b"", b"")
        if self.fail:
            return subprocess.CompletedProcess(args, 1, b"", self.fail.encode("mbcs"))
        self.enabled = args[-1] == "/ENABLE"
        return subprocess.CompletedProcess(args, 0, b"", b"")


def info(last=None, period="P7D", enabled=True):
    return {"enabled": enabled, "period": dp.parse_period(period), "last_run": last, "error": ""}


def test_parse_period_and_time():
    assert dp.parse_period("P7D") == datetime.timedelta(days=7)
    assert dp.parse_period("P1M") == datetime.timedelta(days=30)
    assert dp.parse_period("PT12H") == datetime.timedelta(hours=12)
    assert dp.parse_period("") is None and dp.parse_period("7") is None and dp.parse_period("P") is None
    assert dp.parse_time("2026-12-07T12:00:36.0000000Z") == datetime.datetime(2026, 12, 7, 12, 0, 36, tzinfo=UTC)
    assert dp.parse_time("2026-12-07T21:00:36+09:00") == datetime.datetime(2026, 12, 7, 12, 0, 36, tzinfo=UTC)


def test_task_info_reads_the_powershell_json():
    out = json.dumps({"enabled": True, "period": "P7D", "last": "2026-12-07T12:00:36.0000000Z"}).encode()
    i = dp.task_info(Tasks(out=out))
    assert i == {"enabled": True, "period": datetime.timedelta(days=7),
                 "last_run": datetime.datetime(2026, 12, 7, 12, 0, 36, tzinfo=UTC), "error": ""}
    assert dp.task_info(Tasks(out=b""))["error"]


def test_plan_uses_last_trim_then_task_last_run():
    trim = "2026-12-06T13:00:00+00:00"
    p = dp.plan(trim, info(last=NOW - datetime.timedelta(days=1)), NOW)
    assert p["basis_kind"] == "trim" and p["due"] == datetime.datetime(2026, 12, 13, 13, 0, tzinfo=UTC) and p["near"]
    p = dp.plan("", info(last=NOW - datetime.timedelta(days=1)), NOW)
    assert p["basis_kind"] == "task" and not p["near"]
    p = dp.plan("2026-12-01T12:00:00+00:00", info(), NOW)
    assert p["near"], "overdue"
    assert dp.plan("", info(), NOW)["near"], "unknown is treated as near"
    assert dp.plan("2026-12-07T13:00:00+00:00", info(period="P30D"), NOW)["near"] is False


def test_plan_window_grows_with_the_expected_end():
    trim = "2026-12-08T12:00:00+00:00"
    assert not dp.plan(trim, info(), NOW)["near"]
    assert not dp.plan(trim, info(), NOW, remaining=20 * 3600)["near"]
    p = dp.plan(trim, info(), NOW, remaining=2 * 86400)
    assert p["near"] and p["window"] == datetime.timedelta(days=2, hours=1)


def test_pause_and_restore_keep_the_previous_state():
    reg, t = Reg(), Tasks()
    assert dp.pause(info(), reg, t) is True and t.enabled is False and reg.get(STATE_KEY, dp.MARK)
    assert t.calls[-1] == ["schtasks.exe", "/Change", "/TN", dp.TASK, "/DISABLE"]
    assert dp.restore(reg, t) is True and t.enabled is True and reg.get(STATE_KEY, dp.MARK) is None
    assert dp.restore(reg, t) is False
    t = Tasks(enabled=False)
    assert dp.pause(info(enabled=False), reg, t) is False and t.calls == [] and reg.get(STATE_KEY, dp.MARK) is None


def test_pause_failure_leaves_no_mark():
    reg = Reg()
    with pytest.raises(OSError, match="アクセスが拒否"):
        dp.pause(info(), reg, Tasks(fail="エラー: アクセスが拒否されました。"))
    assert reg.get(STATE_KEY, dp.MARK) is None


def test_restore_leftover_only_when_the_engine_is_gone():
    reg, t = Reg(), Tasks()
    dp.pause(info(), reg, t)
    reg.set(STATE_KEY, dp.MARK, 999999)
    assert dp.restore_leftover(reg, t, alive=lambda pid: True) is False and t.enabled is False
    assert dp.restore_leftover(reg, t, alive=lambda pid: False) is True and t.enabled is True
    assert dp.restore_leftover(reg, t, alive=lambda pid: False) is False


def guard(trim, reg, t, clock=NOW, inf=None):
    logs = []
    g = dp.Guard({"kind": "disk", "trim_time": trim}, logs.append, reg, t, inf or info(), clock=lambda: clock)
    return g, logs


def test_guard_pauses_when_near_and_restores_at_the_end():
    reg, t = Reg(), Tasks()
    g, logs = guard("2026-12-06T20:00:00+00:00", reg, t)
    g.start()
    assert g.paused and t.enabled is False
    assert "次回予定" in logs[-1] and "止めました" in logs[-1]
    res = g.finish()
    assert t.enabled is True and res["paused"] and res["restored"] and "元に戻しました" in logs[-1]


def test_guard_far_does_nothing_until_the_expected_end_reaches_it():
    reg, t = Reg(), Tasks()
    g, logs = guard("2026-12-09T12:00:00+00:00", reg, t)
    g.start()
    assert not g.paused and t.calls == [] and logs == []
    g.check(10 * 3600)
    assert not g.paused
    g.check(3 * 86400)
    assert g.paused and t.enabled is False
    g.finish()
    assert t.enabled is True


def test_guard_logs_when_it_cannot_pause():
    reg, t = Reg(), Tasks(fail="エラー: アクセスが拒否されました。")
    g, logs = guard("2026-12-06T20:00:00+00:00", reg, t)
    g.start()
    g.check(3 * 86400)
    assert not g.paused and len([c for c in t.calls if c[0] == "schtasks.exe"]) == 1
    assert "止められませんでした" in logs[-1] and "アクセスが拒否" in logs[-1]
    assert g.finish()["paused"] is False


def test_guard_ignores_images_and_disabled_tasks():
    reg, t = Reg(), Tasks()
    g = dp.Guard({"kind": "image"}, lambda m: None, reg, t, info())
    g.start()
    assert g.finish() == {} and t.calls == []
    g, _ = guard("2026-12-06T20:00:00+00:00", reg, t, inf=info(enabled=False))
    g.start()
    assert not g.paused and t.calls == []


def test_notice_items():
    src = {"kind": "disk", "trim_time": "2026-12-06T20:00:00+00:00"}
    items = dp.notice_items(src, info(), NOW, admin=True)
    assert len(items) == 1 and items[0].status == "NOTICE" and "終わったら元に戻します" in items[0].message
    assert "管理者として起動" in dp.notice_items(src, info(), NOW, admin=False)[0].message
    assert dp.notice_items({"kind": "disk", "trim_time": "2026-12-12T20:00:00+00:00"}, info(), NOW, admin=True) == []
    assert dp.notice_items({"kind": "image"}, info(), NOW, admin=True) == []


def test_next_text():
    info = {"enabled": True, "period": dp.DEFAULT_PERIOD, "last_run": None, "error": ""}
    t = dp.next_text("2026-12-07T12:00:00Z", info, NOW)
    assert "次回予定" in t and "（あと 1 日）" in t
    assert "（あと 3 時間）" in dp.next_text("2026-12-06T15:00:00Z", info, NOW)
    assert "1 時間以内" in dp.next_text("2026-12-06T12:30:00Z", info, NOW)
    assert "予定を過ぎています" in dp.next_text("2026-12-01T00:00:00Z", info, NOW)
    assert "無効" in dp.next_text(None, dict(info, enabled=False), NOW)
    assert dp.next_text(None, {"enabled": None, "error": "x"}, NOW) == "予約タスクを読み取れませんでした"
    assert "計算できません" in dp.next_text(None, info, NOW)


def test_a_new_process_with_the_engine_s_number_is_not_taken_for_it():
    import os as _os
    reg, t = Reg(), Tasks()
    dp.pause(info(), reg, t)
    mark = reg.get(STATE_KEY, dp.MARK)
    assert mark.startswith(f"{_os.getpid()}:")
    assert dp.owner_alive(mark) and not dp.owner_alive("4:1.000") and not dp.owner_alive("99999999:5.0")
    assert dp.owner_alive(mark, started=lambda pid: float(mark.split(":")[1]) + 0.2)
    assert not dp.owner_alive(mark, started=lambda pid: float(mark.split(":")[1]) + 3600)
    reg.set(STATE_KEY, dp.MARK, "4321:100.000")
    assert dp.restore_leftover(reg, t, alive=lambda m: dp.owner_alive(m, started=lambda pid: 99999.0)) is True
    assert t.enabled is True
    reg.set(STATE_KEY, dp.MARK, 4321)                                            # written by an older version
    assert dp.restore_leftover(reg, t, alive=lambda m: dp.owner_alive(m, started=lambda pid: 5.0)) is False

