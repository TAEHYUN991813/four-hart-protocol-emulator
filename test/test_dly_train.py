# firmware/dly_train.pe 의 eye 학습(입력 line, host 보조 출력 line), 보정 범위 밖 bypass 보고, 보정값 변화에 따른 tap 재조정과 재학습 요청을 상대 모델의 지연과 유효 창에서 계산한 기대값으로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Eye training firmware of the delay lines (branch int5 part D3, docs/dly.md).

The firmware is firmware/dly_train.pe as it is in the tree. What is expected comes from
what the test puts on the pins and from the rules of docs/dly.md, not from the firmware:

- Source drives DIN (P2). After every SCK rise it shows the wrong level, from x ps after
  the rise the right bit for w ps, then the wrong level again. With the chip's sampling
  instant S0 after the SCK rise (measured first, with the line off) and an input line at
  tap k, the chip samples S0 - k x tap ps after the rise, so a byte is right exactly when
  x <= S0 - k x tap < x + w. The window can move from byte to byte (jit), which gives taps
  where only some of the M bytes are wrong.
- Sink takes DOUT (P1) `late` ps after every SCK rise: a receiver whose clock comes later
  than its data and that needs some hold time. The firmware changes DOUT one tick (40 ns)
  after the rise, so with an output line at tap k a byte is right exactly when
  40 ns + k x tap > late.
- The tap the firmware must set is the middle of the longest run of taps without a wrong
  byte in that expected map; the calibration value must be the taps per clock of the tap
  delay the test set (u_dly.tap_ps: 536, 770 and 1188 ps are the three corners).

- test_train_input_corners: twelve windows at the three corners; the report (code, cal,
  tap, eye width, error map), the bytes read before the training (wrong where the window
  misses S0) and after it (all right), a window that is never valid (no eye).
- test_train_out_of_range: taps of 300 ps and 2.1 ns; both trainings report code 1 and
  write no register; back at 770 ps the training works.
- test_train_retrain_rule: the calibration value is moved while a trained line is in use:
  less than DRIFT (nothing), DRIFT or more (the tap follows in proportion; a copy of the
  firmware that never moves it reads wrong bytes), RELIM or more (status 2, no byte moves,
  a new training works), out of range (status 3, registers 0).
- test_train_output_host_assisted: the output line trained with the host passing the
  receiver's count, at two corners; before the training the receiver gets wrong bytes.

Every test also checks that no register of the two lines changed within three clocks after
or one clock before an edge of SCK, DIN or DOUT, and ends with the late flag clear.
"""
import os

import cocotb
from cocotb.triggers import ClockCycles, Edge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench, CLK_PS

GL = os.environ.get("GATES") == "yes"   # the netlist has no u_dly.tap_ps
FW = "dly_train.pe"
SCK, DIN, DOUT = 3, 2, 1
IREG, OREG = 4 + DIN, DOUT              # delay line registers (docs/dly.md)
M = 4                                   # pattern bytes per tap (.equ M of the firmware)
PAT = 0xA5
DRIFT, RELIM = 2, 6                     # .equ DRIFT, RELIM of the firmware (docs/dly.md)
L_IN, L_OUT, MAP = 0x10, 0x18, 0xA0     # data memory of the firmware
TAP = {"fast": 536, "typ": 770, "slow": 1188}   # ps per tap, liberty (docs/dly.md)
CAL_MIN, CAL_MAX = 12, 39
TICK = 2 * CLK_PS
# A register change is seen here at the clock edge after the one that made it.
QUIET_BEFORE, QUIET_AFTER = 4 * CLK_PS, 2 * CLK_PS


def cal_of(tap_ps):
    """Taps an edge passes in one clock, less the flip-flop's share: one of two values."""
    return (CLK_PS // tap_ps, CLK_PS // tap_ps - 1)


def longest_run(emap):
    """(middle tap, length) of the longest run of zeros, the first of equal ones; (0, 0) if none."""
    best, end, run = 0, 0, 0
    for k, e in enumerate(emap):
        run = run + 1 if e == 0 else 0
        if run > best:
            best, end = run, k
    return (end - (best - 1) // 2, best) if best else (0, 0)


class Source:
    """The device on DIN: per SCK rise n (counted from sync()), bit 7 - n % 8 of byte n // 8
    of `data` (PAT when None) is on the pin from x + jit[byte % len(jit)] ps after the rise
    for w ps; before and after the pin shows the opposite level."""

    def __init__(self, b):
        self.b, self.x, self.w, self.jit, self.data, self.n = b, 60000, 12000, [0], None, 0
        b.drive(DIN, 0)
        cocotb.start_soon(self._run())

    def sync(self, data=None):
        self.n, self.data = 0, data

    def set(self, x, w, jit=(0,)):
        self.x, self.w, self.jit = x, w, list(jit)

    async def _run(self):
        while True:
            await RisingEdge(self.b.line(SCK))
            n = self.n
            self.n += 1
            byte = PAT if self.data is None else self.data[(n // 8) % len(self.data)]
            bit = (byte >> (7 - n % 8)) & 1
            self.b.drive(DIN, 1 - bit)
            if self.w:
                await Timer(self.x + self.jit[(n // 8) % len(self.jit)], unit="ps")
                self.b.drive(DIN, bit)
                await Timer(self.w, unit="ps")
                self.b.drive(DIN, 1 - bit)


class Sink:
    """The receiver on DOUT: takes the pin `late` ps after every SCK rise, MSB first."""

    def __init__(self, b, late):
        self.b, self.late, self.bits = b, late, []
        cocotb.start_soon(self._run())

    def clear(self):
        self.bits = []

    def take(self):
        """The bytes received since the last call."""
        assert len(self.bits) % 8 == 0, f"{len(self.bits)} bits"
        out = [int("".join(map(str, self.bits[i:i + 8])), 2) for i in range(0, len(self.bits), 8)]
        self.bits = []
        return out

    async def _run(self):
        while True:
            await RisingEdge(self.b.line(SCK))
            await Timer(self.late, unit="ps")
            self.bits.append(self.b.level(DOUT))


class Link:
    """The host side of the firmware and the checks every test shares."""

    def __init__(self, dut):
        self.dut, self.b, self.buf = dut, Bench(dut), []
        self.u = dut.user_project.u_dly
        self.pin_edges, self.reg_changes, self.loading = [], [], False

    async def start(self):
        await self.b.start()
        self.src = Source(self.b)
        for p in (SCK, DIN, DOUT):
            cocotb.start_soon(self._edges(p))
        cocotb.start_soon(self._regs())

    async def _edges(self, pin):
        line = self.b.line(pin)
        while True:
            await Edge(line)
            if not self.loading:
                self.pin_edges.append((round(get_sim_time("ps")), pin))

    def reg(self, k):
        """Delay line register k as the chip holds it: {enable, 0, tap}."""
        return ((int(self.u.en_q.value) >> k & 1) << 7) | (int(self.u.tap_q.value) >> (6 * k) & 0x3F)

    async def _regs(self):
        last = (self.reg(IREG), self.reg(OREG))
        while True:
            await RisingEdge(self.dut.clk)
            now = (self.reg(IREG), self.reg(OREG))
            if now != last and not self.loading:
                self.reg_changes.append(round(get_sim_time("ps")))
            last = now

    async def load(self, defines=None):
        """Soft reset (every delay line register 0, every pin released) and the firmware
        from word 0. The soft reset is the host's doing: its pin and register changes are
        not the firmware's and are left out of the record that finish() checks."""
        self.loading = True
        await self.b.run_program(name=FW, defines=defines)
        await ClockCycles(self.dut.clk, 20)
        self.loading = False
        self.buf = []

    async def put(self, *data):
        await self.b.xfer([0x20] + list(data))

    async def get(self, n, timeout_ms=60):
        while len(self.buf) < n:
            self.buf += await self.b.recv(1, timeout_ms=timeout_ms)
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    async def idle(self):
        """Nothing more comes from the firmware: it waits for a command."""
        await ClockCycles(self.dut.clk, 400)
        assert not self.buf and (await self.b.status())[3] & 7 == 0, "bytes left in the host FIFO"

    async def mem(self, addr, n):
        return (await self.b.xfer([0x13, addr] + [0] * n))[2:]

    async def train_in(self):
        """Command 1. Returns (code, cal byte, tap, width, error map)."""
        self.src.sync()
        await self.put(1)
        code, calb, tap, width = await self.get(4)
        emap = await self.get((calb & 0x3F) + 1) if code != 1 else []
        return code, calb, tap, width, emap

    async def train_out(self, sink):
        """Command 2: after the bytes of each tap the firmware asks with 0x80 | tap and the
        host answers with the number of bytes the receiver got wrong."""
        self.src.sync()
        sink.clear()
        await self.put(2)
        asked = []
        while True:
            (v,) = await self.get(1)
            if not v & 0x80:
                break
            got = sink.take()
            assert len(got) == M, f"tap {v & 0x3F}: the receiver saw {len(got)} bytes"
            asked.append(v & 0x3F)
            await self.put(sum(1 for g in got if g != PAT))
        calb, tap, width = await self.get(3)
        emap = await self.get((calb & 0x3F) + 1) if v != 1 else []
        return v, calb, tap, width, emap, asked

    async def xfer(self, tx, rx_data=None):
        """Command 3. Returns (status, bytes received on DIN). The device sends rx_data."""
        self.src.sync(rx_data)
        await self.put(3, len(tx))
        (st,) = await self.get(1)
        rx = []
        if st < 2:
            for v in tx:
                await self.put(v)
                rx += await self.get(1)
        return st, rx

    async def finish(self, what):
        """The rule for a register write, and the late flag."""
        await self.idle()
        assert self.reg_changes, "no delay line register was written"
        for t in self.reg_changes:
            near = [(e, p) for e, p in self.pin_edges if t - QUIET_BEFORE <= e <= t + QUIET_AFTER]
            assert not near, f"{what}: register changed at {t} ps, pin edges {near}"
        await self.b.no_late(f"{what}, {FW}")


async def set_tap_ps(dut, ps):
    """Another corner for the simulation's tap delay; waits for two calibration rounds."""
    dut.user_project.u_dly.tap_ps.value = ps
    await ClockCycles(dut.clk, 200)


async def sampling_instant(lk):
    """S0: with the line off, a window of 12 ns is moved until the byte read is right; the
    chip samples DIN S0 ps after the SCK rise, at a clock edge."""
    lk.src.w = 12000
    good = []
    for x in range(20500, 140500, 4000):
        lk.src.x = x
        if (await lk.xfer([0], [0x3C])) == (0, [0x3C]):
            good.append(x)
    assert good, "no window position reads right with the line off"
    last = max(good)
    for x in range(last + 1000, last + 5000, 1000):
        lk.src.x = x
        if (await lk.xfer([0], [0x3C])) == (0, [0x3C]):
            last = x
    s0 = last + 500
    assert s0 % CLK_PS == 0, f"sampling instant {s0} ps after the SCK rise"
    return s0


def in_map(s0, tap_ps, cal, x, w, jit):
    """Wrong bytes of M per tap 0 to cal for a Source window (x, w, jit)."""
    out = []
    for k in range(cal + 1):
        t = s0 - k * tap_ps
        wrong = 0
        for byte in range(M):
            lo = x + jit[byte % len(jit)]
            assert t not in (lo, lo + w), "a tap samples at the instant the device changes the pin"
            wrong += not (w and lo <= t < lo + w)
        out.append(wrong)
    return out


DATA = [0x3C, 0x96, 0x5A, 0xC3, 0x0F, 0x81]


@cocotb.test(skip=GL, timeout_time=3000, timeout_unit="ms")
@no_late_at_end
async def test_train_input_corners(dut):
    """Input line training at the three corners. The middle of the device's window lies d
    before the sampling instant S0; w is its width; jit moves it from byte to byte. The
    report must be code 0, the corner's taps per clock, the error map worked out from the
    window, the length of its longest run of good taps and the tap in the run's middle;
    where the whole eye is inside the range that tap is within one tap of d. Bytes read
    before any training are wrong exactly where the window misses S0, bytes read after a
    training are all right. A device that is never valid gives code 2 and the line off."""
    lk = Link(dut)
    await lk.start()
    await lk.load()
    s0 = await sampling_instant(lk)
    dut._log.info(f"DLYTRAIN sampling instant with the line off: {s0} ps after the SCK rise")
    cases = {   # corner: (d ps, w ps, jit)
        "typ": [(300, 12000, (0,)), (9300, 12000, (0,)), (15300, 12000, (0,)), (7300, 3000, (0,)),
                (10300, 8000, (-700, 700)), (18300, 5000, (0,))],
        "fast": [(9300, 12000, (0,)), (4300, 3000, (0,)), (16300, 6000, (-400, 400))],
        "slow": [(9300, 12000, (0,)), (14300, 4000, (0,)), (3300, 5000, (0,))],
    }
    rows, inside_n, off_wrong = [], 0, 0
    # Before any training the line is off and the chip samples at S0, at every corner.
    off_right = {}
    for d, w, jit in sorted({c for v in cases.values() for c in v}):
        x = s0 - d - w // 2
        lk.src.set(x, w, jit)
        st, rx = await lk.xfer([0] * 4, DATA[:4])
        want_off = [v if x + jit[i % len(jit)] <= s0 < x + jit[i % len(jit)] + w else v ^ 0xFF
                    for i, v in enumerate(DATA[:4])]
        assert (st, rx) == (0, want_off), f"d {d} w {w}: line off read {rx}, expected {want_off}"
        off_right[(d, w, jit)] = rx == DATA[:4]
        off_wrong += rx != DATA[:4]
    assert lk.reg(IREG) == 0
    for corner in ("typ", "fast", "slow"):
        tap = TAP[corner]
        await set_tap_ps(dut, tap)
        for d, w, jit in cases[corner]:
            x = s0 - d - w // 2
            lk.src.set(x, w, jit)
            code, calb, got_tap, width, emap = await lk.train_in()
            cal = calb & 0x3F
            assert calb & 0x80 and cal in cal_of(tap), f"{corner}: cal byte {calb:#04x}"
            want = in_map(s0, tap, cal, x, w, jit)
            assert emap == want, f"{corner} d {d} w {w} jit {jit}: error map {emap}, expected {want}"
            want_tap, want_width = longest_run(want)
            assert want_width, "a case without an eye"
            assert (code, got_tap, width) == (0, want_tap, want_width), (
                f"{corner} d {d} w {w}: code {code}, tap {got_tap}, width {width}; "
                f"expected 0, {want_tap}, {want_width}")
            assert lk.reg(IREG) == 0x80 | want_tap and lk.reg(OREG) == 0
            assert await lk.mem(L_IN, 6) == [1, want_tap, cal, cal, want_tap, want_width]
            assert await lk.mem(MAP, cal + 1) == want
            jmax = max(abs(j) for j in jit)
            inside = d - w // 2 + jmax > 0 and d + w // 2 - jmax < cal * tap
            if inside:
                inside_n += 1
                assert abs(got_tap * tap - d) <= tap, f"{corner} d {d}: tap {got_tap} = {got_tap * tap} ps"
            st, rx = await lk.xfer([0] * 6, DATA)
            assert (st, rx) == (0, DATA), f"{corner} d {d} w {w}: trained read {rx}, status {st}"
            rows.append((corner, d, w, jit, cal, got_tap, width))
            dut._log.info(f"DLYTRAIN in {corner} d {d} w {w} jit {jit}: cal {cal} tap {got_tap} "
                          f"width {width} map {emap} line-off read right {off_right[(d, w, jit)]}")
    assert inside_n >= 6 and off_wrong >= 8, (inside_n, off_wrong)
    assert any(set(in_map(s0, TAP[c], cal_of(TAP[c])[0], s0 - d - w // 2, w, jit)) - {0, M}
               for c in cases for d, w, jit in cases[c]), "no case with a partly wrong tap"
    # A device that is never valid: every tap has M wrong bytes, the line goes off.
    await set_tap_ps(dut, TAP["typ"])
    lk.src.set(s0 - 9300, 0)
    code, calb, got_tap, width, emap = await lk.train_in()
    assert (code, got_tap, width) == (2, 0, 0) and emap == [M] * ((calb & 0x3F) + 1), (code, got_tap, width, emap)
    assert lk.reg(IREG) == 0 and (await lk.mem(L_IN, 1)) == [0]
    await lk.finish("input training")


@cocotb.test(skip=GL, timeout_time=1000, timeout_unit="ms")
@no_late_at_end
async def test_train_out_of_range(dut):
    """A calibration value outside 12 to 39 (taps of 300 ps and of 2.1 ns): both trainings
    report code 1 with the dlyr.cal byte (bit 7 clear), no map, no question to the host,
    and leave the registers 0. The window is placed so that the chip reads right with the
    line off, and it still does. Back at 770 ps the same command trains."""
    lk = Link(dut)
    await lk.start()
    await lk.load()
    s0 = await sampling_instant(lk)
    d, w = 2300, 12000
    lk.src.set(s0 - d - w // 2, w)
    sink = Sink(lk.b, 30000)
    for ps in (300, 2100):
        await set_tap_ps(dut, ps)
        code, calb, tap, width, emap = await lk.train_in()
        cal = calb & 0x3F
        assert code == 1 and not calb & 0xC0 and not CAL_MIN <= cal <= CAL_MAX, f"tap {ps} ps: {code}, {calb:#04x}"
        assert (cal > CAL_MAX) == (ps == 300)
        assert (tap, width, emap) == (0, 0, [])
        await lk.idle()
        code, calb2, tap, width, emap, asked = await lk.train_out(sink)
        assert (code, calb2, tap, width, emap, asked) == (1, calb, 0, 0, [], []), f"tap {ps} ps, output line"
        await lk.idle()
        assert lk.reg(IREG) == 0 and lk.reg(OREG) == 0, "a register was written"
        assert await lk.mem(L_IN, 1) == [0] and await lk.mem(L_OUT, 1) == [0]
        st, rx = await lk.xfer([0] * 6, DATA)
        assert (st, rx) == (0, DATA), f"tap {ps} ps: bypassed read {rx}, status {st}"
        dut._log.info(f"DLYTRAIN out of range: tap {ps} ps, dlyr.cal {calb:#04x}, code 1, registers 0")
    await set_tap_ps(dut, TAP["typ"])
    code, calb, tap, width, emap = await lk.train_in()
    want = in_map(s0, TAP["typ"], calb & 0x3F, s0 - d - w // 2, w, (0,))
    assert code == 0 and emap == want and (tap, width) == longest_run(want), (code, tap, width, emap)
    assert lk.reg(IREG) == 0x80 | tap
    await lk.finish("out of range")


@cocotb.test(skip=GL, timeout_time=2000, timeout_unit="ms")
@no_late_at_end
async def test_train_retrain_rule(dut):
    """The calibration value moves while a trained input line is in use (the tap delay of
    the simulation is changed, as voltage and temperature would). The window is 3 ns wide,
    15.3 ns before S0. Before every transfer the firmware must answer:
    0 while cal is less than DRIFT from the value the tap was set for (800 ps, and 690 ps
      after 700 ps);
    1 at DRIFT or more (880 ps, then 700 ps), with the tap now
      round(trained tap x cal / trained cal), inside the window, and the bytes right;
      a copy of the firmware with DRIFT out of reach keeps the tap and reads wrong at 880 ps;
    2 at RELIM or more from the training (1188 ps): no SCK edge, no register write, until
      a new training, after which the bytes are right at that corner;
    3 when cal leaves the range (2.1 ns): both registers 0, the lines not trained; the next
      transfer runs bypassed with status 0."""
    lk = Link(dut)
    await lk.start()
    await lk.load()
    s0 = await sampling_instant(lk)
    d, w = 15300, 3000
    lk.src.set(s0 - d - w // 2, w)

    def in_window(tap, ps):
        return d - w // 2 < tap * ps <= d + w // 2

    async def train():
        code, calb, tap, width, emap = await lk.train_in()
        assert code == 0 and (tap, width) == longest_run(emap), (code, tap, width, emap)
        return tap, calb & 0x3F

    # The control first: DRIFT and RELIM out of reach, so the tap never follows.
    await lk.load({"DRIFT": 40, "RELIM": 41})
    tap0, cal0 = await train()
    assert in_window(tap0, 770)
    await set_tap_ps(dut, 880)
    st, rx = await lk.xfer([0] * 6, DATA)
    assert st == 0 and lk.reg(IREG) == 0x80 | tap0 and not in_window(tap0, 880)
    assert rx == [v ^ 0xFF for v in DATA], f"tap kept at 880 ps: read {rx}"
    dut._log.info(f"DLYTRAIN control: tap {tap0} kept at 880 ps = {tap0 * 880} ps, all 6 bytes wrong")

    await set_tap_ps(dut, 770)
    await lk.load()
    tap0, cal0 = await train()
    assert cal0 in cal_of(770) and await lk.mem(L_IN, 5) == [1, tap0, cal0, cal0, tap0]
    st, rx = await lk.xfer([0] * 6, DATA)
    assert (st, rx) == (0, DATA)
    cala, tap = cal0, tap0          # what the rule keeps: cal of the present tap, the present tap
    log = [(770, cal0, 0, tap0)]
    for ps, want_st in ((800, 0), (880, 1), (700, 1), (690, 0)):
        await set_tap_ps(dut, ps)
        # every value cal can take at this tap delay leads to the same status
        for c in cal_of(ps):
            assert abs(c - cal0) < RELIM and (abs(c - cala) >= DRIFT) == bool(want_st), (ps, c)
        st, rx = await lk.xfer([0] * 6, DATA)
        rec = await lk.mem(L_IN, 5)
        assert st == want_st, f"tap delay {ps} ps: status {st}, expected {want_st}"
        if want_st:
            cala = rec[3]
            assert cala in cal_of(ps), f"{ps} ps: firmware took cal {cala}"
            tap = (tap0 * cala + cal0 // 2) // cal0
            assert in_window(tap, ps), f"{ps} ps: tap {tap} = {tap * ps} ps is outside the window"
        assert rec == [1, tap0, cal0, cala, tap], f"{ps} ps: record {rec}"
        assert lk.reg(IREG) == 0x80 | tap, f"{ps} ps: register {lk.reg(IREG):#04x}, expected tap {tap}"
        assert rx == DATA, f"{ps} ps: read {rx}"
        log.append((ps, cala, st, tap))
    assert len({t for _, _, _, t in log}) >= 3, log
    # Far from the training: status 2 and nothing else happens.
    await set_tap_ps(dut, TAP["slow"])
    assert all(abs(c - cal0) >= RELIM for c in cal_of(TAP["slow"]))
    for _ in range(2):
        changes = len(lk.reg_changes)
        lk.src.sync(DATA)
        await lk.put(3, 6)
        assert await lk.get(1) == [2]
        await lk.idle()
        assert lk.src.n == 0 and len(lk.reg_changes) == changes, "SCK moved or a register was written"
        assert await lk.mem(L_IN, 5) == [1, tap0, cal0, cala, tap] and lk.reg(IREG) == 0x80 | tap
    tap0, cal0 = await train()
    assert cal0 in cal_of(TAP["slow"]) and in_window(tap0, TAP["slow"])
    st, rx = await lk.xfer([0] * 6, DATA)
    assert (st, rx) == (0, DATA), f"after the new training: status {st}, read {rx}"
    log.append((TAP["slow"], cal0, 2, tap0))
    # Out of range: status 3 once, the registers 0; then bypassed transfers with status 0.
    await set_tap_ps(dut, 2100)
    lk.src.sync(DATA)
    await lk.put(3, 6)
    assert await lk.get(1) == [3]
    await lk.idle()
    assert lk.src.n == 0 and lk.reg(IREG) == 0 and lk.reg(OREG) == 0
    assert await lk.mem(L_IN, 1) == [0] and await lk.mem(L_OUT, 1) == [0]
    st, rx = await lk.xfer([0] * 6, DATA)
    assert st == 0 and rx == [v ^ 0xFF for v in DATA], f"bypassed: status {st}, read {rx}"
    await set_tap_ps(dut, TAP["typ"])
    st, rx = await lk.xfer([0] * 6, DATA)
    assert st == 0 and lk.reg(IREG) == 0, "a line that is not trained was touched"
    dut._log.info(f"DLYTRAIN retrain (tap ps, cal, status, tap): {log}")
    await lk.finish("retrain rule")


@cocotb.test(skip=GL, timeout_time=2000, timeout_unit="ms")
@no_late_at_end
async def test_train_output_host_assisted(dut):
    """Output line training. The receiver takes DOUT `late` ps after the SCK rise, the chip
    changes DOUT 40 ns after it, so a byte is right when 40 ns + tap x tap delay > late.
    late = 52.3 ns: wrong with the line off and at the low taps; the firmware asks the host
    after every tap, gets the receiver's count, and must set the middle of the good run at
    the upper end of the range; the receiver then gets every byte. late = 30 ns: every tap
    is good. late = 70 ns: no tap is good, code 2 and the line off."""
    lk = Link(dut)
    await lk.start()
    sink = Sink(lk.b, 0)
    rows = []
    await lk.load()
    sink.clear()
    for late in (52300, 30000, 70000):   # before any training: the line is off
        sink.late = late
        st, _ = await lk.xfer(DATA)
        got = sink.take()
        assert st == 0 and (got == DATA) == (late < TICK), f"late {late}: line off, receiver got {got}"
        if late > TICK:   # the receiver took the next bit every time
            assert got == [((v << 1) | (v >> 7)) & 0xFF for v in DATA], got
    for corner, late in (("typ", 52300), ("slow", 52300), ("typ", 30000), ("fast", 70000)):
        tap = TAP[corner]
        await set_tap_ps(dut, tap)
        sink.late = late
        code, calb, got_tap, width, emap, asked = await lk.train_out(sink)
        cal = calb & 0x3F
        assert calb & 0x80 and cal in cal_of(tap), f"{corner}: cal byte {calb:#04x}"
        assert asked == list(range(cal + 1)), f"{corner}: the firmware asked for taps {asked}"
        assert all(TICK + k * tap != late for k in range(cal + 1))
        want = [0 if TICK + k * tap > late else M for k in range(cal + 1)]
        assert emap == want, f"{corner} late {late}: error map {emap}, expected {want}"
        want_tap, want_width = longest_run(want)
        assert (code, got_tap, width) == (0 if want_width else 2, want_tap, want_width), (code, got_tap, width)
        assert lk.reg(OREG) == ((0x80 | want_tap) if want_width else 0) and lk.reg(IREG) == 0
        assert await lk.mem(MAP, cal + 1) == want
        if want_width:
            assert await lk.mem(L_OUT, 6) == [1, want_tap, cal, cal, want_tap, want_width]
            assert TICK + want_tap * tap > late
            st, _ = await lk.xfer(DATA)
            got = sink.take()
            assert st == 0 and got == DATA, f"{corner} late {late}: trained, receiver got {got}"
        else:
            assert await lk.mem(L_OUT, 1) == [0]
        rows.append((corner, late, cal, got_tap, width, code))
    assert [r[5] for r in rows] == [0, 0, 0, 2]
    dut._log.info(f"DLYTRAIN out (corner, late ps, cal, tap, width, code): {rows}")
    await lk.finish("output training")
