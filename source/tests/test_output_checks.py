"""Destination file-system / free-space pre-check, default split size, benchmark CSV."""
import csv
import json
import os

from simager import config
from simager.engine.job import output_checks
from simager.safety import checks

GiB = 1 << 30


def spec(fmt="E01", seg=50 * GiB, size=500 * GiB, comp="deflate", dests=None):
    return {"source": {"kind": "disk", "size": size},
            "output": {"format": fmt, "dest_dir": "D:\\case", "base_name": "x", "compression": comp,
                       "segment_size": seg, "destinations": dests}}


def fs(name, free):
    return lambda path: (name, free)


def test_fat32_with_50gib_segments_is_blocked():
    items = output_checks(spec(), fs("FAT32", 10 << 40))
    assert items[0].status == checks.UNSAFE and "4 GiB" in items[0].message


def test_fat32_with_small_segments_is_allowed():
    items = output_checks(spec(seg=4095 << 20), fs("FAT32", 10 << 40))
    assert items[0].status == checks.SAFE


def test_fat32_aff4_larger_than_4gib_is_blocked():
    items = output_checks(spec(fmt="AFF4", seg=0), fs("FAT32", 10 << 40))
    assert items[0].status == checks.UNSAFE


def test_ntfs_and_exfat_allow_50gib_segments():
    for name in ("NTFS", "exFAT", "ReFS"):
        assert output_checks(spec(), fs(name, 10 << 40))[0].status == checks.SAFE


def test_free_space_uncompressed_is_blocked_compressed_is_noted():
    assert output_checks(spec(fmt="RAW", comp="none"), fs("NTFS", 100 * GiB))[0].status == checks.UNSAFE
    it = output_checks(spec(comp="deflate"), fs("NTFS", 100 * GiB))[0]
    assert it.status == checks.SAFE and any("容量不足" in n for n in it.notes)


def test_distributed_aff4_checks_every_destination():
    items = output_checks(spec(fmt="AFF4", dests=["D:\\a", "E:\\b"]), lambda p: ("FAT32" if p.startswith("E") else "NTFS", 1 << 50))
    assert [i.status for i in items] == [checks.SAFE, checks.UNSAFE]


def test_default_split_is_50gib_and_old_default_is_migrated(tmp_path):
    assert config.DEFAULTS["segment_mb"] == 50 * 1024
    assert config.load_settings(str(tmp_path))["segment_mb"] == 51200
    config.save_settings(str(tmp_path), {"segment_mb": 2048})          # settings from the previous version
    assert config.load_settings(str(tmp_path))["segment_mb"] == 51200
    config.save_settings(str(tmp_path), {"segment_mb": 4000, "settings_version": 2})   # user's own choice kept
    assert config.load_settings(str(tmp_path))["segment_mb"] == 4000



def test_org_defaults_override_and_follow_policy_changes(tmp_path, monkeypatch):
    org = tmp_path / "org_settings.json"
    monkeypatch.setattr(config, "org_settings_path", lambda: str(org))
    work = str(tmp_path / "work")
    org.write_text('{"_note": "組織の既定", "segment_mb": 4095}', encoding="utf-8-sig")
    s = config.load_settings(work)
    assert s["segment_mb"] == 4095
    s["segment_mb"] = 8000                                     # examiner's own choice is kept
    config.save_settings(work, s)
    assert config.load_settings(work)["segment_mb"] == 8000
    org.write_text('{"segment_mb": 20480}', encoding="utf-8")  # organization changes its policy
    s = config.load_settings(work)
    assert s["segment_mb"] == 20480
    config.save_settings(work, s)
    org.unlink()
    assert config.load_settings(work)["segment_mb"] == 20480


def test_org_defaults_reject_bad_values(tmp_path, monkeypatch):
    org = tmp_path / "org_settings.json"
    monkeypatch.setattr(config, "org_settings_path", lambda: str(org))
    assert config.load_org_defaults() == ({}, "")
    org.write_bytes('{"examiner": "鑑識 太郎", "segment_mb": -1, "verify": 1, "nope": 2}'.encode("cp932"))
    vals, problem = config.load_org_defaults()
    assert vals == {"examiner": "鑑識 太郎"} and all(k in problem for k in ("segment_mb", "verify", "nope"))
    org.write_text('{"format": "XYZ", "level": 0, "hashes": ["crc"], "compression": "lz4"}', encoding="utf-8")
    vals, problem = config.load_org_defaults()
    assert vals == {"compression": "lz4"} and all(k in problem for k in ("format", "level", "hashes"))
    org.write_text("{segment_mb: 1}", encoding="utf-8")
    assert config.load_org_defaults()[0] == {} and "書式" in config.load_org_defaults()[1]
    assert config.load_settings(str(tmp_path))["segment_mb"] == 51200

def test_benchmark_writes_csv(image_file, tmp_path):
    import threading
    from simager.benchmark.bench import CSV_HEADER, run_benchmark
    img = image_file(8 << 20)
    events = []
    spec_ = {"source": {"kind": "image", "image_paths": [img["path"]], "label": "t"},
             "output": {"format": "RAW", "dest_dir": str(tmp_path / "d"), "base_name": "b"},
             "perf": {"block_size": 1 << 20, "queue_depth": 4, "buffer_mb": 16}, "hashes": ["md5"],
             "work_dir": str(tmp_path / "w"), "log_dir": str(tmp_path / "l"), "workers_list": [1, 2],
             "matrix": [{"format": "RAW", "compression": "none", "level": 0},
                        {"format": "E01", "compression": "deflate", "level": 1}]}
    os.makedirs(tmp_path / "d")
    run_benchmark(spec_, events.append, threading.Event())
    done = [e for e in events if e["type"] == "bench_done"][0]
    with open(done["csv"], encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert rows[0] == CSV_HEADER
    assert len(rows) == 1 + 3                       # RAW x1 + E01 deflate x2 workers
    assert {r[1] for r in rows[1:]} == {"RAW", "E01"}
    assert all(r[12] == "COMPLETE" for r in rows[1:])
    assert json.load(open(done["file"], encoding="utf-8"))["rows"]

def _bench_spec(img, tmp_path, log_dir):
    return {"source": {"kind": "image", "image_paths": [img["path"]], "label": "t"},
            "output": {"format": "RAW", "dest_dir": str(tmp_path / "d"), "base_name": "b"},
            "perf": {"block_size": 1 << 20, "queue_depth": 4, "buffer_mb": 16}, "hashes": ["md5"],
            "work_dir": str(tmp_path / "w"), "log_dir": log_dir, "workers_list": [1],
            "matrix": [{"format": "RAW", "compression": "none", "level": 0}]}


def test_benchmark_closes_the_writer_when_a_run_fails_and_goes_on(image_file, tmp_path, monkeypatch):
    import threading
    from simager.benchmark import bench
    img = image_file(4 << 20)
    os.makedirs(tmp_path / "d")
    aborted = []
    real = bench.jobmod.make_writer

    def make(sub, size, sector):
        w = real(sub, size, sector)
        orig = w.abort
        w.abort = lambda: (aborted.append(1), orig())[1]
        return w
    monkeypatch.setattr(bench.jobmod, "make_writer", make)
    calls = []

    class Boom:
        def __init__(self, *a, **k):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("disk full")
            self.real = real_pipeline(*a, **k)

        def run(self):
            return self.real.run()
    real_pipeline = bench.Pipeline
    monkeypatch.setattr(bench, "Pipeline", Boom)
    spec_ = _bench_spec(img, tmp_path, str(tmp_path / "l"))
    spec_["matrix"] = spec_["matrix"] * 2
    events = []
    rows = bench.run_benchmark(spec_, events.append, threading.Event())
    assert aborted and "disk full" in rows[0]["error"] and rows[1]["status"] == "COMPLETE"
    assert not any(n.startswith("_bench_") for n in os.listdir(tmp_path / "d"))


def test_benchmark_results_in_the_same_second_and_in_a_deep_folder(image_file, tmp_path, monkeypatch):
    import threading
    from simager.benchmark import bench
    img = image_file(2 << 20)
    os.makedirs(tmp_path / "d")
    deep = os.path.join(str(tmp_path), *["ベンチ結果 長いフォルダ名_" + str(i) for i in range(12)])
    assert len(deep) > 260
    monkeypatch.setattr(bench.time, "strftime", lambda fmt, *a: "20261218_120000")
    files = []
    for _ in range(2):
        events = []
        bench.run_benchmark(_bench_spec(img, tmp_path, deep), events.append, threading.Event())
        done = [e for e in events if e["type"] == "bench_done"][0]
        assert "error" not in done, done
        files += [done["file"], done["csv"]]
    assert len(set(files)) == 4 and files[2].endswith("_2.json")
