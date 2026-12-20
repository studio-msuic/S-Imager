"""Auto Performance Controller on simulated throughput curves (virtual clock, runs instantly)."""
import pytest

from simager.tuning.controller import (LOGICAL, RESCUE, AutoPerformanceController, Knob, Profile, classify,
                                       memory_budget)


class Sim:
    """Work advances with virtual time at rate(values).  ``health`` is fixed by the test."""

    def __init__(self, rate, health=None, noise=None):
        self.t = 0.0
        self.bytes = 0.0
        self.files = 0.0
        self.rate = rate
        self.h = health or {}
        self.noise = noise
        self.values = {}

    def clock(self):
        return self.t

    def sleep(self, dt):
        r = self.rate(self.values)
        if self.noise:
            r *= self.noise(self.t)
        self.bytes += r * dt * (1 << 20)
        self.files += r * dt * 10
        self.t += dt

    def counters(self):
        return int(self.files), int(self.bytes), None

    def health(self):
        return dict(self.h)

    def knob(self, name, start, role="read", maximum=16):
        self.values[name] = start
        return Knob(name, name, lambda: self.values[name], lambda v: self.values.__setitem__(name, v), 1, maximum,
                    role=role)


FAST = Profile("test", window=10, settle=2, rounds=3, warmup=5, reprobe=30)


def run(sim, knobs, profile=FAST, cycles=4):
    c = AutoPerformanceController(sim, knobs, profile, None, clock=sim.clock, sleep=sim.sleep)
    end = profile.warmup + cycles * (profile.reprobe + 400)
    orig = c._wait

    def bounded(seconds, guard=False):
        if sim.t > end:
            c.stop_event.set()
        return orig(seconds, guard)
    c._wait = bounded
    c.run()
    return c


def peak_at(best, name="read_workers", slope=0.35):
    return lambda v: 100 * (1 - slope * abs(v[name] - best) / max(best, 1)) if v[name] <= best else \
        100 * (1 - 0.15 * (v[name] - best))


def test_hdd_like_curve_settles_low():
    sim = Sim(lambda v: {1: 100, 2: 80, 3: 60, 4: 55}.get(v["read_workers"], 40))
    c = run(sim, [sim.knob("read_workers", 2)])
    assert sim.values["read_workers"] == 1
    assert any(d.result == "accepted" and d.candidate == 1 for d in c.decisions)


def test_ssd_like_curve_climbs_to_peak():
    sim = Sim(lambda v: min(v["read_workers"], 8) * 50 - max(0, v["read_workers"] - 8) * 30)
    c = run(sim, [sim.knob("read_workers", 2)], cycles=6)
    assert sim.values["read_workers"] == 8, [d.to_dict() for d in c.decisions]


def test_degradation_after_increase_rolls_back():
    sim = Sim(lambda v: 25 * v["read_workers"] if v["read_workers"] <= 4 else 70)
    c = run(sim, [sim.knob("read_workers", 4)])
    assert sim.values["read_workers"] == 4
    up = [d for d in c.decisions if d.candidate == 6]
    assert up and all(d.result == "rolled_back" for d in up)


def test_small_gain_is_not_enough():
    sim = Sim(lambda v: 100 + v["read_workers"])
    run(sim, [sim.knob("read_workers", 4)])
    assert sim.values["read_workers"] <= 4


def test_memory_limit_blocks_increase():
    sim = Sim(lambda v: v["read_workers"] * 100, {"memory_fill": 0.95})
    c = run(sim, [sim.knob("read_workers", 2)])
    assert sim.values["read_workers"] <= 2
    assert not any(d.candidate > d.before for d in c.decisions)


def test_cpu_high_and_writer_saturation_block_reader_increase():
    for h in ({"cpu": 97.0}, {"write_queue": 0.95, "cpu": 20.0}):
        sim = Sim(lambda v: v["read_workers"] * 100, h)
        c = run(sim, [sim.knob("read_workers", 2)])
        assert sim.values["read_workers"] <= 2, h
        assert not any(d.candidate > d.before for d in c.decisions)


def test_sudden_change_is_discarded():
    sim = Sim(lambda v: 100 * v["read_workers"], noise=lambda t: 10.0 if int(t) % 50 < 12 else 1.0)
    c = run(sim, [sim.knob("read_workers", 2, maximum=3)], cycles=1)
    assert all(d.result in ("discarded", "accepted", "rolled_back") for d in c.decisions)
    assert any(d.result == "discarded" for d in c.decisions) or sim.values["read_workers"] == 3


def test_one_knob_at_a_time_and_history():
    sim = Sim(lambda v: v["read_workers"] * 10 + v["compress_workers"])
    c = run(sim, [sim.knob("read_workers", 1), sim.knob("compress_workers", 1, role="cpu")], cycles=2)
    for d in c.decisions:
        assert d.knob in ("read_workers", "compress_workers")
        assert d.ratios and d.reason
    assert sim.values["read_workers"] > 1


def test_rescue_profile_never_increases():
    sim = Sim(lambda v: v["read_workers"] * 100)
    c = run(sim, [sim.knob("read_workers", 1)], profile=Profile("r", window=5, settle=1, warmup=2, reprobe=20,
                                                                allow_increase=False))
    assert sim.values["read_workers"] == 1
    assert RESCUE.allow_increase is False and LOGICAL.allow_increase is True


def test_classify_and_memory_budget():
    assert classify({"memory_fill": 0.95}) == "memory"
    assert classify({"write_queue": 0.9}) == "write"
    assert classify({"cpu": 95}) == "cpu"
    assert classify({"read_util": 0.9, "cpu": 30, "read_queue": 0.5}) == "read"
    b, text = memory_budget(1024, total=16 << 30, available=12 << 30)
    assert b == 1024 << 20 and "OS" in text
    b, _ = memory_budget(1024, total=16 << 30, available=3 << 30)
    assert b < 1024 << 20
    b, _ = memory_budget(8192, total=64 << 30, available=60 << 30)
    assert b == 8192 << 20


def test_physical_pipeline_with_autotune(image_file, tmp_path):
    from simager.engine import reader
    from simager.engine.formats.raw import RawWriter
    from simager.engine.pipeline import Pipeline, PipelineConfig
    img = image_file(24 << 20)
    src = reader.open_image_files([img["path"]])
    w = RawWriter(str(tmp_path / "out"), 0)
    w.open()
    cfg = PipelineConfig(block_size=1 << 20, queue_depth=2, workers=2, buffer_mb=32, auto_tune=True,
                         max_workers=4, max_queue_depth=8)
    pipe = Pipeline(src, w, cfg)
    pipe.set_workers(4)
    pipe.set_queue_depth(8)
    res = pipe.run()
    src.close()
    assert res.completed and res.hashes["md5"] == img["md5"] and res.hashes["sha256"] == img["sha256"]
    assert res.autotune is not None and "final" in res.autotune


# ---------------------------------------------------------------- Budget and the automatic memory limit
class _Bevy:
    chunk_size, cps = 32768, 1024


def _acq(read=4, depth=64, block=1 << 20, **kw):
    from simager.logical.engine import LogicalAcquisition
    return LogicalAcquisition([], _Bevy(), start={"read": read, "queue_depth": depth}, read_block=block,
                              auto_tune=False, **kw)


class _Env:
    def __init__(self, total=64 << 30, avail=60 << 30):
        self.ram, self.t = (total, avail), 0.0

    def clock(self):
        return self.t

    def tick(self, gov, n=1):
        for _ in range(n):
            self.t += 2.1
            gov.tick()


def _gov(env, acq):
    from simager.logical.engine import MemoryGovernor
    return MemoryGovernor(acq, ram=lambda: env.ram, clock=env.clock)


def test_budget_set_limit_wakes_waiter_and_lowering_blocks():
    import threading
    import time
    from simager.logical.engine import Budget
    b, cancel = Budget(100), threading.Event()
    assert b.acquire(80, cancel) == 80
    got = []
    th = threading.Thread(target=lambda: got.append((b.acquire(50, cancel), time.perf_counter())))
    th.start()
    time.sleep(0.05)
    assert not got
    t0 = time.perf_counter()
    b.set_limit(200)
    th.join(2)
    assert got and got[0][1] - t0 < 0.15 and b.used == 130
    b.release(130)
    b.acquire(80, cancel)
    b.set_limit(50)
    assert b.limit == 50 and b.try_acquire(10) is None
    th = threading.Thread(target=lambda: got.append((b.acquire(10, cancel), 0)))
    th.start()
    time.sleep(0.05)
    assert th.is_alive() and b.used == 80
    b.release(80)
    th.join(2)
    assert not th.is_alive() and b.used == 10
    assert b.try_acquire(100) is None and b.try_acquire(40) == 40 and b.try_acquire(5, 0.05) is None


def test_governor_follows_workers_and_bevy_and_records_history():
    env = _Env()
    acq = _acq()
    gov = _gov(env, acq)
    mib = 1 << 20
    assert gov.demand() == (4 * 32 * 3 + 64 + 64) * mib == acq.budget.limit == gov.limit
    assert gov.ceiling == 8 << 30
    env.tick(gov)
    assert not gov.history
    acq.pools["read"].set_limit(8)
    env.tick(gov)
    assert acq.budget.limit == (8 * 32 * 3 + 64 + 64) * mib
    assert gov.history[-1]["before"] == 512 * mib and gov.history[-1]["after"] == 896 * mib
    assert gov.history[-1]["reason"] == "読込ワーカー・読込単位に合わせて" and gov.history[-1]["elapsed"] > 0
    acq.set_read_block(4096)
    env.tick(gov)
    assert acq.budget.limit == (8 * 96 + 64 * 4 + 64) * mib
    acq.pools["read"].set_limit(4)
    env.tick(gov)
    assert acq.budget.limit == (4 * 96 + 64 * 4 + 64) * mib and len(gov.history) == 3


def test_governor_grows_after_three_full_ticks_unless_writer_bound():
    env = _Env()
    acq = _acq()
    gov = _gov(env, acq)
    base = gov.demand()
    acq.budget.used = acq.budget.limit
    env.tick(gov, 2)
    assert acq.budget.limit == base
    env.tick(gov, 1)
    assert acq.budget.limit == int(base * 1.5) and gov.history[-1]["reason"] == "上限付近で待ちが続いたため拡大"
    acq.budget.used = acq.budget.limit
    for _ in range(3):
        acq.busy["write"] += 2.1 * 0.95          # destination is the bottleneck: no growth
        env.tick(gov)
    assert acq.budget.limit == int(base * 1.5)
    env.tick(gov, 3)
    assert acq.budget.limit == int(base * 2.25) and len(gov.history) == 2


def test_governor_ceiling_floor_and_shrink():
    env = _Env(total=16 << 30, avail=6 << 30)     # reserve 4 GiB -> ceiling 1 GiB
    acq = _acq(read=16)
    gov = _gov(env, acq)
    mib = 1 << 20
    assert gov.demand() > gov.ceiling == 1024 * mib and acq.budget.limit == 1024 * mib
    env.ram = (16 << 30, 5 << 30)                  # 512 MiB left for us
    env.tick(gov)
    assert acq.budget.limit == 512 * mib and gov.history[-1]["reason"] == "空きメモリが減ったため縮小"
    env.ram = (16 << 30, 3 << 30)                  # nothing to spare: floor
    env.tick(gov)
    assert acq.budget.limit == 128 * mib
    env.ram = (16 << 30, 12 << 30)
    env.tick(gov)
    assert acq.budget.limit == 1664 * mib and gov.history[-1]["reason"] == "空きメモリが増えたため拡大"
    # our own in-flight bytes count as available to us
    env.ram = (16 << 30, 4 << 30)
    acq.budget.used = 1 << 30
    env.tick(gov)
    assert gov.ceiling == (1 << 30) // 2
    # 8 GiB hard cap however much growth was accumulated
    env.ram = (256 << 30, 250 << 30)
    gov.growth = 1000.0
    acq.budget.used = 0
    env.tick(gov)
    assert acq.budget.limit == 8 << 30


def test_manual_mode_keeps_fixed_limit():
    from simager.tuning.controller import memory_budget
    acq = _acq(buffer_mb=256)
    assert acq.governor is None and acq.budget.limit == memory_budget(256)[0] == acq.budget_bytes
    assert "自動" not in acq.budget_text
    auto = _acq(memory_auto=True)
    assert auto.governor is not None and "自動" in auto.budget_text and auto.budget_bytes == auto.budget.limit
