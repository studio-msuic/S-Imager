"""PC の時計と正しい時刻のずれの記録。"""
import datetime
import os

from simager.device import clock

JST = datetime.timezone(datetime.timedelta(hours=9))


def _app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_measure_sign_and_midnight():
    pc = datetime.datetime(2026, 12, 13, 10, 1, 23, 500000, tzinfo=JST)
    assert clock.measure(pc, datetime.time(10, 0, 0)) == 83.5
    assert clock.measure(pc, datetime.time(10, 2, 0)) == -36.5
    pc = datetime.datetime(2026, 12, 14, 0, 0, 30, tzinfo=JST)
    assert clock.measure(pc, datetime.time(23, 59, 50)) == 40
    pc = datetime.datetime(2026, 12, 13, 23, 59, 50, tzinfo=JST)
    assert clock.measure(pc, datetime.time(0, 0, 5)) == -15


def test_next_minute_is_ahead():
    now = datetime.datetime(2026, 12, 13, 10, 0, 50, tzinfo=JST)
    assert clock.next_minute(now) == datetime.time(10, 2)
    assert clock.next_minute(now.replace(second=10)) == datetime.time(10, 1)


def test_offset_text():
    assert clock.offset_text(0.4) == "PC の時計のずれは 1 秒未満です"
    assert clock.offset_text(83.5) == "PC の時計は 84 秒（約 1 分 24 秒）進んでいます"
    assert clock.offset_text(-12) == "PC の時計は 12 秒遅れています"
    assert clock.offset_text(-(2 * 86400 + 3 * 3600 + 4 * 60)) == "PC の時計は 183840 秒（約 2 日 3 時間 4 分）遅れています"


def test_report_lines_live():
    assert clock.report_lines(None) == []
    text = "\n".join(clock.report_lines({"method": "live", "pc_time": "2026-12-13T10:01:23.500+09:00",
                                         "reference_time": "2026-12-13T10:00:00+09:00",
                                         "offset_seconds": 83.5, "reference_source": "電波時計"}))
    assert "[時刻の照合]" in text and "取得を実行した PC" in text and "電波時計" in text and "+83.5 秒" in text


def test_widget_live_records_and_shares():
    _app()
    from simager.gui.clock_check import ClockCheck
    now = [datetime.datetime(2026, 12, 13, 10, 0, 50, tzinfo=JST)]
    a, b = ClockCheck(clock=lambda: now[0]), ClockCheck(clock=lambda: now[0])
    assert a.value() is None and a.ed_time.time().toString("HH:mm:ss") == "10:02:00"
    a.ed_source.setText("スマートフォン")
    now[0] = datetime.datetime(2026, 12, 13, 10, 2, 3, 250000, tzinfo=JST)
    a.record()
    for w in (a, b):
        v = w.value()
        assert v["offset_seconds"] == 3.2 and v["reference_source"] == "スマートフォン"
        assert v["reference_time"] == "2026-12-13T10:02:00+09:00"
        assert "3 秒進んでいます" in w.lbl_result.text()
    a.deleteLater(); b.deleteLater()


def test_physical_tab_shows_clock_check_only_for_this_pc(monkeypatch):
    _app()
    from simager.gui import main_window as m
    monkeypatch.setattr(m.MainWindow, "refresh_inventory", lambda self: None)
    w = m.MainWindow()
    try:
        assert w.clock_group.isHidden() and w.build_spec()["clock_check"] is None
        w.clock_check.record()
        for src, shown in (({"kind": "disk", "mode": "physical", "bus_type": "NVMe"}, True),
                           ({"kind": "disk", "mode": "physical", "bus_type": "USB"}, False),
                           ({"kind": "image", "mode": "image"}, False)):
            w.source = src
            w._source_changed()
            assert (not w.clock_group.isHidden()) is shown
            assert (w.build_spec()["clock_check"] is not None) is shown
            assert w.build_spec()["ntp"] is shown
        w.source = {"kind": "disk", "mode": "physical", "bus_type": "NVMe"}
        w._source_changed()
        w.clock_check.ck_ntp.setChecked(False)
        assert w.build_spec()["ntp"] is False
        assert w.memory_tab.build_spec()["ntp"] is True
    finally:
        w.close()


def test_logical_keeps_clock_check_only_on_this_pc():
    from simager.logical.job import on_this_pc
    assert on_this_pc({"kind": "NVMe"}) and on_this_pc({"kind": "HDD", "usb_devices": []})
    assert not on_this_pc({"kind": "USB"}) and not on_this_pc({"kind": "NAS"}) and not on_this_pc({"kind": "SSD", "usb_devices": [{"x": 1}]})
    assert not on_this_pc({"kind": "不明"})


def test_physical_report_has_clock_section():
    from simager.acqlog.report import text_report
    r = {"app": "S-Imager", "version": "0", "status": "COMPLETE", "messages": [],
         "spec": {"source": {"kind": "disk"}, "output": {}, "case": {"case_number": "1"},
                  "clock_check": {"method": "live", "pc_time": "x", "reference_time": "y", "offset_seconds": -5.0,
                                  "reference_source": ""}}}
    t = text_report(r)
    assert t.index("[ケース情報]") < t.index("[時刻の照合]") and "5 秒遅れています" in t
