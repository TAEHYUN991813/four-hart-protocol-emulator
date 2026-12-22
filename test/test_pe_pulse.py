# 주기 펄스 하위 모듈(pe_pulse)의 펄스 시각, 폭, 재시작 사건, hold 길이, clear 를 설정값에서 계산한 clock 으로 판정하는 cocotb 시험
"""Pulse sub-module (src/pe_pulse.v, docs/pblock.md "Pulse sub-module") on its own, through
test/tb_pe_pulse.v. Run with:
    make -f Makefile.pulse -B [COCOTB_TEST_FILTER=<test>] [PULSE_SRC=<folder with pe_pulse.v>]

Every expected time is computed from the settings the test writes, in clocks, from the rule
in docs/pblock.md: a pulse starts P clocks after a clock with count 0 (the clock after reset,
clear, a selected restart event or a pulse start), or in the first clock after that in
which it is free to start; it lasts W clocks; a frame end holds new frames for N clocks.
The random test compares every clock with a cycle model written from the same rule.
Measured values are printed as 'PULSE ...' lines.
"""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

CLK_NS = 20
PER0, PER1, PER2, WID, GAP0, GAP1, CTL = range(7)
RS_TX, RS_RX, RS_WR = 1 << 2, 1 << 3, 1 << 4
P_MAX = (1 << 20) - 1


async def setup(dut):
    """Reset; returns the first clock with count 0 (the clock in which rst_n rises)."""
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    dut.rst_n.value = 0
    for s in ("clear", "x_we", "x_addr", "x_wd", "tx_act", "tx_end", "rx_frame"):
        getattr(dut, s).value = 0
    dut.idle_ok.value = 1
    dut.rst_log.value = 1  # the logs and bad restart with every test (one simulation)
    await Timer(3 * CLK_NS, unit="ns")
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    dut.rst_log.value = 0
    return int(dut.cyc.value)


async def at_fall():
    """Wait for the next falling edge; returns nothing (read dut.cyc for the clock)."""
    await FallingEdge(cocotb.top.clk)


async def write(dut, addr, val):
    """One write in the next clock; returns that clock."""
    await at_fall()
    c = int(dut.cyc.value)
    dut.x_we.value = 1
    dut.x_addr.value = addr
    dut.x_wd.value = val
    await at_fall()
    dut.x_we.value = 0
    return c


async def config(dut, p=0, w=0, n=0, val=0, rs=0):
    """Writes P, W, N, CTL (CTL last); returns the clock of the CTL write."""
    for a, v in ((PER0, p & 0xFF), (PER1, (p >> 8) & 0xFF), (PER2, p >> 16), (WID, w),
                 (GAP0, n & 0xFF), (GAP1, n >> 8)):
        await write(dut, a, v)
    return await write(dut, CTL, val | rs)


async def read(dut, addr):
    await at_fall()
    dut.x_addr.value = addr
    await Timer(1, unit="ns")
    return int(dut.x_rd.value)


async def one(dut, name, clocks=1, extra=()):
    """Raise input name (and the inputs in extra) for clocks clocks from the next clock;
    returns the first clock."""
    await at_fall()
    c = int(dut.cyc.value)
    getattr(dut, name).value = 1
    for e in extra:
        getattr(dut, e).value = 1
    for _ in range(clocks):
        await at_fall()
    getattr(dut, name).value = 0
    for e in extra:
        getattr(dut, e).value = 0
    return c


async def frame(dut, length):
    """A sent frame: tx_act for length clocks, tx_end in its last clock. Returns (first,
    last) clock."""
    await at_fall()
    c = int(dut.cyc.value)
    dut.tx_act.value = 1
    for i in range(length):
        if i == length - 1:
            dut.tx_end.value = 1
        await at_fall()
    dut.tx_act.value = 0
    dut.tx_end.value = 0
    return c, c + length - 1


async def until(dut, clock):
    """Wait until the falling edge in clock (without a Python step per clock)."""
    now = int(dut.cyc.value)
    if clock > now:
        await Timer((clock - now) * CLK_NS, unit="ns")
    await Timer(1, unit="ns")
    assert int(dut.cyc.value) >= clock


async def clear_log(dut):
    await at_fall()
    dut.rst_log.value = 1
    await at_fall()
    dut.rst_log.value = 0


def logs(dut):
    def arr(name, n):
        a = getattr(dut, name)
        return [int(a[i].value) for i in range(n)]
    ds, de = int(dut.dn_s.value), int(dut.dn_e.value)
    hs, he = int(dut.hn_s.value), int(dut.hn_e.value)
    return dict(ds=arr("dlog_s", ds), de=arr("dlog_e", de), hs=arr("hlog_s", hs),
                he=arr("hlog_e", he), v=arr("vlog", ds))


def expect_pulses(dut, got, starts, w, val, tag):
    """got: logs(); starts: expected first clocks; each pulse W clocks with value val."""
    assert got["ds"] == starts, f"{tag}: pulse starts {got['ds']} != {starts}"
    assert got["de"][:len(starts)] == [s + w for s in starts], \
        f"{tag}: pulse ends {got['de']} != {[s + w for s in starts]}"
    assert got["v"] == [val] * len(starts), f"{tag}: values {got['v']}"
    assert int(dut.bad.value) == 0, f"{tag}: p_drv with tx_act or without p_hold"


@cocotb.test()
async def test_registers(dut):
    """Reset values 0 everywhere (off); every register reads back what was written, the
    unused bits (PER2[7:4], CTL[7:5]) and addresses 7 to 63 read 0; nothing comes out for
    3,000 clocks after reset."""
    await setup(dut)
    for a in range(64):
        assert await read(dut, a) == 0, f"reset value of {a}"
    rng = random.Random(1)
    vals = {a: rng.randrange(256) for a in range(64)}
    for a in range(64):
        await write(dut, a, vals[a])
    want = {PER0: vals[PER0], PER1: vals[PER1], PER2: vals[PER2] & 0x0F, WID: vals[WID],
            GAP0: vals[GAP0], GAP1: vals[GAP1], CTL: vals[CTL] & 0x1F}
    for a in range(64):
        assert await read(dut, a) == want.get(a, 0), f"read back {a}"
    dut._log.info("PULSE registers: 7 read back, 57 unused read 0")
    # Off after reset: no pulse and no hold.
    dut.rst_n.value = 0
    await at_fall()
    dut.rst_n.value = 1
    await clear_log(dut)
    await until(dut, int(dut.cyc.value) + 3000)
    g = logs(dut)
    assert g["ds"] == [] and g["hs"] == [], "output while off"


@cocotb.test()
async def test_period_from_reset(dut):
    """The timer counts from reset even while off: P = 200, W = 5 written a few clocks after
    reset give pulses at reset + 200 k (k = 1 to 6), each 5 clocks, with VAL on p_val."""
    c0 = await setup(dut)
    await config(dut, p=200, w=5, val=1)
    await until(dut, c0 + 6 * 200 + 50)
    g = logs(dut)
    expect_pulses(dut, g, [c0 + 200 * k for k in range(1, 7)], 5, 1, "from reset")
    assert g["hs"] == g["ds"] and g["he"] == g["de"], "p_hold = pulse"
    dut._log.info(f"PULSE from reset: starts {[s - c0 for s in g['ds']]}, width 5")


@cocotb.test()
async def test_restart_tx_end(dut):
    """RS_TX: a frame cuts the pulse it meets in the same clock (p_drv 0 while tx_act),
    holds new frames N clocks after tx_end, and the next pulse comes P + 1 clocks after the
    tx_end clock. Without RS_TX the timer keeps its phase and the pulse that falls due
    during the frame or the hold starts in the first free clock."""
    c0 = await setup(dut)
    P, W, N = 300, 20, 40
    await config(dut, p=P, w=W, n=N, val=2, rs=RS_TX)
    # A frame that starts 7 clocks into the second pulse.
    await until(dut, c0 + 2 * P + 7 - 1)
    t0, te = await frame(dut, 100)
    assert t0 == c0 + 2 * P + 7
    await until(dut, te + 1 + 2 * P + W + 5)
    g = logs(dut)
    starts = [c0 + P, c0 + 2 * P, te + 1 + P, te + 1 + 2 * P]
    assert g["ds"] == starts, f"RS_TX starts {g['ds']} != {starts}"
    assert g["de"] == [c0 + P + W, t0, te + 1 + P + W, te + 1 + 2 * P + W], g["de"]
    # p_hold: pulse 1, pulse 2 (cut by the frame: the hold ends one clock after p_drv),
    # gap N, pulses 3 and 4.
    assert g["hs"] == [c0 + P, c0 + 2 * P, te + 1, te + 1 + P, te + 1 + 2 * P], g["hs"]
    assert g["he"] == [c0 + P + W, t0 + 1, te + 1 + N, te + 1 + P + W, te + 1 + 2 * P + W], g["he"]
    assert int(dut.bad.value) == 0
    dut._log.info(f"PULSE RS_TX: frame {t0 - c0}..{te - c0}, next pulse at tx_end + {starts[2] - te}, hold {N}")

    # Without RS_TX: the count goes on; the third pulse (due at c0' + 3P) falls inside the
    # frame plus hold and starts in the first free clock (hold over: te + 1 + N, then + 1).
    c1 = await write(dut, CTL, 2)  # RS_TX off; c1 + 1 has no special meaning
    await clear_log(dut)
    base = g["ds"][-1]  # last pulse start: count 0 there
    p3 = base + 3 * P
    await until(dut, p3 - 30 - 1)
    t0, te = await frame(dut, 50)  # due clock p3 - 1 is inside the frame
    await until(dut, te + N + 2 * P)
    g = logs(dut)
    free = te + 1 + N           # first clock with hc = 0 after the gap: the pulse starts next
    starts = [base + P, base + 2 * P, free + 1, free + 1 + P]
    assert g["ds"] == starts, f"no RS_TX starts {g['ds']} != {starts}"
    assert int(dut.bad.value) == 0
    dut._log.info(f"PULSE no RS_TX: pulse due in the frame starts at gap end + {starts[2] - (te + N)}")


@cocotb.test()
async def test_restart_rx(dut):
    """RS_RX: the rising edge of rx_frame restarts the count (next pulse P + 1 clocks after
    it); rx_frame staying high does not restart again; with RS_RX off rx_frame does
    nothing."""
    c0 = await setup(dut)
    P, W = 250, 3
    await config(dut, p=P, w=W, val=3, rs=RS_RX)
    await until(dut, c0 + P + 100 - 1)
    r = await one(dut, "rx_frame", clocks=400)  # high for 400 clocks
    await until(dut, r + 3 * P)
    g = logs(dut)
    starts = [c0 + P, r + 1 + P, r + 1 + 2 * P]
    expect_pulses(dut, g, starts, W, 3, "RS_RX")
    dut._log.info(f"PULSE RS_RX: next pulse at rise + {starts[1] - r}")
    # RS_RX off: the same rise changes nothing.
    await write(dut, CTL, 3)
    base = starts[-1]
    while base + P <= int(dut.cyc.value) + 2:
        base += P
    await until(dut, base + P // 2)
    await clear_log(dut)
    await one(dut, "rx_frame", clocks=10)
    await until(dut, base + 3 * P + 10)
    g = logs(dut)
    want = [base + k * P for k in range(1, 4)]
    expect_pulses(dut, g, want, W, 3, "RS_RX off")


@cocotb.test()
async def test_restart_write(dut):
    """RS_WR: any write to the module, also to an unused address, restarts the count (pulse
    P + 1 clocks after the write clock); the CTL write that sets RS_WR uses the old value
    (no restart)."""
    c0 = await setup(dut)
    P, W = 500, 7
    cw = await config(dut, p=P, w=W, val=1, rs=RS_WR)
    await until(dut, c0 + 2 * P + 50)
    g = logs(dut)
    expect_pulses(dut, g, [c0 + P, c0 + 2 * P], W, 1, "RS_WR set")
    await clear_log(dut)
    w1 = await write(dut, 0x3F, 0xA5)
    await until(dut, w1 + 1 + P + 20)
    w2 = await write(dut, GAP0, 0)
    await until(dut, w2 + 1 + 2 * P + 20)
    g = logs(dut)
    expect_pulses(dut, g, [w1 + 1 + P, w2 + 1 + P, w2 + 1 + 2 * P], W, 1, "RS_WR")
    dut._log.info(f"PULSE RS_WR: CTL write at {cw - c0} no restart, write + {P + 1} -> pulse")


@cocotb.test()
async def test_shorter_period_order(dut):
    """Changing to a period shorter than the count so far (docs/pblock.md Pulse, firmware order):
    with RS_WR set first (that CTL write does not restart), the PER writes restart the count
    and the first pulse comes exactly P + 1 clocks after the last of them; with RS_WR off the
    same change gives no pulse within many periods (the count must wrap at 2^20 first)."""
    c0 = await setup(dut)
    P1, P2, W = 1000, 300, 5
    # running at P1, no restart events; wait until the count is past P2
    await config(dut, p=P1, w=W, val=1, rs=0)
    await until(dut, c0 + P1 + 700)
    await clear_log(dut)
    # RS_WR off: PER to P2 while the count is about 700 > P2 - 1
    for a, v in ((PER0, P2 & 0xFF), (PER1, P2 >> 8), (PER2, 0)):
        await write(dut, a, v)
    t = int(dut.cyc.value)
    await until(dut, t + 4 * P2)
    late = logs(dut)
    # the documented order: CTL with RS_WR first, then PER (each PER write restarts)
    await clear_log(dut)
    await write(dut, CTL, 1 | RS_WR)
    for a, v in ((PER0, P2 & 0xFF), (PER1, P2 >> 8), (PER2, 0)):
        wl = await write(dut, a, v)
    await until(dut, wl + 1 + 2 * P2 + 20)
    g = logs(dut)
    expect_pulses(dut, g, [wl + 1 + P2, wl + 1 + 2 * P2], W, 1, "RS_WR then PER")
    assert late["ds"] == [], f"RS_WR off: pulses {late['ds']} before the count wrapped"
    dut._log.info(f"PULSE shorter period: RS_WR off -> no pulse in {4 * P2} clocks; "
                  f"RS_WR then PER -> first pulse P + 1 after the last PER write")


@cocotb.test()
async def test_bounds(dut):
    """P and W at 0, 1 and maximum: P = 0 or W = 0 give no pulse; P = 1, W = 1 a pulse
    every 2 clocks; P = 2, W = 1 every 2; P = 1, W = 255 every 256 (W + 1: pulses never
    touch); P = 2^20 - 1, W = 255 one pulse 2^20 clocks after the restart."""
    c0 = await setup(dut)
    cases = [(0, 5, None), (100, 0, None), (1, 1, 2), (2, 1, 2), (1, 255, 256), (3, 1, 3),
             (P_MAX, 255, P_MAX)]
    for p, w, per in cases:
        # Off (W = 0) and wait for a pulse in progress to end; then P and RS_WR with W = 0,
        # and the W write last: it restarts the count and turns the pulse on.
        await config(dut, p=0, w=0, rs=RS_WR)
        await until(dut, int(dut.cyc.value) + 300)
        await config(dut, p=p, w=0, val=1, rs=RS_WR)
        await clear_log(dut)
        cw = await write(dut, WID, w)
        if per is None:
            await until(dut, cw + 3000)
            g = logs(dut)
            assert g["ds"] == [] and g["hs"] == [], f"P={p} W={w}: output while off"
            dut._log.info(f"PULSE bounds P={p} W={w}: no pulse")
            continue
        n = 4 if p < 1000 else 1
        await until(dut, cw + 1 + p + (n - 1) * per + w + 5)
        g = logs(dut)
        want = [cw + 1 + p + k * per for k in range(n)]
        assert g["ds"][:n] == want, f"P={p} W={w}: starts {g['ds'][:n]} != {want}"
        assert g["de"][:n] == [s + w for s in want], f"P={p} W={w}: ends {g['de'][:n]}"
        assert int(dut.bad.value) == 0
        dut._log.info(f"PULSE bounds P={p} W={w}: first at write + {want[0] - cw}, every {per}, width {w}")


@cocotb.test()
async def test_hold(dut):
    """N = 0, 1, 300, 65535: p_hold is high exactly N clocks from the clock after tx_end; a
    second tx_end during the hold starts it again; with pulses off nothing else holds."""
    await setup(dut)
    for n in (0, 1, 300, 65535):
        await config(dut, n=n)
        await clear_log(dut)
        t0, te = await frame(dut, 3)
        await until(dut, te + n + 10)
        g = logs(dut)
        if n == 0:
            assert g["hs"] == [], f"N=0: hold {g['hs']}"
        else:
            assert g["hs"] == [te + 1] and g["he"] == [te + 1 + n], f"N={n}: {g['hs']} {g['he']}"
        dut._log.info(f"PULSE hold N={n}: {(g['he'][0] - g['hs'][0]) if g['hs'] else 0} clocks")
    # Restart of the hold by a second frame end.
    await config(dut, n=100)
    await clear_log(dut)
    _, te1 = await frame(dut, 2)
    await until(dut, te1 + 50 - 1)
    _, te2 = await frame(dut, 2)
    await until(dut, te2 + 120)
    g = logs(dut)
    assert g["hs"] == [te1 + 1] and g["he"] == [te2 + 1 + 100], f"{g['hs']} {g['he']}"
    assert int(dut.bad.value) == 0


@cocotb.test()
async def test_idle_ok(dut):
    """A pulse due while idle_ok is low starts in the clock after the first clock with
    idle_ok high; the count then restarts from that pulse."""
    c0 = await setup(dut)
    P, W = 120, 4
    await config(dut, p=P, w=W, val=2)
    await until(dut, c0 + P - 20)
    dut.idle_ok.value = 0
    await until(dut, c0 + P + 60)
    up = int(dut.cyc.value)
    dut.idle_ok.value = 1
    await until(dut, up + 1 + 2 * P + 10)
    g = logs(dut)
    expect_pulses(dut, g, [up + 1, up + 1 + P, up + 1 + 2 * P], W, 2, "idle_ok")
    dut._log.info(f"PULSE idle_ok: due at {P - 1}, idle_ok at {up - c0}, pulse at {g['ds'][0] - c0}")


@cocotb.test()
async def test_clear(dut):
    """clear in the middle of a pulse and in the middle of a hold: in the next clock p_drv
    = p_hold = 0 and every register reads 0; nothing comes out for 3,000 clocks after."""
    c0 = await setup(dut)
    P, W, N = 100, 30, 200
    for where in ("pulse", "hold"):
        await config(dut, p=P, w=W, n=N, val=3, rs=RS_TX | RS_RX | RS_WR)
        if where == "pulse":
            # Wait for a pulse and go 10 clocks into it.
            while int(dut.p_drv.value) == 0:
                await at_fall()
            for _ in range(10):
                await at_fall()
        else:
            await frame(dut, 4)
            for _ in range(10):
                await at_fall()
            assert int(dut.p_hold.value) == 1
        await clear_log(dut)
        await at_fall()
        cc = int(dut.cyc.value)
        dut.clear.value = 1
        await at_fall()
        dut.clear.value = 0
        await Timer(1, unit="ns")
        assert int(dut.cyc.value) == cc + 1
        assert int(dut.p_drv.value) == 0 and int(dut.p_hold.value) == 0, f"{where}: output after clear"
        regs = [await read(dut, a) for a in range(7)]
        assert regs == [0] * 7, f"{where}: registers after clear {regs}"
        await until(dut, cc + 3000)
        g = logs(dut)
        assert g["ds"] == [] and g["hs"] == [], f"{where}: output after clear {g}"
        dut._log.info(f"PULSE clear in {where}: next clock p_drv 0, p_hold 0, registers 0")


class Model:
    """Cycle model of docs/pblock.md "Pulse sub-module" (state after each clock)."""

    def __init__(self):
        self.per = self.wid = self.gap = self.ctl = 0
        self.cnt = self.hc = 0
        self.pls = False
        self.rxq = False

    def outputs(self, tx_act):
        hold = self.hc != 0
        return (self.pls and hold and not tx_act), self.ctl & 3, hold

    def step(self, clear, we, addr, wd, tx_act, tx_end, rx, idle):
        on = self.per != 0 and self.wid != 0
        due = on and self.cnt == (self.per - 1) % (1 << 20)
        rise = rx and not self.rxq
        restart = ((self.ctl & RS_TX) and tx_end) or ((self.ctl & RS_RX) and rise) or \
                  ((self.ctl & RS_WR) and we)
        fire = due and self.hc == 0 and not tx_act and idle and not tx_end
        self.rxq = rx
        if clear:
            self.per = self.wid = self.gap = self.ctl = 0
            self.cnt = self.hc = 0
            self.pls = False
            return
        if restart or fire:
            self.cnt = 0
        elif not due:
            self.cnt = (self.cnt + 1) % (1 << 20)
        if tx_end:
            self.hc, self.pls = self.gap, False
        elif fire:
            self.hc, self.pls = self.wid, True
        elif tx_act and self.pls:
            self.hc, self.pls = 0, False
        elif self.hc:
            self.hc -= 1
            if self.hc == 0:
                self.pls = False
        if we:
            if addr == PER0:
                self.per = (self.per & ~0xFF) | wd
            elif addr == PER1:
                self.per = (self.per & ~0xFF00) | (wd << 8)
            elif addr == PER2:
                self.per = (self.per & 0xFFFF) | ((wd & 0xF) << 16)
            elif addr == WID:
                self.wid = wd
            elif addr == GAP0:
                self.gap = (self.gap & 0xFF00) | wd
            elif addr == GAP1:
                self.gap = (self.gap & 0xFF) | (wd << 8)
            elif addr == CTL:
                self.ctl = wd & 0x1F


@cocotb.test()
async def test_random_model(dut):
    """30,000 clocks of random frames, receive frames, writes (small P, W, N), idle_ok
    drops and clears; outputs compared with the cycle model in every clock."""
    await setup(dut)
    rng = random.Random(7)
    m = Model()
    tx_left = 0
    pulses = holds = 0
    for clk in range(30000):
        await at_fall()
        clear = rng.random() < 0.0005
        we = rng.random() < 0.02
        addr = rng.choice([PER0, PER0, PER1, PER2, WID, GAP0, CTL, CTL, 9])
        if addr == PER0:
            wd = rng.randrange(1, 60)
        elif addr in (PER1, PER2):
            wd = rng.choice([0, 0, 0, 1])
        elif addr == WID:
            wd = rng.randrange(0, 12)
        elif addr == GAP0:
            wd = rng.randrange(0, 20)
        else:
            wd = rng.randrange(256)
        if tx_left == 0 and rng.random() < 0.01:
            tx_left = rng.randrange(1, 30)
        tx_act = tx_left > 0
        tx_end = tx_left == 1
        tx_left = max(0, tx_left - 1)
        rx = rng.random() < 0.3 if clk % 50 < 10 else False
        idle = rng.random() > 0.05
        for s, v in (("clear", clear), ("x_we", we), ("x_addr", addr), ("x_wd", wd),
                     ("tx_act", tx_act), ("tx_end", tx_end), ("rx_frame", rx), ("idle_ok", idle)):
            getattr(dut, s).value = int(v)
        await Timer(1, unit="ns")
        d, v, h = m.outputs(tx_act)
        got = (int(dut.p_drv.value), int(dut.p_val.value), int(dut.p_hold.value))
        assert got == (int(d), v, int(h)), f"clock {clk}: rtl {got} model {(int(d), v, int(h))}"
        pulses += d
        holds += h
        m.step(clear, we, addr, wd, tx_act, tx_end, rx, idle)
    for s in ("clear", "x_we", "tx_act", "tx_end", "rx_frame"):
        getattr(dut, s).value = 0
    assert int(dut.bad.value) == 0
    assert pulses > 500 and holds > 1000, f"too little activity: {pulses} {holds}"
    dut._log.info(f"PULSE random: 30000 clocks equal, p_drv clocks {pulses}, p_hold clocks {holds}")
