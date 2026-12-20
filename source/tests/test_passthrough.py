import ctypes
import os
import struct

import pytest

from simager.device import sct_erc
from simager.engine import reader as rd
from simager.rescue import passthrough_reader as ptr
from simager.winapi import kernel as k
from simager.winapi import passthrough as pt

SS = 512


def fixed_sense(key, asc, ascq):
    s = bytearray(18)
    s[0], s[2], s[7], s[12], s[13] = 0x70, key, 10, asc, ascq
    return bytes(s)


class FakeDisk(pt.Channel):
    """Emulates a disk behind IOCTL_SCSI_PASS_THROUGH_DIRECT / IOCTL_ATA_PASS_THROUGH at the struct level."""

    def __init__(self, data: bytes, bad=(), ata_ioctl=True, erc=70, erc_supported=True, smart_enabled=True,
                 unit_attention_once=False):
        super().__init__(None)
        self.data, self.bad, self.ata_ioctl = data, set(bad), ata_ioctl
        self.erc, self.erc_supported, self.smart_enabled = erc, erc_supported, smart_enabled
        self.ua = unit_attention_once
        self.sct_last = (0, 0, 0)
        self.sent = []
        self.limits = {"max_transfer": 128 * 1024, "max_pages": 33, "alignment_mask": 1}

    def identify(self):
        w = [0] * 256
        w[82] = 1
        w[85] = 1 if self.smart_enabled else 0
        w[206] = 0x09 if self.erc_supported else 0x01
        return struct.pack("<256H", *w)

    def sct_status(self):
        b = bytearray(512)
        struct.pack_into("<H", b, 0, 3)
        struct.pack_into("<HHH", b, 14, *self.sct_last)
        return bytes(b)

    def ata_exec(self, command, features, lba_low, data_out):
        """Returns (data_in, regs_out)."""
        self.sent.append(("ata", command, features))
        if command == pt.ATA_IDENTIFY:
            return self.identify(), {}
        if features == pt.SMART_READ_LOG:
            return self.sct_status(), {}
        action, function, selection, value = struct.unpack_from("<HHHH", data_out)
        self.sct_last = (0, action, function)
        if function == pt.SCT_SET_CURRENT:
            self.erc = value
            return b"", {}
        return b"", {"count": self.erc & 0xFF, "lba_low": self.erc >> 8}

    def _ioctl(self, code, buf, size):
        if code == pt.IOCTL_ATA_PASS_THROUGH:
            if not self.ata_ioctl:
                return pt.ERROR_NOT_SUPPORTED
            tf = bytes(buf.apt.CurrentTaskFile)
            out = bytes(buf.Data) if buf.apt.AtaFlags & pt.ATA_FLAGS_DATA_OUT else None
            data, regs = self.ata_exec(tf[6], tf[0], tf[2], out)
            if data:
                ctypes.memmove(buf.Data, data, 512)
            buf.apt.CurrentTaskFile[1] = regs.get("count", 0)
            buf.apt.CurrentTaskFile[2] = regs.get("lba_low", 0)
            buf.apt.CurrentTaskFile[6] = 0x50
            return 0
        assert code == pt.IOCTL_SCSI_PASS_THROUGH_DIRECT
        spt = buf.spt
        cdb = bytes(spt.Cdb[:spt.CdbLength])
        self.sent.append(("scsi", cdb[0]))
        if cdb[0] == pt.OP_READ16:
            if self.ua:
                self.ua = False
                spt.ScsiStatus = pt.CHECK_CONDITION
                ctypes.memmove(buf.Sense, fixed_sense(6, 0x29, 0), 18)
                return 0
            lba, blocks = struct.unpack_from(">QI", cdb, 2)
            assert blocks * SS == spt.DataTransferLength <= self.limits["max_transfer"]
            hit = [s for s in range(lba, lba + blocks) if s in self.bad]
            if hit:
                spt.ScsiStatus = pt.CHECK_CONDITION
                spt.DataTransferLength = 0
                ctypes.memmove(buf.Sense, fixed_sense(3, 0x11, 0), 18)
                return 0
            ctypes.memmove(spt.DataBuffer, self.data[lba * SS:(lba + blocks) * SS], blocks * SS)
            return 0
        if cdb[0] == pt.OP_SERVICE_IN16:
            ctypes.memmove(spt.DataBuffer, struct.pack(">QI", len(self.data) // SS - 1, SS) + bytes(20), 32)
            return 0
        if cdb[0] == pt.OP_ATA16:
            direction = spt.DataIn
            out = ctypes.string_at(spt.DataBuffer, 512) if direction == pt.DATA_OUT else None
            data, regs = self.ata_exec(cdb[14], cdb[4], cdb[8], out)
            if data:
                ctypes.memmove(spt.DataBuffer, data, 512)
            if cdb[2] & 0x20:
                s = bytearray(22)
                s[0], s[1], s[3], s[7] = 0x72, 0x01, 0x1D, 14
                d = s[8:22]
                d[0], d[1], d[5], d[7], d[13] = 0x09, 12, regs.get("count", 0), regs.get("lba_low", 0), 0x50
                s[8:22] = d
                spt.ScsiStatus = pt.CHECK_CONDITION
                ctypes.memmove(buf.Sense, bytes(s), len(s))
            return 0
        raise AssertionError(cdb)


class FakeSource:
    def __init__(self, data, bad=()):
        self.data, self.bad = data, set(bad)
        self.size, self.sector_size = len(data), SS
        self.cancel = None

    def read_sync(self, off, addr, n, slot):
        if any(s in self.bad for s in range(off // SS, (off + n) // SS)):
            return 23
        ctypes.memmove(addr, self.data[off:off + n], n)
        return 0


@pytest.fixture
def disk_bytes():
    return os.urandom(4 << 20)


def test_struct_layout_matches_windows_x64():
    assert ctypes.sizeof(pt.SPTD) == 56 and pt.SPTD.DataBuffer.offset == 24 and pt.SPTD.Cdb.offset == 36
    assert ctypes.sizeof(pt.APTEx) == 48 and pt.APTEx.DataBufferOffset.offset == 24
    assert pt.APTEx.CurrentTaskFile.offset == 40


@pytest.mark.parametrize("cdb", [bytes([0x2A] + [0] * 9), bytes([0x8A] + [0] * 15), bytes([0x35] + [0] * 9),
                                 bytes([0x9E, 0x11] + [0] * 14)])
def test_write_type_scsi_commands_are_refused(cdb):
    with pytest.raises(pt.NotAllowed):
        pt.check_scsi(cdb, pt.DATA_OUT)
    with pytest.raises(pt.NotAllowed):
        pt.check_scsi(cdb, pt.DATA_IN)


def test_only_sct_erc_read_timer_payload_may_be_written():
    ok = struct.pack("<HHHH", 3, 1, 1, 20) + bytes(504)
    pt.check_ata(pt.ATA_SMART, pt.SMART_WRITE_LOG, pt.SCT_LOG, pt.DATA_OUT, ok)
    for bad in (struct.pack("<HHHH", 1, 1, 1, 0) + bytes(504),        # SCT action 1 (long sector access)
                struct.pack("<HHHH", 3, 3, 1, 20) + bytes(504),       # set power-on (persistent)
                struct.pack("<HHHH", 3, 5, 1, 0) + bytes(504),        # restore manufacturer default
                struct.pack("<HHHH", 3, 1, 2, 20) + bytes(504),       # write timer
                ok[:-1] + b"\x01"):
        with pytest.raises(pt.NotAllowed):
            pt.check_ata(pt.ATA_SMART, pt.SMART_WRITE_LOG, pt.SCT_LOG, pt.DATA_OUT, bad)
    for cmd, feat, lba in ((0xCA, 0, 0), (0x35, 0, 0), (pt.ATA_SMART, pt.SMART_WRITE_LOG, 0x80), (0xEF, 0x02, 0)):
        with pytest.raises(pt.NotAllowed):
            pt.check_ata(cmd, feat, lba, pt.DATA_OUT, ok)
    with pytest.raises(pt.NotAllowed):
        pt.check_scsi(pt.sat16(0xCA, 0, 1, 0, 0, 0, pt.DATA_OUT, False), pt.DATA_OUT, ok)


def test_sense_parsing_and_description():
    assert pt.parse_sense(fixed_sense(3, 0x11, 0)) == (3, 0x11, 0)
    assert pt.parse_sense(bytes([0x72, 0x04, 0x44, 0x00, 0, 0, 0, 0])) == (4, 0x44, 0)
    code = pt.sense_code(3, 0x11, 0)
    assert pt.is_sense_code(code) and not pt.is_sense_code(23) and not pt.is_sense_code(1117)
    assert pt.describe(code).startswith("SCSI 03/11/00") and "訂正不能" in pt.describe(code)
    assert rd.error_name(code) == pt.describe(code) and rd.error_name(23) == "CRC エラー"


def test_read16_cdb():
    assert pt.read16(0x0102030405, 8) == bytes([0x88, 0, 0, 0, 0, 0x01, 0x02, 0x03, 0x04, 0x05, 0, 0, 0, 8, 0, 0])


def test_reader_chunks_maps_sense_and_retries_unit_attention(disk_bytes):
    dev = FakeDisk(disk_bytes, bad={3000}, unit_attention_once=True)
    src = FakeSource(disk_bytes)
    r = ptr.PassthroughReader(src, dev, 10, ptr.max_transfer(dev.limits, SS))
    assert r.max_bytes == 128 * 1024
    buf = k.AlignedBuffer(1 << 20)
    assert r.read_sync(0, buf.addr, 1 << 20, None) == 0
    assert bytes(buf.view(1 << 20)) == disk_bytes[:1 << 20]
    assert len([x for x in dev.sent if x == ("scsi", pt.OP_READ16)]) == 8 + 1
    err = r.read_sync(3000 * SS, buf.addr, SS, None)
    assert err == pt.sense_code(3, 0x11, 0)
    assert r.summary()["sense"] == {pt.describe(err): 1}
    buf.free()


@pytest.mark.parametrize("ata_ioctl", [True, False])
def test_sct_erc_get_set_restore(ata_ioctl, disk_bytes):
    dev = FakeDisk(disk_bytes, ata_ioctl=ata_ioctl, erc=70)
    assert sct_erc.get_read_timer(dev) == (70, "")
    assert dev.ata_mode == ("ata" if ata_ioctl else "sat")
    st = sct_erc.apply(dev, 15)
    assert (st["before"], st["set"], dev.erc) == (70, 15, 15)
    sct_erc.restore(dev, st)
    assert st["restored"] is True and dev.erc == 70
    sct_erc.restore(dev, st)
    assert dev.erc == 70


def test_sct_erc_not_set_when_unsupported_or_smart_off(disk_bytes):
    dev = FakeDisk(disk_bytes, erc_supported=False)
    st = sct_erc.apply(dev, 15)
    assert st["supported"] is False and st["set"] is None
    assert not any(x[2] == pt.SMART_WRITE_LOG for x in dev.sent if x[0] == "ata")
    dev = FakeDisk(disk_bytes, smart_enabled=False)
    st = sct_erc.apply(dev, 15)
    assert st["set"] is None and dev.erc == 70 and "SMART が無効" in st["messages"][0]


def test_attach_switches_reads_and_detach_restores(disk_bytes):
    dev = FakeDisk(disk_bytes, erc=0)
    src = FakeSource(disk_bytes)
    orig = src.read_sync
    logs = []
    rec = ptr.attach(src, r"\\.\PhysicalDrive9", 7, 12, logs.append, opener=lambda p: dev)
    assert rec["used"] and src.read_sync == rec["reader"].read_sync
    assert rec["erc"]["before"] == 0 and dev.erc == 12 and rec["max_transfer"] == 128 * 1024
    assert len([c for c in rec["checks"] if "一致" in c]) == 3
    ptr.detach(src, rec, logs.append)
    assert src.read_sync == orig and dev.erc == 0 and rec["erc"]["restored"]
    assert any("元の値" in m for m in logs)


def test_attach_falls_back_when_capacity_or_data_differ(disk_bytes):
    other = bytearray(disk_bytes)
    other[0] ^= 0xFF
    src = FakeSource(disk_bytes)
    orig = src.read_sync
    rec = ptr.attach(src, "x", 7, None, lambda m: None, opener=lambda p: FakeDisk(bytes(other)))
    assert not rec["used"] and "確かめられません" in rec["reason"] and src.read_sync == orig
    rec = ptr.attach(src, "x", 7, None, lambda m: None, opener=lambda p: FakeDisk(disk_bytes + bytes(SS)))
    assert not rec["used"] and "容量" in rec["reason"]


def test_attach_restores_erc_and_closes_when_preparation_fails(disk_bytes, monkeypatch):
    dev = FakeDisk(disk_bytes, erc=40)
    closed = []
    dev.close = lambda: closed.append(True)
    src = FakeSource(disk_bytes)
    orig = src.read_sync
    real_apply = sct_erc.apply

    def apply_then_fail(ch, value, st):
        real_apply(ch, value, st)
        assert dev.erc == 10
        raise RuntimeError("boom")
    monkeypatch.setattr(ptr.sct_erc, "apply", apply_then_fail)
    with pytest.raises(RuntimeError):
        ptr.attach(src, "x", 7, 10, lambda m: None, opener=lambda p: dev)
    assert closed and src.read_sync == orig and dev.erc == 40


def test_erc_restored_when_set_reply_is_lost(disk_bytes):
    dev = FakeDisk(disk_bytes, erc=40)
    real = sct_erc.get_read_timer
    calls = []

    def flaky(ch):
        calls.append(1)
        if len(calls) == 2:
            raise OSError("reply lost")
        return real(ch)
    st = {}
    sct_erc.get_read_timer, old = flaky, sct_erc.get_read_timer
    try:
        with pytest.raises(OSError):
            sct_erc.apply(dev, 10, st)
    finally:
        sct_erc.get_read_timer = old
    assert st["set"] is None and st["attempted"] == 10 and dev.erc == 10
    sct_erc.restore(dev, st)
    assert dev.erc == 40 and st["restored"]


class RefusingDisk(FakeDisk):
    """Takes the set command but keeps the old read timer (some bridges ignore SCT writes)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.keep = self.erc

    def __setattr__(self, name, value):
        if name == "erc" and getattr(self, "keep", None) is not None:
            value = self.keep
        super().__setattr__(name, value)


def test_a_set_that_did_not_take_is_never_recorded_as_set(disk_bytes, monkeypatch):
    dev = RefusingDisk(disk_bytes, erc=40)
    st = sct_erc.apply(dev, 10)
    assert st["set"] is None and st["attempted"] == 10 and st["restored"] is True and dev.erc == 40
    assert any("一致しません" in m for m in st["messages"])
    dev = FakeDisk(disk_bytes, erc=40)
    real_set = sct_erc.set_read_timer
    monkeypatch.setattr(sct_erc, "set_read_timer", lambda ch, v: "ABORTED" if v == 10 else real_set(ch, v))
    st = sct_erc.apply(dev, 10)
    assert st["set"] is None and st["restored"] is True and any("設定に失敗しました" in m for m in st["messages"])
    from simager.rescue.job import passthrough_summary as summ
    used = {"used": True, "timeout": 7, "erc": st}
    text, level = summ({"settings": {"timeout": 7, "erc": 10}, "rounds": [used]})
    assert "設定しませんでした" in text and "設定に失敗しました" in text and "に設定し" not in text


def test_attach_logs_a_change_only_when_it_took(disk_bytes):
    logs = []
    rec = ptr.attach(FakeSource(disk_bytes), r"\\.\PhysicalDrive9", 7, 10, logs.append,
                     opener=lambda p: RefusingDisk(disk_bytes, erc=40))
    assert rec["erc"]["set"] is None and not any("→" in m for m in logs)
    ptr.detach(FakeSource(disk_bytes), rec, logs.append) if rec.get("reader") else None


def test_result_summary_flags_fallback_and_unrestored_erc():
    from simager.rescue.job import passthrough_summary as summ
    assert summ(None) == ("", "")
    used = {"used": True, "timeout": 7, "erc": {"set": 20, "before": 0, "restored": True, "messages": []}}
    text, level = summ({"settings": {"timeout": 7, "erc": 20}, "rounds": [used]})
    assert level == "ok" and "使用" in text and "2.0 秒 に設定" in text and "0（上限なし）" in text
    text, level = summ({"settings": {"timeout": 7, "erc": None},
                        "rounds": [{"used": False, "reason": "READ CAPACITY が通りません"}]})
    assert level == "warn" and "使えず" in text and "READ CAPACITY" in text and "SCT" not in text
    text, level = summ({"settings": {"timeout": 7, "erc": 20},
                        "rounds": [used, {"used": False, "reason": "書き込み可のハンドルで開けません"}]})
    assert level == "warn" and "2 回のうち 1 回" in text
    lost = dict(used, erc={"set": 20, "before": 0, "restored": False, "messages": ["x"]})
    text, level = summ({"settings": {"timeout": 7, "erc": 20}, "rounds": [lost]})
    assert level == "error" and "戻せませんでした" in text
    text, level = summ({"settings": {"timeout": 7, "erc": 20}, "rounds": [
        dict(used, erc={"set": None, "before": None, "restored": None, "messages": ["この媒体は SCT ERC に対応していません"]})]})
    assert level == "warn" and "設定しませんでした" in text and "対応していません" in text


def test_attach_reports_when_handle_cannot_be_opened(disk_bytes):
    def deny(path):
        raise k.WinError(19, "write protected")
    src = FakeSource(disk_bytes)
    rec = ptr.attach(src, "x", 7, None, lambda m: None, opener=deny)
    assert not rec["used"] and "書き込み可" in rec["reason"]


def test_scsi_data_buffers_are_page_aligned(monkeypatch):
    seen = []

    def ioctl(self, code, b, size):
        addr = b.spt.DataBuffer
        seen.append((addr, b.spt.DataIn, b.spt.DataTransferLength))
        if b.spt.DataIn == pt.DATA_IN:
            ctypes.memmove(addr, b"\x5a" * b.spt.DataTransferLength, b.spt.DataTransferLength)
        else:
            seen.append(ctypes.string_at(addr, b.spt.DataTransferLength))
        return 0
    monkeypatch.setattr(pt.Channel, "_ioctl", ioctl)
    ch = pt.Channel(None)
    try:
        r = ch.scsi(bytes([0x12, 0, 0, 0, 36, 0]), pt.DATA_IN, 36)
        assert r.data == b"\x5a" * 36
        payload = struct.pack("<HHHH", pt.SCT_ERC, pt.SCT_GET_CURRENT, pt.SCT_READ_TIMER, 0) + bytes(504)
        ch.scsi(pt.sat16(pt.ATA_SMART, pt.SMART_WRITE_LOG, 1, pt.SCT_LOG, 0x4F, 0xC2, pt.DATA_OUT, False), pt.DATA_OUT,
                data_out=payload)
    finally:
        ch.close()
    assert seen[0][0] % 4096 == 0 and seen[1][0] % 4096 == 0
    assert seen[2] == payload
