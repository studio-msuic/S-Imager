"""Memory acquisition driver check on this PC (run as Administrator; no memory image is written).

  .venv\\Scripts\\python tools\\memory_admin_check.py

1. Windows' "pmem" service registration before / after (must be unchanged)
2. the driver is taken out of the bundled EXE, registered as SImagerPmem and loaded
3. memory ranges from the driver == ranges in the registry; NtBuildNumber == this Windows build
4. 64 MiB of the largest RAM range read with the PTE method (zero pages and read errors counted)
5. the kernel image found through the page tables from CR3 starts with "MZ" / "PE" (the data is real memory)
6. unload: SImagerPmem service and \\\\.\\pmem are gone, the driver file is deleted
The report is written to logs\\memory_admin_check_<time>.txt in this project folder.
"""
import ctypes
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.memory import job as memjob  # noqa: E402
from simager.memory import pmem  # noqa: E402
from simager.winapi import scm  # noqa: E402

LINES: list[str] = []
SPAN = 64 << 20


def say(msg: str) -> None:
    print(msg, flush=True)
    LINES.append(msg)


def ok(cond: bool, what: str) -> bool:
    say(f"[{'OK' if cond else 'NG'}] {what}")
    return cond


PA_MASK = 0x000FFFFFFFFFF000


def kernel_header(reader, cr3: int, va: int) -> tuple[int | None, bytes]:
    """Physical address of ``va`` (4-level paging, large pages) and the first bytes of that page."""
    q = lambda pa: int.from_bytes(reader.read(pa, 8), "little")
    table = cr3 & PA_MASK
    for shift, large_mask in ((39, None), (30, 0x000FFFFFC0000000), (21, 0x000FFFFFFFE00000), (12, None)):
        e = q(table + ((va >> shift) & 0x1FF) * 8)
        if not e & 1:
            return None, b""
        if shift == 12:
            pa = (e & PA_MASK) | (va & 0xFFF)
            break
        if large_mask and e & 0x80:
            pa = (e & large_mask) | (va & ((1 << shift) - 1))
            break
        table = e & PA_MASK
    return pa, reader.read(pa, 0x200)


def main() -> int:
    say(f"S-Imager memory driver check  {time.strftime('%Y-%m-%d %H:%M:%S')}  build {sys.getwindowsversion().build}")
    if not ctypes.windll.shell32.IsUserAnAdmin():
        say("管理者として実行してください（右クリック → 管理者として実行）")
        return 2
    results = []
    win_before = scm.service_exists("pmem")
    say(f"Windows の pmem サービス（実行前）: {win_before}")
    say(f"SImagerPmem の残り: {pmem.stale_service()}   \\\\.\\pmem の存在: {pmem.device_exists()}")
    if pmem.stale_service():
        pmem.remove_stale_service()
        say("前回の SImagerPmem を削除しました")
    work = os.path.join(ROOT, "work", "memcheck")
    os.makedirs(work, exist_ok=True)
    path = os.path.join(work, f"simager_pmem_{os.getpid()}.sys")
    rec = pmem.extract_driver(memjob.winpmem_path(), path)
    say(f"ドライバ: {path}  SHA-256 {rec['sha256']}")
    d = pmem.Driver(lambda m: say(f"  操作: {m}"))
    try:
        d.load(path)
        d.open()
        results.append(ok(True, "ドライバの読み込みと \\\\.\\pmem のオープン"))
        info = d.info()
        reg = pmem.registry_runs()
        for s, n in info["runs"]:
            say(f"  driver   Start 0x{s:012X} Length 0x{n:012X}")
        for s, n in reg or []:
            say(f"  registry Start 0x{s:012X} Length 0x{n:012X}")
        results.append(ok(pmem.check_runs(info["runs"]) is None, "ドライバのメモリ範囲の形式"))
        results.append(ok(info["runs"] == reg, "ドライバとレジストリのメモリ範囲が一致"))
        results.append(ok(info["nt_build"] == sys.getwindowsversion().build,
                          f"NtBuildNumber {info['nt_build']} == Windows のビルド番号"))
        say(f"  KernBase 0x{info['kernel_base']:X}  CR3 0x{info['cr3']:X}")
        for mode in memjob.MODES:
            try:
                d.set_mode(mode)
                say(f"読み取り方式: {pmem.MODE_JA[mode]}")
                break
            except OSError as e:
                say(f"読み取り方式 {pmem.MODE_JA[mode]} は使えません: {e}")
        errors: list = []
        reader = memjob._Reader(d, errors)
        start, length = max(info["runs"], key=lambda r: r[1])
        span = min(SPAN, length)
        t0 = time.perf_counter()
        zero_pages = 0
        for off in range(start, start + span, memjob.CHUNK):
            data = reader.read(off, min(memjob.CHUNK, start + span - off))
            zero_pages += sum(1 for p in range(0, len(data), pmem.PAGE) if not any(data[p:p + pmem.PAGE]))
        el = time.perf_counter() - t0
        pages = span // pmem.PAGE
        say(f"最大の範囲 0x{start:X} から {span >> 20} MiB: {el:.2f} 秒（{span / el / 1e6:,.0f} MB/s）、全ゼロのページ {zero_pages}/{pages}、"
            f"読めなかった量 {reader.bad_bytes} bytes")
        for e in errors[:20]:
            say(f"  読めず 0x{e['offset']:X} + 0x{e['length']:X}: {e['error']}")
        results.append(ok(zero_pages < pages * 0.9, "メモリの内容を読めた（ほとんどが 0 ではない）"))
        pa, head = kernel_header(reader, info["cr3"], info["kernel_base"])
        pe = int.from_bytes(head[0x3C:0x40], "little") if len(head) >= 0x40 else 0
        good = head[:2] == b"MZ" and 0 < pe <= 0x1FC and head[pe:pe + 4] == b"PE\0\0"
        say(f"KernBase 0x{info['kernel_base']:X} → 物理 0x{pa or 0:X}  先頭 {head[:4].hex()}")
        results.append(ok(good, "ページテーブルをたどった先にカーネルの先頭（MZ / PE）がある"))
    except OSError as e:
        results.append(ok(False, f"ドライバの操作: {e}"))
    finally:
        try:
            d.unload()
        except OSError as e:
            say(f"解放・登録削除の失敗: {e}")
        try:
            os.remove(path)
        except OSError as e:
            say(f"ドライバファイルを削除できません: {e}")
    results.append(ok(scm.service_exists(pmem.SERVICE_NAME) is False, "SImagerPmem の登録が残っていない"))
    results.append(ok(not pmem.device_exists(), "\\\\.\\pmem が残っていない"))
    results.append(ok(not os.path.exists(path), "ドライバファイルが残っていない"))
    win_after = scm.service_exists("pmem")
    results.append(ok(win_after == win_before, f"Windows の pmem サービスの登録が変わっていない（実行後: {win_after}）"))
    say("総合: " + ("すべて OK" if all(results) else "NG あり"))
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    out = os.path.join(ROOT, "logs", f"memory_admin_check_{time.strftime('%Y%m%d_%H%M%S')}.txt")
    with open(out, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    print(f"\n結果: {out}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
