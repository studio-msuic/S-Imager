"""レスキュー取得（ddrescue 方式）: 合成データだけで検証する。実ディスクには触れない。"""
import ctypes
import hashlib
import json
import os
import random
import threading

import pytest

from simager.engine import reader
from simager.engine.job import Job
from simager.rescue import rescue_map as rm
from simager.rescue import resume
from simager.rescue.engine import RescueEngine, RescueOptions
from simager.rescue.job import RescueJob
from simager.rescue.store import RescueStore

SS = 512
KIB = 1024
MIB = 1 << 20


class FakeSource:
    """ファイルではなくメモリ上のデータ + 不良セクタ集合。reader.Source と同じ read_sync / presence_check を持つ。"""

    def __init__(self, data, bad=(), flaky=None, disconnect_after=None, vanish_on_error=False, on_read=None):
        self.data = data
        self.size = len(data)
        self.sector_size = SS
        self.bad = set(bad)
        self.flaky = dict(flaky or {})
        self.disconnect_after = disconnect_after
        self.vanish_on_error = vanish_on_error
        self.on_read = on_read
        self.reads = []
        self.gone = False
        self.presence_check = self._presence

    def _presence(self):
        if self.gone:
            raise OSError(1167, "デバイスが接続されていません（模擬）")

    def read_sync(self, offset, addr, length, slot):
        self.reads.append((offset, length))
        if self.on_read:
            self.on_read(self)
        if self.gone:
            return 1167
        if self.disconnect_after is not None and len(self.reads) > self.disconnect_after:
            self.gone = True
            return 1167
        failed = False
        for sct in range(offset // SS, (offset + length - 1) // SS + 1):
            if sct in self.bad:
                failed = True
            elif self.flaky.get(sct, 0) > 0:
                self.flaky[sct] -= 1
                failed = True
        if failed:
            if self.vanish_on_error:
                self.gone = True
            return 23
        ctypes.memmove(addr, bytes(self.data[offset:offset + length]), length)
        return 0


def make_data(size, seed=7):
    return bytearray(random.Random(seed).randbytes(size))


def expected_image(data, bad_sectors):
    out = bytearray(data)
    for s in bad_sectors:
        out[s * SS:(s + 1) * SS] = bytes(SS)
    return bytes(out)


IDENT = {"kind": "disk", "model": "FAKE", "vendor": "V", "serial": "SN-1", "unique_id_digest": "u1",
         "size": 0, "logical_sector_size": 512, "physical_sector_size": 4096, "partition_style": "MBR",
         "disk_id": "d1", "mbr_signature": "12345678"}


class Env:
    def __init__(self, tmp_path, data, **src_kw):
        self.dir = tmp_path
        self.base = str(tmp_path / "EV")
        self.data = data
        self.source = FakeSource(data, **src_kw)
        self.store = RescueStore.create(self.base + ".rescue.raw", len(data))
        ident = dict(IDENT, size=len(data))
        self.ident = ident
        self.rmap = rm.RescueMap.create(self.base, len(data), SS, 4096, ident, self.store.path, self.store.file_id())

    def engine(self, source=None, cancel=None, progress=None, **opt):
        base = dict(block_size=64 * KIB, skip_min=128 * KIB, progress_interval=0, sync_seconds=0.05)
        base.update(opt)
        return RescueEngine(source or self.source, self.store, self.rmap, RescueOptions(**base),
                            progress=progress, cancel=cancel)

    def store_bytes(self):
        self.store.sync()
        with open(self.store.path, "rb") as f:
            return f.read()

    def close(self):
        self.rmap.close()
        self.store.close()


@pytest.fixture
def env(tmp_path):
    made = []

    def _make(size=4 * MIB, **kw):
        d = tmp_path / f"env{len(made)}"
        d.mkdir()
        e = Env(d, make_data(size), **kw)
        made.append(e)
        return e
    yield _make
    for e in made:
        e.close()


def sect_range(s0, s1):
    return {s for s in range(s0, s1)}


# ---------------------------------------------------------------- map

def test_map_split_merge_and_stats(tmp_path):
    m = rm.RescueMap.create(str(tmp_path / "M"), 1000 * SS, SS, 4096, {}, "x", None)
    m.set_range(100 * SS, 200 * SS, rm.FINISHED)
    m.set_range(200 * SS, 300 * SS, rm.FINISHED)
    assert [(r[0], r[1], r[2]) for r in m.ranges] == [(0, 100 * SS, "UNTRIED"), (100 * SS, 300 * SS, "FINISHED"),
                                                      (300 * SS, 1000 * SS, "UNTRIED")]
    m.set_range(150 * SS, 160 * SS, rm.BAD, attempts=1, error=23)
    assert len(m.ranges) == 5
    assert m.state_at(155 * SS) == rm.BAD and m.state_at(160 * SS) == rm.FINISHED
    m.set_range(150 * SS, 160 * SS, rm.FINISHED)
    assert len(m.ranges) == 3
    st = m.stats()
    assert st["bytes"]["FINISHED"] == 200 * SS and st["bytes"]["UNTRIED"] == 800 * SS
    assert sum(st["bytes"].values()) == 1000 * SS
    assert st["good_pct"] == pytest.approx(20.0) and st["bad_pct"] == 0
    m.close()


def test_map_journal_recovery_truncated_and_corrupt(tmp_path):
    base = str(tmp_path / "J")
    m = rm.RescueMap.create(base, 1000 * SS, SS, 4096, {"serial": "x"}, "x", None)
    m.set_range(0, 10 * SS, rm.FINISHED)
    m.commit()
    m.set_range(10 * SS, 20 * SS, rm.BAD, attempts=1, error=23)
    m.commit()
    m.set_range(20 * SS, 30 * SS, rm.FINISHED)
    m.commit()
    m.close()
    jp = base + rm.JOURNAL_SUFFIX
    raw = open(jp, "rb").read()
    assert raw.count(b"\n") == 3
    open(jp, "wb").write(raw[:-7])
    m2 = rm.RescueMap.load(base)
    assert m2.journal_discarded == 1 and m2.journal_replayed == 2
    assert m2.state_at(5 * SS) == "FINISHED" and m2.state_at(15 * SS) == "BAD" and m2.state_at(25 * SS) == "UNTRIED"
    m2.close()
    assert os.path.getsize(jp) == 0
    m3 = rm.RescueMap.load(base)
    assert m3.journal_discarded == 0 and m3.state_at(15 * SS) == "BAD"
    m3.set_range(30 * SS, 40 * SS, rm.FINISHED)
    m3.commit()
    m3.set_range(40 * SS, 50 * SS, rm.FINISHED)
    m3.commit()
    m3.close()
    lines = open(jp, "rb").read().split(b"\n")
    lines[0] = lines[0][:10] + b"X" + lines[0][11:]
    open(jp, "wb").write(b"\n".join(lines))
    m4 = rm.RescueMap.load(base)
    assert m4.journal_discarded == 2
    assert m4.state_at(35 * SS) == "UNTRIED" and m4.state_at(15 * SS) == "BAD"
    m4.close()


def test_map_snapshot_without_journal_truncate_is_idempotent(tmp_path):
    base = str(tmp_path / "S")
    m = rm.RescueMap.create(base, 100 * SS, SS, 4096, {}, "x", None)
    m.set_range(0, 10 * SS, rm.FINISHED)
    m.commit()
    m.set_range(0, 5 * SS, rm.BAD, attempts=1, error=1)
    m.commit()
    m._write_snapshot()          # スナップショット後・ジャーナル切り詰め前にクラッシュしたと仮定
    expect = [list(r) for r in m.ranges]
    m.close()
    m2 = rm.RescueMap.load(base)
    assert [r[:6] for r in m2.ranges] == [r[:6] for r in expect]
    m2.close()


def test_map_snapshot_by_line_count(tmp_path):
    base = str(tmp_path / "L")
    m = rm.RescueMap.create(base, 10000 * SS, SS, 4096, {}, "x", None, snapshot_lines=5)
    for i in range(0, 12, 2):
        m.set_range(i * SS, (i + 1) * SS, rm.BAD, attempts=1, error=23)
        m.commit()
    assert os.path.getsize(base + rm.JOURNAL_SUFFIX) < 600
    snap = json.load(open(base + rm.MAP_SUFFIX, encoding="utf-8"))
    assert len(snap["ranges"]) > 3
    m.close()


# ---------------------------------------------------------------- engine

def test_copy_pass_skips_after_error_and_later_passes_finish(env):
    bad = {2048 + 5}              # 1 MiB + 5 セクタ
    e = env(bad=bad)
    res = e.engine(passes=("copy1",), retries=0).run()
    rmp = e.rmap
    assert res.status == "COMPLETE_WITH_BAD_SECTORS"      # NON_TRIMMED が残る
    assert rmp.state_at(MIB) == rm.NON_TRIMMED
    assert rmp.state_at(MIB + 64 * KIB) == rm.UNTRIED and rmp.state_at(MIB + 192 * KIB - 1) == rm.UNTRIED
    assert rmp.state_at(MIB + 192 * KIB) == rm.FINISHED
    skipped = [o for o, _ in e.source.reads if MIB + 64 * KIB <= o < MIB + 192 * KIB]
    assert skipped == []
    res = e.engine(retries=0).run()
    assert res.status == "COMPLETE_WITH_BAD_SECTORS"
    assert rmp.bytes_in(rm.UNTRIED) == rmp.bytes_in(rm.NON_TRIMMED) == rmp.bytes_in(rm.NON_SCRAPED) == 0
    assert [(b["offset"], b["length"]) for b in res.bad_ranges] == [(2053 * SS, SS)]
    assert e.store_bytes() == expected_image(e.data, bad)


def test_skip_size_doubles_and_resets(env):
    e = env(size=8 * MIB, bad=sect_range(2048, 2048 + 2 * 256 * 8))     # 1MiB から 4MiB 分連続不良
    e.engine(passes=("copy1",)).run()
    offs = [o for o, _ in e.source.reads]
    # 64K ブロック、skip 128K -> 256K -> 512K -> 1M ...: 失敗ごとに間隔が倍になる
    fails = [o for o in offs if MIB <= o < 5 * MIB]
    gaps = [b - a for a, b in zip(fails, fails[1:])]
    assert gaps[:3] == [64 * KIB + 128 * KIB, 64 * KIB + 256 * KIB, 64 * KIB + 512 * KIB]
    assert e.rmap.state_at(6 * MIB) == rm.FINISHED


def test_reverse_pass_reads_backwards(env):
    e = env(bad={2048 + 5})
    e.engine(passes=("copy1",)).run()
    mark = len(e.source.reads)
    e.engine(passes=("copy1", "copy2")).run()
    after = [o for o, _ in e.source.reads[mark:]]
    assert after == [MIB + 128 * KIB, MIB + 64 * KIB]
    assert e.rmap.bytes_in(rm.UNTRIED) == 0


def test_trim_leaves_non_scraped_middle_and_scrape_marks_exact_bad(env):
    bad = {2048 + 10, 2048 + 50, 2048 + 100}
    e = env(bad=bad)
    e.engine(passes=("copy1", "copy2", "copy3", "trim")).run()
    rmp = e.rmap
    assert rmp.state_at(MIB + 9 * SS) == rm.FINISHED
    assert rmp.state_at(MIB + 10 * SS) == rm.BAD and rmp.state_at(MIB + 100 * SS) == rm.BAD
    assert rmp.state_at(MIB + 101 * SS) == rm.FINISHED
    assert rmp.state_at(MIB + 11 * SS) == rm.NON_SCRAPED and rmp.state_at(MIB + 99 * SS) == rm.NON_SCRAPED
    assert rmp.bytes_in(rm.NON_SCRAPED) == 89 * SS
    res = e.engine(retries=0).run()
    assert sorted(b["offset"] for b in res.bad_ranges) == sorted(s * SS for s in bad)
    assert all(b["length"] == SS and b["error_code"] == 23 and b["pass"] in ("trim", "scrape") for b in res.bad_ranges)
    assert e.store_bytes() == expected_image(e.data, bad)


def test_retry_recovers_flaky_sector_and_alternates_direction(env):
    e = env(flaky={2048 + 10: 2})
    res = e.engine(retries=1).run()
    assert res.status == "COMPLETE" and res.bad_ranges == []
    assert e.store_bytes() == bytes(e.data)

    e2 = env(size=4 * MIB, bad={10, 6000})
    e2.engine(passes=("copy1", "copy2", "copy3", "trim", "scrape")).run()
    assert e2.rmap.bytes_in(rm.BAD) == 2 * SS
    mark = len(e2.source.reads)
    res = e2.engine(retries=2).run()
    after = [o for o, ln in e2.source.reads[mark:] if ln == SS]
    assert after == [6000 * SS, 10 * SS, 10 * SS, 6000 * SS]
    assert sorted((b["offset"], b["retries"]) for b in res.bad_ranges) == [(10 * SS, 2), (6000 * SS, 2)]
    assert res.status == "COMPLETE_WITH_BAD_SECTORS"


def test_single_retry_reads_backwards_and_resumes_after_cancel(env):
    e = env(size=4 * MIB, bad={10, 3000, 6000})
    e.engine(passes=("copy1", "copy2", "copy3", "trim", "scrape")).run()
    cancel = threading.Event()
    mark = len(e.source.reads)

    def stop_after_first(src):
        if len(src.reads) > mark:
            cancel.set()
    e.source.on_read = stop_after_first
    assert e.engine(retries=1, cancel=cancel).run().status == "CANCELLED"
    assert e.rmap.bytes_in(rm.RETRY_PENDING) == 3 * SS
    e.source.on_read = None
    res = e.engine(retries=1).run()
    after = [o for o, ln in e.source.reads[mark:] if ln == SS]
    assert after == [6000 * SS, 6000 * SS, 3000 * SS, 10 * SS]
    assert res.status == "COMPLETE_WITH_BAD_SECTORS" and e.rmap.bytes_in(rm.RETRY_PENDING) == 0


def test_full_run_content_equals_source_except_bad_zero(env):
    bad = sect_range(300, 305) | {2000} | {7000, 7001}
    e = env(size=4 * MIB, bad=bad)
    res = e.engine().run()
    assert res.status == "COMPLETE_WITH_BAD_SECTORS"
    assert e.store_bytes() == expected_image(e.data, bad)
    assert sum(b["length"] for b in res.bad_ranges) == len(bad) * SS
    assert e.rmap.stats()["bad_pct"] > 0
    assert e.rmap.fingerprints and all(len(v[1]) == 64 for v in e.rmap.fingerprints.values())


def test_single_reader_and_no_write_to_source_path(env):
    e = env()
    threads = set()
    orig = e.source.read_sync

    def spy(*a):
        threads.add(threading.get_ident())
        return orig(*a)
    e.source.read_sync = spy
    e.engine().run()
    assert len(threads) == 1


def test_progress_reports(env):
    e = env(bad={2048 + 5})
    snaps = []
    e.engine(progress=snaps.append).run()
    assert snaps
    last = snaps[-1]
    for key in ("pass", "offset", "finished", "untried", "non_trimmed", "non_scraped", "bad", "retry_pending",
                "speed_mbps", "good_pct", "bad_pct", "eta_seconds", "errors"):
        assert key in last
    assert last["finished"] + last["bad"] == e.source.size and last["errors"] >= 1
    assert any(s["pass"] == "copy1" for s in snaps) and any(s["pass"] == "trim" for s in snaps)


# ---------------------------------------------------------------- 再開

class CancelAfter:
    def __init__(self, n):
        self.n, self.event = n, threading.Event()

    def __call__(self, src):
        if len(src.reads) >= self.n:
            self.event.set()


def test_cancel_then_resume_does_not_reread_finished(env):
    bad = {1000, 5000, 5001}
    ca = CancelAfter(25)
    e = env(bad=bad, on_read=ca)
    res = e.engine(cancel=ca.event).run()
    assert res.status == "CANCELLED"
    finished = [(s, t) for s, t, _ in e.rmap.ranges_of(rm.FINISHED)]
    assert finished
    e.rmap.close()
    e.store.close()

    rmap = rm.RescueMap.load(e.base)
    store = RescueStore.open_existing(e.store.path, e.source.size)
    src2 = FakeSource(e.data, bad=bad)
    chk = resume.check_resume(rmap, e.ident, src2, store, mode="full")
    assert chk.ok and chk.reset == [] and chk.store_checked > 0
    src2.reads.clear()
    res = RescueEngine(src2, store, rmap, RescueOptions(block_size=64 * KIB, skip_min=128 * KIB, progress_interval=0)).run()
    assert res.status == "COMPLETE_WITH_BAD_SECTORS"
    for off, ln in src2.reads:
        assert not any(off < t and s < off + ln for s, t in finished), (off, ln)
    store.sync()
    assert open(store.path, "rb").read() == expected_image(e.data, bad)
    rmap.close()
    store.close()
    e.rmap, e.store = rmap, store


def _finish_some(env_, **kw):
    ca = CancelAfter(30)
    e = env_(on_read=ca, **kw)
    res = e.engine(cancel=ca.event, fp_chunk=64 * KIB).run()
    assert res.status == "CANCELLED"
    assert e.rmap.media.get("fingerprints"), "保存時に確認用フィンガープリントが記録されているはず"
    return e


def test_resume_refused_when_identity_differs(env):
    e = _finish_some(env)
    for key, val in (("serial", "OTHER"), ("size", e.source.size + SS), ("model", "X")):
        cur = dict(e.ident, **{key: val})
        chk = resume.check_resume(e.rmap, cur, FakeSource(e.data), e.store)
        assert not chk.ok and any(key in r for r in chk.reasons)
    chk = resume.check_resume(e.rmap, e.ident, FakeSource(e.data), e.store)
    assert chk.ok


def test_resume_allowed_with_a_warning_when_the_partition_table_cannot_be_read(env):
    e = _finish_some(env)
    for style in ("", "RAW"):
        cur = {k: v for k, v in e.ident.items() if k != "mbr_signature"}
        cur.update(partition_style=style, disk_id="")
        chk = resume.check_resume(e.rmap, cur, FakeSource(e.data), e.store)
        assert chk.ok and any("パーティション表を読めない" in w for w in chk.warnings), chk.reasons
    cur = dict(e.ident, partition_style="GPT", disk_id="other")
    assert not resume.check_resume(e.rmap, cur, FakeSource(e.data), e.store).ok
    cur = dict(e.ident, partition_style="", disk_id="", serial="OTHER")
    assert not resume.check_resume(e.rmap, cur, FakeSource(e.data), e.store).ok
    other = bytearray(e.data)
    for start, _ln, _sha in e.rmap.media["fingerprints"]:
        other[start] ^= 0xFF
    cur = dict(e.ident, partition_style="", disk_id="")
    assert not resume.check_resume(e.rmap, cur, FakeSource(other), e.store).ok


def test_resume_refused_when_source_fingerprint_chunk_changed(env):
    e = _finish_some(env)
    start, ln, _sha = e.rmap.media["fingerprints"][0]
    other = bytearray(e.data)
    other[start + 3] ^= 0xFF
    chk = resume.check_resume(e.rmap, e.ident, FakeSource(other), e.store)
    assert not chk.ok and any("取得元の内容" in r for r in chk.reasons)


def test_resume_refused_when_store_replaced_or_missing(env):
    e = _finish_some(env)
    path = e.store.path
    e.store.close()
    data = open(path, "rb").read()
    os.remove(path)
    open(path, "wb").write(data)         # 同内容でも別ファイル（ファイル ID が変わる）
    chk = resume.check_resume(e.rmap, e.ident, FakeSource(e.data), None)
    assert not chk.ok and any("ファイル識別情報" in r for r in chk.reasons)
    os.remove(path)
    chk = resume.check_resume(e.rmap, e.ident, FakeSource(e.data), None)
    assert not chk.ok and any("見つかりません" in r for r in chk.reasons)
    e.store = RescueStore.create(path, e.source.size)


def test_store_integrity_check_resets_tampered_chunk(env):
    e = _finish_some(env)
    start, ln, _ = e.rmap.sorted_fingerprints()[3]
    before_other = e.rmap.state_at(e.rmap.sorted_fingerprints()[2][0])
    e.store.write_at(start + 10, b"TAMPERED")
    e.store.sync()
    chk = resume.check_resume(e.rmap, e.ident, FakeSource(e.data), e.store, mode="full")
    assert chk.ok and chk.reset == [(start, ln)]
    assert e.rmap.state_at(start) == rm.UNTRIED and e.rmap.state_at(start + ln - 1) == rm.UNTRIED
    assert before_other == rm.FINISHED == e.rmap.state_at(e.rmap.sorted_fingerprints()[2][0])
    res = e.engine().run()
    assert res.status == "COMPLETE"
    assert e.store_bytes() == bytes(e.data)


def test_sample_mode_checks_at_most_64_chunks(env):
    e = env(size=8 * MIB)
    e.engine(fp_chunk=64 * KIB, sync_bytes=64 * KIB).run()
    assert len(e.rmap.fingerprints) > 64
    chk = resume.check_resume(e.rmap, e.ident, FakeSource(e.data), e.store, mode="sample")
    assert chk.ok and chk.store_checked == 64


# ---------------------------------------------------------------- 切断・保存先エラー

def test_disconnect_stops_without_bad_marks(env):
    e = env(disconnect_after=20)
    res = e.engine().run()
    assert res.status == "SOURCE_DISCONNECTED" and not res.completed
    assert e.rmap.bytes_in(rm.BAD) == 0 and e.rmap.bytes_in(rm.NON_TRIMMED) == 0
    assert e.rmap.state_at(e.source.size - 1) == rm.UNTRIED
    last_off = e.source.reads[-1][0]
    assert e.rmap.state_at(last_off) == rm.UNTRIED
    # 保存されたマップも同じ状態
    m = rm.RescueMap.load(e.base, readonly=True)
    assert m.bytes_in(rm.BAD) == 0 and m.bytes_in(rm.FINISHED) == e.rmap.bytes_in(rm.FINISHED) > 0
    # 切断後に別の接続で再開すれば完了できる
    res = e.engine(source=FakeSource(e.data)).run()
    assert res.status == "COMPLETE" and e.store_bytes() == bytes(e.data)


def test_generic_error_with_presence_failure_is_disconnect(env):
    e = env(bad={2048 + 5}, vanish_on_error=True)
    res = e.engine().run()
    assert res.status == "SOURCE_DISCONNECTED"
    assert e.rmap.bytes_in(rm.BAD) == 0 and e.rmap.bytes_in(rm.NON_TRIMMED) == 0


class LimitedStore(RescueStore):
    limit = 10
    code = 28

    def write_at(self, offset, data):
        LimitedStore.limit -= 1
        if LimitedStore.limit < 0:
            raise OSError(LimitedStore.code, "保存先エラー（模擬）")
        return super().write_at(offset, data)


@pytest.mark.parametrize("code,status", [(28, "DISK_FULL"), (64, "DEST_DISCONNECTED"), (5, "DEST_ERROR")])
def test_destination_errors_stop_with_durable_map(env, code, status):
    e = env()
    e.store.__class__ = LimitedStore
    LimitedStore.limit, LimitedStore.code = 10, code
    res = e.engine().run()
    assert res.status == status and not res.completed
    m = rm.RescueMap.load(e.base, readonly=True)
    assert m.bytes_in(rm.BAD) == 0
    assert m.bytes_in(rm.FINISHED) == e.rmap.bytes_in(rm.FINISHED) == 10 * 64 * KIB
    e.store.__class__ = RescueStore
    res = e.engine().run()
    assert res.status == "COMPLETE" and e.store_bytes() == bytes(e.data)


# ---------------------------------------------------------------- ジョブ

class BadSectorSource(reader.Source):
    def __init__(self, base, bad):
        super().__init__(base.info, base.handles, retries=1)
        self.bad = set(bad)
        self.reads = []

    def read_sync(self, offset, addr, length, slot):
        self.reads.append((offset, length))
        if any(s in self.bad for s in range(offset // SS, (offset + length - 1) // SS + 1)):
            return 23
        return super().read_sync(offset, addr, length, slot)


def patch_open(monkeypatch, img_path, bad):
    orig = reader.open_image_files
    holder = {}

    def fake(paths, sector_size=512):
        src = orig(paths, sector_size)
        if os.path.normcase(paths[0]) == os.path.normcase(img_path):
            src = BadSectorSource(src, bad)
            holder["src"] = src
        return src
    monkeypatch.setattr(reader, "open_image_files", fake)
    return holder


def job_spec(img, tmp_path, fmt="RAW", **rescue):
    rc = {"block_size": 64 * KIB, "retries": 1, "reverse": True}
    rc.update(rescue)
    return {
        "mode": "rescue",
        "source": {"kind": "image", "mode": "image", "image_paths": [img["path"]], "label": "test.raw"},
        "output": {"format": fmt, "dest_dir": str(tmp_path / "dest"), "base_name": "RS01", "segment_size": 0,
                   "compression": "deflate", "level": 1},
        "rescue": rc,
        "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 2, "buffer_mb": 32},
        "hashes": ["md5", "sha256"], "verify": True,
        "case": {"case_number": "C-1", "evidence_number": "E-1", "examiner": "tester", "description": "d", "notes": ""},
        "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs"),
    }


def test_job_raw_no_bad_sectors(image_file, tmp_path):
    img = image_file(6 << 20)
    events = []
    r = RescueJob(job_spec(img, tmp_path, progress_interval=0), events.append).run()
    assert r["status"] == "COMPLETE", r["messages"]
    dd = tmp_path / "dest" / "RS01.dd"
    assert hashlib.md5(dd.read_bytes()).hexdigest() == img["md5"] == r["acquisition_hashes"]["md5"]
    assert r["verification"]["status"] == "PASS"
    assert not (tmp_path / "dest" / "RS01.rescue.raw").exists()
    assert (tmp_path / "dest" / ("RS01" + rm.MAP_SUFFIX)).exists()
    types = {e["type"] for e in events}
    assert {"stage", "log", "rescue_progress", "result"} <= types
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "レスキュー取得ログ" in txt and img["md5"] in txt
    data = json.load(open([f for f in r["log_files"] if f.endswith(".log.json")][0], encoding="utf-8"))
    assert data["status"] == "COMPLETE" and data["bad_ranges"] == []


def test_job_raw_with_bad_sectors(image_file, tmp_path, monkeypatch):
    img = image_file(6 << 20)
    bad = {100, 101, 4000, 9000}
    patch_open(monkeypatch, img["path"], bad)
    r = RescueJob(job_spec(img, tmp_path), lambda e: None).run()
    assert r["status"] == "COMPLETE_WITH_BAD_SECTORS", r["messages"]
    orig = open(img["path"], "rb").read()
    assert (tmp_path / "dest" / "RS01.dd").read_bytes() == expected_image(orig, bad)
    assert [(b["offset"], b["length"]) for b in r["bad_ranges"]] == [(100 * SS, 2 * SS), (4000 * SS, SS), (9000 * SS, SS)]
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "区別できません" in txt and str(4000 * SS) in txt
    assert r["verification"]["status"] == "PASS"


def test_job_e01_no_bad_sectors(image_file, tmp_path):
    img = image_file(6 << 20)
    r = RescueJob(job_spec(img, tmp_path, "E01"), lambda e: None).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["verification"]["status"] == "PASS" and r["verification"]["reader"].startswith("libewf")
    assert r["acquisition_hashes"]["md5"] == img["md5"]
    assert (tmp_path / "dest" / "RS01.E01").exists()
    assert (tmp_path / "dest" / "RS01.rescue.raw").exists()          # 自動削除しない
    assert any("削除していません" in m for m in r["messages"])


def test_job_e01_with_bad_sectors(image_file, tmp_path, monkeypatch):
    img = image_file(6 << 20)
    bad = {500, 501, 3000}
    patch_open(monkeypatch, img["path"], bad)
    r = RescueJob(job_spec(img, tmp_path, "E01"), lambda e: None).run()
    assert r["status"] == "COMPLETE_WITH_BAD_SECTORS", r["messages"]
    assert r["verification"]["status"] == "PASS"
    assert [(b["offset"], b["length"]) for b in r["bad_ranges"]] == [(500 * SS, 2 * SS), (3000 * SS, SS)]
    orig = open(img["path"], "rb").read()
    assert r["acquisition_hashes"]["md5"] == hashlib.md5(expected_image(orig, bad)).hexdigest()
    assert (tmp_path / "dest" / "RS01.rescue.raw").read_bytes() == expected_image(orig, bad)
    # E01 の error2 セクションが読み取り不能範囲を持つ（コンバート時の読み取りエラーとして渡している）
    assert r["convert_job"]["status"] == "COMPLETE_WITH_ERRORS"
    assert b"error2" in (tmp_path / "dest" / "RS01.E01").read_bytes()


def test_job_blocked_when_output_exists(image_file, tmp_path):
    img = image_file(1 << 20)
    os.makedirs(tmp_path / "dest")
    (tmp_path / "dest" / "RS01.dd").write_bytes(b"old")
    r = RescueJob(job_spec(img, tmp_path), lambda e: None).run()
    assert r["status"] == "BLOCKED"
    assert (tmp_path / "dest" / "RS01.dd").read_bytes() == b"old"
    assert not (tmp_path / "dest" / "RS01.rescue.raw").exists()


def test_job_blocked_when_space_insufficient(image_file, tmp_path):
    img = image_file(1 << 20)
    job = RescueJob(job_spec(img, tmp_path, "E01"), lambda e: None)
    job.space_lookup = lambda p: ("NTFS", 1 << 20)          # 一時 RAW + 最終イメージ分は無い
    r = job.run()
    assert r["status"] == "BLOCKED"
    assert not (tmp_path / "dest" / "RS01.rescue.raw").exists()
    assert any("空き容量不足" in i["message"] for i in r["safety"]["items"])


def test_space_is_counted_per_volume_not_per_drive_letter(image_file, tmp_path, monkeypatch):
    from simager.rescue import job as rjob
    img = image_file(1 << 20)
    spec = job_spec(img, tmp_path, "E01")
    other = str(tmp_path / "mnt" / "big")                    # a folder where another volume is mounted
    spec["output"]["destinations"] = [spec["output"]["dest_dir"], other]
    mount = os.path.normcase(str(tmp_path / "mnt"))
    _orig_key = rjob.volume_key
    from simager.winapi.fileinfo import display_path as fi_display
    monkeypatch.setattr(rjob, "volume_key", lambda p: _orig_key(p, lambda q: (
        str(tmp_path / "mnt") + "\\" if os.path.normcase(fi_display(q)).startswith(mount) else "C:\\")))
    job = RescueJob(spec, lambda e: None)
    looked = []
    job.space_lookup = lambda p: (looked.append(p), ("NTFS", 1 << 40))[1]
    items = job._space_items(1 << 20, 1 << 20)
    assert len(items) == 2 and len(looked) == 2
    assert _orig_key("C:\\a", lambda q: "C:\\") == _orig_key("C:\\b\\c", lambda q: "C:\\") == "c:"
    assert _orig_key("C:\\m\\x", lambda q: "C:\\m\\") == "c:\\m"


def test_job_records_windows_disk_timeout(image_file, tmp_path, monkeypatch):
    from simager.device import disk_timeout as dt
    from simager.rescue import job as rjob
    from test_removable_read import FakePolicyReg
    st = dt.status(FakePolicyReg(values={(dt.KEY, dt.VALUE): 20}))
    monkeypatch.setattr(rjob.disk_timeout, "status", lambda backend=None: st)
    img = image_file(1 << 20)
    patch_open(monkeypatch, img["path"], set())
    evs = []
    r = RescueJob(job_spec(img, tmp_path), evs.append).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["disk_timeout"]["seconds"] == 20 and "3 分 0 秒" in r["disk_timeout"]["text"]
    assert any(e["type"] == "log" and "待ち時間: 20 秒" in e["message"] for e in evs)
    assert "Windows の待ち時間: 20 秒" in rjob.text_report(r)


def test_job_reports_preparation_before_first_read(image_file, tmp_path, monkeypatch):
    img = image_file(1 << 20)
    patch_open(monkeypatch, img["path"], set())
    evs = []
    r = RescueJob(job_spec(img, tmp_path), evs.append).run()
    assert r["status"] == "COMPLETE", r["messages"]
    stages = [e.get("stage") for e in evs if e["type"] == "stage"]
    assert stages.index("open") < stages.index("prepare") < stages.index("rescue")
    i_prep = next(i for i, e in enumerate(evs) if e.get("stage") == "prepare")
    i_made = next(i for i, e in enumerate(evs) if e["type"] == "log" and "作成しました" in e["message"])
    first = next(e for e in evs if e["type"] == "rescue_progress")
    assert i_prep < i_made and "秒" in evs[i_made]["message"]
    assert first["pass"] == "copy1" and first["reads"] == 0


def test_preview_report_matches_job_and_writes_nothing(image_file, tmp_path):
    from simager.rescue.job import preview_report
    img = image_file(1 << 20)
    os.makedirs(tmp_path / "dest")
    (tmp_path / "dest" / "RS01.dd").write_bytes(b"old")
    spec = job_spec(img, tmp_path)
    before = json.dumps(spec, sort_keys=True)
    rep = preview_report(spec)
    assert json.dumps(spec, sort_keys=True) == before
    assert not rep.can_start
    assert sorted(os.listdir(tmp_path / "dest")) == ["RS01.dd"]
    r = RescueJob(job_spec(img, tmp_path), lambda e: None).run()
    assert r["status"] == "BLOCKED"
    assert [(i.label, i.status) for i in rep.items] == [(i["label"], i["status"]) for i in r["safety"]["items"]]
    os.remove(tmp_path / "dest" / "RS01.dd")
    assert preview_report(job_spec(img, tmp_path)).can_start
    assert os.listdir(tmp_path / "dest") == []


def test_job_cancel_then_resume_and_mismatch(image_file, tmp_path, monkeypatch):
    img = image_file(6 << 20)
    bad = {700}
    patch_open(monkeypatch, img["path"], bad)
    cancel = threading.Event()
    r = RescueJob(job_spec(img, tmp_path, progress_interval=0, sync_seconds=0),
                  lambda e: cancel.set() if e["type"] == "rescue_progress" and e.get("reads", 0) >= 20 else None,
                  cancel).run()
    assert r["status"] == "CANCELLED", r["messages"]
    assert (tmp_path / "dest" / "RS01.rescue.raw").exists() and not (tmp_path / "dest" / "RS01.dd").exists()
    mp = str(tmp_path / "dest" / ("RS01" + rm.MAP_SUFFIX))

    # 取得元が変わっていれば再開を拒否する
    img2 = image_file(6 << 20, seed=2, name="other.raw")
    spec = job_spec(img2, tmp_path, resume_map=mp)
    r2 = RescueJob(spec, lambda e: None).run()
    assert r2["status"] == "RESUME_MISMATCH", r2["messages"]
    assert not (tmp_path / "dest" / "RS01.dd").exists()

    # 同じ取得元なら再開して完了する
    r3 = RescueJob(job_spec(img, tmp_path, resume_map=mp), lambda e: None).run()
    assert r3["status"] == "COMPLETE_WITH_BAD_SECTORS", r3["messages"]
    orig = open(img["path"], "rb").read()
    assert (tmp_path / "dest" / "RS01.dd").read_bytes() == expected_image(orig, bad)
    assert r3["resume"]["reasons"] == []


@pytest.mark.parametrize("fmt", ["E01", "RAW"])
def test_job_resume_finish_now_builds_image_without_reading(image_file, tmp_path, monkeypatch, fmt):
    img = image_file(6 << 20)
    holder = patch_open(monkeypatch, img["path"], set(range(700, 740)))
    cancel = threading.Event()
    r = RescueJob(job_spec(img, tmp_path, fmt, progress_interval=0, sync_seconds=0),
                  lambda e: cancel.set() if e["type"] == "rescue_progress" and e.get("pass") == "scrape" else None,
                  cancel).run()
    assert r["status"] == "CANCELLED", r["messages"]
    mp = str(tmp_path / "dest" / ("RS01" + rm.MAP_SUFFIX))
    m = rm.RescueMap.load(str(tmp_path / "dest" / "RS01"), readonly=True)
    unread = m.bytes_in(rm.NON_SCRAPED)
    m.close()
    assert unread > 0
    mark = len(holder["src"].reads)
    r = RescueJob(job_spec(img, tmp_path, fmt, resume_map=mp, passes=[], finish_now=True), lambda e: None).run()
    assert r["status"] == "COMPLETE_WITH_BAD_SECTORS", r["messages"]
    assert r["verification"]["status"] == "PASS" and r["finished_early"]
    reads = [x for x in holder["src"].reads[mark:] if x[1] <= 64 * KIB]
    assert reads == []
    states = {b["state"] for b in r["bad_ranges"]}
    assert rm.NON_SCRAPED in states and sum(b["length"] for b in r["bad_ranges"] if b["state"] == rm.NON_SCRAPED) == unread
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "残りの範囲を読まずに取得を終了しました" in txt and "NON_SCRAPED" in txt


def test_repeated_runs_keep_one_result_log_on_top(image_file, tmp_path, monkeypatch):
    from simager.rescue.job import HISTORY_SUFFIX
    img = image_file(6 << 20)
    patch_open(monkeypatch, img["path"], set(range(700, 740)))
    dest = tmp_path / "dest"

    def spec(**kw):
        return dict(job_spec(img, tmp_path, "E01", **kw), log_dir=str(dest))
    cancel = threading.Event()
    r = RescueJob(spec(progress_interval=0, sync_seconds=0),
                  lambda e: cancel.set() if e["type"] == "rescue_progress" and e.get("pass") == "scrape" else None,
                  cancel).run()
    assert r["status"] == "CANCELLED", r["messages"]
    mp = str(dest / ("RS01" + rm.MAP_SUFFIX))
    top_txt = dest / "RS01.rescue.log.txt"
    hist = dest / ("RS01" + HISTORY_SUFFIX)
    assert "CANCELLED" in top_txt.read_text(encoding="utf-8-sig")

    job = RescueJob(spec(resume_map=mp), lambda e: None)
    job.space_lookup = lambda p: ("NTFS", 1)
    assert job.run()["status"] == "BLOCKED"
    assert "CANCELLED" in top_txt.read_text(encoding="utf-8-sig")

    r = RescueJob(spec(resume_map=mp, passes=[], finish_now=True), lambda e: None).run()
    assert r["status"] == "COMPLETE_WITH_BAD_SECTORS", r["messages"]
    txt = top_txt.read_text(encoding="utf-8-sig")
    assert "COMPLETE_WITH_BAD_SECTORS" in txt and str(hist) in txt
    assert json.loads((dest / "RS01.rescue.log.json").read_text(encoding="utf-8"))["status"] == r["status"]
    logs_on_top = sorted(f for f in os.listdir(dest) if ".log." in f or f.endswith(".txt"))
    assert logs_on_top == ["RS01.rescue.log.json", "RS01.rescue.log.txt"]
    runs = sorted(f for f in os.listdir(hist) if "_rescue_" in f)
    assert len([f for f in runs if f.endswith(".log.txt")]) == 3 and len(runs) == 6
    assert all(os.path.dirname(f) == str(hist) for f in r["convert_job"]["log_files"])
    assert r["log_files"][:2] == [str(dest / "RS01.rescue.log.json"), str(top_txt)]


def test_top_log_drops_stale_affected_list(tmp_path, monkeypatch):
    from simager.rescue import job as rjob
    from simager.rescue.job import HISTORY_SUFFIX
    monkeypatch.setattr(rjob, "text_report", lambda data: data["status"])
    spec = job_spec({"path": "x"}, tmp_path)
    os.makedirs(tmp_path / "dest")
    job = RescueJob(spec, lambda e: None)
    job._log_safe = True
    row = {"partition": 1, "fs": "NTFS", "path": "/a.txt", "stream": "", "kind": "file", "affected": 512, "size": 1024,
           "first_offset": 0, "states": ["BAD"], "inode": 5}
    job.result.update(status="CANCELLED", affected={"files": [row]})
    job._write_logs()
    top_csv = tmp_path / "logs" / "RS01.rescue.affected_files.csv"
    assert top_csv.exists() and job.result["affected"]["csv"] == str(top_csv)
    job.result.update(status="COMPLETE", affected={"files": []})
    job._write_logs()
    assert not top_csv.exists()
    assert len([f for f in os.listdir(tmp_path / "logs" / ("RS01" + HISTORY_SUFFIX)) if f.endswith(".csv")]) == 1
    assert (tmp_path / "dest" / "RS01.rescue.log.txt").exists()


def test_passthrough_not_used_for_image_sources(image_file, tmp_path):
    from simager.rescue import job as rjob
    img = image_file(1 << 20)
    r = RescueJob(job_spec(img, tmp_path, passthrough={"timeout": 5, "erc": 20}), lambda e: None).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert "物理ディスク以外" in r["passthrough"]["rounds"][0]["reason"]
    assert not any(i["label"] == "強化読み取り（パススルー）" for i in r["safety"]["items"])
    assert "[強化読み取り（パススルー）]" in rjob.text_report(r)


def test_passthrough_reads_record_sense_and_restore_erc(image_file, tmp_path, monkeypatch):
    from simager.rescue import job as rjob
    from test_passthrough import FakeDisk
    img = image_file(6 << 20)
    data = open(img["path"], "rb").read()
    dev = FakeDisk(data, bad={5000, 5001}, erc=0)
    real = rjob.ptr.attach
    monkeypatch.setattr(rjob, "PT_KINDS", ("disk", "image"))
    monkeypatch.setattr(rjob.ptr, "attach", lambda src, path, t, erc, log: real(src, path, t, erc, log,
                                                                              opener=lambda p: dev))
    spec = job_spec(img, tmp_path, "E01", passthrough={"timeout": 7, "erc": 20})
    spec["source"]["device_path"] = img["path"]
    events = []
    r = RescueJob(spec, events.append).run()
    assert r["status"] == "COMPLETE_WITH_BAD_SECTORS", r["messages"]
    assert [(b["offset"], b["length"]) for b in r["bad_ranges"]] == [(5000 * SS, 2 * SS)]
    assert {b["error_code"] for b in r["bad_ranges"]} == {rjob.pt.sense_code(3, 0x11, 0)}
    rd = r["passthrough"]["rounds"][0]
    assert rd["used"] and rd["timeout"] == 7 and "reader" not in rd
    assert (rd["erc"]["before"], rd["erc"]["set"], rd["erc"]["restored"], dev.erc) == (0, 20, True, 0)
    assert rd["sense"] and rd["reads"] > 0
    notice = [i for i in r["safety"]["items"] if i["label"] == "強化読み取り（パススルー）"]
    assert notice and notice[0]["status"] == "NOTICE" and "2.0 秒" in notice[0]["message"]
    txt = rjob.text_report(r)
    assert "SCSI 03/11/00" in txt and "元に戻した True" in txt
    assert any(e["type"] == "log" and "強化読み取り: 使用" in e["message"] for e in events)
    assert json.loads(json.dumps(report_jsonable(r)))


def test_passthrough_restores_erc_when_reading_is_cancelled(image_file, tmp_path, monkeypatch):
    from simager.rescue import job as rjob
    from test_passthrough import FakeDisk
    img = image_file(6 << 20)
    dev = FakeDisk(open(img["path"], "rb").read(), bad={700}, erc=50)
    real = rjob.ptr.attach
    monkeypatch.setattr(rjob, "PT_KINDS", ("disk", "image"))
    monkeypatch.setattr(rjob.ptr, "attach", lambda src, path, t, erc, log: real(src, path, t, erc, log,
                                                                              opener=lambda p: dev))
    spec = job_spec(img, tmp_path, passthrough={"timeout": 7, "erc": 10}, progress_interval=0)
    spec["source"]["device_path"] = img["path"]
    cancel = threading.Event()
    r = RescueJob(spec, lambda e: cancel.set() if e["type"] == "rescue_progress" and e.get("reads", 0) >= 5 else None,
                  cancel).run()
    assert r["status"] == "CANCELLED"
    assert dev.erc == 50 and r["passthrough"]["rounds"][0]["erc"]["restored"] is True


def report_jsonable(r):
    from simager.acqlog import report
    return report.jsonable(r)


def test_engine_main_dispatches_rescue_mode(image_file, tmp_path):
    import subprocess
    import sys
    img = image_file(4 << 20)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ, PYTHONPATH=os.path.join(root, "src"))
    p = subprocess.Popen([sys.executable, "-m", "simager.engine.main"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    p.stdin.write(json.dumps(job_spec(img, tmp_path)) + "\n")
    p.stdin.flush()
    res = None
    for line in p.stdout:
        ev = json.loads(line)
        if ev["type"] == "result":
            res = ev["result"]
            break
    p.stdin.close()
    p.wait(60)
    assert res["status"] == "COMPLETE" and res["verification"]["status"] == "PASS"


# ---------------------------------------------------------------- cancellation (point 3)

def test_cancel_during_read_is_clean_and_resumable(env):
    """中止は進行中の読み取りで効き、未完成のRAW/マップを残して再開可能にする。"""
    cancel = threading.Event()

    def on_read(src):
        # 1 MiB のブロックを読んでいる最中に中止要求が入った状況を模擬する
        if src.reads and src.reads[-1][0] >= MIB:
            cancel.set()
    e = env(size=4 * MIB, on_read=on_read)
    res = e.engine(passes=("copy1",), cancel=cancel).run()
    rmp = e.rmap
    assert res.status == "CANCELLED"
    assert rmp.bad_ranges(include_unfinished=False) == []   # 中止された読み取りを不良セクタにしない
    assert rmp.bytes_in(rm.BAD) == 0                   # ゼロ埋めもしない
    assert rmp.state_at(MIB) != rm.FINISHED            # 読み取り中だったブロックを取得成功にしない
    # 一時RAWとマップ（ジャーナル）が残っていること（再開可能）
    assert os.path.exists(e.store.path)
    assert os.path.exists(e.base + rm.MAP_SUFFIX) or os.path.exists(e.base + rm.JOURNAL_SUFFIX)


def test_cancel_during_error_reread_does_not_zero_fill(env):
    """不良セクタの再読込（トリム）中に中止しても、その読み取りを成功にも不良にもしない。"""
    bad = {2048 + 10}                      # 1 MiB ブロック内の 1 セクタ
    e = env(bad=bad)
    e.engine(passes=("copy1",), retries=0).run()       # NON_TRIMMED を作る
    bad_before = e.rmap.bytes_in(rm.BAD)
    assert bad_before == 0                             # copy1 では BAD はまだ付かない
    cancel = threading.Event()
    bad_off = (2048 + 10) * SS

    def on_read(src):
        # トリムが不良セクタそのものを再読込している最中（読み取りはエラーで戻る）に中止要求が入る
        if src.reads[-1] == (bad_off, SS):
            cancel.set()
    e.source.on_read = on_read
    res = e.engine(passes=("trim",), cancel=cancel, retries=0).run()
    assert res.status == "CANCELLED"
    assert e.rmap.bytes_in(rm.BAD) == 0                # 中止された読み取りのエラーを BAD にしない
    assert e.rmap.state_at(bad_off) == rm.NON_TRIMMED  # 未処理のまま残し、再開時に読み直す
    assert os.path.exists(e.store.path)                # 一時RAWは保持


def test_slow_sector_reads_are_logged_and_scrape_retry_show_eta(env):
    bad = {2048 + 10, 2048 + 50}
    e = env(bad=bad)
    e.engine(passes=("copy1", "copy2", "copy3")).run()
    clock = [0.0]

    def slow(src):
        if src.reads[-1][1] == SS:
            clock[0] += 40.0
    e.source.on_read = slow
    snaps, logs = [], []
    eng = RescueEngine(e.source, e.store, e.rmap, RescueOptions(block_size=64 * KIB, skip_min=128 * KIB,
                       progress_interval=0, sync_seconds=0.05, retries=1), progress=snaps.append,
                       log=logs.append, clock=lambda: clock[0])
    eng.run()
    slow_logs = [m for m in logs if m.startswith("応答の遅い読み取り")]
    assert any(f"位置 {MIB + 10 * SS:,} / 512 B / 40 秒 / " in m and "成功" not in m for m in slow_logs)
    assert any(f"位置 {MIB + 11 * SS:,} / 512 B / 40 秒 / 成功" in m for m in slow_logs)
    scrape = [s for s in snaps if s["pass"] == "scrape" and 0 < s["non_scraped"] < 39 * SS]
    assert scrape and all(s["eta_rough"] and s["eta_seconds"] == pytest.approx(40 * s["non_scraped"] / SS)
                          for s in scrape)
    retry = [s for s in snaps if s["pass"] == "retry1" and s["retry_pending"] == SS]
    assert retry and all(s["eta_seconds"] == pytest.approx(40) for s in retry)
    assert all(not s["eta_rough"] for s in snaps if s["pass"] in ("copy1", "trim"))


def test_scrape_eta_follows_recent_reads_when_they_turn_slow(env):
    e = env(bad=set(range(2048 + 10, 2048 + 120)))
    e.engine(passes=("copy1", "copy2", "copy3", "trim")).run()
    assert e.rmap.bytes_in(rm.NON_SCRAPED) > 60 * SS
    clock, count = [0.0], [0]

    def timed(src):
        count[0] += 1
        clock[0] += 1.0 if count[0] <= 20 else 90.0
    e.source.on_read = timed
    snaps = []
    RescueEngine(e.source, e.store, e.rmap, RescueOptions(block_size=64 * KIB, skip_min=128 * KIB, progress_interval=0,
                 sync_seconds=0.05, retries=0, passes=("scrape",)), progress=snaps.append,
                 clock=lambda: clock[0]).run()
    etas = [s["eta_seconds"] for s in snaps if s["pass"] == "scrape" and s["eta_seconds"]]
    steady = etas[30:]
    assert steady and steady == sorted(steady, reverse=True)
    assert steady[0] == pytest.approx(90.0 * [s for s in snaps if s["eta_seconds"] == steady[0]][0]["non_scraped"] / SS)


def test_a_source_disk_is_opened_unbuffered_unless_asked(monkeypatch):
    from simager.rescue import job as rjob
    seen = []
    monkeypatch.setattr(rjob.reader, "open_device", lambda path, kind, no_buffering=False: seen.append(no_buffering))
    rjob.open_source_device(r"\\.\PhysicalDrive9", {})
    rjob.open_source_device(r"\\.\PhysicalDrive9", {"perf": {}})
    rjob.open_source_device(r"\\.\PhysicalDrive9", {"perf": {"no_buffering": False}})
    assert seen == [True, True, False]
    src = open(rjob.__file__, encoding="utf-8").read()
    assert src.count("reader.open_device(") == 1 and src.count("open_source_device(") == 3


@pytest.mark.parametrize("fmt", ["RAW", "E01"])
def test_stopping_the_verification_keeps_a_complete_result_without_a_verification_line(image_file, tmp_path, fmt):
    from simager.gui.announce import outcome
    img = image_file(6 << 20)
    ev, events = threading.Event(), []

    def emit(e):
        events.append(e)
        if e.get("type") == "stage" and e.get("stage") == "verify":
            ev.set()
    r = RescueJob(job_spec(img, tmp_path, fmt), emit, verify_cancel=ev).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["verification"]["status"] == "SKIPPED" and outcome(r) == "done"
    assert r["acquisition_hashes"]["md5"] == img["md5"]
    assert (tmp_path / "dest" / ("RS01.dd" if fmt == "RAW" else "RS01.E01")).exists()
    assert any(e["type"] == "verify_skipped" for e in events)
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "SKIPPED" not in txt and "検証: " not in txt
