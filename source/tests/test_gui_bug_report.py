"""Exercise the real header and dialog without starting an external browser."""
import pytest

from test_gui_memory import qapp, win  # noqa: F401
from simager.gui import bug_report as report


@pytest.mark.parametrize("label, url", [
    ("GitHub Issues", "https://github.com/studio-msuic/S-Imager/issues/new/choose"),
    ("Google フォーム", "https://docs.google.com/forms/d/e/"
     "1FAIpQLSd323rFCmwXDBKb54AxhF7VSpAK2-WLWXejBZGLqVEtgUNjNg/viewform"),
])
def test_report_from_header(win, monkeypatch, label, url):
    opened = []
    dialogs = []
    monkeypatch.setattr(report.QDesktopServices, "openUrl", lambda u: opened.append(u.toString()) or True)
    monkeypatch.setattr(report.BugReportDialog, "exec", lambda self: dialogs.append(self) or 0)
    win.btn_bug_report.click()
    assert opened == []
    dialog, = dialogs
    button, = [b for b in dialog.findChildren(report.QPushButton) if b.text() == label]
    button.click()
    assert opened == [url]
    assert dialog.result() == report.QDialog.DialogCode.Accepted


def test_browser_failure_offers_copy_and_retry(qapp, monkeypatch):
    dialog = report.BugReportDialog(None)
    monkeypatch.setattr(report.QDesktopServices, "openUrl", lambda u: False)
    for url in (report.FORM, report.ISSUES):
        dialog.open_url(url)
        assert not dialog.error.isHidden()
        assert dialog.address.isReadOnly() and dialog.address.selectedText() == url
        assert dialog.result() == 0
