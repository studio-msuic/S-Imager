"""時刻サーバーへの問い合わせ（通信は偽物）。"""
import struct

import pytest

from simager.device import clock, ntp


def ntp_bytes(t: float) -> bytes:
    t += ntp.NTP_EPOCH
    return struct.pack("!II", int(t), int((t % 1) * 2 ** 32))


class FakeUdp:
    """サーバーの時刻 = PC の時刻 + server_ahead。片道 0.01 秒。"""

    def __init__(self, server_ahead: float, clock_box: list, reply=True, stratum=1):
        self.ahead, self.box, self.reply, self.stratum = server_ahead, clock_box, reply, stratum

    def settimeout(self, t):
        pass

    def sendto(self, data, addr):
        assert len(data) == 48 and data[0] == 0x23 and addr == ("192.0.2.1", 123)

    def recvfrom(self, n):
        if not self.reply:
            raise TimeoutError("timed out")
        t1 = self.box[0]
        t2 = t1 + 0.01 + self.ahead
        t3 = t2 + 0.002
        self.box[0] = t1 + 0.022
        pkt = bytes([0x24, self.stratum]) + b"\0" * 30 + ntp_bytes(t2) + ntp_bytes(t3)
        return pkt, ("192.0.2.1", 123)

    def close(self):
        pass


def run(ahead, **kw):
    box = [1_800_000_000.0]
    return ntp.query("ntp.example", now=lambda: box[0], resolve=lambda s: ("192.0.2.1", 123),
                     udp=lambda: FakeUdp(ahead, box, **kw))


def test_offset_sign_and_delay():
    r = run(5.0)
    assert r["offset_seconds"] == pytest.approx(-5.0, abs=0.001) and r["delay_seconds"] == pytest.approx(0.02, abs=0.001)
    assert r["server"] == "ntp.example" and r["address"] == "192.0.2.1" and r["stratum"] == 1
    assert run(-2.5)["offset_seconds"] == pytest.approx(2.5, abs=0.001)


def test_bad_replies():
    with pytest.raises(TimeoutError):
        run(0, reply=False)
    with pytest.raises(ValueError):
        run(0, stratum=0)


def test_check_falls_through_and_reports_failures():
    calls = []

    def q(sv):
        calls.append(sv)
        if sv != "c":
            raise OSError(f"{sv} unreachable")
        return {"server": "c", "offset_seconds": -1.0}
    r = ntp.check(("a", "b", "c", "d"), q)
    assert calls == ["a", "b", "c"] and r["server"] == "c" and r["tried"] == ["a", "b", "c"]
    assert r["errors"] == {"a": "a unreachable", "b": "b unreachable"}
    r = ntp.check(("a", "b"), lambda sv: (_ for _ in ()).throw(OSError("offline")))
    assert r == {"server": None, "tried": ["a", "b"], "errors": {"a": "offline", "b": "offline"}}


def test_report_and_log_text():
    ok = {"server": "ntp.nict.jp", "address": "133.243.238.163", "stratum": 1, "offset_seconds": -1.079,
          "delay_seconds": 0.014, "pc_time": "2026-12-13T10:00:00.000+09:00", "server_time": "2026-12-13T01:00:01.079+00:00"}
    assert clock.ntp_text(ok) == "時刻サーバー ntp.nict.jp: PC の時計は 1 秒遅れています（-1.079 秒、往復 0.014 秒）"
    text = "\n".join(clock.report_lines(None, ok))
    for s in ("[時刻の照合]", "ntp.nict.jp（133.243.238.163、stratum 1）", "2026-12-13T01:00:01.079+00:00",
              "-1.079 秒。＋は PC が進み。往復 0.014 秒"):
        assert s in text, s
    ng = {"server": None, "tried": ["ntp.nict.jp", "time.windows.com"], "errors": {}}
    assert clock.ntp_text(ng) == "時刻サーバーに接続できませんでした（ntp.nict.jp, time.windows.com）"
    both = "\n".join(clock.report_lines({"offset_seconds": 2.0}, ng))
    assert "接続できませんでした" in both and "基準の時計と見比べて測定" in both
    assert clock.report_lines(None, None) == []
