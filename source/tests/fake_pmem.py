"""Stand-in for the WinPmem driver controller: no service is created and no driver is loaded."""
import ctypes
import hashlib
import threading
import time

PAGE = 0x1000


def page_bytes(addr: int) -> bytes:
    return hashlib.sha256(b"pg%d" % (addr // PAGE)).digest() * (PAGE // 32)


def physical(off: int, n: int) -> bytes:
    first = off - off % PAGE
    blob = b"".join(page_bytes(a) for a in range(first, off + n, PAGE))
    return blob[off - first:off - first + n]


class Config:
    def __init__(self):
        self.runs = [(0x1000, 0x9E000), (0x100000, 0x200000)]
        self.bad_pages: set[int] = set()
        self.fail_load = False
        self.info_error = None
        self.bad_modes: set[int] = set()
        self.registered = False
        self.windows_pmem = True
        self.delay = 0.0
        self.started = threading.Event()
        self.calls: list[str] = []

    def image(self) -> bytes:
        end = self.runs[-1][0] + self.runs[-1][1]
        out = bytearray(end)
        for s, n in self.runs:
            out[s:s + n] = physical(s, n)
        for p in self.bad_pages:
            out[p:p + PAGE] = bytes(PAGE)
        return bytes(out)

    def service_state(self, name):
        from simager.memory import pmem
        return self.registered if name == pmem.SERVICE_NAME else self.windows_pmem if name == "pmem" else False


class FakeDriver:
    def __init__(self, cfg: Config, note):
        self.cfg = cfg
        self.note = note

    def load(self, path):
        self.cfg.calls.append("load")
        if self.cfg.fail_load:
            raise OSError(577, "StartServiceW SImagerPmem: Windows cannot verify the digital signature (Win32 577)")
        self.cfg.registered = True
        self.note("サービス SImagerPmem を登録")

    def open(self):
        self.cfg.calls.append("open")

    def info(self):
        if self.cfg.info_error:
            raise OSError(0, self.cfg.info_error)
        return {"cr3": 0x1AA000, "nt_build": 26200, "kernel_base": 0xFFFFF80000000000, "runs": list(self.cfg.runs)}

    def set_mode(self, mode):
        self.cfg.calls.append(f"mode{mode}")
        if mode in self.cfg.bad_modes:
            raise OSError(31, "DeviceIoControl: not supported")

    def read(self, off, buf, n):
        self.cfg.started.set()
        if self.cfg.delay:
            time.sleep(self.cfg.delay)
        for p in range(off - off % PAGE, off + n, PAGE):
            if p in self.cfg.bad_pages:
                raise OSError(1117, f"ReadFile 0x{off:X}: I/O device error (Win32 1117)")
        ctypes.memmove(buf, physical(off, n), n)
        return n

    def close(self):
        pass

    def unload(self):
        self.cfg.calls.append("unload")
        self.cfg.registered = False
        self.note("サービス SImagerPmem の登録を削除")
