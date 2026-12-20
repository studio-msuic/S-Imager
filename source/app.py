"""S-Imager entry point (GUI; ``--engine`` runs the acquisition engine process)."""
import os
import sys

sys.dont_write_bytecode = True
if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))


def elevate_if_needed() -> bool:
    """Development launch: restart elevated (the frozen EXE elevates via its manifest).

    Returns True when a new elevated process was started and this one should exit.
    ``--no-elevate`` keeps the current (non-administrator) process, which is enough
    for converting existing RAW images.
    """
    import ctypes
    if getattr(sys, "frozen", False) or "--no-elevate" in sys.argv or "--elevated" in sys.argv:
        return False
    if os.environ.get("SIMAGER_NO_ELEVATE") == "1" or ctypes.windll.shell32.IsUserAnAdmin():
        return False
    script = os.path.abspath(sys.modules["__main__"].__file__)
    args = " ".join(f'"{a}"' for a in [script] + sys.argv[1:] + ["--elevated"])
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, args,
                                             os.path.dirname(script), 1)
    if rc > 32:
        return True
    from simager.i18n import tr
    print(tr("管理者への昇格がキャンセルされました。管理者権限なしで続行するには --no-elevate を付けて起動してください。"))
    return True


def main() -> int:
    import multiprocessing
    multiprocessing.freeze_support()
    if "--engine" in sys.argv:
        from simager.engine.main import main as engine_main
        return engine_main()
    from simager import config, i18n
    # before any UI / job module is imported: their texts are fixed at import time
    i18n.init_from_settings(config.load_settings(config.default_work_dir()))
    if elevate_if_needed():
        return 0
    from simager import audit
    audit.install("gui")
    config.redirect_temp(config.default_work_dir())
    from simager import crashlog
    crash = crashlog.open_file(os.path.join(config.default_log_dir(), "crash"), f"gui_{os.getpid()}.txt")
    if crash is not None:
        crashlog.enable(crash)
        crashlog.log_unhandled(crash)
    if not getattr(sys, "frozen", False):  # the EXE is grouped by its own path, with the icon inside it
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SImager.ForensicImager")
        except (AttributeError, OSError):
            pass
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from simager.gui.main_window import MainWindow
    app = QApplication(sys.argv)
    app.setApplicationName("S-Imager")
    app.setWindowIcon(QIcon(config.asset_path("s_imager.ico")))
    from simager.gui import theme
    theme.apply(app)
    w = MainWindow()
    from simager.gui.winicon import set_class_icon
    set_class_icon(w, config.asset_path("s_imager.ico"))
    w.show()
    rc = app.exec()
    audit.stage("exit")
    crashlog.disable()
    crashlog.close_file(crash)
    return rc


if __name__ == "__main__":
    sys.exit(main())
