"""保存先 1 台の書き込みが追いつかないときの「2 台でやり直すと早い」見積もりと表示。"""
import os

import pytest

from simager.engine import dest_advice as da

MB = 1_000_000
TB = 1_000_000_000_000


def run(total, phases, source_speed=0.0, hash_busy=0.0, until=None):
    """phases: [(秒数, MB/s, 書き込み稼働率)] を 10 秒ごとのスナップショットにして流す。"""
    adv = da.Advisor(total, source_speed)
    t, done, busy, fired = 0.0, 0, {"write": 0.0, "read": 0.0, "compress": 0.0, "hash_sha256": 0.0}, []
    for secs, mbps, wb in phases:
        for _ in range(int(secs // 10)):
            t += 10
            done = min(total, done + int(mbps * MB * 10))
            busy = {"write": busy["write"] + wb * 10, "read": busy["read"] + 2, "compress": busy["compress"] + 1,
                    "hash_sha256": busy["hash_sha256"] + hash_busy * 10}
            r = adv.update({"elapsed": t, "bytes_done": done, "stage_busy": dict(busy), "workers": 4})
            if r:
                fired.append((t, r))
            if until and t >= until:
                return adv, fired
    return adv, fired


def test_ssd_cache_then_slow_recommends_two():
    adv, fired = run(4 * TB, [(120, 1000, 0.3), (3000, 200, 0.95)])
    assert len(fired) == 1
    t, r = fired[0]
    assert t >= da.WARMUP
    assert r["speed"] == pytest.approx(200 * MB)
    assert r["speed2"] == pytest.approx(400 * MB)
    assert r["saving"] >= da.MIN_SAVING and r["redo"] < r["rest"]


def test_read_bound_is_quiet():
    _, fired = run(4 * TB, [(3000, 200, 0.5)], source_speed=1500 * MB)
    assert fired == []


def test_hash_bound_is_quiet():
    _, fired = run(4 * TB, [(120, 1000, 0.3), (3000, 200, 0.95)], hash_busy=0.97)
    assert fired == []


def test_hdd_destination_needs_source_speed():
    _, fired = run(2 * TB, [(3000, 120, 0.95)])
    assert fired == []
    _, fired = run(2 * TB, [(3000, 120, 0.95)], source_speed=1500 * MB)
    assert len(fired) == 1 and fired[0][1]["speed2"] == pytest.approx(240 * MB)


def test_small_saving_is_quiet():
    _, fired = run(300_000 * MB, [(120, 1000, 0.3), (3000, 200, 0.95)])
    assert fired == []


def test_short_bottleneck_is_quiet():
    _, fired = run(4 * TB, [(500, 1000, 0.3), (200, 200, 0.95), (600, 1000, 0.3)])
    assert fired == []


def test_span_text():
    assert da.span_text(3 * 3600) == "3 時間"
    assert da.span_text(3600 + 30 * 60) == "1 時間 30 分"
    assert da.span_text(100) == "10 分"
    assert da.span_text(3600 * 2 + 58 * 60) == "3 時間"


def test_message_mentions_aff4_only_when_needed():
    adv = {"saving": 3 * 3600, "rest": 8 * 3600, "redo": 5 * 3600}
    assert "AFF4" not in da.message(adv, True) and "約 3 時間 早く" in da.message(adv, True)
    assert "AFF4" in da.message(adv, False)


def test_advisor_only_for_single_destination():
    from simager.engine.job import Job

    class Src:
        size = TB
        handles = [-1]

    spec = {"source": {"kind": "disk", "bus_type": "NVMe"}, "output": {"format": "AFF4", "destinations": ["D:\\", "E:\\"]}}
    assert Job._dest_advisor(spec, Src()) is None
    spec["output"] = {"format": "E01"}
    a = Job._dest_advisor(spec, Src())
    assert a is not None and a.source_speed == 1500 * MB
    spec["source"] = {"kind": "memory"}
    assert Job._dest_advisor(spec, Src()) is None


QtW = None


@pytest.fixture
def win(monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    global QtW
    QtW = pytest.importorskip("PySide6.QtWidgets")
    app = QtW.QApplication.instance() or QtW.QApplication([])
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    w = mwmod.MainWindow()
    yield w
    w.close()
    app.processEvents()


def test_gui_shows_yellow_and_speaks_without_logging(win, monkeypatch):
    played = []
    monkeypatch.setattr(win.announcer, "play", lambda key, name, queue=False: played.append(key))
    win._on_event({"type": "stage", "stage": "acquire", "text": "取得中"})
    before = win.prog_log.toPlainText()
    win._on_event({"type": "dest_advice", "aff4": False, "saving": 3 * 3600, "rest": 8 * 3600, "redo": 5 * 3600,
                   "speed": 200 * MB, "speed2": 400 * MB})
    assert not win.lbl_advice.isHidden()
    assert "fff3c4" in win.lbl_advice.styleSheet()
    assert "AFF4" in win.lbl_advice.text() and "約 3 時間 早く" in win.lbl_advice.text()
    assert played == ["dest_slow"]
    assert win.prog_log.toPlainText() == before
    win._on_event({"type": "stage", "stage": "finalize", "text": "確定"})
    assert win.lbl_advice.isHidden()


def test_dest_slow_sentence_exists():
    from simager.gui import announce
    assert announce.sentence("ja", "dest_slow", "").startswith("保存先の書き込みが追いついていません")
    assert announce.sentence("en", "dest_slow", "")


def test_aff4_dist_delete_button(win):
    lst = win.aff4_dist
    win.cb_format.setCurrentText("E01")
    assert not win.btn_dist_add.isEnabled() and not win.btn_dist_del.isEnabled()
    win.cb_format.setCurrentText("AFF4")
    assert win.btn_dist_add.isEnabled() and not win.btn_dist_del.isEnabled()
    lst.addItem("D:\\a")
    lst.addItem("E:\\b")
    lst.setCurrentRow(1)
    assert win.btn_dist_del.isEnabled()
    win.btn_dist_del.click()
    assert [lst.item(i).text() for i in range(lst.count())] == ["D:\\a"]
    lst.setCurrentRow(0)
    win.btn_dist_del.click()
    assert lst.count() == 0 and not win.btn_dist_del.isEnabled()
