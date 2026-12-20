"""Last retrim from this PC's Optimize Drives records (Defrag event 258), matched to the right volume."""
import datetime
import sys
from types import SimpleNamespace

import pytest

from simager.device import trim

UTC = datetime.timezone.utc
G_C = "{855e19cd-7b32-41b1-9e77-f953db516cbf}"
G_D = "{0d6fb7d9-1eca-46d4-8d59-9401a0f20009}"


def event_xml(op, vol, when, binary="00000000BC020000840200000000000022B63823DBB1BD381B0700000000000000000000"):
    return ("<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System>"
            "<Provider Name='Microsoft-Windows-Defrag'/><EventID Qualifiers='0'>258</EventID>"
            f"<TimeCreated SystemTime='{when}'/></System><EventData><Data>{op}</Data><Data>{vol}</Data>"
            f"<Binary>{binary}</Binary></EventData></Event>")


def vol(guid, letters=(), label=""):
    return SimpleNamespace(guid_path=f"\\\\?\\Volume{guid}\\", mount_points=[f"{x}\\" for x in letters], label=label)


def test_parse_event_as_logged_on_japanese_windows():
    e = trim.parse_event(event_xml("トリムの再実行", "Windows (C:)", "2026-10-26T13:01:39.8724560Z"))
    assert e["time"] == datetime.datetime(2026, 10, 26, 13, 1, 39, 872456, tzinfo=UTC)
    assert e["operation"] == "トリムの再実行" and e["volume"] == "Windows (C:)" and e["code"] == 0x2BC
    assert trim.is_retrim(e)


def test_other_operations_are_not_retrim():
    opt = trim.parse_event(event_xml("最適化", "Windows (C:)", "2026-10-26T13:01:39Z",
                                     "00000000ED010000A30100000000000022B651A2296BEDD85E9C8D030000000000000000"))
    assert opt["code"] == 0x1ED and not trim.is_retrim(opt)
    en = trim.parse_event(event_xml("retrim", "Data (E:)", "2026-10-01T00:00:00Z", ""))
    assert en["code"] is None and trim.is_retrim(en)


def test_assign_matches_letter_and_label_of_known_volumes_only():
    events = [trim.parse_event(x) for x in (
        event_xml("トリムの再実行", "Windows (C:)", "2026-10-26T13:01:39Z"),
        event_xml("最適化", "TEST (D:)", "2026-10-20T00:00:00Z", "00000000ED01000000"),
        event_xml("トリムの再実行", "TEST (D:)", "2026-10-12T10:47:17Z"),
        event_xml("トリムの再実行", "Windows (C:)", "2026-10-20T03:19:10Z"),
        event_xml("トリムの再実行", "OLD (E:)", "2026-09-01T00:00:00Z"),
        event_xml("トリムの再実行", "ローカル ディスク (F:)", "2026-08-01T00:00:00Z"),
        event_xml("トリムの再実行", "(G:)", "2026-07-01T00:00:00Z"),
    )]
    c, d, e_other, e_new, nolabel = (vol(G_C, ["C:"], "Windows"), vol(G_D, ["D:"], "TEST"), vol("{e0000000-0000-0000-0000-000000000001}", ["E:"], "OLD"),
                                      vol("{e0000000-0000-0000-0000-000000000002}", ["E:"], "OLD"), vol(G_D, ["D:"], ""))
    known = {G_C, G_D, "{e0000000-0000-0000-0000-000000000001}"}
    trim.assign([c, d, e_other, e_new, nolabel], events, known)
    assert c.trim["time"].startswith("2026-10-26T13:01:39") and c.trim["event"] == "Windows (C:)"
    assert c.trim["text"] == datetime.datetime(2026, 10, 26, 13, 1, 39, tzinfo=UTC).astimezone().strftime("%Y-%m-%d %H:%M")
    assert d.trim["time"].startswith("2026-10-12")
    assert e_other.trim["time"].startswith("2026-09-01")
    assert e_new.trim == {"time": "", "text": trim.NO_RECORD, "event": ""}
    assert nolabel.trim["text"] == trim.NO_RECORD          # "TEST (D:)" was another volume with that letter
    f, g = vol(G_C, ["F:"], ""), vol(G_C, ["G:"], "")
    trim.assign([f, g], events, known)
    assert f.trim["time"].startswith("2026-08-01") and g.trim["time"].startswith("2026-07-01")
    relabeled = vol(G_D, ["D:"], "NEW")
    trim.assign([relabeled], events, known)
    assert relabeled.trim["text"] == trim.NO_RECORD


def test_unreadable_log_is_reported():
    v = vol(G_C, ["C:"], "Windows")
    trim.assign([v], None, set(), "access denied")
    assert v.trim["time"] == "" and "access denied" in v.trim["text"]


def test_disk_summary_picks_latest_volume():
    a, b, c = vol(G_C, ["C:"]), vol(G_D, ["D:"]), vol("{x}", [], "SYSTEM")
    a.trim = {"time": "2026-10-12T10:47:17+00:00", "text": "2026-10-12 19:47"}
    b.trim = {"time": "2026-10-26T13:01:39+00:00", "text": "2026-10-26 22:01"}
    c.trim = {"time": "", "text": trim.NO_RECORD}
    assert trim.disk_summary([a, b, c]) == "D: 2026-10-26 22:01"
    assert trim.disk_summary([c]) == trim.NO_RECORD and trim.disk_summary([]) == "-"
    c.trim = {"time": "", "text": "確認できません（x）"}
    assert trim.disk_summary([c]) == "確認できません（x）"


def test_delete_notify_text():
    assert "有効" in trim.delete_notify_text(True) and trim.delete_notify_text(False) == "無効"
    assert trim.delete_notify_text(None) == "不明"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows event log")
def test_real_log_and_registry_read():
    events = trim.read_events(50)
    assert all(e["time"] is not None and e["volume"] for e in events)
    assert all(g.startswith("{") for g in trim.known_volumes())
    assert trim.delete_notify() in (True, False, None)
