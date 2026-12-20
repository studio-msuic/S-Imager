"""保存したイメージの中身表示（BitLocker を鍵で復号して読む）。"""
import os
import struct

import pytest

from simager.device import bitlocker_fve as F
from simager.device import image_view as iv
from simager.device import rawfs

from test_bitlocker_fve import HDR_OFF, HDR_SECTORS, REAL, RP, SIZE, SS, VM_CASES, VM_VHD, build

WRONG_RP = "-".join(f"{11 * v:06d}" for v in (1, 2, 3, 4, 5, 6, 7, 8))


def _image(tmp_path, raw, name="vol.dd"):
    p = tmp_path / name
    p.write_bytes(raw)
    return str(p)


def _plain_view(s):
    p = s.bitlocker_parts()[0]
    k = s.keys[p.offset]
    return iv.BitLockerReader(s.reader, p.offset, p.length, k["md"], k["method"], k["fvek"]).read(0, p.length)


def _same_outside_backup(got, plain):
    hdr = slice(HDR_OFF, HDR_OFF + HDR_SECTORS * SS)
    return got[:hdr.start] == plain[:hdr.start] and got[hdr.stop:] == plain[hdr.stop:]


@pytest.mark.parametrize("method", [0x8004, 0x8005, 0x8002, 0x8003])
def test_recovery_password_decrypts_the_whole_volume(tmp_path, method):
    raw, plain, _ = build(method, clear=False, recovery=RP)
    s = iv.open_image_session(_image(tmp_path, raw))
    try:
        assert [p.fs for p in s.partitions] == ["BitLocker"] and s.locked_parts()
        with pytest.raises(rawfs.RawFsError):
            s.fs_for(s.partitions[0])
        ks = iv.KeySet()
        ks.add_text(f"回復キー: {RP}\n")
        r = s.unlock(ks)
        assert r[0]["ok"] and not s.locked_parts()
        assert "回復パスワード" in s.partitions[0].caption
        got = _plain_view(s)
        assert len(got) == SIZE and _same_outside_backup(got, plain)
    finally:
        s.close()


def test_clear_key_opens_without_any_key(tmp_path):
    raw, plain, _ = build(0x8004, clear=True)
    s = iv.open_with_nearby_keys(_image(tmp_path, raw))
    try:
        assert not s.locked_parts() and s.keys[s.partitions[0].offset]["source"] == "ClearKey"
        assert _same_outside_backup(_plain_view(s), plain)
    finally:
        s.close()


def test_key_files_saved_next_to_the_image_are_used(tmp_path):
    raw, plain, fvek = build(0x8005, clear=False, recovery=RP, seed=3)
    img = _image(tmp_path, raw, "EV01.dd")
    (tmp_path / "EV01_C.fvek").write_bytes(struct.pack("<H", 0x8005) + fvek.ljust(64, b"\0"))
    s = iv.open_with_nearby_keys(img)
    try:
        assert s.keys[s.partitions[0].offset]["source"] == "FVEK"
        assert _same_outside_backup(_plain_view(s), plain)
    finally:
        s.close()
    os.remove(tmp_path / "EV01_C.fvek")
    (tmp_path / "EV01.bitlocker.txt").write_text(f"ボリューム C:\n  回復パスワード: {RP}\n", encoding="utf-8-sig")
    s = iv.open_with_nearby_keys(img)
    try:
        assert s.keys[s.partitions[0].offset]["source"] == "RecoveryPassword"
    finally:
        s.close()


def test_wrong_keys_leave_it_locked_and_say_so(tmp_path):
    raw, _, _ = build(0x8004, clear=False, recovery=RP, seed=4)
    s = iv.open_image_session(_image(tmp_path, raw))
    try:
        ks = iv.KeySet()
        ks.add_text(WRONG_RP)
        ks.fveks.append((0x8004, bytes(64)))
        ks.fveks.append((0x8005, bytes(64)))
        r = s.unlock(ks)
        assert not r[0]["ok"] and s.locked_parts()
        assert "指定した鍵では開けませんでした" in "\n".join(s.status_lines())
        with pytest.raises(rawfs.RawFsError, match="鍵を指定"):
            s.fs_for(s.partitions[0])
    finally:
        s.close()


def test_keyset_reads_text_files_and_rejects_others(tmp_path):
    ks = iv.KeySet()
    ks.add_text("Opus5NOQ8h32yfWv", password=True)
    ks.add_text(RP + "\n" + RP)
    assert ks.passwords == ["Opus5NOQ8h32yfWv"] and ks.recovery_passwords == [RP]
    (tmp_path / "a.fvek").write_bytes(b"x" * 10)
    (tmp_path / "b.txt").write_text("no key here", encoding="utf-8")
    (tmp_path / "c.txt").write_bytes(("回復キー " + RP).encode("utf-16"))
    (tmp_path / "big.bek").write_bytes(b"\0" * (iv.MAX_KEY_FILE + 1))
    (tmp_path / "d.BEK").write_bytes(b"BEK")
    ok = [ks.add_file(str(tmp_path / n)) for n in ("a.fvek", "b.txt", "c.txt", "big.bek", "d.BEK")]
    assert ok == [False, False, True, False, True]
    assert ks.bek_files == [b"BEK"] and len(ks.problems) == 3


def test_not_an_image_says_unsupported(tmp_path):
    p = tmp_path / "x.L01"
    p.write_bytes(b"LVF\x09\x0d\x0a\xff\x00" + bytes(1000))
    with pytest.raises(rawfs.RawFsError):
        iv.open_image_session(str(p))


@pytest.mark.skipif(not os.path.exists(os.path.join(REAL, "bltest_opus.vhdx")), reason="real BitLocker VHDX not present")
def test_real_vhdx_lists_files_after_the_credentials_file_is_given():
    pytest.importorskip("pytsk3")
    s = iv.open_image_session(os.path.join(REAL, "bltest_opus.vhdx"))
    try:
        part = s.bitlocker_parts()[0]
        ks = iv.KeySet()
        assert ks.add_file(os.path.join(REAL, "opus_credentials.txt"))
        assert s.unlock(ks)[0]["ok"]
        names = [e.name for e in s.fs_for(part).list_dir()[0]]
        assert "$MFT" in names and "System Volume Information" in names
    finally:
        s.close()


@pytest.mark.skipif(not os.path.isdir(VM_VHD), reason="set SIMAGER_BL_VHD_DIR to the VHDs made by work/bitlocker_test/key/mk2b.ps1, mk3.ps1")
@pytest.mark.parametrize("name,source,method", VM_CASES)
def test_volumes_made_by_windows_show_their_files(name, source, method):
    pytest.importorskip("pytsk3")
    s = iv.open_image_session(os.path.join(VM_VHD, name + ".vhdx"))
    try:
        ks = iv.KeySet()
        for ext in ("recovery", "password"):
            p = os.path.join(REAL, "key", f"{name}.{ext}.txt")
            if os.path.exists(p):
                ks.add_text(open(p, encoding="utf-8-sig").read(), password=ext == "password")
        r = s.unlock(ks)
        k = s.keys[s.bitlocker_parts()[0].offset]
        assert r[0]["ok"] and k["source"] == source and k["method"] == method
        fs = s.fs_for(s.bitlocker_parts()[0])
        ents = {e.name: e for e in fs.list_dir()[0]}
        hello, pat = ents["hello.txt"], ents["pattern2mb.bin"]
        assert fs.read_file(hello, 0, hello.size) == f"S-Imager BitLocker key test {name}".encode()
        assert fs.read_file(pat, 0, pat.size) == bytes((i * 7) % 251 for i in range(2 << 20))
    finally:
        s.close()


def test_gui_dialog_shows_the_unlocked_volume(tmp_path, qtbot=None):
    from PySide6 import QtWidgets as QtW
    from PySide6.QtCore import QCoreApplication
    from simager.gui import image_content as ic
    app = QtW.QApplication.instance() or QtW.QApplication([])
    raw, _, _ = build(0x8004, clear=False, recovery=RP, seed=5)
    dlg = ic.ImageContentDialog(_image(tmp_path, raw))
    try:
        from PySide6.QtCore import Qt
        flags = dlg.windowFlags()
        assert flags & Qt.WindowType.WindowMaximizeButtonHint and flags & Qt.WindowType.WindowMinimizeButtonHint
        g = app.primaryScreen().availableGeometry()
        assert dlg.width() >= g.width() * 0.8 and dlg.height() >= g.height() * 0.8
        import time
        t0 = time.time()
        while dlg.tree.busy() and time.time() - t0 < 20:
            QCoreApplication.processEvents()
        QCoreApplication.processEvents()
        top = dlg.tree.tree.topLevelItem(0)
        assert top.childCount() == 1 and "鍵を指定" in top.child(0).text(0)
        assert dlg.btn_keys.isEnabled()
        ks = iv.KeySet()
        ks.add_text(RP)
        dlg.apply_keys(ks)
        t0 = time.time()
        while dlg.tree.busy() and time.time() - t0 < 20:
            QCoreApplication.processEvents()
        QCoreApplication.processEvents()
        top = dlg.tree.tree.topLevelItem(0)
        assert "回復パスワード" in top.text(0) and not dlg.btn_keys.isEnabled()
        assert "回復パスワードで復号して表示します" in dlg.status.toPlainText()
        assert RP not in dlg.status.toPlainText()
    finally:
        dlg.close()
        app.processEvents()


@pytest.mark.parametrize("fmt", ["E01", "AFF4"])
def test_acquired_image_opens_with_the_key_file_saved_beside_it(tmp_path, fmt):
    from simager.engine.job import Job
    from test_job_end_to_end import make_spec
    raw, plain, _ = build(0x8004, clear=False, recovery=RP, seed=6)
    src = _image(tmp_path, raw, "src.dd")
    spec = make_spec({"path": src}, tmp_path, fmt)
    spec["verify"] = False
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE", r["messages"]
    (tmp_path / "dest" / "EV01.bitlocker.txt").write_text(f"回復パスワード: {RP}\n", encoding="utf-8-sig")
    s = iv.open_with_nearby_keys(r["output_files"][0])
    try:
        assert not s.locked_parts()
        assert _same_outside_backup(_plain_view(s), plain)
    finally:
        s.close()
