"""Where does S-Imager write?  (chapter 20.5)

Runs the complete GUI flow offscreen (start -> select RAW image source -> safety
check -> acquire E01 -> verify -> exit) with SIMAGER_AUDIT_LOG set, so both the
GUI and the engine subprocess log every write-type file operation made through
Python.  In addition, directories where native libraries could write are
snapshotted before/after (catches writes by Qt, libewf, COM, etc. that bypass
Python), and differences are reported.  Other processes on the PC can also
change those directories; such entries are listed as "要確認".

usage: python tools/audit_writes.py <test_root>
"""
import collections
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tests"))


def snapshot(dirs, depth=3):
    snap = {}
    for base in dirs:
        if not os.path.isdir(base):
            continue
        base_depth = base.rstrip("\\").count("\\")
        for dp, dns, fns in os.walk(base):
            if dp.count("\\") - base_depth >= depth:
                dns[:] = []
            for fn in fns:
                p = os.path.join(dp, fn)
                try:
                    st = os.stat(p)
                    snap[p] = (st.st_size, st.st_mtime_ns)
                except OSError:
                    pass
    return snap


def main():
    test_root = os.path.abspath(sys.argv[1])
    os.makedirs(test_root, exist_ok=True)
    audit_log = os.path.join(test_root, "audit.jsonl")
    if os.path.exists(audit_log):
        os.remove(audit_log)
    os.environ["SIMAGER_AUDIT_LOG"] = audit_log
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    user_temp = os.environ["TEMP"]
    local = os.environ["LOCALAPPDATA"]
    watch = [user_temp, os.environ["APPDATA"], local, os.environ["USERPROFILE"]]
    src_dir = os.path.join(test_root, "source")
    os.makedirs(src_dir, exist_ok=True)
    from conftest import make_test_image
    img = os.path.join(src_dir, "evidence.raw")
    if not os.path.exists(img):
        make_test_image(img, 64 << 20, seed=11)
    watch.append(src_dir)
    before = snapshot(watch)
    t_start = time.time()

    from simager import audit, config
    audit.install("gui")
    config.redirect_temp(config.default_work_dir())
    from PySide6.QtWidgets import QApplication
    from simager.gui import main_window as mw
    app = QApplication([])
    mw.QMessageBox.question = staticmethod(lambda *a, **k: mw.QMessageBox.StandardButton.Yes)
    w = mw.MainWindow()

    def pump(cond, timeout=300):
        t = time.time()
        while not cond():
            app.processEvents()
            time.sleep(0.02)
            if time.time() - t > timeout:
                raise TimeoutError
    pump(lambda: w.btn_refresh.isEnabled())
    w.use_image_source(img)
    w.ed_dest.setText(os.path.join(test_root, "dest"))
    w.ed_base.setText(time.strftime("AUDIT_%H%M%S"))
    w.run_safety()
    assert w.report.can_start, w.report.text()
    w.ck_confirm.setChecked(True)
    w.start_acquisition()
    pump(lambda: w.proc is None and w.result is not None)
    audit.stage("exit")
    w.close()
    app.processEvents()
    after = snapshot(watch)
    status = (w.result["status"], w.result["verification"]["status"])

    events = [json.loads(l) for l in open(audit_log, encoding="utf-8")]
    expected_roots = [os.path.normcase(p) for p in (config.default_work_dir(), config.default_log_dir(),
                                                    os.path.join(test_root, "dest"), audit_log)]

    def cat(p):
        p = os.path.normcase(os.path.abspath(p))
        return "想定内（作業/ログ/保存先）" if any(p.startswith(r) for r in expected_roots) else "想定外"

    by_stage = collections.defaultdict(list)
    for e in events:
        if e["event"] == "stage":
            continue
        by_stage[(e["role"], e["stage"])].append((cat(e["path"]), e["event"], e["path"]))
    changed = []
    for p, v in after.items():
        if before.get(p) != v and v[1] >= int(t_start * 1e9) - 2_000_000_000:
            changed.append(p)
    lines = [f"# S-Imager 書き込み先監査  {time.strftime('%Y-%m-%d %H:%M:%S')}", "",
             f"結果: 取得 {status[0]} / 検証 {status[1]}", f"取得元: {img}", "",
             "## Python 監査フックで記録された書き込み系操作（GUI・エンジン両プロセス）", ""]
    unexpected = 0
    for (role, stg), items in by_stage.items():
        lines.append(f"### {role} / 段階: {stg}  ({len(items)} 件)")
        seen = set()
        for c, ev, p in items:
            key = (c, ev, os.path.dirname(p))
            if key in seen:
                continue
            seen.add(key)
            if c == "想定外":
                unexpected += 1
            lines.append(f"- [{c}] {ev} {p}")
        lines.append("")
    lines += ["## ディレクトリ差分（ネイティブDLLによる書き込みも含む。他プロセスの変更が混在しうる）",
              f"監視: {', '.join(watch)}", ""]
    src_changed = [p for p in changed if os.path.normcase(p).startswith(os.path.normcase(src_dir))]
    for p in changed:
        c = "**取得元フォルダ**" if p in src_changed else ("想定内（作業/ログ/保存先/監査ログ）" if cat(p) != "想定外" else "要確認（他プロセスの可能性）")
        lines.append(f"- {c} {p}")
    if not changed:
        lines.append("- 変化なし")
    lines += ["", f"Python 経由の想定外書き込み: {unexpected} 件", f"取得元フォルダ内の変化: {len(src_changed)} 件"]
    out = os.path.join(test_root, "audit_report.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
