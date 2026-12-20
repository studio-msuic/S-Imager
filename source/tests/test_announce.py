"""保全終了の知らせ（音声ファイル＋イメージ名の読み上げ）。音は鳴らさず、何をどの順で鳴らすかを確かめる。"""
import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")
QtTTS = pytest.importorskip("PySide6.QtTextToSpeech")

from simager import config  # noqa: E402
from simager.gui import announce  # noqa: E402

State = QtTTS.QTextToSpeech.State


@pytest.fixture(scope="module")
def qapp():
    yield QtW.QApplication.instance() or QtW.QApplication([])


@pytest.mark.parametrize("r, key", [
    (None, "incomplete"),
    ({"status": "COMPLETE", "verification": {"status": "PASS"}}, "done"),
    ({"status": "COMPLETE", "verification": {"status": "PASS"}, "read_error_bytes": 4096}, "warn"),
    ({"status": "COMPLETE", "verification": {"status": "NOT_VERIFIED"}}, "done"),
    ({"status": "COMPLETE", "verification": {"status": "SKIPPED"}}, "done"),
    ({"status": "COMPLETE", "verification": {"status": "INCOMPLETE"}}, "warn"),
    ({"status": "COMPLETE"}, "done"),
    ({"status": "COMPLETE_WITH_ERRORS", "verification": {"status": "PASS"}}, "warn"),
    ({"status": "COMPLETE_WITH_BAD_SECTORS", "verification": {"status": "PASS"}}, "warn"),
    ({"status": "PARTIAL", "verification": {"status": "PASS"}}, "warn"),
    ({"status": "PARTIAL_PARTS", "verification": {"status": "PASS"}}, "warn"),
    ({"status": "COMPLETE", "verification": {"status": "FAIL"}}, "fail"),
    ({"status": "CANCELLED", "verification": {"status": "NOT_VERIFIED"}}, "cancel"),
    ({"status": "FAILED"}, "incomplete"),
    ({"status": "INCOMPLETE"}, "incomplete"),
    ({"status": "SOURCE_DISCONNECTED"}, "incomplete"),
    ({"status": "DISK_FULL"}, "incomplete"),
    ({"status": "RESUME_MISMATCH"}, "incomplete"),
    ({"status": "BLOCKED"}, None),
])
def test_outcome(r, key):
    assert announce.outcome(r) == key


def test_image_name_and_headline():
    r = {"status": "COMPLETE", "verification": {"status": "PASS"},
         "output_files": [r"\\server\share\証拠\CASE1.E01", r"\\server\share\証拠\CASE1.E02"]}
    assert announce.image_name(r) == "CASE1.E01"
    assert announce.headline(r) == "CASE1.E01 の保全が完了しました"
    r = {"status": "CANCELLED", "output_files": ["D:/x/mem.raw.partial"]}
    assert announce.headline(r) == "mem.raw の保全を中止しました"
    assert announce.headline({"status": "FAILED"}) == "保全が完了しませんでした"
    assert announce.headline({"status": "BLOCKED", "output_files": ["a.E01"]}) == ""


def test_sentences_cover_every_outcome():
    for lang in announce.LANGS:
        for key in announce.HEADLINES:
            assert announce.sentence(lang, key, "")
            if not key.startswith("batch_"):
                assert "X.E01" in announce.sentence(lang, key, "X.E01")
    assert announce.sentence("en", "done", "C.E01") == "Acquisition of C.E01 is complete."
    assert announce.sentence("ja", "cancel", "") == "保全を中止しました"


class FakeVoice:
    def __init__(self, name):
        self._name = name

    def name(self):
        return self._name


class FakeTTS:
    def __init__(self, a, lang, log, start=True):
        self.a, self.lang, self.log, self.start = a, lang, log, start
        self.v = None

    def setVoice(self, v):
        self.v = v

    def voice(self):
        return self.v

    def say(self, text):
        self.log.append(("say", self.lang, self.v.name(), text))
        if self.start:
            self.a._on_state(State.Speaking, self.lang)

    def done(self):
        self.a._on_state(State.Ready, self.lang)

    def stop(self):
        pass


def fake_announcer(qapp, monkeypatch, settings=None, ja=True, en=True, start=True, clips=True, tmp=None):
    monkeypatch.delenv(announce.NO_SOUND_ENV, raising=False)
    clip_dir = tmp
    if clips:
        for lang in announce.LANGS:
            for key in announce.HEADLINES:
                (clip_dir / f"{lang}_{key}.wav").write_bytes(b"RIFF")
    monkeypatch.setattr(announce, "clip_path", lambda lang, key: str(clip_dir / f"{lang}_{key}.wav"))
    s = {**{k: v for k, v in config.DEFAULTS.items() if k.startswith("announce")}, **(settings or {})}
    a = announce.Announcer(s)
    log = []
    a._loaded = True
    a.engine = "fake"
    a.voices = {"ja": [FakeVoice("Microsoft Haruka"), FakeVoice("Microsoft Ayumi")] if ja else [],
                "en": [FakeVoice("Microsoft David"), FakeVoice("Microsoft Zira")] if en else []}
    a.tts = {lang: FakeTTS(a, lang, log, start) for lang in announce.LANGS}
    monkeypatch.setattr(a, "_play_clip", lambda lang, key: log.append(("clip", lang, key)))
    monkeypatch.setattr(a, "_stop_clip", lambda: None)
    monkeypatch.setattr(a, "_beep", lambda: log.append(("beep",)))
    return a, log


@pytest.fixture
def fake(qapp, monkeypatch, tmp_path):
    return lambda **kw: fake_announcer(qapp, monkeypatch, tmp=tmp_path, **kw)


def wait(qapp, ms):
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def test_default_reads_name_with_zira_then_english_clip(fake, qapp, monkeypatch):
    a, log = fake()
    a.notify({"status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["C:/e/CASE1.E01"]})
    assert log == [("say", "en", "Microsoft Zira", "CASE1.E01")]
    a.tts["en"].done()
    assert log[-1] == ("clip", "en", "done")


def test_japanese_without_extension(fake, qapp, monkeypatch):
    a, log = fake(settings={"announce_language": "ja", "announce_ext": False,
                                                "announce_voice_ja": "Microsoft Ayumi"})
    a.notify({"status": "COMPLETE", "verification": {"status": "FAIL"}, "output_files": ["C:/e/CASE1.E01"]})
    a.tts["ja"].done()
    assert log == [("say", "ja", "Microsoft Ayumi", "CASE1 の"), ("clip", "ja", "fail")]


def test_no_japanese_voice_reads_name_in_english(fake, qapp, monkeypatch):
    a, log = fake(settings={"announce_language": "ja"}, ja=False)
    a.notify({"status": "CANCELLED", "output_files": ["x.E01"]})
    a.tts["en"].done()
    assert log == [("say", "en", "Microsoft Zira", "x.E01"), ("clip", "ja", "cancel")]


@pytest.mark.parametrize("settings, ja, en", [
    ({"announce_name": False}, True, True),
    ({}, False, False),
])
def test_clip_only(fake, qapp, monkeypatch, settings, ja, en):
    a, log = fake(settings=settings, ja=ja, en=en)
    a.notify({"status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["x.E01"]})
    assert log == [("clip", "en", "done")]


def test_no_name_plays_clip_only(fake, qapp, monkeypatch):
    a, log = fake()
    a.notify(None)
    assert log == [("clip", "en", "incomplete")]


def test_off_or_blocked_is_silent(fake, qapp, monkeypatch):
    a, log = fake(settings={"announce": False})
    a.notify({"status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["x.E01"]})
    a, log2 = fake()
    a.notify({"status": "BLOCKED", "output_files": ["x.E01"]})
    assert log == [] and log2 == []


def test_silent_tts_failure_still_plays_clip(fake, qapp, monkeypatch):
    monkeypatch.setattr(announce, "START_TIMEOUT_MS", 50)
    a, log = fake(start=False)
    a.notify({"status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["x.E01"]})
    assert log == [("say", "en", "Microsoft Zira", "x.E01")]
    wait(qapp, 300)
    assert log[-1] == ("clip", "en", "done")


def test_tts_that_never_ends_still_plays_clip(fake, qapp, monkeypatch):
    monkeypatch.setattr(announce, "SPEAK_TIMEOUT_MS", 50)
    a, log = fake()
    a.notify({"status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["x.E01"]})
    wait(qapp, 300)
    assert log[-1] == ("clip", "en", "done")
    a.tts["en"].done()
    assert [e for e in log if e[0] == "clip"] == [("clip", "en", "done")]


def test_second_notify_replaces_first(fake, qapp, monkeypatch):
    a, log = fake()
    a.notify({"status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["a.E01"]})
    a.notify({"status": "CANCELLED", "output_files": ["b.E01"]})
    a.tts["en"].done()
    assert [e for e in log if e[0] == "clip"] == [("clip", "en", "cancel")]


DONE = {"status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["C:/e/CASE1.E01"]}


def test_without_clips_reads_whole_sentence(fake):
    a, log = fake(clips=False)
    a.notify(DONE)
    a.tts["en"].done()
    assert log == [("say", "en", "Microsoft Zira", "Acquisition of CASE1.E01 is complete.")]


def test_without_clips_japanese_without_extension(fake):
    a, log = fake(clips=False, settings={"announce_language": "ja", "announce_ext": False})
    a.notify({**DONE, "verification": {"status": "FAIL"}})
    assert log == [("say", "ja", "Microsoft Haruka", "CASE1 の保全は終わりましたが、検証が一致しませんでした。結果を確認してください")]


def test_without_clips_no_japanese_voice_uses_english_sentence(fake):
    a, log = fake(clips=False, settings={"announce_language": "ja"}, ja=False)
    a.notify({"status": "CANCELLED", "output_files": ["x.E01"]})
    assert log == [("say", "en", "Microsoft Zira", "Acquisition of x.E01 was cancelled.")]


def test_without_clips_name_off_reads_plain_sentence(fake):
    a, log = fake(clips=False, settings={"announce_name": False})
    a.notify(DONE)
    assert log == [("say", "en", "Microsoft Zira", "Acquisition is complete.")]


def test_without_clips_or_voices_beeps(fake):
    a, log = fake(clips=False, ja=False, en=False)
    a.notify(DONE)
    assert log == [("beep",)]


def test_without_clips_silent_tts_failure_beeps(fake, qapp, monkeypatch):
    monkeypatch.setattr(announce, "START_TIMEOUT_MS", 50)
    a, log = fake(clips=False, start=False)
    a.notify(DONE)
    wait(qapp, 300)
    assert log[-1] == ("beep",)


def test_org_can_set_announce_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "app_root", lambda: str(tmp_path))
    (tmp_path / config.ORG_FILE).write_text(json.dumps({"announce": False, "announce_language": "ja"}), encoding="utf-8")
    s = config.load_settings(str(tmp_path / "work"))
    assert s["announce"] is False and s["announce_language"] == "ja"
    (tmp_path / config.ORG_FILE).write_text(json.dumps({"announce_language": "fr"}), encoding="utf-8")
    org, problem = config.load_org_defaults()
    assert "announce_language" not in org and "announce_language" in problem


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "default_work_dir", lambda: str(tmp_path / "work"))
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    w = mwmod.MainWindow()
    yield w
    w.close()
    qapp.processEvents()


def test_settings_saved_and_restored(win, qapp, tmp_path, monkeypatch):
    assert win.ck_announce.isChecked() and win.cb_announce_lang.currentData() == "en"
    win.cb_announce_lang.setCurrentIndex(win.cb_announce_lang.findData("ja"))
    win.ck_announce_ext.setChecked(False)
    win.ck_announce.setChecked(False)
    assert not win.ck_announce_name.isEnabled() and not win.btn_announce_test.isEnabled()
    saved = json.load(open(config.settings_path(str(tmp_path / "work")), encoding="utf-8"))
    assert (saved["announce"], saved["announce_language"], saved["announce_ext"]) == (False, "ja", False)
    assert win.announcer.settings["announce"] is False
    from simager.gui import main_window as mwmod
    w2 = mwmod.MainWindow()
    try:
        assert not w2.ck_announce.isChecked() and w2.cb_announce_lang.currentData() == "ja"
        assert not w2.ck_announce_ext.isChecked()
    finally:
        w2.close()


def test_result_banners_show_image_name(win):
    played = []
    win.announcer.notify = lambda r: played.append(r)
    r = {"status": "COMPLETE", "verification": {"status": "PASS"}, "messages": [], "output_files": ["C:/e/CASE7.E01"]}
    win.result = r
    win._on_finished(0)
    assert win.result_banner.text().splitlines()[0] == "CASE7.E01 の保全が完了しました"
    win.memory_tab.result = {**r, "output_files": ["C:/e/mem.raw"], "spec": {}}
    win.memory_tab.on_finished(0)
    assert win.memory_tab.banner.text().splitlines()[0] == "mem.raw の保全が完了しました"
    assert len(played) == 2
    win.memory_tab.result = None
    win.memory_tab.on_finished(1)
    assert played[-1] is None
