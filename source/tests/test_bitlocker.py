"""BitLocker key capture, notices, choice and plan execution with a fake provider (no admin, no real BitLocker)."""
import base64
import copy
import hashlib
import json
from types import SimpleNamespace
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_memory import SIZE, Resolver as MemResolver, env, mem_spec  # noqa: E402,F401
import fake_pmem  # noqa: E402,F401

from simager.acqlog import report  # noqa: E402
from simager.device import bitlocker_keys as bk  # noqa: E402
from simager.device import bitlocker_plan as bp  # noqa: E402
from simager.device.bitlocker_check import check_with_memory as REAL_CHECK_WITH_MEMORY  # noqa: E402
from simager.engine import job as jobmod  # noqa: E402
from simager.engine import reader  # noqa: E402
from simager.engine.job import Job  # noqa: E402
from simager.memory import job as memjob  # noqa: E402
from simager.safety import checks  # noqa: E402
from simager.safety.paths import Location  # noqa: E402

G_C = "\\\\?\\Volume{11111111-1111-1111-1111-111111111111}\\"
G_D = "\\\\?\\Volume{22222222-2222-2222-2222-222222222222}\\"
G_E = "\\\\?\\Volume{33333333-3333-3333-3333-333333333333}\\"
G_F = "\\\\?\\Volume{44444444-4444-4444-4444-444444444444}\\"
G_G = "\\\\?\\Volume{55555555-5555-5555-5555-555555555555}\\"
G_H = "\\\\?\\Volume{66666666-6666-6666-6666-666666666666}\\"
PID_NUM = "{AAAAAAAA-1111-2222-3333-444444444444}"
PID_EXT = "{BBBBBBBB-1111-2222-3333-444444444444}"
PID_TPM = "{CCCCCCCC-1111-2222-3333-444444444444}"
EXT_KEY = bytes([0x7A, 0x13, 0xC4, 0x99, 0x5E, 0x02, 0xF1, 0x6B] * 4)


def make_pw(seed: int) -> str:
    return "-".join(f"{11 * (1000 + seed * 977 + i * 4231):06d}" for i in range(8))


PW_C = make_pw(1)
PW_D = make_pw(2)


def rec(letter, guid, *, conv=1, prot=1, lock=0, pct=100, protectors=(), errors=()):
    return {"device_id": guid, "drive_letter": letter, "persistent_volume_id": "PV-" + letter, "volume_type": 1,
            "protection_status": prot, "conversion_status": conv, "encryption_percentage": pct, "lock_status": lock,
            "encryption_method": 7, "protectors": [dict(p) for p in protectors], "errors": list(errors)}


def p_num(pid, pw):
    return {"id": pid, "type": 3, "name": "回復パスワード", "numerical_password": pw, "external_key": None, "errors": []}


def p_ext(pid, key):
    return {"id": pid, "type": 2, "name": "外部キー", "numerical_password": None, "external_key": key, "errors": []}


def p_tpm(pid):
    return {"id": pid, "type": 1, "name": "TPM", "numerical_password": None, "external_key": None, "errors": []}


class FakeProvider:
    name = "FAKE"

    def __init__(self, records, admin=True, error=None):
        self.records, self.admin, self.error = records, admin, error
        self.calls = []

    def is_admin(self):
        return self.admin

    def read_all(self, select=None, secrets=True):
        self.calls.append(secrets)
        if self.error:
            raise bk.ProviderError(self.error)
        out = []
        for r in self.records:
            if select and not select(r["device_id"], r["drive_letter"]):
                continue
            r = copy.deepcopy(r)
            if not secrets or r["lock_status"] == 1:
                for p in r["protectors"]:
                    p["numerical_password"] = p["external_key"] = None
            out.append(r)
        return out


def target(guid, letter, size=1 << 30, **kw):
    t = {"guid_path": guid, "mount_points": [letter + ":\\"], "label": "", "size": size, "hint_encrypted": None}
    t.update(kw)
    return t


# ---------------------------------------------------------------- recovery password
def test_recovery_password_validation():
    assert bk.validate_recovery_password(PW_C) == (True, "")
    ok_max = "-".join(["720885"] * 8)
    assert bk.validate_recovery_password(ok_max)[0]
    assert not bk.validate_recovery_password("-".join(["720896"] * 8))[0]         # 11 * 65536
    assert not bk.validate_recovery_password("-".join(["000012"] * 8))[0]         # not divisible by 11
    assert not bk.validate_recovery_password("-".join(["000011"] * 7))[0]         # 7 groups
    assert not bk.validate_recovery_password("-".join(["00001a"] * 8))[0]
    assert not bk.validate_recovery_password("-".join(["0000110"] * 8))[0]        # 7 digits
    assert not bk.validate_recovery_password("")[0]


def test_invalid_recovery_password_is_recorded_as_failure_and_not_saved(tmp_path):
    bad = "-".join(["000012"] * 8)
    prov = FakeProvider([rec("C:", G_C, protectors=[p_num(PID_NUM, bad)])])
    msgs = []
    r = bk.run_capture([target(G_C, "C")], str(tmp_path), "EV", {}, msgs.append, prov)
    text = open(r["file"], encoding="utf-8-sig").read()
    assert bad not in text and "回復パスワード : 取得できませんでした" in text
    assert any("回復パスワード" in f and PID_NUM in f for f in r["failures"])
    p = r["volumes"][0]["protectors"][0]
    assert p["numerical_pw_captured"] is False and p["numerical_pw_valid"] is False


# ---------------------------------------------------------------- key files
def test_key_file_content_and_bek(tmp_path):
    prov = FakeProvider([rec("C:", G_C, protectors=[p_tpm(PID_TPM), p_num(PID_NUM, PW_C), p_ext(PID_EXT, EXT_KEY)])])
    msgs = []
    case = {"case_number": "C-7", "evidence_number": "E-3", "examiner": "tester", "description": "pc", "notes": ""}
    r = bk.run_capture([target(G_C, "C")], str(tmp_path / "dest"), "EV01", case, msgs.append, prov)
    f = tmp_path / "dest" / "EV01.bitlocker.txt"
    assert r["file"] == str(f)
    raw = f.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    for want in (PW_C, PID_NUM, "事件番号: C-7", "コンピューター名:", "取得日時:", G_C, "PV-C", "NumericalPassword",
                 "ExternalKey", "TPM", "ロック解除", "完全に暗号化済み", "XTS-AES-256", "回復パスワード : " + PW_C):
        assert want in text, want
    bek = tmp_path / "dest" / f"EV01.{PID_EXT}.BEK"
    assert bek.read_bytes() == EXT_KEY and r["bek_files"][0]["sha256"] == hashlib.sha256(EXT_KEY).hexdigest()
    assert r["file_sha256"] == hashlib.sha256(raw).hexdigest()
    assert any("回復キーを別ファイルに保存: " + str(f) in m and r["file_sha256"] in m for m in msgs)


def test_key_files_are_never_overwritten(tmp_path):
    prov = FakeProvider([rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C), p_ext(PID_EXT, EXT_KEY)])])
    first = bk.run_capture([target(G_C, "C")], str(tmp_path), "EV", {}, lambda m: None, prov)
    before = open(first["file"], "rb").read()
    second = bk.run_capture([target(G_C, "C")], str(tmp_path), "EV", {}, lambda m: None, prov)
    assert second["file"] != first["file"] and second["file"].endswith(".bitlocker_2.txt")
    assert open(first["file"], "rb").read() == before
    assert any("BEK ファイルを作成できません" in f for f in second["failures"])       # the BEK already exists


def test_locked_tpm_conversion_suspended_states(tmp_path):
    recs = [rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C)]),
            rec("D:", G_D, lock=1, protectors=[p_num(PID_EXT, PW_D)]),
            rec("E:", G_E, protectors=[p_tpm(PID_TPM)]),
            rec("F:", G_F, conv=2, pct=40, prot=0, protectors=[p_tpm(PID_TPM)]),
            rec("G:", G_G, prot=0, protectors=[p_tpm(PID_TPM), p_num(PID_NUM, PW_D)])]
    prov = FakeProvider(recs)
    targets = [target(g, c) for g, c in ((G_C, "C"), (G_D, "D"), (G_E, "E"), (G_F, "F"), (G_G, "G"))]
    r = bk.run_capture(targets, str(tmp_path), "EV", {}, lambda m: None, prov)
    text = open(r["file"], encoding="utf-8-sig").read()
    assert PW_C in text and PW_D in text                 # D is locked but G (suspended) is readable
    d = next(v for v in r["volumes"] if v["volume"] == "D:\\")
    assert d["lock_status"] == 1 and d["protectors"][0]["numerical_pw_captured"] is False
    assert any("D:\\" in f and "ロックされている" in f for f in r["failures"])
    e = next(v for v in r["volumes"] if v["volume"] == "E:\\")
    assert [p["type_text"] for p in e["protectors"]] == ["TPM"]
    f = next(v for v in r["volumes"] if v["volume"] == "F:\\")
    assert f["conversion_text"] == "暗号化中" and f["encryption_percentage"] == 40


def test_provider_failure_and_not_admin_are_recorded(tmp_path):
    for prov, why in ((FakeProvider([], error="WMI に接続できません"), "WMI に接続できません"),
                      (FakeProvider([], admin=False), "管理者権限がありません")):
        r = bk.run_capture([target(G_C, "C")], str(tmp_path), "EV", {}, lambda m: None, prov)
        assert r["file"] is None and r["volumes"][0]["state"] == "UNDETERMINED" and why in r["volumes"][0]["reason"]
        assert any(why in f for f in r["failures"])
    assert not list(tmp_path.glob("*.bitlocker*"))


def test_memory_scope_captures_every_bitlocker_volume_only(tmp_path):
    recs = [rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C)]), rec("X:", G_E, conv=0, prot=0)]
    r = bk.run_capture(None, str(tmp_path), "RAM", {}, lambda m: None, FakeProvider(recs))
    assert [v["volume"] for v in r["volumes"]] == ["C:\\"] and PW_C in open(r["file"], encoding="utf-8-sig").read()


def test_powershell_json_is_parsed_and_validated():
    js = json.dumps([{"MountPoint": "C:", "VolumeType": "OperatingSystem", "VolumeStatus": "FullyEncrypted",
                      "ProtectionStatus": "On", "LockStatus": "Unlocked", "EncryptionMethod": "XtsAes128",
                      "EncryptionPercentage": 100,
                      "KeyProtector": [{"Id": PID_NUM, "Type": "RecoveryPassword", "RecoveryPassword": PW_C},
                                       {"Id": PID_TPM, "Type": "Tpm", "RecoveryPassword": ""}]}])
    recs = bk.parse_powershell(js)
    assert recs[0]["conversion_status"] == 1 and recs[0]["encryption_method"] == 6
    assert [p["type"] for p in recs[0]["protectors"]] == [3, 1]
    states, _ = bk.read_states([target(G_C, "C")], FakeProvider(recs), True)
    assert states[0].protectors[0].numerical_password == PW_C and states[0].has_numerical
    assert bk.parse_powershell("") == []


def test_powershell_mount_points_give_the_letter_and_the_volume_guid(monkeypatch):
    gpath = "\\\\?\\Volume{12345678-1234-1234-1234-123456789abc}\\"
    assert bk.ps_mount_points(["E:", gpath]) == (gpath, "E:")
    assert bk.ps_mount_points(gpath.rstrip("\\")) == (gpath, "")
    assert bk.ps_mount_points("C:") == ("", "C:")
    js = json.dumps([{"MountPoint": [gpath], "VolumeType": "Data", "VolumeStatus": "FullyEncrypted",
                      "ProtectionStatus": "On", "LockStatus": "Locked", "EncryptionMethod": "XtsAes128",
                      "EncryptionPercentage": 100, "KeyProtector": []}])
    rec = bk.parse_powershell(js)[0]
    assert rec["device_id"] == gpath and rec["drive_letter"] == "" and bk.PS_NO_GUID not in rec["errors"]
    rec = bk.parse_powershell(js.replace(json.dumps(gpath), json.dumps("C:")))[0]
    assert rec["device_id"] == "" and bk.PS_NO_GUID in rec["errors"]
    import subprocess
    out = SimpleNamespace(returncode=0, stdout=js.replace(json.dumps(gpath), json.dumps("C:")).encode(), stderr=b"")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: out)
    monkeypatch.setattr(bk.k, "volume_guid_for_mount_point", lambda m: gpath)
    rec = bk.PowerShellProvider().read_all()[0]
    assert rec["device_id"] == gpath and bk.PS_NO_GUID not in rec["errors"]


def test_unknown_encryption_method_keeps_the_raw_value():
    assert bk.method_text(7) == "XTS-AES-256" and bk.method_text(None) == "不明"
    assert bk.method_text(9) == "不明（値 9）"
    js = json.dumps({"MountPoint": "C:", "VolumeType": "OperatingSystem", "VolumeStatus": "FullyEncrypted",
                     "ProtectionStatus": "On", "LockStatus": "Unlocked", "EncryptionMethod": "NewMethod",
                     "EncryptionPercentage": 100, "KeyProtector": []})
    rec = bk.parse_powershell(js)[0]
    assert rec["encryption_method"] is None
    assert any("NewMethod" in e for e in rec["errors"])
    known = bk.parse_powershell(js.replace("NewMethod", "XtsAes256"))[0]
    assert known["encryption_method"] == 7 and not any("既知の値" in e for e in known["errors"])


# ---------------------------------------------------------------- normal logs never contain the secrets
def secret_strings():
    return [PW_C, PW_C.replace("-", ""), EXT_KEY.hex(), EXT_KEY.hex().upper(), base64.b64encode(EXT_KEY).decode(),
            repr(EXT_KEY), str(list(EXT_KEY)), PW_D]


def all_log_text(r, extra_dirs=()):
    out = []
    for f in r["log_files"]:
        out.append(open(f, encoding="utf-8-sig").read())
    for d in extra_dirs:
        for name in os.listdir(d):
            if name.endswith((".txt", ".json")) and ".bitlocker" not in name:
                out.append(open(os.path.join(d, name), encoding="utf-8-sig").read())
    return "\n".join(out)


class Fakes:
    def __init__(self, monkeypatch, tmp_path, image_file, provider):
        self.opened = []
        self.disk = image_file(6 << 20, seed=1, name="disk.raw")
        self.v1 = image_file(3 << 20, seed=2, name="vol_c.raw")
        self.v2 = image_file(2 << 20, seed=3, name="vol_x.raw")
        self.paths = {"VOL1": self.v1["path"], "VOL2": self.v2["path"]}
        self.fail_open = set()
        real_build = jobmod.build_source_spec

        def fake_build(spec):
            s = spec["source"]
            if s["kind"] == "volume":
                return checks.SourceSpec("image", s["label"], [], image_paths=[self.paths[s["device_path"]]],
                                         identity_status=checks.SAFE), []
            return real_build(spec)

        def fake_open(path, kind, no_buffering=False):
            self.opened.append(path)
            if path in self.fail_open:
                raise OSError(f"cannot open {path}")
            return reader.open_image_files([self.paths[path]], 512)
        real_img = reader.open_image_files

        def spy_img(paths, ss=512):
            self.opened.append(os.path.basename(paths[0]))
            return real_img(paths, ss)
        monkeypatch.setattr(jobmod, "build_source_spec", fake_build)
        monkeypatch.setattr(reader, "open_device", fake_open)
        monkeypatch.setattr(reader, "open_image_files", spy_img)
        monkeypatch.setattr(bk, "default_provider", lambda: provider)
        self.tmp = tmp_path

    @property
    def devs(self):
        return [x for x in self.opened if x in ("disk.raw", "VOL1", "VOL2")]

    def spec(self, mode, keys=True, fmt="E01", size_gb=1000, place=True):
        def vol(guid, letter, img, dev, suffix, off, ln):
            size = img["size"]
            return {"guid_path": guid, "mount_points": [letter + ":\\"] if letter else [], "label": "", "size": size,
                    "suffix": suffix, "offset": off if place else None, "length": ln if place else None,
                    "source": {"kind": "volume", "mode": "volume_bitlocker", "device_path": dev, "volume_fingerprint": {},
                               "member_fingerprints": [], "size": size, "label": (letter + ":\\ [NTFS]") if letter else dev,
                               "buses": [], "model": "", "serial": "", "bitlocker_text": "x", "locked": False}}
        spec = {
            "source": {"kind": "image", "mode": "image", "image_paths": [self.disk["path"]], "label": "disk.raw",
                       "size": self.disk["size"]},
            "output": {"format": fmt, "dest_dir": str(self.tmp / "dest"), "base_name": "EV01", "segment_size": 0,
                       "compression": "deflate", "level": 1},
            "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 2, "buffer_mb": 32},
            "hashes": ["md5", "sha256"], "verify": True,
            "case": {"case_number": "C-1", "evidence_number": "E-1", "examiner": "tester", "description": "d", "notes": ""},
            "work_dir": str(self.tmp / "work"), "log_dir": str(self.tmp / "logs"),
            "bitlocker_keys": keys,
            "bitlocker_targets": [target(G_C, "C"), target(G_E, "E")],
        }
        if mode:
            spec["bitlocker_plan"] = {"choice": bp.AUTO, "mode": mode, "size_gb": size_gb, "disk_size": self.disk["size"],
                                      "volumes": [vol(G_C, "C", self.v1, "VOL1", "C", *C_PLACE),
                                                  vol(G_E, "", self.v2, "VOL2", "vol2", *E_PLACE)]}
        return spec

    def keys(self, c, e):
        """Result of the key check of C: and E: (VERIFIED / NOT_FOUND / ...)."""
        from simager.device import bitlocker_check as bc
        out = [{"volume": n, "guid": g, "status": st, "source": "RecoveryPassword" if st == "VERIFIED" else None}
               for n, g, st in (("C:\\", G_C, c), ("E:\\", G_E, e)) if st]
        self.mp.setattr(bc, "check_with_memory", lambda *a, **k: [dict(x) for x in out])

    def disk_md5(self, off, ln):
        with open(self.disk["path"], "rb") as f:
            f.seek(off)
            return hashlib.md5(f.read(ln)).hexdigest()


KiB, MiB = 1 << 10, 1 << 20
C_PLACE = (512 * KiB, 3 * MiB)
E_PLACE = (4 * MiB, 3 * MiB // 2)


@pytest.fixture
def fakes(monkeypatch, tmp_path, image_file):
    prov = FakeProvider([rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C), p_ext(PID_EXT, EXT_KEY)]),
                         rec("E:", G_E, protectors=[p_tpm(PID_TPM)])])
    f = Fakes(monkeypatch, tmp_path, image_file, prov)
    f.provider, f.mp = prov, monkeypatch
    f.keys("VERIFIED", "NOT_FOUND")
    return f


def test_physical_job_writes_keys_to_separate_file_and_not_to_logs(fakes, tmp_path):
    events = []
    r = Job(fakes.spec(None), events.append).run()
    assert r["status"] == "COMPLETE", r["messages"]
    dest = tmp_path / "dest"
    assert PW_C in (dest / "EV01.bitlocker.txt").read_text(encoding="utf-8-sig")
    assert (dest / f"EV01.{PID_EXT}.BEK").read_bytes() == EXT_KEY
    body = all_log_text(r, [tmp_path / "logs", dest])
    for s in secret_strings():
        assert s not in body, s
    js = json.load(open([f for f in r["log_files"] if f.endswith(".json")][0], encoding="utf-8"))
    assert js["bitlocker"]["file"] == str(dest / "EV01.bitlocker.txt")
    assert js["bitlocker"]["file_sha256"] == hashlib.sha256((dest / "EV01.bitlocker.txt").read_bytes()).hexdigest()
    prot = js["bitlocker"]["volumes"][0]["protectors"]
    assert {p["protector_id"] for p in prot} == {PID_NUM, PID_EXT}
    assert next(p for p in prot if p["protector_id"] == PID_NUM)["numerical_pw_captured"] is True
    txt = [f for f in r["log_files"] if f.endswith(".txt")][0]
    t = open(txt, encoding="utf-8-sig").read()
    assert "回復キーを別ファイルに保存: " + str(dest / "EV01.bitlocker.txt") + "（SHA-256: " + js["bitlocker"]["file_sha256"] in t
    assert PID_NUM in t and "[BitLocker 回復キー]" in t
    stages = [e["stage"] for e in events if e["type"] == "stage"]
    assert stages.index("bitlocker") < stages.index("open")
    assert js["spec"]["bitlocker_keys"] is True              # the checkbox state is kept in the log


def test_bitlocker_step_is_off_without_the_flag_and_failure_does_not_stop(fakes, tmp_path, monkeypatch):
    r = Job(fakes.spec(None, keys=False), lambda e: None).run()
    assert r["status"] == "COMPLETE" and "bitlocker" not in r
    assert not list((tmp_path / "dest").glob("*.bitlocker*"))
    monkeypatch.setattr(bk, "default_provider", lambda: FakeProvider([], error="WMI 失敗"))
    spec = fakes.spec(None)
    spec["output"]["base_name"] = "EV02"
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE" and any("WMI 失敗" in f for f in r["bitlocker"]["failures"])


def test_memory_job_captures_keys_after_the_image(env, monkeypatch):
    prov = FakeProvider([rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C), p_ext(PID_EXT, EXT_KEY)])])
    monkeypatch.setattr(bk, "default_provider", lambda: prov)
    from simager.memory import job as memjob
    tmp = env["tmp"]
    spec = mem_spec(tmp, bitlocker_keys=True)
    events = []
    r = memjob.MemoryJob(spec, events.append, None, env["resolver"]).run()
    assert r["status"] == "COMPLETE", r["messages"]
    stages = [e["stage"] for e in events if e["type"] == "stage"]
    assert stages.index("memory") < stages.index("bitlocker")
    assert PW_C in (tmp / "dest" / "RAM01.bitlocker.txt").read_text(encoding="utf-8-sig")
    body = all_log_text(r)
    for s in secret_strings():
        assert s not in body
    assert "[BitLocker 回復キー]" in body and "回復キーを別ファイルに保存" in body


def test_embedded_memory_step_does_not_capture(env, monkeypatch):
    prov = FakeProvider([rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C)])])
    monkeypatch.setattr(bk, "default_provider", lambda: prov)
    from simager.memory import job as memjob
    spec = {"output": {"dest_dir": str(env["tmp"] / "d"), "base_name": "X"}, "work_dir": str(env["tmp"] / "w"),
            "log_dir": str(env["tmp"] / "l"), "memory_first": {"enabled": True}, "bitlocker_keys": True, "case": {}}
    assert "bitlocker_keys" not in memjob.embedded_spec(spec)


class LogicalResolver(checks.Resolver):
    def __init__(self, src_root):
        self.src = os.path.normcase(str(src_root))

    def resolve(self, path):
        p = os.path.normcase(os.path.abspath(path))
        mine = p.startswith(self.src)
        return Location(path=path, kind="local", disk_numbers=[90 if mine else 91],
                        volume_guid=G_C if mine else G_E)

    def runtime_paths(self):
        return [checks.runtime.RuntimePath("exe", "C:\\prog\\S-Imager.exe", "app")]

    def is_admin(self):
        return False


def test_logical_job_captures_keys_of_the_volume_holding_the_sources(tmp_path, monkeypatch):
    from simager.device import enumerate as en
    from simager.logical.job import LogicalJob
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_bytes(b"hello" * 100)
    prov = FakeProvider([rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C)]), rec("E:", G_E, protectors=[p_num(PID_EXT, PW_D)])])
    monkeypatch.setattr(bk, "default_provider", lambda: prov)
    monkeypatch.setattr(en, "query_volume", lambda g: en.VolumeInfo(guid_path=g, mount_points=["C:\\"], size=1 << 30))
    spec = {"mode": "logical", "sources": [str(src)], "bitlocker_keys": True,
            "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "LOG01", "compression": "deflate", "level": 1},
            "perf": {"auto_tune": False, "buffer_mb": 256}, "hashes": ["md5", "sha256"], "verify": False,
            "case": {"case_number": "C-1"}, "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs")}
    r = LogicalJob(spec, lambda e: None, resolver=LogicalResolver(src)).run()
    assert r["status"] == "COMPLETE", r["messages"]
    text = (tmp_path / "dest" / "LOG01.bitlocker.txt").read_text(encoding="utf-8-sig")
    assert PW_C in text and PW_D not in text                 # the other volume is not a target
    body = all_log_text(r)
    assert PW_C not in body and "[BitLocker 回復キー]" in body


# ---------------------------------------------------------------- safety rows / levels
def evaluate(recs, targets, **kw):
    return bp.evaluate(targets, FakeProvider(recs, **kw))


def msgs(items):
    return [i.message for i in items]


def test_notice_rows_for_each_state():
    recs = [rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C)]),
            rec("D:", G_D, lock=1, protectors=[p_num(PID_NUM, PW_D)]),
            rec("E:", G_E, protectors=[p_tpm(PID_TPM)]),
            rec("F:", G_F, conv=2, pct=40, prot=0, protectors=[p_tpm(PID_TPM)]),
            rec("G:", G_G, prot=0, protectors=[p_tpm(PID_TPM), p_num(PID_NUM, PW_D)])]
    targets = [target(g, c) for g, c in ((G_C, "C"), (G_D, "D"), (G_E, "E"), (G_F, "F"), (G_G, "G"))]
    states, items = evaluate(recs, targets)
    by = {i.label: i for i in items}
    assert set(by) == {"D:\\", "E:\\", "F:\\"}                  # C ok, G is suspended (log only)
    assert all(i.status == checks.NOTICE and i.category == "BitLocker" for i in items)
    assert by["D:\\"].message == ("ロックされているため、中身は取得できません（物理イメージは暗号化されたままになります）。"
                                  "回復パスワードを別途入手してください")
    assert by["E:\\"].message == ("回復パスワードが設定されていません。ディスクの取得では、メモリから鍵を探し、"
                                  "見つからないときはこのボリュームを Windows が復号した状態で取得します")
    assert by["F:\\"].message == ("暗号化（または復号）の途中です（進捗 40%）。"
                                  "ディスクの取得では、このボリュームを Windows が復号した状態で取得します")
    g = next(s for s in states if s.guid_path == G_G)
    assert "保護がオフ" in " ".join(g.notices)                    # recorded in the log, not shown
    assert not any(i.label == "G:\\" for i in items)


def test_passwords_are_not_read_for_the_safety_check():
    prov = FakeProvider([rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C)])])
    states, items = bp.evaluate([target(G_C, "C")], prov)
    assert prov.calls == [False] and items == []
    assert states[0].protectors[0].numerical_password is None


def test_the_notice_says_the_key_is_not_searched_in_memory_when_memory_is_not_taken(monkeypatch):
    recs = [rec("E:", G_E, protectors=[p_tpm(PID_TPM)]), rec("F:", G_F, conv=2, pct=40, protectors=[p_tpm(PID_TPM)])]
    _s, items = evaluate(recs, [target(G_E, "E"), target(G_F, "F")])
    before = [(i.label, i.message) for i in items]
    assert (("E:\\", bp.MSG_NO_RECOVERY) in before and any(lb == "F:\\" and m != bp.MSG_NO_RECOVERY for lb, m in before))
    assert bp.without_memory(items) is items
    assert [(i.label, i.message) for i in items] == [
        (lb, bp.MSG_NO_RECOVERY_NO_MEMORY if m == bp.MSG_NO_RECOVERY else m) for lb, m in before]
    assert "メモリ" not in bp.MSG_NO_RECOVERY_NO_MEMORY and "メモリから鍵を探し" in bp.MSG_NO_RECOVERY

    monkeypatch.setattr(bp, "notice_items", lambda targets: [checks.CheckItem("BitLocker", "E:\\", checks.NOTICE,
                                                                              bp.MSG_NO_RECOVERY)])
    for on, scan, want in ((True, None, bp.MSG_NO_RECOVERY), (False, True, bp.MSG_NO_RECOVERY),
                           (False, None, bp.MSG_NO_RECOVERY_NO_MEMORY), (None, None, bp.MSG_NO_RECOVERY_NO_MEMORY)):
        spec = {"source": {"kind": "disk"}, "bitlocker_targets": [{"guid_path": G_E}]}
        if on is not None:
            spec["memory_first"] = {"enabled": on}
        if scan is not None:
            spec["scan_memory"] = scan
        job = Job.__new__(Job)
        job.spec = spec
        assert [i.message for i in job._bitlocker_notices()] == [want]


def test_undetermined_is_notice_and_grouped():
    t = [target(G_C, "C"), target(G_D, "D")]
    for kw, why in (({"admin": False}, "管理者権限がありません"), ({"error": "WMI 失敗"}, "WMI 失敗")):
        _s, items = evaluate([], t, **kw)
        assert len(items) == 1 and items[0].status == checks.NOTICE
        assert items[0].message == f"BitLocker の状態を確認できません（{why}）。管理者として起動して確認してください"
        assert items[0].label == "C:\\, D:\\"
    _s, items = evaluate([], [target(G_C, "C", hint_encrypted=False)], admin=False)
    assert items == []                                             # known not encrypted: nothing to say
    _s, items = bp.evaluate(None, FakeProvider([], error="WMI 失敗"))
    assert len(items) == 1 and "WMI 失敗" in items[0].message


def test_notice_never_blocks_and_does_not_hide_unknown():
    rep = checks.SafetyReport()
    rep.add("取得元", "a", checks.SAFE, "ok")
    rep.add("BitLocker", "D:", checks.NOTICE, "注意")
    assert rep.overall == checks.SAFE and rep.can_start
    assert "[NOTICE]" in rep.text() and rep.to_dict()["can_start"] is True
    rep.add("保存先", "b", checks.UNKNOWN, "?")
    assert rep.overall == checks.UNKNOWN and not rep.can_start
    rep.add("保存先", "c", checks.UNSAFE, "x")
    assert rep.overall == checks.UNSAFE
    only = checks.SafetyReport()
    only.add("BitLocker", "D:", checks.NOTICE, "注意")
    assert not only.can_start                                      # no real check at all is still not startable
    assert checks.STATUS_JA[checks.NOTICE] == "注意"


def test_readable_volumes_are_every_unlocked_bitlocker_volume():
    recs = [rec("D:", G_D, lock=1), rec("E:", G_E, protectors=[p_tpm(PID_TPM)]),
            rec("F:", G_F, conv=3, pct=10, prot=0), rec("G:", G_G, prot=0, protectors=[p_tpm(PID_TPM)]),
            rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C)]),
            rec("H:", G_H, prot=0, protectors=[p_tpm(PID_TPM), p_num(PID_NUM, PW_D)])]
    states, _ = evaluate(recs, [target(g, c) for g, c in ((G_C, "C"), (G_D, "D"), (G_E, "E"), (G_F, "F"), (G_G, "G"), (G_H, "H"))])
    assert sorted(s.display for s in bp.readable(states)) == ["C:\\", "E:\\", "F:\\", "G:\\", "H:\\"]


def test_encrypted_with_protection_off_and_no_recovery_password_is_shown_before_the_start():
    """「回復キーのコマンドでは何も出ないのに、イメージは暗号化されている」: デバイスの暗号化の有効化待ちなど。"""
    recs = [rec("G:", G_G, prot=0, protectors=[p_tpm(PID_TPM)]), rec("H:", G_H, prot=0)]
    states, items = evaluate(recs, [target(G_G, "G"), target(G_H, "H")])
    assert [i.label for i in items] == ["G:\\", "H:\\"]
    for i in items:
        assert i.status == checks.NOTICE
        assert i.message == ("暗号化されていますが、保護がオフ（一時停止、または有効化待ち）で回復パスワードがありません"
                             "（コマンドで回復キーを表示しても出ません）。保護オフの間は鍵が保護されずにディスク上にあるため、"
                             "ディスクの取得ではその鍵で開けることを確かめ、確かめられないときは Windows が復号した状態で取得します")
    assert all(bp.MSG_CLEAR_KEY not in s.notices for s in states)
    plan = bp.make_plan(bp.readable(states), [], [], 100)
    assert plan["volumes"] == []                                   # volumes not listed: nothing to plan


# ---------------------------------------------------------------- decisions / estimates
GiB = 1 << 30
GB = 1_000_000_000


def test_speed_table():
    assert bp.medium_speed("NVMe", False) == ("NVMe SSD", 1500)
    assert bp.medium_speed("SATA", False) == ("SATA SSD", 450)
    assert bp.medium_speed("SATA", True) == ("HDD", 150)
    assert bp.medium_speed("USB", True) == ("USB HDD", 120)
    assert bp.medium_speed("USB", False) == ("USB SSD", 350)
    assert bp.medium_speed("USB", None) == ("USB HDD", 120)
    assert bp.medium_speed("iSCSI", None) == ("NAS・不明", 100)
    assert bp.disk_speed(None) == ("NAS・不明", 100)

    class L:
        kind, disk_numbers = "network", []
    assert bp.location_speed(L(), []) == ("NAS・不明", 100)
    assert bp.location_speed(None, []) == ("NAS・不明", 100)


def test_estimate_time_text():
    assert bp.estimate_text(bp.estimate_seconds(40 * GiB, 1500, 120)) == "約 6 分（目安：媒体種別の一般的な速度から計算）"
    assert bp.estimate_text(bp.estimate_seconds(2000 * GiB, 150, 150)).startswith("約 3 時間 ")
    assert bp.duration_text(5) == "約 1 分" and bp.duration_text(3600 + 40 * 60) == "約 1 時間 40 分"


def plan_of(mode, size_gb=1000, sizes=(2000 * GB, 10 * GB, 10 * GB, 10 * GB)):
    vols = [{"guid_path": g, "mount_points": [c + ":\\"], "suffix": c, "size": n, "offset": i * GiB, "length": GiB}
            for i, (g, c, n) in enumerate(zip((G_C, G_D, G_E, G_F), "CDEF", sizes), 1)]
    return {"choice": bp.AUTO, "mode": mode, "size_gb": size_gb, "disk_size": 10 * GiB, "volumes": vols}


BL_RECORD = {"volumes": [{"guid": G_C, "conversion_status": 1}, {"guid": G_D, "conversion_status": 1},
                         {"guid": G_E, "conversion_status": 2}, {"guid": G_F, "conversion_status": 0}],
             "key_checks": [{"guid": G_C, "status": "NOT_FOUND"}, {"guid": G_D, "status": "VERIFIED", "source": "RecoveryPassword"},
                            {"guid": G_E, "status": "VERIFIED", "source": "ClearKey"}]}


def ways(decisions):
    return [("raw" if d["raw"] else "") + ("+" if d["raw"] and d["decrypted"] else "") + ("dec" if d["decrypted"] else "")
            for d in decisions]


def test_decide_follows_the_setting_only_for_volumes_whose_key_is_not_confirmed():
    # C: key not found (2000 GB)  D: key confirmed  E: converting (key confirmed, still not enough)  F: not encrypted
    assert ways(bp.decide(plan_of("auto"), BL_RECORD)) == ["dec", "raw", "dec", "raw"]
    assert ways(bp.decide(plan_of("both"), BL_RECORD)) == ["raw+dec", "raw", "raw+dec", "raw"]
    assert ways(bp.decide(plan_of("size"), BL_RECORD)) == ["dec", "raw", "raw+dec", "raw"]
    assert ways(bp.decide(plan_of("size", 3000), BL_RECORD)) == ["raw+dec", "raw", "raw+dec", "raw"]
    d = bp.decide(plan_of("size"), BL_RECORD)
    assert "鍵が見つからない" in d[0]["reason"] and "1000 GB 以上" in d[0]["reason"]
    assert "回復パスワード" in d[1]["reason"] and "途中" in d[2]["reason"] and "暗号化されていない" in d[3]["reason"]


def test_always_decrypted_takes_every_encrypted_volume_decrypted_too():
    plan = dict(plan_of("auto"), always_decrypted=True)
    d = bp.decide(plan, BL_RECORD)
    assert ways(d) == ["dec", "raw+dec", "dec", "raw"] and "復号した状態でも取得します" in d[1]["reason"]
    assert bp.max_total(plan) == 10 * GiB + 2000 * GB + 30 * GB


@pytest.mark.parametrize("mode", ["auto", "both", "size", "", None, "nonsense", "C"])
@pytest.mark.parametrize("size_gb", [1, 1000, 1 << 20, 0, None])
def test_a_volume_without_a_confirmed_key_is_always_taken_decrypted(mode, size_gb):
    """設定の誤りがあっても、鍵を確かめられないボリュームの中身が残らない取り方にはならない。"""
    recs = (None, {}, {"volumes": [], "key_checks": []}, BL_RECORD,
            {"volumes": [{"guid": G_C, "conversion_status": 1}], "key_checks": [{"guid": G_C, "status": s}]
             } if (s := "MISMATCH") else None,
            {"volumes": [{"guid": G_C, "conversion_status": 1}], "key_checks": [{"guid": G_C, "status": "UNREADABLE"}]})
    for r in recs:
        plan = plan_of(mode, size_gb)
        for d in bp.decide(plan, r):
            assert d["raw"] or d["decrypted"]
            if d["guid"] == G_C:
                assert d["decrypted"], (mode, size_gb, r)
        ranges, _note = bp.disk_layout(plan, bp.decide(plan, r), 10 * GiB)
        assert ranges is None or all(o + n <= 10 * GiB for o, n in ranges)


def test_a_decrypted_part_that_did_not_complete_makes_the_encrypted_form_read_too():
    d = bp.decide(plan_of("auto"), BL_RECORD)
    bp.after_decrypted(d, {"C": "FAILED", "E": "COMPLETE"})
    assert ways(d) == ["raw+dec", "raw", "dec", "raw"] and "異常終了" in d[0]["reason"]
    d = bp.decide(plan_of("auto"), BL_RECORD)
    bp.after_decrypted(d, {"C": "COMPLETE_WITH_ERRORS", "E": "COMPLETE"})
    assert ways(d)[0] == "raw+dec"
    d = bp.decide(plan_of("auto"), BL_RECORD)
    bp.after_decrypted(d, {"C": "COMPLETE"})
    assert ways(d) == ["dec", "raw", "raw+dec", "raw"]                 # E's part did not run either


def test_rest_ranges_and_disk_layout():
    assert bp.rest_ranges(100, [(10, 20), (50, 10)]) == [(0, 10), (30, 20), (60, 40)]
    assert bp.rest_ranges(100, [(0, 30), (25, 75)]) == []
    assert bp.rest_ranges(100, []) == [(0, 100)]
    plan = plan_of("auto")
    d = bp.decide(plan, BL_RECORD)
    assert bp.disk_layout(plan, d, 10 * GiB) == ([(0, GiB), (2 * GiB, GiB), (4 * GiB, 6 * GiB)], "")
    plan["volumes"][0]["offset"] = None                                 # spans several extents: whole disk instead
    d = bp.decide(plan, BL_RECORD)
    ranges, note = bp.disk_layout(plan, d, 10 * GiB)
    assert ranges is None and "C:\\" in note and all(x["raw"] for x in d) and d[0]["decrypted"]
    d = bp.decide(plan_of("both"), BL_RECORD)
    assert bp.disk_layout(plan_of("both"), d, 10 * GiB) == (None, "")


def test_output_checks_and_planned_outputs_follow_the_setting():
    def spec(mode, size_gb=1000):
        return {"source": {"kind": "disk", "size": 100 * GiB},
                "output": {"format": "RAW", "dest_dir": "D:\\o", "base_name": "X", "segment_size": 0},
                "bitlocker_plan": {"choice": bp.AUTO, "mode": mode, "size_gb": size_gb, "disk_size": 100 * GiB,
                                   "volumes": [{"size": 40 * GiB, "suffix": "C", "offset": 10 * GiB, "length": 40 * GiB}]}}
    assert bp.plan_total_size(spec("auto")) == 100 * GiB
    assert bp.plan_total_size(spec("both")) == 140 * GiB
    assert bp.plan_total_size(spec("size", 40)) == 100 * GiB and bp.plan_total_size(spec("size", 50)) == 140 * GiB
    assert bp.plan_max_size(spec("auto")) == 140 * GiB
    look = lambda p: ("NTFS", 120 * GiB)
    assert [i.status for i in jobmod.output_checks(spec("auto"), look)] == [checks.SAFE, checks.NOTICE]
    assert [i.status for i in jobmod.output_checks(spec("auto"), lambda p: ("NTFS", 140 * GiB))] == [checks.SAFE]
    assert [i.status for i in jobmod.output_checks(spec("both"), look)] == [checks.UNSAFE]
    names = jobmod.planned_outputs(spec("auto"))
    for n in ("X.dd", "X_C_decrypted.dd", "X_2_C_decrypted.dd", "X_1_disk.dd", "X_3_disk.dd"):
        assert "D:\\o\\" + n in names, n


def test_file_numbers_follow_the_disk_and_a_later_range_keeps_the_order():
    plan = {"volumes": [{"suffix": "A", "offset": 100, "length": 100}, {"suffix": "B", "offset": 300, "length": 100},
                        {"suffix": "C", "offset": 500, "length": 100}]}
    d = [{"suffix": "A", "raw": False, "decrypted": True}, {"suffix": "B", "raw": False, "decrypted": True},
         {"suffix": "C", "raw": True, "decrypted": True}]
    nums = bp.file_numbers(plan, d, 1000)
    assert nums == {"offsets": {0: 1, 100: 2, 200: 3, 300: 4, 400: 5}, "volumes": {"A": 2, "B": 4}}
    assert [x["raw"] for x in d] == [False, False, True]
    assert bp.volume_tail("A", 2) == "2_A_decrypted" and bp.volume_tail("C", None) == "C_decrypted"
    d[0]["raw"] = True
    ranges, _ = bp.disk_layout(plan, d, 1000)
    assert [nums["offsets"][off] for off, _ln in ranges] == [1, 5]
    assert bp.file_numbers(plan, [dict(x, raw=True) for x in d], 1000) == {}
    assert bp.join_name("20261220_", "1_disk") == "20261220_1_disk" and bp.join_name("EV01", "1_disk") == "EV01_1_disk"
    assert bp.sector_text(16777216, 5350883328, 512) == "セクタ 32768〜10483711（10450944 セクタ）"
    assert bp.sector_text(100, 512, 512) == "セクタの境目に揃っていません" and bp.sector_text(0, 512, None) == "セクタ 不明"


def test_file_names_past_the_windows_limit_or_reserved_are_refused_before_the_start():
    assert checks.log_name_samples("20261220_")[0] == "20261220_20261231_235959_99.log.json"
    base = "a" * 240
    item, = checks.name_items(base, [base + ".E01"] + checks.log_name_samples(base))
    assert item.status == checks.UNSAFE and "268 文字" in item.message and "227 文字以内" in item.message
    assert checks.name_items("a" * 227, ["a" * 227 + ".E01"] + checks.log_name_samples("a" * 227)) == []
    item, = checks.name_items("con", ["con.E01", "con_20261231_235959_99.log.json"])
    assert item.status == checks.UNSAFE and "con.E01" in item.message
    assert checks.name_items("CONTOSO", ["CONTOSO.E01"]) == []
    spec = {"source": {"kind": "disk", "size": GiB},
            "output": {"format": "E01", "dest_dir": "D:\\o", "base_name": "x" * 195, "segment_size": 0},
            "bitlocker_keys": True, "bitlocker_targets": [target(G_E, "", mount_points=[])]}
    assert jobmod.name_check_items(spec) == []
    spec["output"]["base_name"] = "x" * 205
    assert [i.status for i in jobmod.name_check_items(spec)] == [checks.UNSAFE]


def test_a_too_long_file_name_blocks_the_job_before_anything_is_written(fakes):
    spec = fakes.spec("auto")
    spec["output"]["base_name"] = "E" * 240
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "BLOCKED" and not any((fakes.tmp / "dest").glob("*.E01"))
    assert any(i["label"] == "ファイル名の長さ・予約名" and i["status"] == checks.UNSAFE for i in r["safety"]["items"])


def test_make_plan_names_volumes_and_places_them_on_the_disk():
    from simager.device import enumerate as en
    v1 = en.VolumeInfo(guid_path=G_C, mount_points=["C:\\"], label="Win", filesystem="NTFS", size=40 * GiB,
                       extents=[{"disk_number": 5, "offset": 1 << 20, "length": 40 * GiB}], disk_numbers=[5],
                       bitlocker={"encrypted": True, "locked": False})
    v2 = en.VolumeInfo(guid_path=G_E, mount_points=[], size=GiB, extents=[{"disk_number": 5, "offset": 0, "length": GiB}],
                       disk_numbers=[5])
    states, _ = evaluate([rec("C:", G_C, protectors=[p_tpm(PID_TPM)]), rec("", G_E, conv=2, pct=5, prot=0)],
                         [bp.volume_target(v1), bp.volume_target(v2)])
    plan = bp.make_plan(bp.readable(states), [v1, v2], [], 100 * GiB, 5, "size", 50)
    assert [v["suffix"] for v in plan["volumes"]] == ["C", "vol2"]
    assert [(v["offset"], v["length"]) for v in plan["volumes"]] == [(1 << 20, 40 * GiB), (0, GiB)]
    assert plan["volumes"][0]["source"]["kind"] == "volume" and plan["volumes"][0]["source"]["mode"] == "volume_bitlocker"
    assert plan["volumes"][0]["source"]["volume_fingerprint"]["guid_path"] == G_C
    assert (plan["mode"], plan["size_gb"], plan["disk_size"], plan["choice"]) == ("size", 50, 100 * GiB, bp.AUTO)
    assert bp.plan_summary(plan)["volumes"][0]["volume"] == "C:\\"
    other = bp.make_plan(bp.readable(states), [v1, v2], [], 100 * GiB, 6, "nonsense", 0)
    assert other["volumes"][0]["offset"] is None and other["mode"] == "auto" and other["size_gb"] == 1000


def test_org_settings_accept_only_the_known_ways():
    from simager import config
    assert config.DEFAULTS["bitlocker_unconfirmed"] == "auto" and config.DEFAULTS["bitlocker_size_gb"] == 1000
    assert all(config.org_value_ok("bitlocker_unconfirmed", m) for m in bp.MODES)
    assert not config.org_value_ok("bitlocker_unconfirmed", "none") and not config.org_value_ok("bitlocker_unconfirmed", 1)
    assert config.org_value_ok("bitlocker_size_gb", 500)
    assert not any(config.org_value_ok("bitlocker_size_gb", v) for v in (0, -1, "500", 5.0, 1 << 21))


def test_reader_window_limits_the_source(image_file):
    img = image_file(4 * MiB, seed=7, name="w.raw")
    src = reader.window(reader.open_image_files([img["path"]], 512), MiB, 2 * MiB)
    try:
        assert src.size == 2 * MiB
        assert [(e.file_offset, e.length) for e in src.info.extents] == [(MiB, 2 * MiB)]   # contents: range part hashes
    finally:
        src.close()
    for off, ln in ((1, 512), (0, 5 * MiB), (0, 0)):
        with pytest.raises(ValueError):
            reader.window(reader.open_image_files([img["path"]], 512), off, ln)


# ---------------------------------------------------------------- plan execution
def log_text(r):
    return open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()


def _live_scan(monkeypatch, found: bool, calls: list):
    from simager.device import bitlocker_check as bc
    from simager.memory import job as memjob
    key = b"K" * 32

    def fake_check(states, d, b, log, keys=None, only=None, **kw):
        hit = found and keys == [key]
        return [{"volume": "C:\\", "guid": G_C, "status": "VERIFIED", "source": "RecoveryPassword"},
                {"volume": "E:\\", "guid": G_E, "status": "VERIFIED" if hit else "NOT_FOUND",
                 "source": "Memory" if hit else None}]

    def fake_live(spec, resolver, log, emit, cancelled):
        calls.append(spec["output"]["base_name"])
        return ([key] if found else []), {"image_saved": False, "candidates": 1 if found else 0, "elapsed": 2.0,
                                          "scanned_bytes": 8 << 30, "unreadable_bytes": 0,
                                          "system_changes": [{"time": "t", "action": "サービス SImagerPmem を登録"}]}
    monkeypatch.setattr(bc, "check_with_memory", REAL_CHECK_WITH_MEMORY)
    monkeypatch.setattr(bc, "check_states", fake_check)
    monkeypatch.setattr(memjob, "live_keys", fake_live)


@pytest.mark.parametrize("found", [True, False])
def test_without_a_memory_image_the_key_is_searched_for_in_the_memory_without_saving_it(fakes, monkeypatch, found):
    calls = []
    _live_scan(monkeypatch, found, calls)
    spec = fakes.spec("auto")
    spec["scan_memory"] = True
    r = Job(spec, lambda e: None).run()
    assert calls == ["EV01"] and r["memory_scan"]["image_saved"] is False
    assert ways(r["bitlocker_decisions"]) == (["raw", "raw"] if found else ["raw", "dec"])
    assert not any(f.endswith(".mem") for f in os.listdir(fakes.tmp / "dest"))
    text = log_text(r)
    assert "[メモリからの鍵の探索（メモリのイメージは保存していません）]" in text and "サービス SImagerPmem を登録" in text
    assert ("鍵の候補       : 1 個" if found else "鍵の候補       : 0 個") in text


def test_the_engine_without_a_resolver_reads_the_memory_for_the_key(fakes, env, monkeypatch):
    from simager.device import bitlocker_check as bc
    from simager.device import bitlocker_memscan as ms
    monkeypatch.setattr(ms, "CHUNK", 1 << 16)
    key = os.urandom(32)
    mem = bytearray(os.urandom(0x300000))
    mem[0x180000:0x180000 + 240] = ms.expand(key)
    monkeypatch.setattr(fake_pmem, "physical", lambda off, n: bytes(mem[off:off + n]))

    def fake_check(states, d, b, log, keys=None, only=None, **kw):
        hit = key in (keys or [])
        return [{"volume": "C:\\", "guid": G_C, "status": "VERIFIED", "source": "RecoveryPassword"},
                {"volume": "E:\\", "guid": G_E, "status": "VERIFIED" if hit else "NOT_FOUND",
                 "source": "Memory" if hit else None}]
    monkeypatch.setattr(bc, "check_with_memory", REAL_CHECK_WITH_MEMORY)
    monkeypatch.setattr(bc, "check_states", fake_check)
    spec = fakes.spec("auto")
    spec["scan_memory"] = True
    r = Job(spec, lambda e: None).run()
    scan = r["memory_scan"]
    assert not scan.get("error") and scan["candidates"] >= 1 and scan["image_saved"] is False
    assert env["cfg"].calls[0] == "load" and env["cfg"].calls[-1] == "unload" and not env["cfg"].registered
    assert not any("照合で例外" in n for n in r["bitlocker"]["notes"])
    assert ways(r["bitlocker_decisions"]) == ["raw", "raw"]


def test_the_memory_is_not_read_when_the_spec_does_not_ask_for_it(fakes, monkeypatch):
    calls = []
    _live_scan(monkeypatch, True, calls)
    r = Job(fakes.spec("auto"), lambda e: None).run()
    assert calls == [] and "memory_scan" not in r and ways(r["bitlocker_decisions"]) == ["raw", "dec"]


def test_auto_takes_the_unconfirmed_volume_decrypted_first_then_the_rest_of_the_disk(fakes, tmp_path):
    events = []
    r = Job(fakes.spec("auto"), events.append).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert fakes.devs == ["VOL2", "disk.raw", "disk.raw"]                # decrypted first, then two ranges
    dest = tmp_path / "dest"
    assert not (dest / "EV01.E01").exists() and not list(dest.glob("EV01*_C_decrypted.E01"))
    assert all((dest / n).exists() for n in ("EV01_1_disk.E01", "EV01_2_vol2_decrypted.E01", "EV01_3_disk.E01"))
    assert [p["kind"] for p in r["parts"]] == ["volume", "range", "range"]
    assert ways(r["bitlocker_decisions"]) == ["raw", "dec"]
    want = [(0, E_PLACE[0]), (sum(E_PLACE), fakes.disk["size"] - sum(E_PLACE))]
    assert [(x["offset"], x["length"]) for x in r["bitlocker_ranges"]] == want
    for part, (off, ln) in zip(r["range_parts"], want):
        assert part["acquisition_hashes"]["md5"] == fakes.disk_md5(off, ln) and part["verification"]["status"] == "PASS"
    assert r["volume_parts"][0]["acquisition_hashes"]["md5"] == fakes.v2["md5"]
    assert r["verification"]["status"] == "PASS"
    finals = [e["final"] for e in events if e["type"] == "acquired"]
    assert finals == [False, False, True]
    stages = [e["stage"] for e in events if e["type"] == "stage"]
    assert stages.index("bitlocker") < stages.index("open")
    t = log_text(r)
    for want_text in ("[BitLocker ボリュームの取り方]", "鍵を確かめられないとき: 復号済みボリューム＋ディスクの残りの部分",
                      "BitLocker C:\\: 暗号化のまま（ディスクのイメージに含める）", "回復パスワード",
                      "BitLocker vol2: 復号済みボリューム（暗号化のままの部分は読まない）", "鍵が見つからない",
                      "ディスク全体のイメージは作成していません", "[番号 1 ディスクの残りの部分（0 バイト目から",
                      "読み取りエラーの位置は、この範囲の先頭からの位置", fakes.v2["md5"]):
        assert want_text in t, want_text
    assert "書き込み失敗" not in t
    for want_text in ("ファイルの番号とディスク上の位置（ディスク上の順。1 セクタ 512 バイト、終わりのセクタも含む）",
                      "番号 1  セクタ 0〜8191（8192 セクタ）", "番号 2  セクタ 8192〜11263（3072 セクタ）",
                      "番号 3  セクタ 11264〜12287（1024 セクタ）"):
        assert want_text in t, want_text
    assert t.index("EV01_1_disk.E01") < t.index("EV01_2_vol2_decrypted.E01") < t.index("EV01_3_disk.E01")
    assert "None" not in t.split("[ケース情報]")[0] and "キュー深度 None" not in t
    assert f"({fakes.disk['size']} bytes)" in t.split("[ケース情報]")[0]
    from simager.verification import batch
    data = json.load(open([f for f in r["log_files"] if f.endswith(".log.json")][0], encoding="utf-8"))
    labels = [x["label"] for x in batch._parts(data)]
    assert labels[0] == "番号 2 復号済みボリューム vol2" and labels[1].startswith("番号 1 ディスクの残りの部分") and len(labels) == 3


def test_single_log_verification_points_to_batch_for_parts_and_keeps_only_the_disk_files(fakes, tmp_path):
    from simager.verification import standalone
    r = Job(fakes.spec("auto"), lambda e: None).run()
    log = [f for f in r["log_files"] if f.endswith(".log.json")][0]
    with pytest.raises(ValueError, match="一括検証"):
        standalone.reference_from_log(log)
    fakes.keys("NOT_FOUND", "NOT_FOUND")
    spec = fakes.spec("both")
    spec["output"]["base_name"] = "EV02"
    r = Job(spec, lambda e: None).run()
    ref = standalone.reference_from_log([f for f in r["log_files"] if f.endswith(".log.json")][0])
    assert [os.path.basename(f) for f in ref["files"]] == ["EV02.E01"] and ref["hashes"]["md5"] == fakes.disk["md5"]


def test_auto_with_every_key_confirmed_is_a_plain_disk_acquisition(fakes, tmp_path):
    fakes.keys("VERIFIED", "VERIFIED")
    r = Job(fakes.spec("auto"), lambda e: None).run()
    assert r["status"] == "COMPLETE" and fakes.devs == ["disk.raw"] and "parts" not in r
    assert r["acquisition_hashes"]["md5"] == fakes.disk["md5"] and ways(r["bitlocker_decisions"]) == ["raw", "raw"]
    assert not list((tmp_path / "dest").glob("EV01_*.E01"))


def test_both_takes_the_decrypted_volumes_then_the_whole_disk(fakes, tmp_path):
    fakes.keys("NOT_FOUND", "NOT_FOUND")
    events = []
    r = Job(fakes.spec("both"), events.append).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert fakes.devs == ["VOL1", "VOL2", "disk.raw"]
    assert [p["kind"] for p in r["parts"]] == ["volume", "volume", "disk"]
    assert r["acquisition_hashes"]["md5"] == fakes.disk["md5"] and r["verification"]["status"] == "PASS"
    assert set(r["output_files"]) >= {str(tmp_path / "dest" / n) for n in ("EV01.E01", "EV01_C_decrypted.E01", "EV01_vol2_decrypted.E01")}
    assert [e["final"] for e in events if e["type"] == "acquired"] == [False, False, True]
    assert "bitlocker_ranges" not in r


def test_size_reads_the_encrypted_form_only_for_volumes_under_the_threshold(fakes, tmp_path):
    fakes.keys("NOT_FOUND", "NOT_FOUND")
    spec = fakes.spec("size", size_gb=1000)
    spec["bitlocker_plan"]["volumes"][0]["size"] = 2000 * GB           # C: counted as 2000 GB
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert ways(r["bitlocker_decisions"]) == ["dec", "raw+dec"]
    assert fakes.devs == ["VOL1", "VOL2", "disk.raw", "disk.raw"]
    assert [(x["offset"], x["length"]) for x in r["bitlocker_ranges"]] == [
        (0, C_PLACE[0]), (sum(C_PLACE), fakes.disk["size"] - sum(C_PLACE))]


def test_a_failed_decrypted_part_makes_the_whole_disk_taken(fakes, tmp_path):
    fakes.fail_open.add("VOL2")
    r = Job(fakes.spec("auto"), lambda e: None).run()
    assert r["status"] == "PARTIAL_PARTS"
    assert [(p["kind"], p["status"]) for p in r["parts"]] == [("volume", "FAILED"), ("disk", "COMPLETE")]
    assert (tmp_path / "dest" / "EV01.E01").exists() and r["acquisition_hashes"]["md5"] == fakes.disk["md5"]
    assert ways(r["bitlocker_decisions"]) == ["raw", "raw+dec"]
    t = log_text(r)
    assert "暗号化されたままの部分も取得します" in t and "[番号 2 復号済みボリューム vol2 の取得] 結果: 異常終了" in t
    assert (tmp_path / "dest" / "EV01.INCOMPLETE.txt").exists()


def test_a_volume_without_a_place_on_the_disk_makes_the_whole_disk_taken(fakes, tmp_path):
    r = Job(fakes.spec("auto", place=False), lambda e: None).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert [p["kind"] for p in r["parts"]] == ["volume", "disk"] and fakes.devs == ["VOL2", "disk.raw"]
    assert "ディスク上の位置を 1 か所に決められないボリュームがあるため" in log_text(r)


def test_without_key_capture_every_volume_is_taken_decrypted(fakes, monkeypatch):
    monkeypatch.setattr(bk, "default_provider", lambda: FakeProvider([rec("C:", G_C)], admin=False))
    from simager.device import enumerate as en
    calls, real = [], bp.evaluate
    monkeypatch.setattr(bp, "evaluate", lambda t, p=None: calls.append(t) or real(t, p))
    monkeypatch.setattr(en, "list_volumes", lambda: pytest.fail("a volume part must not list the volumes again"))
    r = Job(fakes.spec("auto", keys=False), lambda e: None).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert ways(r["bitlocker_decisions"]) == ["dec", "dec"] and "設定のため" in r["bitlocker_decisions"][0]["reason"]
    assert len(calls) == 1 and len(r["volume_parts"]) == 2
    assert len(bl_rows(r["safety"]["items"])) == 1
    assert not any(bl_rows(p["safety"]["items"]) for p in r["volume_parts"] + r["range_parts"])


def test_cancel_marks_remaining_parts_not_run(fakes, tmp_path):
    import threading
    cancel = threading.Event()
    fakes.keys("NOT_FOUND", "NOT_FOUND")

    def emit(ev):
        if ev.get("type") == "stage" and ev.get("stage") == "finalize":
            cancel.set()
    r = Job(fakes.spec("auto"), emit, cancel).run()
    assert [p["status"] for p in r["parts"]][1:] == ["NOT_RUN"] * (len(r["parts"]) - 1)
    assert r["status"] == "PARTIAL_PARTS" and r["volume_parts"][1]["status"] == "NOT_RUN"
    assert all(x["status"] == "NOT_RUN" for x in r["range_parts"])
    assert fakes.devs == ["VOL1"]


def test_plan_without_volumes_is_a_plain_disk_acquisition(fakes):
    spec = fakes.spec("auto")
    spec["bitlocker_plan"]["volumes"] = []
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE" and fakes.devs == ["disk.raw"]


def test_secrets_stay_out_of_every_log_in_plan_runs(fakes, tmp_path):
    fakes.keys("NOT_FOUND", "NOT_FOUND")
    r = Job(fakes.spec("both"), lambda e: None).run()
    body = all_log_text(r, [tmp_path / "logs", tmp_path / "dest"])
    for s in secret_strings():
        assert s not in body, s


def test_volume_size_tolerance_for_decrypted_view(fakes, tmp_path):
    fakes.keys("NOT_FOUND", "NOT_FOUND")
    spec = fakes.spec("both")
    spec["bitlocker_plan"]["volumes"][0]["source"]["size"] += 1 << 20        # partition a bit larger than the view
    r = Job(spec, lambda e: None).run()
    assert r["volume_parts"][0]["status"] == "COMPLETE"
    spec = fakes.spec("both")
    spec["output"]["base_name"] = "EV03"
    spec["bitlocker_plan"]["volumes"][0]["source"]["size"] += 512 << 20      # far larger: still a mismatch
    r = Job(spec, lambda e: None).run()
    assert r["volume_parts"][0]["status"] == "BLOCKED" and r["status"] == "PARTIAL_PARTS"


def test_scrub_still_drops_secret_named_keys():
    data = report._scrub({"recovery_password": "x", "ok": 1, "bitlocker_keys": True, "nested": {"key": "k", "v": 2}})
    assert data == {"ok": 1, "bitlocker_keys": True, "nested": {"v": 2}}


def test_the_key_check_reaches_the_saved_logs_and_the_key_itself_never_does(fakes, tmp_path):
    from simager.device import bitlocker_check as bc
    checked = [{"volume": "C:\\", "guid": G_C, "status": "VERIFIED", "source": "RecoveryPassword", "method": "AES-XTS 128",
                "check": {"boot_sector": True, "compared": 8, "matched": 8, "skipped_unencrypted": 0},
                "fvek_file": str(tmp_path / "dest" / "EV01_C.fvek"), "fvek_file_sha256": "ab" * 32,
                "tried": [{"source": "RecoveryPassword", "ok": True, "error": ""}], "error": "",
                "fvek": "SECRET-FVEK-BYTES", "recovery_password": PW_C}]
    fakes.mp.setattr(bc, "check_with_memory", lambda *a, **k: [dict(x) for x in checked])
    r = Job(fakes.spec("auto"), lambda e: None).run()
    js = [p for p in r["log_files"] if p.endswith(".log.json")]
    data = json.loads(open(js[0], encoding="utf-8").read())
    kc = data["bitlocker"]["key_checks"][0]
    assert kc["status"] == "VERIFIED" and kc["fvek_file_sha256"] == "ab" * 32 and kc["check"]["matched"] == 8
    assert "fvek" not in kc and "recovery_password" not in kc
    body = all_log_text(r, [tmp_path / "logs", tmp_path / "dest"])
    assert "[BitLocker ディスクを開く鍵（FVEK）の照合]" in body and "ab" * 32 in body
    assert "SECRET-FVEK-BYTES" not in body and PW_C not in body


# ---------------------------------------------------------------- BitLocker NOTICE rows in the job's own safety result
NOADMIN = "管理者権限がありません"


def bl_rows(items):
    return [i for i in items if i["category"] == "BitLocker"]


def has_notice_line(messages):
    return any(m.split(" ", 1)[1].startswith("注意: BitLocker") and NOADMIN in m for m in messages)


def logical_spec(tmp_path, src, keys):
    return {"mode": "logical", "sources": [str(src)], "bitlocker_keys": keys,
            "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "LOG01", "compression": "deflate", "level": 1},
            "perf": {"auto_tune": False, "buffer_mb": 256}, "hashes": ["md5", "sha256"], "verify": False,
            "case": {"case_number": "C-1"}, "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs")}


@pytest.fixture
def logical_env(tmp_path, monkeypatch):
    from simager.device import enumerate as en
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_bytes(b"hello" * 100)
    prov = FakeProvider([rec("C:", G_C, protectors=[p_num(PID_NUM, PW_C)])], admin=False)
    monkeypatch.setattr(bk, "default_provider", lambda: prov)
    monkeypatch.setattr(en, "query_volume", lambda g: en.VolumeInfo(guid_path=g, mount_points=["C:\\"], size=1 << 30))
    return src, prov


@pytest.mark.parametrize("keys", [False, True])
def test_logical_job_safety_result_has_the_bitlocker_notice(tmp_path, logical_env, keys):
    from simager.logical.job import LogicalJob
    src, _prov = logical_env
    r = LogicalJob(logical_spec(tmp_path, src, keys), lambda e: None, resolver=LogicalResolver(src)).run()
    assert r["status"] == "COMPLETE", r["messages"]
    rows = bl_rows(r["safety"]["items"])
    assert len(rows) == 1 and rows[0]["status"] == checks.NOTICE and NOADMIN in rows[0]["message"]
    assert r["safety"]["can_start"] is True and r["safety"]["overall"] == checks.SAFE
    assert has_notice_line(r["messages"])
    js = json.load(open([f for f in r["log_files"] if f.endswith(".log.json")][0], encoding="utf-8"))
    assert NOADMIN in bl_rows(js["safety"]["items"])[0]["message"]
    assert "安全確認: すべて SAFE" in " ".join(r["messages"])


def test_logical_report_and_job_show_the_same_bitlocker_rows(tmp_path, logical_env):
    from simager.gui.logical_tab import logical_report
    from simager.logical.job import LogicalJob
    src, prov = logical_env
    spec = logical_spec(tmp_path, src, False)
    res = LogicalResolver(src)
    rep = logical_report(copy.deepcopy(spec), res, prov)
    r = LogicalJob(spec, lambda e: None, resolver=res).run()
    gui_rows = bl_rows([i.to_dict() for i in rep.items])
    assert gui_rows and gui_rows == bl_rows(r["safety"]["items"])
    empty = logical_report(dict(copy.deepcopy(spec), sources=[]), res, prov)
    assert not bl_rows([i.to_dict() for i in empty.items]) and any(i.category == "設定" for i in empty.items)


def test_logical_job_without_a_local_volume_adds_no_row(tmp_path, monkeypatch):
    from simager.logical.job import LogicalJob
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_bytes(b"x")
    monkeypatch.setattr(bk, "default_provider", lambda: pytest.fail("no BitLocker volume: the provider must not be asked"))

    class NoGuid(LogicalResolver):
        def resolve(self, path):
            loc = super().resolve(path)
            loc.volume_guid = ""
            return loc
    r = LogicalJob(logical_spec(tmp_path, src, False), lambda e: None, resolver=NoGuid(src)).run()
    assert r["status"] == "COMPLETE" and not bl_rows(r["safety"]["items"])


def test_notice_items_helpers_never_raise_and_skip_empty_targets():
    prov = FakeProvider([rec("C:", G_C)], admin=False)
    assert bp.notice_items([], prov) == [] and bp.notice_items_for_paths([], None, prov) == []
    (row,) = bp.notice_items([target(G_C, "C")], prov)
    assert row.status == checks.NOTICE and row.category == "BitLocker" and NOADMIN in row.message
    (row,) = bp.notice_items(None, FakeProvider([], error="WMI 失敗"))
    assert row.status == checks.NOTICE and "WMI 失敗" in row.message

    class Boom(checks.Resolver):
        def resolve(self, path):
            raise RuntimeError("resolver down")
    assert bp.notice_items_for_paths(["C:/x"], Boom(), prov) == []         # an unresolvable path has no volume

    class BadProvider:
        def is_admin(self):
            raise RuntimeError("boom")
    (row,) = bp.notice_items([target(G_C, "C")], BadProvider())
    assert row.status == checks.NOTICE and "boom" in row.message


def test_notice_items_for_paths_failure_in_targets_gives_one_notice(monkeypatch):
    monkeypatch.setattr(bp, "targets_for_paths", lambda p, r=None, lookup=None: (_ for _ in ()).throw(ValueError("bad")))
    (row,) = bp.notice_items_for_paths(["C:/x"], None, FakeProvider([]))
    assert row.status == checks.NOTICE and "ValueError: bad" in row.message


def test_safety_report_notice_lines():
    rep = checks.SafetyReport()
    rep.add("BitLocker", "D:", checks.NOTICE, "注意です")
    rep.add("保存先", "x", checks.SAFE, "ok")
    assert rep.notice_lines() == ["注意: BitLocker / D:: 注意です"]


def test_physical_job_safety_result_has_the_bitlocker_notice(fakes, tmp_path, monkeypatch):
    monkeypatch.setattr(bk, "default_provider", lambda: FakeProvider([rec("C:", G_C)], admin=False))
    spec = fakes.spec(None, keys=False)
    spec["bitlocker_targets"] = [target(G_C, "C")]
    r = Job(spec, lambda e: None).run()
    rows = bl_rows(r["safety"]["items"])
    assert len(rows) == 1 and rows[0]["status"] == checks.NOTICE and NOADMIN in rows[0]["message"]
    assert r["safety"]["items"][0]["category"] == "BitLocker"
    if r["status"] != "BLOCKED":
        assert has_notice_line(r["messages"])
    spec = fakes.spec(None, keys=False)
    spec["bitlocker_targets"] = []
    spec["output"]["base_name"] = "EV02"
    assert not bl_rows(Job(spec, lambda e: None).run()["safety"]["items"])


def test_memory_full_safety_report_has_the_bitlocker_notice_and_preview_is_unaffected(env, monkeypatch):
    spec = mem_spec(env["tmp"])
    rep = memjob.full_safety_report(spec, env["resolver"], FakeProvider([rec("C:", G_C)], admin=False))
    rows = bl_rows([i.to_dict() for i in rep.items])
    assert len(rows) == 1 and rows[0]["status"] == checks.NOTICE and NOADMIN in rows[0]["message"]
    assert rep.can_start and rep.items[0].category == "BitLocker"
    assert not bl_rows([i.to_dict() for i in memjob.safety_report(spec, env["resolver"]).items])
    monkeypatch.setattr(bk, "default_provider", lambda: pytest.fail("preview must not read BitLocker"))
    pspec = {"output": {"dest_dir": str(env["tmp"] / "out"), "base_name": "X"}, "work_dir": str(env["tmp"] / "w"),
             "log_dir": str(env["tmp"] / "l"), "memory_first": {"enabled": True}, "case": {}}
    assert memjob.preview_item(pspec, env["resolver"]).message == "取得の前にメモリを保全できます"


def test_memory_job_safety_result_has_the_bitlocker_notice(env, monkeypatch):
    monkeypatch.setattr(bk, "default_provider", lambda: FakeProvider([rec("C:", G_C)], admin=False))
    r = memjob.MemoryJob(mem_spec(env["tmp"]), lambda e: None, None, env["resolver"]).run()
    assert r["status"] == "COMPLETE", r["messages"]
    rows = bl_rows(r["safety"]["items"])
    assert len(rows) == 1 and rows[0]["status"] == checks.NOTICE and NOADMIN in rows[0]["message"]
    assert has_notice_line(r["messages"])


# ---------------------------------------------------------------- 2026-12-18 review: amounts, failed verification, unknown state
def test_normal_and_max_amounts():
    disk, vols = 10 * GiB, 2000 * GB + 30 * GB
    assert (bp.normal_total(plan_of("auto")), bp.max_total(plan_of("auto"))) == (disk, disk + vols)
    assert bp.normal_total(plan_of("both")) == disk + vols
    assert bp.normal_total(plan_of("size")) == disk + 30 * GB                      # only the small ones both ways
    assert bp.normal_total(dict(plan_of("auto"), always_decrypted=True)) == disk + vols
    for off, ln in ((None, GiB), (GiB, None), (GiB, 0)):
        p = plan_of("auto")
        p["volumes"][0].update(offset=off, length=ln)                               # place unknown: whole disk too
        assert bp.normal_total(p) == disk + vols, (off, ln)
    p = plan_of("auto")
    p["volumes"][0].update(offset=0, length=GiB)                                    # at the very start is a known place
    assert bp.normal_total(p) == disk
    assert bp.normal_total({"volumes": []}, 5) == 5 and bp.max_total({}, 5) == 5


@pytest.mark.parametrize("ver, retake", [("FAIL", True), ("INCOMPLETE", True), ("SKIPPED", False),
                                         ("NOT_VERIFIED", False), ("PASS", False), (None, False)])
def test_a_decrypted_image_that_did_not_pass_makes_the_encrypted_form_read_too(ver, retake):
    d = bp.decide(plan_of("auto"), BL_RECORD)
    bp.after_decrypted(d, {"C": "COMPLETE", "E": "COMPLETE"}, {"C": ver, "E": "PASS"})
    assert ways(d)[0] == ("raw+dec" if retake else "dec")
    if retake:
        assert "検証に合格しなかったため" in d[0]["reason"]
    risk = bp.decrypted_at_risk(d, {"C": "COMPLETE", "E": "COMPLETE"}, {"C": ver, "E": "PASS"})
    assert risk == (["C:\\"] if ver in ("FAIL", "INCOMPLETE", "SKIPPED") else [])


def test_only_volumes_whose_key_was_not_confirmed_are_at_risk():
    d = bp.decide(plan_of("auto"), BL_RECORD)
    st = {"C": "FAILED", "D": "FAILED", "E": "COMPLETE", "F": "FAILED"}
    assert bp.decrypted_at_risk(d, st, {"E": "FAIL"}) == ["C:\\", "E:\\"]
    assert [x["confirmed"] for x in d] == [False, True, False, True]


@pytest.mark.parametrize("conv, raw_only", [(0, True), (1, True), (2, False), (3, False), (4, False), (5, False),
                                            (None, False), (9, False), ("x", False)])
def test_a_confirmed_key_counts_only_for_a_fully_encrypted_volume(conv, raw_only):
    rec = {"volumes": [{"guid": G_C, "conversion_status": conv}] if conv is not None else [{"guid": G_C}],
           "key_checks": [{"guid": G_C, "status": "VERIFIED", "source": "RecoveryPassword"}]}
    d = bp.decide(plan_of("auto"), rec)[0]
    assert (d["raw"], d["decrypted"]) == ((True, False) if raw_only else (False, True)), conv
    if conv in (None, 9, "x"):
        assert "暗号化の状態を確認できない" in d["reason"]


def test_a_volume_found_only_by_its_signature_is_taken_decrypted():
    unlisted = bk.VolumeState(guid_path=G_C, mount_points=["C:\\"], size=GiB, status="NOT_LISTED",
                              hint_encrypted=True, hint_locked=False)
    locked = bk.VolumeState(guid_path=G_E, mount_points=["E:\\"], size=GiB, status="NOT_LISTED",
                            hint_encrypted=True, hint_locked=True)
    plain = bk.VolumeState(guid_path=G_D, mount_points=["D:\\"], size=GiB, status="NOT_LISTED", hint_encrypted=False)
    assert unlisted.unlocked_by_signature and not locked.unlocked_by_signature and not plain.unlocked_by_signature
    assert bp.readable([unlisted, locked, plain]) == [unlisted]
    d = bp.decide(plan_of("auto"), {"volumes": [], "key_checks": []})[0]
    assert d["decrypted"] and not d["confirmed"] and "暗号化の状態を確認できない" in d["reason"]


def test_coverage_problems_send_the_whole_disk():
    assert bp.coverage_problems(100, [(0, 10), (30, 70)], [(10, 20)]) == []
    assert "どの取得にも含まれない" in bp.coverage_problems(100, [(0, 10), (30, 70)], [(10, 10)])[0]
    assert "2 回取得する" in bp.coverage_problems(100, [(0, 20), (30, 70)], [(10, 20)])[0]
    assert "ディスクの終わりを超える" in bp.coverage_problems(100, [(0, 10)], [(10, 95)])[-1]
    assert "長さが 0 以下" in bp.coverage_problems(100, [(0, 100)], [(50, 0)])[0]
    plan = plan_of("auto")
    plan["volumes"][0].update(offset=9 * GiB, length=2 * GiB)                     # past the end of the disk
    d = bp.decide(plan, BL_RECORD)
    ranges, note = bp.disk_layout(plan, d, 10 * GiB)
    assert ranges is None and "過不足なく覆わない" in note and d[0]["raw"]


def test_position_text_and_the_range_table():
    assert bp.position_text(None) == "-" and bp.position_text(0) == "0"
    r = {"bitlocker_plan": {"disk_size": 100, "volumes": [
            {"suffix": "C", "mount_points": ["C:\\"], "size": 40, "offset": 10, "length": 40},
            {"suffix": "vol2", "mount_points": [], "size": 5, "offset": None, "length": None}]},
         "bitlocker_ranges": [{"offset": 0, "length": 10}, {"offset": 50, "length": 50}],
         "range_parts": [{"offset": 0, "status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["X_rest1.E01"]},
                         {"offset": 50, "status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["X_rest2.E01"]}],
         "volume_parts": [{"suffix": "C", "volume": "C:\\", "status": "COMPLETE", "verification": {"status": "PASS"},
                           "output_files": ["X_C.E01"]},
                          {"suffix": "vol2", "volume": "vol2", "status": "COMPLETE", "verification": {"status": "PASS"},
                           "output_files": ["X_vol2.E01"]}],
         "bitlocker_decisions": [{"suffix": "C", "raw": False, "decrypted": True}, {"suffix": "vol2", "raw": False, "decrypted": True}]}
    assert bp.omitted_bytes(r) == 40
    text = "\n".join(bp.coverage_lines(r))
    assert text.index("X_rest1.E01") < text.index("X_C.E01") < text.index("X_rest2.E01")
    assert "位置不明" in text and "X_vol2.E01" in text


def _verify_fail_for(name, times):
    from simager.verification import verify as vmod
    real, calls = vmod.verify, []

    def fake(fmt, files, *a, **k):
        if any(name in os.path.basename(f) for f in files):
            calls.append(1)
            if len(calls) <= times:
                return {"status": "FAIL", "messages": ["わざと不一致"], "comparisons": [], "restored_hashes": {}}
        return real(fmt, files, *a, **k)
    return fake, calls


def test_a_failed_verification_of_a_decrypted_part_is_read_once_more(fakes, tmp_path, monkeypatch):
    from simager.verification import verify as vmod
    fake, calls = _verify_fail_for("_vol2", 1)
    monkeypatch.setattr(vmod, "verify", fake)
    r = Job(fakes.spec("auto"), lambda e: None).run()
    vol = r["volume_parts"][0]
    assert len(calls) == 2 and vol["verification"]["status"] == "PASS"
    assert vol["verification"]["first_attempt"]["status"] == "FAIL"
    assert any("1 回目の検証: FAIL" in m for m in vol["verification"]["messages"])
    assert ways(r["bitlocker_decisions"]) == ["raw", "dec"] and not r.get("bitlocker_decrypted_at_risk")


def test_a_decrypted_part_that_fails_twice_takes_the_whole_disk_and_warns(fakes, tmp_path, monkeypatch):
    from simager.verification import verify as vmod
    fake, calls = _verify_fail_for("_vol2", 2)
    monkeypatch.setattr(vmod, "verify", fake)
    r = Job(fakes.spec("auto"), lambda e: None).run()
    assert len(calls) == 2 and r["volume_parts"][0]["verification"]["status"] == "FAIL"
    assert ways(r["bitlocker_decisions"]) == ["raw", "raw+dec"] and "検証に合格しなかったため" in r["bitlocker_decisions"][1]["reason"]
    assert [p["kind"] for p in r["parts"]] == ["volume", "disk"] and r["acquisition_hashes"]["md5"] == fakes.disk["md5"]
    assert r["bitlocker_decrypted_at_risk"] == ["vol2"]
    assert any("【重要】" in m for m in r["messages"]) and "【重要】vol2" in log_text(r)


def test_the_planned_amount_follows_the_parts_decided_in_the_job(fakes):
    events = []
    Job(fakes.spec("auto"), events.append).run()
    planned = [e["bytes"] for e in events if e["type"] == "parts_planned"]
    assert planned == [fakes.v2["size"] + fakes.disk["size"] - E_PLACE[1]]


def test_recovery_key_file_and_bek_in_a_folder_over_260_characters(long_dir):
    st = bk.VolumeState(guid_path=G_C, mount_points=["C:\\"], status="OK")
    st.protectors = [bk.ProtectorInfo(id=PID_NUM, type=3, numerical_password=PW_C),
                     bk.ProtectorInfo(id=PID_TPM, type=bk.TYPE_EXTERNAL, external_key=b"K" * 32)]
    out = bk.write_key_files([st], os.path.join(long_dir, "保存先"), "EV01", None, {"method": "test"}, "2026-12-18 10:00:00")
    assert out["file"] and len(out["file"]) > 260 and not out["failures"]
    from simager.winapi.fileinfo import long_path
    assert PW_C in open(long_path(out["file"]), encoding="utf-8-sig").read()
    assert len(out["bek_files"]) == 1 and open(long_path(out["bek_files"][0]["file"]), "rb").read() == b"K" * 32
