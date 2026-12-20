"""切断時の自動再開（電源が瞬断する SD カード向け）: 試験用イメージで切断を模擬する。"""
import json
import os
import threading

from simager.device.enumerate import DiskInfo
from simager.device.identity import DiskFingerprint, find_medium
from simager.engine import reader
from simager.rescue import rescue_map as rm
from simager.rescue.engine import quarantine
from simager.rescue.job import RescueJob

from test_rescue import KIB, SS, expected_image, job_spec

GONE = 1167


class FlakySource(reader.Source):
    """開くたびに作り直される取得元。cut_after 回読むか poison セクタに触れると切断し、以後は全部失敗する。"""

    def __init__(self, base, log, cut_after=None, poison=(), bad=()):
        super().__init__(base.info, base.handles, retries=1)
        self.log, self.cut_after, self.poison, self.bad = log, cut_after, set(poison), set(bad)
        self.n = 0
        self.gone = False

    def read_sync(self, offset, addr, length, slot):
        self.n += 1
        secs = range(offset // SS, (offset + length - 1) // SS + 1)
        if self.gone or (self.cut_after is not None and self.n > self.cut_after) or any(s in self.poison for s in secs):
            self.gone = True
            self.log.append(("cut", offset, length))
            return GONE
        self.log.append(("read", offset, length))
        if any(s in self.bad for s in secs):
            return 23
        return super().read_sync(offset, addr, length, slot)


def patch_flaky(monkeypatch, img_path, **kw):
    orig = reader.open_image_files
    st = {"opens": 0, "log": [], "on_open": None}

    def fake(paths, sector_size=512):
        src = orig(paths, sector_size)
        if os.path.normcase(paths[0]) == os.path.normcase(img_path):
            st["opens"] += 1
            if st["on_open"]:
                st["on_open"](st["opens"])
            k = {key: (v(st["opens"]) if callable(v) else v) for key, v in kw.items()}
            src = FlakySource(src, st["log"], **k)
        return src
    monkeypatch.setattr(reader, "open_image_files", fake)
    return st


def auto_spec(img, tmp_path, fmt="RAW", **rescue):
    return job_spec(img, tmp_path, fmt, progress_interval=0, sync_seconds=0, auto_reconnect=True,
                    reconnect_settle=0, reconnect_poll=0.01, **rescue)


def test_power_cuts_are_resumed_until_complete(image_file, tmp_path, monkeypatch):
    img = image_file(6 << 20)
    st = patch_flaky(monkeypatch, img["path"], cut_after=15)
    events = []
    r = RescueJob(auto_spec(img, tmp_path), events.append).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["verification"]["status"] == "PASS"
    orig = open(img["path"], "rb").read()
    assert (tmp_path / "dest" / "RS01.dd").read_bytes() == orig
    rc = r["reconnects"]
    assert len(rc) >= 5 and st["opens"] == len(rc) + 1
    assert all(x["result"] == "RECONNECTED" for x in rc)
    assert r["bad_ranges"] == []
    assert r["engine"]["bytes_recovered"] == len(orig)
    assert any(e["type"] == "rescue_reconnect" for e in events)
    assert any(e["type"] == "stage" and e["stage"] == "reconnect" for e in events)
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "[切断と自動再開]" in txt and "再接続・再開" in txt


def test_same_spot_is_quarantined_and_rest_is_recovered(image_file, tmp_path, monkeypatch):
    img = image_file(4 << 20)
    poison = 3000
    st = patch_flaky(monkeypatch, img["path"], poison={poison})
    r = RescueJob(auto_spec(img, tmp_path, same_spot_limit=3), lambda e: None).run()
    assert r["status"] == "COMPLETE_WITH_BAD_SECTORS", r["messages"]
    bad = r["bad_ranges"]
    assert [(b["offset"], b["length"], b["error_code"]) for b in bad] == [(poison * SS, SS, GONE)]
    orig = open(img["path"], "rb").read()
    assert (tmp_path / "dest" / "RS01.dd").read_bytes() == expected_image(orig, {poison})
    q = [x["quarantined"] for x in r["reconnects"] if x["quarantined"]]
    assert q == [rm.NON_TRIMMED, rm.BAD]
    # 再試行パスは後回しにしたセクタを読み直さない（読み直すと再び切断する）
    cuts = [x for x in st["log"] if x[0] == "cut"]
    assert len(cuts) == len(r["reconnects"]) <= 6


def test_retry_pass_skips_unstable_spot(tmp_path):
    from simager.rescue.store import RescueStore
    base = str(tmp_path / "EV")
    size = 64 * KIB
    store = RescueStore.create(base + ".rescue.raw", size)
    m = rm.RescueMap.create(base, size, SS, 4096, {"kind": "disk", "size": size}, store.path, store.file_id())
    try:
        m.set_range(0, size, rm.FINISHED)
        m.set_range(10 * SS, 12 * SS, rm.RETRY_PENDING, attempts=2, error=23)
        assert quarantine(m, 10 * SS, SS, GONE, "retry1") == rm.BAD
        assert m.state_at(10 * SS) == rm.BAD and m.state_at(11 * SS) == rm.RETRY_PENDING
        assert m.meta["unstable_spots"] == [[10 * SS, SS]]
        assert quarantine(m, 0, SS, GONE, "copy1") is None
    finally:
        m.close()
        store.close()


def test_changed_medium_after_reconnect_is_refused(image_file, tmp_path, monkeypatch):
    img = image_file(6 << 20)
    other = open(image_file(6 << 20, seed=9, name="other.raw")["path"], "rb").read()

    def swap(n):
        if n == 2:
            with open(img["path"], "r+b") as f:
                f.write(other)
    st = patch_flaky(monkeypatch, img["path"], cut_after=40)
    st["on_open"] = swap
    r = RescueJob(auto_spec(img, tmp_path), lambda e: None).run()
    assert r["status"] == "RESUME_MISMATCH", r["messages"]
    assert not (tmp_path / "dest" / "RS01.dd").exists()
    assert (tmp_path / "dest" / "RS01.rescue.raw").exists()


def test_wait_times_out_and_leaves_resumable_map(image_file, tmp_path, monkeypatch):
    img = image_file(4 << 20)
    patch_flaky(monkeypatch, img["path"], cut_after=10)
    moved = img["path"] + ".away"

    def hide(ev):
        if ev["type"] == "stage" and ev["stage"] == "reconnect":
            os.replace(img["path"], moved)
    r = RescueJob(auto_spec(img, tmp_path, reconnect_wait=0.2), hide).run()
    assert r["status"] == "SOURCE_DISCONNECTED", r["messages"]
    assert r["reconnects"][-1]["result"] == "TIMEOUT"
    assert any("再開用マップ" in m for m in r["messages"])
    assert r["verification"]["status"] == "INCOMPLETE"
    os.replace(moved, img["path"])
    monkeypatch.undo()
    mp = str(tmp_path / "dest" / ("RS01" + rm.MAP_SUFFIX))
    r2 = RescueJob(job_spec(img, tmp_path, resume_map=mp), lambda e: None).run()
    assert r2["status"] == "COMPLETE", r2["messages"]


def test_cancel_while_waiting(image_file, tmp_path, monkeypatch):
    img = image_file(4 << 20)
    patch_flaky(monkeypatch, img["path"], cut_after=10)
    cancel = threading.Event()
    moved = img["path"] + ".away"

    def ev(e):
        if e["type"] == "stage" and e["stage"] == "reconnect":
            os.replace(img["path"], moved)
            threading.Timer(0.2, cancel.set).start()
    r = RescueJob(auto_spec(img, tmp_path), ev, cancel).run()
    assert r["status"] == "CANCELLED", r["messages"]
    assert r["reconnects"][-1]["result"] == "CANCELLED"


def test_no_progress_stops(image_file, tmp_path, monkeypatch):
    img = image_file(4 << 20)
    patch_flaky(monkeypatch, img["path"], cut_after=lambda n: 10 if n == 1 else 0)
    r = RescueJob(auto_spec(img, tmp_path, same_spot_limit=0, idle_rounds=3), lambda e: None).run()
    assert r["status"] == "SOURCE_DISCONNECTED", r["messages"]
    assert r["reconnects"][-1]["result"] == "NO_PROGRESS"
    assert any("何も読めなかった" in m for m in r["messages"])


def test_without_auto_mode_disconnect_still_stops(image_file, tmp_path, monkeypatch):
    img = image_file(4 << 20)
    st = patch_flaky(monkeypatch, img["path"], cut_after=10)
    r = RescueJob(job_spec(img, tmp_path, progress_interval=0, sync_seconds=0), lambda e: None).run()
    assert r["status"] == "SOURCE_DISCONNECTED" and st["opens"] == 1
    assert "reconnects" not in r


def _disk(n, serial="SN1", size=8 << 30, parts=((1048576, 100, "0x0c"),), disk_id="1234"):
    d = DiskInfo(number=n, path=rf"\\.\PhysicalDrive{n}", interface_path=f"usb#{n}")
    d.model, d.vendor, d.serial, d.size = "Reader", "V", serial, size
    d.logical_sector_size, d.physical_sector_size = 512, 512
    d.partition_style, d.disk_id = "MBR", disk_id
    d.partitions = [{"offset": o, "length": ln, "mbr_type": t} for o, ln, t in parts]
    return d


def test_find_medium_follows_number_and_rejects_swapped_card():
    expected = DiskFingerprint.from_disk(_disk(3))
    disks = {1: _disk(1, serial="X"), 5: _disk(5)}
    d, fp, notes = find_medium(expected, numbers=[1, 5], query=lambda n: disks[n])
    assert fp.number == 5 and fp.interface_path == "usb#5" and notes == []
    disks[5] = _disk(5, disk_id="9999")
    d, fp, notes = find_medium(expected, numbers=[1, 5], query=lambda n: disks[n])
    assert fp is None and len(notes) == 1 and "disk_id" in notes[0]
    empty = _disk(5, size=0)
    d, fp, notes = find_medium(expected, numbers=[5], query=lambda n: empty)
    assert fp is None and notes == []


def test_log_json_records_reconnects(image_file, tmp_path, monkeypatch):
    img = image_file(4 << 20)
    patch_flaky(monkeypatch, img["path"], cut_after=20)
    r = RescueJob(auto_spec(img, tmp_path), lambda e: None).run()
    data = json.load(open([f for f in r["log_files"] if f.endswith(".log.json")][0], encoding="utf-8"))
    assert data["auto_reconnect"]["same_spot_limit"] == 3
    assert data["reconnects"] and data["reconnects"][0]["error"] == GONE


def test_high_spot_limit_is_reached_before_no_progress_stop(image_file, tmp_path, monkeypatch):
    img = image_file(4 << 20)
    patch_flaky(monkeypatch, img["path"], poison={3000})
    r = RescueJob(auto_spec(img, tmp_path, same_spot_limit=7, idle_rounds=5), lambda e: None).run()
    assert r["status"] == "COMPLETE_WITH_BAD_SECTORS", r["messages"]
    assert [b["offset"] for b in r["bad_ranges"]] == [3000 * SS]

def test_quarantine_during_trim_moves_the_rest_of_the_block_to_scrape(tmp_path):
    from simager.rescue.store import RescueStore
    base = str(tmp_path / "EV")
    size = 64 * KIB
    store = RescueStore.create(base + ".rescue.raw", size)
    m = rm.RescueMap.create(base, size, SS, 4096, {"kind": "disk", "size": size}, store.path, store.file_id())
    try:
        m.set_range(0, size, rm.FINISHED)
        m.set_range(8 * SS, 40 * SS, rm.NON_TRIMMED, attempts=1)
        m.set_range(8 * SS, 12 * SS, rm.FINISHED)
        assert quarantine(m, 12 * SS, SS, GONE, "trim") == rm.BAD
        assert m.state_at(12 * SS) == rm.BAD and m.state_at(13 * SS) == rm.NON_SCRAPED and m.state_at(39 * SS) == rm.NON_SCRAPED
        assert m.bytes_in(rm.NON_TRIMMED) == 0 and m.state_at(40 * SS) == rm.FINISHED
    finally:
        m.close()
        store.close()


def test_find_medium_accepts_the_same_device_whose_partition_table_became_unreadable():
    expected = DiskFingerprint.from_disk(_disk(3))
    lost = _disk(5, parts=(), disk_id="")
    lost.partition_style = "RAW"
    d, fp, notes = find_medium(expected, numbers=[5], query=lambda n: lost)
    assert fp is not None and fp.number == 5
    other = _disk(5, serial="X", parts=(), disk_id="")
    other.partition_style = ""
    d, fp, notes = find_medium(expected, numbers=[5], query=lambda n: other)
    assert fp is None
