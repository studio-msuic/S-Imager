"""イメージ復元・D2D（実ディスクの代わりにファイルへ書く）。"""
import hashlib
import os
import threading

import pytest

from simager.convert.inputs import RawInput, open_input
from simager.device.enumerate import DiskInfo, VolumeInfo
from simager.device.identity import DiskFingerprint
from simager.restore import job
from simager.safety import checks
from simager.safety.paths import Location
from simager.safety.runtime import RuntimePath

MIB = 1 << 20
TARGET = 3
SOURCE = 4


def disk(n, size, ss=512, **kw):
    d = DiskInfo(number=n, path=rf"\\.\PhysicalDrive{n}", model=f"MODEL{n}", serial=f"SER{n}", size=size,
                 logical_sector_size=ss, writable=True, unique_id_digest=f"u{n}")
    d.__dict__.update(kw)
    return d


class FileTarget:
    def __init__(self, path, corrupt_at=None):
        self.f = open(path, "r+b")
        self.writes = []
        self.corrupt_at = corrupt_at
        self.updated = False

    def write_at(self, off, buf, n):
        data = bytearray(buf.view(n))
        if off == self.corrupt_at:
            data[100] ^= 0xFF
        self.writes.append((off, n))
        self.f.seek(off)
        self.f.write(data)

    def read_at(self, off, buf, n):
        self.f.seek(off)
        buf.view(n)[:] = self.f.read(n)

    def begin_write(self, off, buf, n):
        self.write_at(off, buf, n)

    def begin_read(self, off, buf, n):
        self.read_at(off, buf, n)

    def end(self, token):
        pass

    def flush(self):
        self.f.flush()
        self.writes.append("flush")

    def update_properties(self):
        self.updated = True

    def close(self):
        self.f.close()


def test_write_places_are_checked_against_the_source_and_the_target():
    from simager.restore.job import write_place_problems
    res = Resolver({"E:": 4, "F:": 2})
    spec = {"log_dir": r"G:\logs", "work_dir": r"E:\work"}
    bad = write_place_problems(spec, 2, 4, res)
    assert len(bad) == 1 and "作業フォルダ" in bad[0] and "コピー元" in bad[0]
    assert "復元先" in write_place_problems({"log_dir": r"F:\l", "work_dir": r"G:\w"}, 2, None, res)[0]
    assert write_place_problems({"log_dir": r"G:\l", "work_dir": r"G:\w"}, 2, 4, res) == []
    assert "設定されていません" in write_place_problems({"log_dir": "", "work_dir": r"G:\w"}, 2, 4, res)[0]


class Resolver(checks.Resolver):
    def __init__(self, places):
        self.places = places

    def resolve(self, path):
        for prefix, n in self.places.items():
            if os.path.normcase(path).startswith(os.path.normcase(prefix)):
                return Location(path=path, kind="local", disk_numbers=[n])
        return Location(path=path, kind="local", disk_numbers=[9])

    def runtime_paths(self):
        return [RuntimePath("exe", r"Z:\tool\S-Imager.exe", "app")]


class Env(job.WinEnv):
    def __init__(self, tmp_path, tdisk, places=None, sysd=(), vols=(), mismatch=False, corrupt_at=None,
                 sources=None, admin=True):
        self.tdisk, self.sysd, self.vols, self.mismatch = tdisk, set(sysd), list(vols), mismatch
        self.places = places or {}
        self.sources = sources or {}
        self.admin = admin
        self.corrupt_at = corrupt_at
        self.locked = None
        self.target = None
        self.tpath = str(tmp_path / "target.bin")
        with open(self.tpath, "wb") as f:
            f.write(b"\xAA" * tdisk.size)

    def hold(self, files):
        class H:
            def close(self):
                pass
        return H()

    def is_admin(self):
        return self.admin

    def resolver(self):
        return Resolver(self.places)

    def recheck(self, fp):
        if self.mismatch:
            return "MISMATCH", ["serial: 'SER3' / 'X'"], None
        if fp["number"] == self.tdisk.number:
            return "SAME", [], self.tdisk
        return "SAME", [], self.sources[fp["number"]][0]

    def open_source_disk(self, d):
        return RawInput([self.sources[d.number][1]], d.logical_sector_size)

    def volumes(self):
        return self.vols

    def system_disks(self):
        return self.sysd

    def lock(self, paths):
        self.locked = list(paths)

        class Locks:
            def close(self):
                pass
        return Locks()

    def open_target(self, fp, ss):
        self.target = FileTarget(self.tpath, self.corrupt_at)
        return self.target

    def content(self):
        with open(self.tpath, "rb") as f:
            return f.read()


def spec(tmp_path, tdisk, src=None, src_disk=None, **kw):
    s = {"mode": "restore", "target": {"fingerprint": DiskFingerprint.from_disk(tdisk).to_dict()},
         "source": job.target_spec(tdisk, src_disk), "work_dir": str(tmp_path / "work"),
         "log_dir": str(tmp_path / "logs"), "verify": True}
    if src_disk is not None:
        s["source_disk"] = {"fingerprint": DiskFingerprint.from_disk(src_disk).to_dict()}
    else:
        s["input"] = src
    s.update(kw)
    return s


def run(s, env, cancel=None):
    ev = []
    r = job.restore(s, ev.append, cancel, env)
    return r, ev


@pytest.fixture(autouse=True)
def _no_real_log_check(monkeypatch):
    monkeypatch.setattr(checks, "safe_to_write_logs", lambda spec, *a, **k: not spec["log_dir"].endswith("on_target"))


def test_image_restore_writes_image_and_head_last(image_file, tmp_path):
    img = image_file(size=10 * MIB + 3 * 512)
    t = disk(TARGET, 24 * MIB)
    vol = VolumeInfo(guid_path="\\\\?\\Volume{1}\\", mount_points=["X:\\"], disk_numbers=[TARGET])
    env = Env(tmp_path, t, vols=[vol])
    r, ev = run(spec(tmp_path, t, img["path"]), env)
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["verification_result"] == "PASS"
    data = env.content()
    assert hashlib.sha256(data[:img["size"]]).hexdigest() == img["sha256"]
    assert r["source_evidence_stream_hashes"]["sha256"] == img["sha256"]
    assert r["readback_hashes"]["md5"] == img["md5"]
    assert data[-MIB:] == bytes(MIB)
    assert data[img["size"]:24 * MIB - MIB] == b"\xAA" * (24 * MIB - MIB - img["size"])
    w = env.target.writes
    assert w[0] == (0, 4 * MIB)
    assert w[1] == (23 * MIB, MIB) and w[2] == "flush"
    assert w[-3] == "flush" and w[-2][0] == 0 and w[-1] == "flush"
    assert env.locked == ["\\\\?\\Volume{1}"]
    assert env.target.updated
    assert any(e["type"] == "restore_progress" for e in ev)
    txt = open(r["log_files"][1], encoding="utf-8-sig").read()
    assert "復元ログ" in txt and "PASS" in txt and "X:\\" in txt


def test_zero_fill_and_padding(tmp_path):
    p = str(tmp_path / "odd.dd")
    raw = os.urandom(5 * MIB + 100)
    with open(p, "wb") as f:
        f.write(raw)
    t = disk(TARGET, 12 * MIB)
    env = Env(tmp_path, t)
    r, _ = run(spec(tmp_path, t, p, zero_fill=True), env)
    assert r["status"] == "COMPLETE", r["messages"]
    data = env.content()
    assert data[:len(raw)] == raw
    assert data[len(raw):] == bytes(len(data) - len(raw))
    assert r["write_plan"]["padding"] == 512 - 100


@pytest.mark.parametrize("kw, words", [
    ({"sysd": {TARGET}}, "Windows が入っている"),
    ({"tsize": 4 * MIB}, "小さい"),
    ({"ss": 4096}, "セクタサイズ"),
    ({"writable": False}, "書き込み禁止"),
    ({"admin": False}, "管理者"),
    ({"place_input": True}, "復元先と同じ物理ディスク"),
    ({"spanned": True}, "複数のディスク"),
])
def test_refusals_leave_target_untouched(image_file, tmp_path, kw, words):
    img = image_file(size=6 * MIB)
    t = disk(TARGET, kw.get("tsize", 16 * MIB), ss=kw.get("ss", 512), writable=kw.get("writable", True))
    places = {img["path"]: TARGET} if kw.get("place_input") else {}
    vols = [VolumeInfo(guid_path="\\\\?\\Volume{2}\\", disk_numbers=[TARGET, 5])] if kw.get("spanned") else []
    env = Env(tmp_path, t, places=places, sysd=kw.get("sysd", ()), vols=vols, admin=kw.get("admin", True))
    r, _ = run(spec(tmp_path, t, img["path"]), env)
    assert r["status"] == "BLOCKED"
    assert words in "".join(r["messages"])
    assert env.target is None and env.locked is None
    assert env.content() == b"\xAA" * t.size
    assert r["target_state"] == "復元先には何も書き込んでいません"


def test_log_dir_on_target_blocks_and_writes_no_log(image_file, tmp_path):
    img = image_file(size=2 * MIB)
    t = disk(TARGET, 8 * MIB)
    log_dir = str(tmp_path / "on_target")
    env = Env(tmp_path, t, places={log_dir: TARGET})
    r, _ = run(spec(tmp_path, t, img["path"], log_dir=log_dir), env)
    assert r["status"] == "BLOCKED"
    assert "ログ保存先" in "".join(r["messages"])
    assert not os.path.exists(log_dir)


def test_identity_mismatch_blocks(image_file, tmp_path):
    img = image_file(size=2 * MIB)
    t = disk(TARGET, 8 * MIB)
    env = Env(tmp_path, t, mismatch=True)
    r, _ = run(spec(tmp_path, t, img["path"]), env)
    assert r["status"] == "BLOCKED"
    assert "選び直して" in "".join(r["messages"])
    assert r["target"]["label"].startswith("PhysicalDrive3  MODEL3 S/N SER3")
    txt = open(r["log_files"][1], encoding="utf-8-sig").read()
    assert "（選択時の情報）" in txt and "None" not in txt
    assert env.content() == b"\xAA" * t.size


def test_cancel_leaves_blank_head(image_file, tmp_path):
    img = image_file(size=16 * MIB)
    t = disk(TARGET, 20 * MIB)
    env = Env(tmp_path, t)
    cancel = threading.Event()

    def emit(e):
        if e["type"] == "restore_progress":
            cancel.set()
    r = job.restore(spec(tmp_path, t, img["path"]), emit, cancel, env)
    assert r["status"] == "CANCELLED"
    assert env.content()[:4 * MIB] == bytes(4 * MIB)
    assert "未初期化" in r["target_state"]


def test_readback_mismatch_fails_verification(image_file, tmp_path):
    img = image_file(size=10 * MIB)
    t = disk(TARGET, 12 * MIB)
    env = Env(tmp_path, t, corrupt_at=4 * MIB)
    r, _ = run(spec(tmp_path, t, img["path"]), env)
    assert r["verification_result"] == "FAIL"
    assert any("一致しません" in w for w in r["warnings"])


def test_e01_restore_checks_stored_hash(image_file, tmp_path):
    pytest.importorskip("pyewf")
    from test_convert import make_e01
    img = image_file(size=6 * MIB)
    files = make_e01(img, str(tmp_path / "ev"))
    t = disk(TARGET, 8 * MIB)
    env = Env(tmp_path, t)
    r, _ = run(spec(tmp_path, t, files[0]), env)
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["source_format"] == "E01"
    assert r["source_stored_hash_check"] and all(c["match"] for c in r["source_stored_hash_check"])
    assert hashlib.sha256(env.content()[:img["size"]]).hexdigest() == img["sha256"]


def test_d2d_copies_source_disk(image_file, tmp_path):
    img = image_file(size=9 * MIB)
    s = disk(SOURCE, img["size"])
    t = disk(TARGET, 16 * MIB)
    env = Env(tmp_path, t, sources={SOURCE: (s, img["path"])})
    r, _ = run(spec(tmp_path, t, src_disk=s), env)
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["kind"] == "d2d" and r["source_disk"]["number"] == SOURCE
    assert r["verification_result"] == "PASS"
    assert hashlib.sha256(env.content()[:img["size"]]).hexdigest() == img["sha256"]
    assert os.path.basename(r["log_files"][0]).startswith("d2d_PhysicalDrive3_")
    assert "ディスク → ディスク" in open(r["log_files"][1], encoding="utf-8-sig").read()


def test_d2d_refuses_same_disk_and_logs_on_source(image_file, tmp_path):
    img = image_file(size=2 * MIB)
    t = disk(TARGET, 8 * MIB)
    env = Env(tmp_path, t, sources={TARGET: (t, img["path"])})
    r, _ = run(spec(tmp_path, t, src_disk=t), env)
    assert r["status"] == "BLOCKED" and "同じディスク" in "".join(r["messages"])

    s = disk(SOURCE, 2 * MIB)
    log_dir = str(tmp_path / "logs_src")
    env = Env(tmp_path, t, places={log_dir: SOURCE}, sources={SOURCE: (s, img["path"])})
    r, _ = run(spec(tmp_path, t, src_disk=s, log_dir=log_dir), env)
    assert r["status"] == "BLOCKED" and "コピー元と同じ物理ディスク" in "".join(r["messages"])


def test_log_safety_covers_target_and_source():
    sp = {"source": {"kind": "disk", "fingerprint": {"number": 3}, "extra_disk_numbers": [4]}}
    assert checks.source_spec_from_spec(sp, checks.Resolver()).disk_numbers == [3, 4]


def test_only_restore_target_opens_disks_for_write():
    root = os.path.join(os.path.dirname(__file__), "..", "src", "simager")
    hits = []
    for d, _, fs in os.walk(root):
        for f in fs:
            if f.endswith(".py"):
                p = os.path.join(d, f)
                if "GENERIC_WRITE" in open(p, encoding="utf-8").read():
                    hits.append(os.path.relpath(p, root).replace("\\", "/"))
    assert sorted(hits) == ["device/automount.py", "memory/pmem.py", "restore/target.py", "winapi/passthrough.py"]


def test_win32_write_and_read_paths_on_a_file(tmp_path):
    from simager.restore.source import DiskInput
    from simager.restore.target import DiskTarget, buffer, copy_into
    p = str(tmp_path / "dev.bin")
    with open(p, "wb") as f:
        f.write(bytes(8 * MIB))
    t = DiskTarget(p, 512).open()
    b = buffer(MIB)
    data = os.urandom(MIB - 300)
    copy_into(b, data, MIB)
    t.write_at(5 * MIB + 4096, b, MIB)
    t.flush()
    rb = buffer(MIB)
    t.read_at(5 * MIB + 4096, rb, MIB)
    assert bytes(rb.view(MIB)) == data + bytes(300)
    t.close()
    b.free()
    rb.free()
    inp = DiskInput(disk(SOURCE, 8 * MIB, path=p))
    try:
        assert inp.read(5 * MIB + 4096, MIB - 300) == data
        assert inp.read(0, 4096) == bytes(4096)
    finally:
        inp.close()


def test_real_overlapped_target_on_a_file(image_file, tmp_path):
    from simager.restore.target import DiskTarget
    img = image_file(size=37 * MIB + 512)
    t = disk(TARGET, 48 * MIB)
    env = Env(tmp_path, t)
    env.open_target = lambda fp, ss: DiskTarget(env.tpath, ss).open()
    r, _ = run(spec(tmp_path, t, img["path"], zero_fill=True), env)
    assert r["status"] == "COMPLETE" and r["verification_result"] == "PASS", r["messages"]
    data = env.content()
    assert hashlib.sha256(data[:img["size"]]).hexdigest() == img["sha256"]
    assert data[img["size"]:] == bytes(len(data) - img["size"])
    assert r["write_plan"]["readers"] == 2 and r["write_plan"]["io_depth"] == job.DEPTH


def test_ordered_reader_keeps_order_and_reports_errors():
    import random
    import time as _t
    from simager.restore.pipeline import OrderedReader
    src = os.urandom(10 * 4096 + 100)

    class Slow:
        def __init__(self, fail_at=None):
            self.fail_at = fail_at

        def read(self, off, n):
            _t.sleep(random.random() / 200)
            if off == self.fail_at:
                raise OSError("bad sector")
            return src[off:off + n]
    rd = OrderedReader([Slow(), Slow(), Slow()], len(src), 4096)
    got = b"".join(d for _o, d in rd)
    rd.close()
    assert got == src
    rd = OrderedReader([Slow(fail_at=5 * 4096), Slow(fail_at=5 * 4096)], len(src), 4096)
    with pytest.raises(OSError, match="bad sector"):
        for _ in rd:
            pass
    rd.close()


def test_io_queue_never_reuses_a_pending_buffer():
    from simager.restore.pipeline import IoQueue

    class Async:
        def __init__(self):
            self.inflight = set()
            self.log = []

        def begin_write(self, off, buf, n):
            assert id(buf) not in self.inflight or buf == "Z"
            self.inflight.add(id(buf))
            return (off, buf)

        def begin_read(self, off, buf, n):
            return self.begin_write(off, buf, n)

        def end(self, tok):
            self.inflight.discard(id(tok[1]))
            self.log.append(tok[0])
    a = Async()
    q = IoQueue(a, [bytearray(1), bytearray(1), bytearray(1)])
    for i in range(10):
        q.write(i, lambda b: None, 1)
        q.write_shared(100 + i, "Z", 1)
    order = []
    for i in range(5):
        q.read(200 + i, 1, lambda b, i=i: order.append(i))
    q.drain()
    assert order == [0, 1, 2, 3, 4]
    assert len(q.free) == 3 and not q.pending


def _aff4(tmp_path, data, bases, stored=None):
    import types
    from simager.engine.formats.aff4 import Aff4Writer
    w = Aff4Writer([str(tmp_path / b) for b in bases], len(data), 512, chunk_size=4096, chunks_per_segment=2,
                   meta={"tool": "S-Imager test"})
    w.open()
    blk = types.SimpleNamespace(data=data, offset=0)
    w.write(blk, w.prepare(blk))
    w.finalize(stored or {"md5": hashlib.md5(data).hexdigest(), "sha256": hashlib.sha256(data).hexdigest()}, [])
    return w.commit()


def test_missing_aff4_volume_never_touches_the_target(tmp_path):
    data = os.urandom(512 * 200)
    files = _aff4(tmp_path, data, ["a/Ev", "b/Ev"])
    t = disk(TARGET, 4 * MIB)
    env = Env(tmp_path, t)
    r, _ = run(spec(tmp_path, t, files[0]), env)
    assert r["status"] == "BLOCKED" and not r["target_written"] and env.target is None
    assert env.content() == b"\xAA" * t.size
    r, _ = run(spec(tmp_path, t, files[0], input_extra=[files[1]]), env)
    assert r["status"] == "COMPLETE" and r["verification_result"] == "PASS" and r["input_check_result"] == "PASS"
    assert env.content()[:len(data)] == data


def test_unreadable_input_end_never_touches_the_target(image_file, tmp_path, monkeypatch):
    img = image_file(size=6 * MIB)
    t = disk(TARGET, 16 * MIB)
    env = Env(tmp_path, t)
    real = RawInput.read

    def bad(self, off, n):
        if off + n == self.size:
            raise OSError("bad sector (test)")
        return real(self, off, n)
    monkeypatch.setattr(RawInput, "read", bad)
    r, _ = run(spec(tmp_path, t, img["path"]), env)
    assert r["status"] == "BLOCKED" and "書き込みません" in " ".join(r["messages"])
    assert env.target is None and env.content() == b"\xAA" * t.size


def test_stored_hash_mismatch_is_restored_but_input_mismatch(tmp_path):
    data = os.urandom(512 * 64)
    wrong = {"md5": "0" * 31 + "1", "sha256": hashlib.sha256(b"other").hexdigest()}
    files = _aff4(tmp_path, data, ["w/Ev"], stored=wrong)
    t = disk(TARGET, 4 * MIB)
    env = Env(tmp_path, t)
    r, _ = run(spec(tmp_path, t, files[0]), env)
    assert r["status"] == "COMPLETE" and r["verification_result"] == "PASS"
    assert r["input_check_result"] == "FAIL" and job.outcome_text(r) == job.INPUT_MISMATCH
    txt = open(r["log_files"][1], encoding="utf-8-sig").read()
    assert job.INPUT_MISMATCH in txt and "入力の照合" in txt


def test_pre_verify_refuses_a_mismatching_input_before_writing(tmp_path):
    data = os.urandom(512 * 64)
    files = _aff4(tmp_path, data, ["p/Ev"], stored={"sha256": hashlib.sha256(b"other").hexdigest()})
    t = disk(TARGET, 4 * MIB)
    env = Env(tmp_path, t)
    r, ev = run(spec(tmp_path, t, files[0], pre_verify=True), env)
    assert r["status"] == "BLOCKED" and r["input_check_result"] == "FAIL" and env.target is None
    assert env.content() == b"\xAA" * t.size


def test_pre_verify_then_write(image_file, tmp_path):
    img = image_file(size=5 * MIB)
    t = disk(TARGET, 8 * MIB)
    env = Env(tmp_path, t)
    r, ev = run(spec(tmp_path, t, img["path"], pre_verify=True), env)
    assert r["status"] == "COMPLETE" and r["input_pre_hashes"]["sha256"] == img["sha256"]
    assert r["input_check_result"] == "PASS" and job.outcome_text(r) == job.STATUS_JA["COMPLETE"]
