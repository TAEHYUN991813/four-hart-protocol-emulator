# 예측 발사기(pe_pel)의 주기 추정값, lock, 재초기화, 발사 시각을 문서의 식으로 만든 cycle 모델과 클록 단위로 비교하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The launcher's estimator, lock and launch time against a cycle model, to the clock.

test_pel.py checks launches within one clock of the edge and the period within 0.1 clock;
the estimator itself (what PEL_R reads, when STATUS reports lock) was only checked with a
tolerance. Mutation testing (docs/mutation.md, second campaign) found twelve changes of
src/pe_pel.v that stay inside those tolerances. This module drives the reference pin P0
(falling edges, the reset choice of pelsel) at chosen clock numbers and compares, after
every edge, the lock flag and err (STATUS) and the period estimate (PEL_R) with a model,
and the time of a launch with the model's prediction.

The model (PelModel) is the estimator as the header of src/pe_pel.v and
docs/architecture.md (Predictive launcher) state it: per is 15.8 fixed point; a second
edge sets it to the interval; a consistent interval (within -8..+7 clocks of the integer
period) moves it by (err + 8) >> 2 for the first 8 updates and (err + 8) >> 4 afterwards,
err = interval - per in 1/256 clock; the 32nd consistent update declares lock; dph is
7/8 of (dph - err). The model takes err and dph as Python integers, with no width: a wrap
of the RTL's fixed-width arithmetic shows as a difference (an interval 8 clocks short with
a fraction in per wrapped the 12-bit err of the first RTL, a period step of -8 clocks its
14-bit dph - err). Two periods without an edge drop the lock and cancel a pending launch;
a long interval keeps per, clears dph and declares lock again if it had been reached; a
short interval, or a long one right after another, restarts the estimate; soft reset
clears the control state, not per. A launch armed after edge e changes its pin on the
rising clock edge e + floor(per + dph) + off - 1, LAT = 3 and the two output registers
included (header of src/pe_pel.v).

Pins and host link only, so it also runs at gate level.
"""
import random

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test_pel import CLK_PS, Bench, PinLog

REF, OUT, ARMED, GO = 0, 4, 5, 6


def sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


class PelModel:
    """Cycle model of the launcher with reference pin P0, falling edges."""

    def __init__(self):
        self.prev, self.tsl, self.per, self.dph, self.rem = 1, 0x8000, 0, 0, 0
        self.edge_at = None  # cycle of the last reference edge
        self.fires = []      # cycles in which a launch hit (the pin changes 2 clocks later)
        self.clear()

    def clear(self):
        self.seen = self.per_v = self.gap_q = self.stale_q = 0
        self.age = self.locked = self.pend = self.fire = self.err = 0

    def ph_int(self):
        """floor(per + dph), the predicted interval in clocks."""
        return ((self.per + self.dph) >> 8) & 0x7FFF

    def update(self, interval):
        """(per, dph, age) after a consistent interval, as e_norm computes them; err and
        dph are integers without a width."""
        err = interval * 256 - self.per
        per = (self.per + ((err + 8) >> (2 if self.age < 8 else 4))) & 0x7FFFFF
        x = self.dph - err
        return per, x - (x >> 3), self.age + (self.age != 31)

    def step(self, cur, soft=False, cycle=None, arm=None):
        """One clock; arm is the offset of a plaunch armed in this clock, or None."""
        edge = cur != self.prev and cur == 0
        per_int = self.per >> 8
        d = (self.tsl - per_int) & 0xFFFF
        cons = (d >> 3) in (0, 0x1FFF)
        d15 = d >> 15
        e_init = self.seen and not self.per_v
        e_norm = self.per_v and cons
        e_gap = self.per_v and not cons and not d15 and not self.gap_q
        e_reinit = self.per_v and not cons and (d15 or self.gap_q)
        lock_ok = self.age == 31
        cancel = self.stale_q or (edge and e_reinit)
        hit = self.pend and not cancel and self.rem == 4
        past = self.pend and not cancel and self.rem < 4
        arm_acc = arm is not None and not self.pend and self.locked and not cancel
        diff = sx(self.ph_int() + (arm or 0) - (0 if edge else self.tsl), 17)
        err_set = (arm is not None and not arm_acc) or past or (cancel and self.pend)
        if hit and not soft:
            self.fires.append(cycle)
        upd = self.update(self.tsl)  # from the state before this clock (age included)
        if soft:
            self.clear()
        else:
            locked = self.locked and not self.stale_q
            seen, per_v, age, gap_q = self.seen, self.per_v, self.age, self.gap_q
            if edge:
                seen = 1
                gap_q = int(bool(self.per_v and not cons and not d15))
                if e_init:
                    per_v, age = 1, 0
                elif e_norm:
                    age = age + (not lock_ok)
                    locked = lock_ok
                elif e_gap:
                    locked = lock_ok
                elif e_reinit:
                    age, locked = 0, 0
            self.stale_q = int(bool(self.per_v and self.locked and not edge and (self.tsl >> 1) >= per_int))
            self.fire, self.err = int(bool(hit)), int(bool(self.err or err_set))
            self.seen, self.per_v, self.age, self.gap_q = int(bool(seen)), int(bool(per_v)), age, gap_q
            self.locked = int(bool(locked))
            if cancel or hit or past:
                self.pend = 0
            elif arm_acc:
                self.pend = 1
        if edge:
            if e_init or e_reinit:
                self.per, self.dph = (self.tsl & 0x7FFF) << 8, 0
            elif e_norm:
                self.per, self.dph, _ = upd
            elif e_gap:
                self.dph = 0
            self.edge_at = cycle
        self.prev = cur
        self.tsl = 1 if edge else (self.tsl if self.tsl & 0x8000 else self.tsl + 1)
        self.rem = diff if arm_acc else sx(self.rem - 1, 17)


class Ref:
    """Drives P0 at chosen clock numbers and keeps the model in step with the chip.

    Clock k is the time after rising edge k, counted from the rising edge at which the
    Ref is made (Bench.start returns on one). A level written just after the falling
    edge of clock n reaches the launcher (after the two synchronizer flip-flops) in
    clock n + 2."""

    def __init__(self, b):
        self.b, self.dut = b, b.dut
        self.t_ref = int(get_sim_time("ps"))
        self.model = PelModel()
        self.sched = {}
        self.soft = set()
        self.arms = {}       # cycle -> offset of a model arm
        self.mcyc = self.now()
        self.level = 1
        b.drive(REF, 1)

    def now(self):
        return (int(get_sim_time("ps")) - self.t_ref) // CLK_PS

    def clock_of(self, t_ps):
        return (int(t_ps) - self.t_ref) // CLK_PS

    async def at(self, k):
        """Return just after the falling edge of clock k (k must not have passed)."""
        n = self.now()
        assert k >= n, (k, n)
        if k - n > 2:
            await ClockCycles(self.dut.clk, k - n - 2, rising=False)
        while True:
            await FallingEdge(self.dut.clk)
            if self.now() >= k:
                assert self.now() == k, (self.now(), k)
                return

    def set(self, level):
        self.b.drive(REF, level)
        self.sched[self.now() + 2] = level
        self.level = level

    def advance(self, k):
        """Model registers as they are during clock k."""
        while self.mcyc < k:
            c = self.mcyc
            if c in self.sched:
                self.cur = self.sched.pop(c)
            self.model.step(getattr(self, "cur", 1), c in self.soft, c, self.arms.get(c))
            self.mcyc += 1
        return self.model

    async def fall_at(self, k, high_after=None):
        await self.at(k)
        self.set(0)
        if high_after is not None:
            await self.at(k + high_after)
            self.set(1)


async def read_pair(ref, what):
    """Lock flag (STATUS byte 0) and PEL_R from the chip, and the model's, which must not
    change over the whole read (about 620 clocks)."""
    b = ref.b
    k0 = ref.now() + 1
    s = await b.host_xfer([0x03, 0])
    hi, lo = (await b.host_xfer([0x34, 0, 0]))[1:]
    k1 = ref.now()
    m = ref.advance(k0)
    want = (m.locked, m.per & 0xFFFF)
    m = ref.advance(k1)
    assert want == (m.locked, m.per & 0xFFFF), f"{what}: the model changes during the read"
    return ((s[1] >> 2) & 1, (hi << 8) | lo), want


async def read_state(ref, what):
    """Lock flag and PEL_R from the chip, against the model."""
    got, want = await read_pair(ref, what)
    assert got == want, (f"{what}: chip lock {got[0]} per {got[1] / 256:.4f}, "
                         f"model lock {want[0]} per {want[1] / 256:.4f}")
    return got


async def edges(ref, start, intervals, what, read=True, read_last=True):
    """Falling edges at start, start + intervals[0], ...; P0 rises 300 clocks after each.
    The state is then read (about 620 clocks) when the next edge is at least 950 clocks
    away (after the last edge only with read_last). Returns the clock of the last edge."""
    times = [start]
    for iv in intervals:
        times.append(times[-1] + iv)
    for n, t in enumerate(times):
        await ref.fall_at(t, high_after=300)
        nxt = times[n + 1] if n + 1 < len(times) else None
        if read and (read_last if nxt is None else nxt - t >= 950):
            await read_state(ref, f"{what}, edge {n}")
    return t


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_estimate_and_lock_exact(dut):
    """Period estimate (PEL_R), lock and err (STATUS) after every reference edge, against
    the model: learning with jitter, lock at the 32nd consistent update, a short interval
    (restart), a pause (lock lost after two periods, back at the next edge), two pauses
    in a row (restart), a new period, and a soft reset with the reference running."""
    b = Bench(dut)
    await b.start()
    ref = Ref(b)
    rng = random.Random(29)
    T = 1000
    t = await edges(ref, ref.now() + 20, [T + rng.choice([-1, 0, 1]) for _ in range(40)], "learn",
                    read_last=False)
    # A short interval: the estimate restarts, the lock goes.
    t = await edges(ref, t + T // 2, [T + rng.choice([-1, 0, 1]) for _ in range(38)], "after a short interval")
    # A pause of four periods: the lock goes after two, the next edge brings it back.
    t = await ref_pause(ref, t, 4 * T, "pause")
    t = await edges(ref, t + T, [T, T + 1, T - 1], "after the pause")
    # Two pauses in a row: the second restarts the estimate.
    t = await ref_pause(ref, t, 4 * T, "first of two pauses")
    t = await ref_pause(ref, t, 4 * T, "second of two pauses")
    t = await edges(ref, t + T, [T + 3, T + 3, T + 3, T - 2], "after two pauses")
    # A new period: a long interval keeps per, the next one restarts at the new period.
    t = await edges(ref, t + T + 40, [T + 40, T + 41, T + 39], "new period", read_last=False)
    # Soft reset with the reference running: control state cleared, per kept; the second
    # edge after it sets per to the interval again.
    await ref.at(t + 310)
    await b.host_xfer([0x01, 4])
    ref.soft.add(ref.now() - 1)
    t = await edges(ref, t + T + 42, [T + 42, T + 43, T + 41, T + 42], "after a soft reset")
    s = await b.host_xfer([0x03, 0, 0, 0, 0, 0])
    assert s[5] >> 7 == 0 and ref.advance(ref.now()).err == 0, f"err: {s}"


async def ref_pause(ref, t, length, what):
    """No reference edge for length clocks after the edge at t; the state is read in the
    middle of the pause (lock lost) and after the edge that ends it."""
    await ref.at(t + 3 * length // 4)
    await read_state(ref, f"{what}, three quarters in")
    await ref.fall_at(t + length, high_after=300)
    await read_state(ref, f"{what}, edge after it")
    return t + length


LAUNCH_PROG = f"""
        low {OUT}
loop:   waitp {GO}, 1           ; the test raises GO before the edge it wants a launch on
        waitp {REF}, 1
        waitp {REF}, 0          ; that reference fall
        plaunch {OUT}, 1, 0     ; OUT rises at the next predicted fall
        waitp {GO}, 0
        low {OUT}
        jmp loop
"""


def steer_to_ff(m, limit=6, want=0xFF):
    """Consistent intervals (offsets -2..+2 from the integer period) after which the
    fraction of per is want (0xFF unless given), by a breadth-first search on the model's
    update."""
    level = [((m.per, m.dph, m.age), [])]
    for _ in range(limit):
        nxt = []
        for (per, dph, age), path in level:
            for d in (-2, -1, 0, 1, 2):
                probe = PelModel()
                probe.per, probe.dph, probe.age = per, dph, age
                iv = (per >> 8) + d
                p2, h2, a2 = probe.update(iv)
                if p2 & 0xFF == want:
                    return path + [iv]
                nxt.append(((p2, h2, a2), path + [iv]))
        level = nxt[:4000]
    raise AssertionError(f"no interval sequence reaches fraction {want:#04x}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_launch_after_pause_exact(dut):
    """A launch armed on the edge that ends a pause fires at that edge + floor(per) - 1
    clocks, to the clock: the pause clears dph (the phase correction of the last
    intervals), here first after a late interval (dph about -2.6 clocks), then with the
    fraction of per at 255/256, where 1/256 left in dph would move it one clock later, and
    at 0, where 1/256 below 0 would move it one clock earlier."""
    b = Bench(dut)
    await b.start()
    b.drive(GO, 0)
    await b.run_text(LAUNCH_PROG)
    ref = Ref(b)
    log = PinLog(dut.p4)
    rng = random.Random(31)
    T = 1000
    t = await edges(ref, ref.now() + 20, [T + rng.choice([-1, 0, 1]) for _ in range(40)], "learn", read=False)
    for case in ("late interval", "fraction 255/256", "fraction 0"):
        m = ref.advance(ref.now())
        if case == "late interval":
            ivs = [(m.per >> 8) + 3]
        else:
            ivs = steer_to_ff(m, want=0xFF if case == "fraction 255/256" else 0)
        t = await edges(ref, t + ivs[0], ivs[1:], case, read=False)
        m = ref.advance(ref.now())
        dut._log.info(f"{case}: per {m.per / 256:.4f}, dph {m.dph / 256:+.4f} before the pause")
        assert case != "fraction 255/256" or m.per & 0xFF == 0xFF
        assert case != "fraction 0" or (m.per & 0xFF == 0 and m.dph != 0), (m.per, m.dph)
        await ref.at(t + 2 * T)
        b.drive(GO, 1)
        log.clear()
        e_drive = t + 4 * T
        await ref.fall_at(e_drive)
        await ref.at(e_drive + 3)
        m = ref.advance(e_drive + 3)
        e = m.edge_at
        assert e == e_drive + 2 and m.locked, (e, m.locked)
        want = e + m.ph_int() - 1
        await ref.at(e_drive + 300)
        ref.set(1)
        # regular edges go on; the launch comes at the first of them
        t = await edges(ref, e_drive + T, [T] * 3, f"after {case}", read=False)
        got = [(ref.clock_of(tt), v) for tt, v in log.events]
        dut._log.info(f"{case}: launch at clock {got}, model {want} (edge {e}, per {m.per / 256:.4f})")
        assert got == [(want, 1)], f"{case}: OUT changes {got}, model: rise at clock {want}"
        b.drive(GO, 0)
        await ClockCycles(dut.clk, 20)
        log.clear()
    s = await b.host_xfer([0x03, 0, 0, 0, 0, 0])
    assert s[5] >> 7 == 0, f"launch error flagged: {s}"


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_short_interval_exact(dut):
    """An interval 8 clocks shorter than the integer period, the shortest one that is still
    consistent, while per has a fraction (255/256, then the one tracking leaves): err =
    interval - per is below -8 clocks, so per must move down and dph up (header of
    src/pe_pel.v). PEL_R after the edge is lower than before it and both equal the
    model's, and a launch armed after the edge fires at e + floor(per + dph) - 1."""
    b = Bench(dut)
    await b.start()
    b.drive(GO, 0)
    await b.run_text(LAUNCH_PROG)
    ref = Ref(b)
    log = PinLog(dut.p4)
    rng = random.Random(41)
    T = 1000
    t = await edges(ref, ref.now() + 20, [T + rng.choice([-1, 0, 1]) for _ in range(40)], "learn", read=False)
    for case in ("fraction 255/256", "fraction after tracking"):
        m = ref.advance(ref.now())
        ivs = steer_to_ff(m) if case == "fraction 255/256" else [(m.per >> 8) + 1]
        t = await edges(ref, t + ivs[0], ivs[1:], case, read=False)
        before = await read_state(ref, f"{case}, before the short interval")
        m = ref.advance(ref.now())
        assert m.locked and m.per & 0xFF and (case != "fraction 255/256" or m.per & 0xFF == 0xFF), \
            (case, m.locked, m.per & 0xFF)
        iv = (m.per >> 8) - 8
        err = iv * 256 - m.per
        b.drive(GO, 1)           # P0 is high: the hart arms after the next fall
        log.clear()
        await ref.fall_at(t + iv, high_after=300)
        t += iv
        after, want = await read_pair(ref, f"{case}, after the short interval")
        dut._log.info(f"{case}: interval {iv}, err {err / 256:+.4f} clocks; PEL_R {before[1] / 256:.4f} -> "
                      f"{after[1] / 256:.4f}, model {want[1] / 256:.4f}")
        assert after[1] < before[1], (f"{case}: the interval is {-err / 256:.4f} clocks short of per, but PEL_R "
                                      f"moved up from {before[1] / 256:.4f} to {after[1] / 256:.4f}")
        assert after == want, (f"{case}: chip lock {after[0]} per {after[1] / 256:.4f}, "
                               f"model lock {want[0]} per {want[1] / 256:.4f}")
        m = ref.advance(ref.now())
        assert m.edge_at == t + 2 and m.locked, (m.edge_at, m.locked)
        launch = m.edge_at + m.ph_int() - 1
        dut._log.info(f"{case}: dph {m.dph / 256:+.4f} clocks after the edge, launch expected at clock {launch}")
        t = await edges(ref, t + (m.per >> 8), [m.per >> 8] * 2, f"after {case}", read=False)
        got = [(ref.clock_of(tt), v) for tt, v in log.events]
        assert got == [(launch, 1)], f"{case}: OUT changes {got}, model: rise at clock {launch}"
        b.drive(GO, 0)
        await ClockCycles(dut.clk, 20)
        log.clear()
    s = await b.host_xfer([0x03, 0, 0, 0, 0, 0])
    assert s[5] >> 7 == 0, f"launch error flagged: {s}"


STALE_PROG = f"""
        low {OUT}
        low {ARMED}
        ldi r1, 100
        waitp {GO}, 1
        waitp {REF}, 1
        waitp {REF}, 0
        plaunchr {OUT}, 1, r1   ; 100 clocks after the next predicted fall
        high {ARMED}
        halt
"""


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_pel_stale_cancels_launch(dut):
    """A launch reserved beyond two periods is cancelled when the reference stops: no
    edge for two periods drops the lock and the reservation, err is set and the pin
    does not move (period 60 clocks, offset +100)."""
    b = Bench(dut)
    await b.start()
    b.drive(GO, 0)
    await b.run_text(STALE_PROG)
    ref = Ref(b)
    log = PinLog(dut.p4)
    T = 60
    state = {"stop": False}

    async def run_ref():
        k = ref.now() + 10
        while not state["stop"]:
            await ref.fall_at(k, high_after=T // 2)
            k += T
    cocotb.start_soon(run_ref())
    await ClockCycles(dut.clk, 45 * T)
    s = await b.host_xfer([0x03, 0, 0, 0, 0, 0])
    assert (s[1] >> 2) & 1 == 1 and s[5] >> 7 == 0, f"not locked before the arm: {s}"
    b.drive(GO, 1)
    await RisingEdge(dut.p5)
    state["stop"] = True  # the edge it armed on is the last one
    armed = ref.now()
    await ClockCycles(dut.clk, 400)
    assert not log.events, f"OUT moved after the reference stopped: {log.events}"
    s = await b.host_xfer([0x03, 0, 0, 0, 0, 0])
    dut._log.info(f"armed at clock {armed}, STATUS {s[1:]}")
    assert (s[1] >> 2) & 1 == 0 and s[5] >> 7 == 1, f"lock and err after the stop: {s}"


OFFSETS = [0, 5, -5, 63, -64, 64, -65, 100, -100, 127, -128, 1, -1, 37, -37, 0]

TRACK_PROG = f"""
        low {OUT}
        ldi r2, 0xA0            ; the offsets, one per launch, from the data memory
        waitp {GO}, 1
loop:   waitp {REF}, 1
        waitp {REF}, 0          ; a reference fall
        ld r1, [r2]
        addi r2, 1
        plaunchr {OUT}, 1, r1   ; rise at the next predicted fall + r1 clocks
        waitp {REF}, 1
        waitp {REF}, 0
        ld r1, [r2]
        addi r2, 1
        plaunchr {OUT}, 0, r1   ; fall at the next predicted fall + r1 clocks
        jmp loop
"""


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_launch_offsets_exact(dut):
    """Launches armed after every reference edge while the launcher tracks, so dph (the
    phase correction) is not 0, with register offsets over the whole -128..127 range,
    after intervals 5 to 8 clocks off the period (still consistent): each fires on the
    rising clock edge e + floor(per + dph) + off - 1, e the edge it was armed after, to
    the clock (header of src/pe_pel.v)."""
    b = Bench(dut)
    await b.start()
    b.drive(GO, 0)
    await b.host_xfer([0x01, 0])
    await b.host_xfer([0x12, 0xA0] + [o & 0xFF for o in OFFSETS])
    await b.run_text(TRACK_PROG)
    ref = Ref(b)
    log = PinLog(dut.p4)
    rng = random.Random(37)
    T = 1000
    t = await edges(ref, ref.now() + 20, [T + rng.choice([-1, 0, 1]) for _ in range(40)], "learn", read=False)
    t += T
    await ref.fall_at(t)         # GO goes high while P0 is low: the hart arms from the next fall
    b.drive(GO, 1)
    await ref.at(t + 300)
    ref.set(1)
    log.clear()
    steps = [5, -6, 7, -8, 2, -3, 6, -7, 1, 0, 4, -5, 3, -2, 7, -8]
    want = []
    for k, off in enumerate(OFFSETS):
        m = ref.advance(ref.now())
        iv = (m.per >> 8) + steps[k]
        t = await edges(ref, t + iv, [], f"launch {k}", read=False)
        m = ref.advance(t + 3)
        assert m.edge_at == t + 2 and m.locked, (k, m.edge_at, m.locked)
        want.append((m.edge_at + m.ph_int() + off - 1, 1 - (k & 1)))
    await ref.at(ref.now() + T)
    got = [(ref.clock_of(tt), v) for tt, v in log.events]
    dut._log.info(f"launches (clock, level): got {got}, model {want}")
    assert got == want, f"launch times\n got  {got}\n want {want}"


NONE = 0x55  # no second launch
ONE_PROG = f"""
        low {OUT}
        low {ARMED}
        ldi r2, 0xA0            ; offset pairs, one pair per GO pulse, from the data memory
loop:   waitp {GO}, 1
        waitp {REF}, 1
        waitp {REF}, 0
        ld r1, [r2]
        addi r2, 1
        ld r3, [r2]
        addi r2, 1
        plaunchr {OUT}, 1, r1
        cmpi r3, {NONE}
        jz one
        plaunchr {OUT}, 1, r3   ; a second arm at once: it waits while the first is pending
one:    high {ARMED}
        waitp {GO}, 0
        low {OUT}
        low {ARMED}
        jmp loop
"""
ONE_PAIRS = [(63, None), (64, None), (65, None), (-128, 10)]


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_pel_stale_and_past_exact(dut):
    """Period 60 clocks; a launch armed after an edge, then the reference stops. A stale
    lock (two periods without an edge) cancels the reservation in the clock after the edge
    counter reaches twice the period, and sets err: of the offsets 63, 64 and 65 around
    that point the model says which fire and when. An offset of -128 has passed at arm:
    err, nothing fires, the reservation is free at once, so a second arm right after it
    (offset 10) fires. The model arms 10 clocks after the edge (and 6 later for the
    second); where in that window the hart arms does not change the outcome."""
    b = Bench(dut)
    await b.start()
    b.drive(GO, 0)
    await b.host_xfer([0x01, 0])
    table = []
    for a, c in ONE_PAIRS:
        table += [a & 0xFF, NONE if c is None else c & 0xFF]
    await b.host_xfer([0x12, 0xA0] + table)
    await b.run_text(ONE_PROG)
    ref = Ref(b)
    log = PinLog(dut.p4)
    T = 60
    t = ref.now() + 20
    for first, second in ONE_PAIRS:
        for _ in range(40):                  # (re)lock
            await ref.fall_at(t, high_after=T // 2)
            t += T
        b.drive(GO, 1)
        await ref.fall_at(t)                 # the edge the hart arms after
        ref.arms[t + 2 + 10] = first
        if second is not None:
            ref.arms[t + 2 + 16] = second
        log.clear()                          # no launch can come before the next period
        n_fires = len(ref.advance(ref.now()).fires)
        await ref.at(t + T // 2)
        ref.set(1)
        if not int(dut.p5.value):            # the hart raises ARMED after its arms
            await First(RisingEdge(dut.p5), Timer(20, unit="us"))
        if not int(dut.p5.value):
            s = await b.host_xfer([0x03, 0, 0, 0, 0, 0, 0, 0])
            raise AssertionError(f"offsets {first}, {second}: the hart did not arm, STATUS {s}")
        await ClockCycles(dut.clk, 400)      # no edge: the lock goes stale
        m = ref.advance(ref.now())
        want = [(c + 2, 1) for c in m.fires[n_fires:]]
        got = [(ref.clock_of(tt), v) for tt, v in log.events]
        s = await b.host_xfer([0x03, 0, 0, 0, 0, 0])
        m = ref.advance(ref.now())
        what = f"offsets {first}, {second}"
        dut._log.info(f"{what}: launches {got}, model {want}, err {s[5] >> 7}, model err {m.err}")
        assert got == want, f"{what}: launches {got}, model {want}"
        assert (s[5] >> 7, (s[1] >> 2) & 1) == (m.err, m.locked), f"{what}: STATUS {s}, model err {m.err}"
        b.drive(GO, 0)
        await ClockCycles(dut.clk, 40)
        t = ref.now() + 20


STEP_PROG = f"""
        low {OUT}
        waitp {GO}, 1
loop:   waitp {REF}, 1
        waitp {REF}, 0          ; a reference fall
        plaunch {OUT}, 1, 0     ; rise at the next predicted fall
        waitp {REF}, 1
        waitp {REF}, 0
        plaunch {OUT}, 0, 0     ; fall at the next predicted fall
        jmp loop
"""


async def period_step(dut, step, follow=False):
    """The reference period steps from 1000 to 1000 + step clocks while the launcher
    tracks, 26 edges (with follow, every interval is step clocks off the integer period
    of the estimate instead, so the period keeps moving); PEL_R and the lock flag are read
    after every edge against the model and a launch is armed after every edge. Returns the
    launches seen and the model's, the lowest and highest dph, and the largest |dph - err|
    of the model's updates."""
    b = Bench(dut)
    await b.start()
    b.drive(GO, 0)
    await b.run_text(STEP_PROG)
    ref = Ref(b)
    log = PinLog(dut.p4)
    T = 1000
    t = await edges(ref, ref.now() + 20, [T] * 40, "learn", read=False)
    t += T
    await ref.fall_at(t)         # GO goes high while P0 is low: the hart arms from the next fall
    b.drive(GO, 1)
    await ref.at(t + 300)
    ref.set(1)
    log.clear()
    want, low, high, x_max = [], 0, 0, 0
    for k in range(26):
        m = ref.advance(ref.now())   # before the edge: dph - err of this update
        iv = (m.per >> 8) + step if follow else T + step
        x_max = max(x_max, abs(m.dph - (iv * 256 - m.per)))
        t = await edges(ref, t + iv, [], f"step {step:+d}, edge {k}", read_last=True)
        m = ref.advance(t + 3)
        assert m.edge_at == t + 2 and m.locked, (k, m.edge_at, m.locked)
        want.append((m.edge_at + m.ph_int() - 1, 1 - (k & 1)))
        low, high = min(low, m.dph), max(high, m.dph)
    await ref.at(ref.now() + T)
    got = [(ref.clock_of(tt), v) for tt, v in log.events]
    dut._log.info(f"period {'ramp' if follow else 'step'} {step:+d}: dph {low / 256:+.2f} to {high / 256:+.2f} clocks, |dph - err| up to "
                  f"{x_max / 256:.2f} clocks; launches got {got}, model {want}")
    return got, want, low, high, x_max


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_period_step_exact(dut):
    """The reference period steps from 1000 to 1007 clocks while the launcher tracks: every
    interval stays consistent, per follows with gain 1/16, and dph, the phase correction
    (6.8 signed, at most 64 clocks either way), grows past 16 clocks behind per for about
    20 edges. After every edge PEL_R and the lock flag equal the model's, and a launch
    armed after the edge fires on the rising clock edge e + floor(per + dph) - 1, to the
    clock (header of src/pe_pel.v)."""
    got, want, low, _, _ = await period_step(dut, 7)
    assert low < -16 * 256, f"dph reached only {low / 256:.2f} clocks"
    assert got == want, f"launch times\n got  {got}\n want {want}"


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_period_step_down_exact(dut):
    """The period steps down from 1000 to 992 clocks, the largest step down that stays
    consistent. Exact intervals leave per at 1000 + 8/256 (the + 8 rounding of the first
    8 updates), so the first short interval is 8 clocks short with a fraction; dph then
    rises past 24 clocks and dph - err past 32 clocks, outside a 5.8 value. After every
    edge PEL_R and the lock flag equal the model's, and every launch fires at
    e + floor(per + dph) - 1, to the clock."""
    got, want, _, high, x_max = await period_step(dut, -8)
    assert high > 24 * 256 and x_max > 32 * 256, f"dph up to {high / 256:.2f}, |dph - err| {x_max / 256:.2f}"
    assert got == want, f"launch times\n got  {got}\n want {want}"


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_period_ramp_exact(dut):
    """Every interval 8 clocks shorter than the integer period of the estimate, 26 edges in
    a row: a period that keeps falling by about half a clock per edge, the input of the
    consistent window that drives dph furthest. dph rises past 48 clocks, beyond the range
    of a 5.8 value, so bit 14 of dph and the 16-bit dph - err are used. After every edge
    PEL_R and the lock flag equal the model's, and every launch fires at
    e + floor(per + dph) - 1, to the clock."""
    got, want, _, high, x_max = await period_step(dut, -8, follow=True)
    assert high > 48 * 256, f"dph up to {high / 256:.2f}, |dph - err| {x_max / 256:.2f}"
    assert got == want, f"launch times\n got  {got}\n want {want}"
