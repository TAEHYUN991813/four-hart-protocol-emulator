# 한 칩의 두 hart 가 같은 두 핀에서 I2C controller 와 target 을 맡는 통신과, 한 hart 가 다른 hart 의 선에 넣은 고장을 상대 모델이 검출하는지 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Same pins, two roles (docs/dual_role.md).

Each hart drives the pins through its own output/enable registers and a pin is the wired
AND of both, so the two harts behave like two chips on one open-drain bus.

1. hart 0 runs firmware/i2c_master_gen.pe (controller), hart 1 firmware/i2c_target_gen.pe
   (target, with clock stretching) on the same SCL and SDA pins, both files unchanged in
   one image. The bench only pulls the released lines up; it never drives them. The bus
   monitor of test_i2c.py (written from NXP UM10204 Rev. 7.0, not from the RTL) decodes
   S, Sr, P, address and data bytes with ACK/NACK and checks Table 11; the stretching
   check below measures every SCL LOW phase on the bus (3.1.9).
2. hart 1 runs the target alone on the bus with the UM10204 controller model of
   test_i2c.py, and hart 0 runs firmware/glitch.pe, which pulls SDA low for a set time
   after the Nth SCL fall. The controller model has to see the fault: arbitration lost on
   a bit it sends (3.1.8), or a wrong data bit it reads.

Run from a private build folder: COCOTB_TEST_MODULES=test_dual_role. Measured values are
printed as 'DUAL ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402
from test_i2c import Bus, Controller, Monitor, data_r, m_set, m_txn  # noqa: E402

FW = os.path.join(HERE, "..", "firmware")
TICK_NS = 40
SCL, SDA = 0, 1
ADDR = 0x42

# Target settings and registers moved out of the controller's data bytes (0x00 to 0x0F):
# settings to 0x10..0x16, registers to 0xA0..0xAF (the target reaches them through a
# register, so the upper data memory works).
T_SET = {"S_ADDR": 0x10, "S_GC": 0x11, "S_STR": 0x12, "S_STEP": 0x13, "S_TSU": 0x14,
         "S_PTR": 0x15, "S_AW": 0x16, "REG": 0xA0}


def compose(name0, name1, defines):
    """One image: name0 for hart 0, then name1 for hart 1 after a hart1 label."""
    with open(os.path.join(FW, name0), encoding="utf8") as f:
        t0 = f.read()
    with open(os.path.join(FW, name1), encoding="utf8") as f:
        t1 = f.read()
    return assemble(t0 + "\nhart1:\n" + t1, defines)


async def boot_pair(b, name0, name1, defines, settings, run=3):
    words, labels = compose(name0, name1, defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    for addr, data in settings.items():
        await b.xfer([0x12, addr] + list(data))
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, run])
    return len(words), h1


def low_phases(ev):
    """SCL LOW phases on the bus as (bit, ns): bit k is the bit whose HIGH follows the k-th
    SCL fall after the last S or Sr (k = 1 is the first address bit, 9 its ACK, and so on)."""
    out, k, t_fall = [], 0, None
    for (_, s0, d0), (t, s1, d1) in zip(ev, ev[1:]):
        if s0 == 1 and s1 == 1 and d0 == 1 and d1 == 0:      # S or Sr
            k = 0
        elif s0 == 1 and s1 == 0:
            k, t_fall = k + 1, t
        elif s0 == 0 and s1 == 1 and t_fall is not None and k:
            out.append((k, t - t_fall))
    return out


def stretched(ev, limit_ns):
    """Bits whose LOW phase lasted longer than limit_ns: SCL held low by someone other
    than the controller, whose own LOW is shorter (UM10204 3.1.9)."""
    return [k for k, ns in low_phases(ev) if ns > limit_ns]


def i2c_settings(t_low, t_high, stretch, tsu):
    s = m_set(t_low, t_high)
    s[T_SET["S_ADDR"]] = [ADDR, 0, 1 if stretch else 0, 0, tsu]
    s[T_SET["REG"]] = [0x10 + i for i in range(16)]
    return s


async def dual_i2c(b, t_low, t_high, stretch, tsu=200):
    """Boot the controller + target image on P0/P1; returns the bus monitor."""
    bus = Bus(b, SCL, SDA)
    mon = Monitor(bus, chip_pins=True)
    n, h1 = await boot_pair(b, "i2c_master_gen.pe", "i2c_target_gen.pe",
                            dict(T_SET, SCL=SCL, SDA=SDA), i2c_settings(t_low, t_high, stretch, tsu))
    dut = b.dut
    dut._log.info(f"DUAL image {n} words, hart 1 at {h1}")
    await ClockCycles(dut.clk, 400)
    return mon


async def regs(b):
    return await data_r(b, T_SET["REG"], 16)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_dual_i2c_same_pins(dut):
    """Controller (hart 0) and target (hart 1) on the same SCL/SDA, Fast-mode, the target
    stretching the clock. Exact bus decode, Table 11, stretching where the target changes
    SDA, the target's registers, the controller's replies."""
    b = Bench(dut)
    await b.start()
    mon = await dual_i2c(b, 34, 20, stretch=True)
    mon.clear()
    data, st = await m_txn(b, ADDR, [2, 0x11, 0x22, 0x33, 0x44])
    assert st == 0xA0 and data == [], (data, st)
    assert (await regs(b))[2:6] == [0x11, 0x22, 0x33, 0x44]
    tok_w, mins, errs = mon.check("Fm")
    ev_w = list(mon.ev)
    mon.clear()
    data, st = await m_txn(b, ADDR, [2], 4)
    assert (data, st) == ([0x11, 0x22, 0x33, 0x44], 0xA0), (data, st)
    tok_r, mins_r, errs_r = mon.check("Fm")
    ev_r = list(mon.ev)
    mon.clear()
    data, st = await m_txn(b, 0x33, [0])
    assert st == 0xA1, hex(st)
    tok_n, _, errs_n = mon.check("Fm")
    dut._log.info(f"DUAL tokens write {tok_w}")
    dut._log.info(f"DUAL tokens read  {tok_r}")
    dut._log.info(f"DUAL tokens nack  {tok_n}")
    assert tok_w == ["S", (ADDR << 1, "A"), (2, "A"), (0x11, "A"), (0x22, "A"), (0x33, "A"),
                     (0x44, "A"), "P"], tok_w
    assert tok_r == ["S", (ADDR << 1, "A"), (2, "A"), "Sr", ((ADDR << 1) | 1, "A"), (0x11, "A"),
                     (0x22, "A"), (0x33, "A"), (0x44, "N"), "P"], tok_r
    assert tok_n == ["S", (0x33 << 1, "N"), "P"], tok_n
    assert not errs and not errs_r and not errs_n, (errs, errs_r, errs_n)
    # Stretching (UM10204 3.1.9): the controller's own LOW is (T_LOW + 2) ticks; a LOW
    # phase 2 us longer is the target holding SCL. The target changes SDA before the
    # ACK bit (9) and before the bit after it (1) of every byte it acknowledges, and
    # before every bit it sends (1 to 8) and the controller's ACK (9) when it is read.
    limit = (34 + 2) * TICK_NS + 2000
    sw, sr = stretched(ev_w, limit), stretched(ev_r, limit)
    dut._log.info(f"DUAL stretched LOW phases write {sw} read {sr}; "
                  f"longest {max(ns for _, ns in low_phases(ev_w)):.0f} ns; mins {mins}")
    want_w = sorted({9 * i + 9 for i in range(6)} | {9 * i + 10 for i in range(6)})
    assert sw == want_w, (sw, want_w)
    # Read: ACK and release of the address and the pointer (9, 10, 18, 19), then after Sr
    # the address ACK (9) and every bit of the four bytes it sends with the release for
    # the controller's ACK (10 to 45).
    assert sr == [9, 10, 18, 19] + list(range(9, 46)), sr


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_dual_i2c_no_stretch_control(dut):
    """Control: the same pair with stretching off. No LOW phase is longer than the
    controller's own, so the stretching check of the test above sees what the target
    does, not something the controller does by itself."""
    b = Bench(dut)
    await b.start()
    mon = await dual_i2c(b, 34, 20, stretch=False)
    mon.clear()
    data, st = await m_txn(b, ADDR, [2], 4)
    assert (data, st) == ([0x12, 0x13, 0x14, 0x15], 0xA0), (data, st)
    limit = (34 + 2) * TICK_NS + 2000
    ph = low_phases(mon.ev)
    dut._log.info(f"DUAL no stretch: longest LOW {max(ns for _, ns in ph):.0f} ns")
    assert stretched(mon.ev, limit) == []


@cocotb.test(timeout_time=60, timeout_unit="ms")
# the first run, without stretching, is late on purpose (docs/i2c.md)
@late_on_purpose
async def test_dual_i2c_fm_plus_needs_stretch(dut):
    """At the controller's Fast-mode Plus setting (about 1 MHz) the target answers too
    late without stretching (docs/i2c.md: 556 kHz without, 1 MHz with). With it the
    controller follows the held clock on the shared pin and every byte arrives."""
    got = {}
    for stretch in (False, True):
        b = Bench(dut)
        await b.start()
        mon = await dual_i2c(b, 11, 4, stretch=stretch, tsu=8)
        mon.clear()
        data, st = await m_txn(b, ADDR, [4], 4)
        got[stretch] = (data, st)
        dut._log.info(f"DUAL Fm+ stretch={stretch}: {[hex(x) for x in data]} status {st:#x}")
        if stretch:
            # the bus of the stretched read: exact decode and UM10204 Table 11, Fast-mode Plus
            tok, mins, errs = mon.check("Fm+")
            dut._log.info(f"DUAL Fm+ tokens {tok}; mins {mins}; {errs}")
            assert tok == ["S", (ADDR << 1, "A"), (4, "A"), "Sr", ((ADDR << 1) | 1, "A"), (0x14, "A"),
                           (0x15, "A"), (0x16, "A"), (0x17, "N"), "P"], tok
            assert not errs, errs
    assert got[True] == ([0x14, 0x15, 0x16, 0x17], 0xA0), got[True]
    assert got[False] != got[True], got


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_wired_and_truth_table(dut):
    """Both harts drive P2 in every combination of release, low and high (push-pull):
    the pin is low when either drives low, high when one drives high and none low, and
    pulled up when both release (UM10204 3.1.1 wired-AND, here inside the chip). Hart 0
    sets its drive first and hart 1 after it, so with one shared register the later
    write would win instead. rdp reads the pin; the pad enable is the OR of both."""
    b = Bench(dut)
    await b.start()
    await b.run_program(text="""
        .equ MB, 31     ; drive mode for hart 1
loop:   rxb r0          ; {hart 0 mode, hart 1 mode}: 0 release, 1 low, 2 high
        mov r1, r0
        shr r1
        shr r1
        shr r1
        shr r1
        ldi r2, 15
        and r0, r2
        cmpi r1, 1
        jz lo
        cmpi r1, 2
        jz hi
        rel 2
        jmp w
lo:     low 2
        jmp w
hi:     high 2
w:      st r0, MB
        tset 40
        twait
        twait
        rdp r5
        txb r5
        jmp loop
hart1:  ldi r7, 0xFF
h1:     ld r0, MB
        cmp r0, r7
        jz h1
        mov r7, r0
        cmpi r0, 1
        jz h1_lo
        cmpi r0, 2
        jz h1_hi
        rel 2
        jmp h1
h1_lo:  low 2
        jmp h1
h1_hi:  high 2
        jmp h1
""", harts=3)
    rows = []
    for m0, m1 in [(a, c) for a in range(3) for c in range(3)] + [(1, 0), (0, 1), (2, 1), (1, 2)]:
        await b.send([(m0 << 4) | m1])
        got = (await b.recv(1))[0]
        want = 0 if 1 in (m0, m1) else 1
        oe = (int(dut.uio_oe.value) >> 2) & 1
        rows.append((m0, m1, (got >> 2) & 1, b.level(2), oe))
        assert (got >> 2) & 1 == want and b.level(2) == want, (m0, m1, got, want)
        assert oe == int(m0 != 0 or m1 != 0), (m0, m1, oe)
    dut._log.info(f"DUAL wired AND (h0, h1, rdp, pin, oe): {rows}")


PAD_PROG = """
        high 6          ; first tick of hart 0: P6 release -> high (output first)
        low 2           ; P2 low until the soft reset
        tset 5
loop:   high 3          ; release -> high
        high 0          ; P0, also behind the USB pin select of the top level
        twait
        rel 3           ; high -> release
        rel 0
        twait
        low 3           ; release -> low
        twait
        high 3          ; low -> high
        twait
        rel 3           ; high -> release
        twait
        high 5          ; P5 shared with hart 1 (period 5 against 7 ticks)
        twait
        rel 5
        twait
        jmp loop
hart1:  low 6           ; one clock after hart 0's high 6: P6 from (0, 1) to low
        high 7          ; P7 high until the soft reset
        rel 6           ; hart 0 still drives P6 high: low -> high
        tset 7
h1:     low 5
        twait
        rel 5
        twait
        high 4
        high 1          ; P1, also behind the USB pin select of the top level
        twait
        rel 4
        rel 1
        twait
        jmp h1
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_pad_one_bit_per_edge(dut):
    """Pad timing (docs/dual_role.md): at no rising edge does a pad change its output and
    its enable bit together, except from (enable 0, output 1) to (enable 1, output 0),
    whose two steps in between are both high on a pulled-up line. Release -> high moves
    the output first, high -> release (also by a soft reset) the enable first. Both harts
    drive their own pins and shared ones; P6 takes the one two-bit move (hart 0's high 6,
    hart 1's low 6 one clock later), and P0 and P1 pass the USB pin select of the top level
    like every pin outside USB mode. Which hart runs first after the start depends on the
    clock the CTRL byte lands in, so the program runs twice, the second start one clock
    later than the first: one of the two runs has hart 0 first. Judged at every rising edge after the outputs settle
    (ReadOnly), and on the bus lines: no line has two edges at the same time (a zero-width
    pulse, as the int2 netlist showed at gate level), and P3 is low exactly for its five
    ticks of low per loop."""
    b = Bench(dut)
    await b.start()
    seen = {"up": 0, "down": 0, "two_bits": 0, "one_bit": 0}
    bad = []
    edges = {p: [] for p in range(8)}

    async def pads():
        po = pe = None
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            o, e = int(dut.uio_out.value), int(dut.uio_oe.value)
            if po is not None:
                for p in range(8):
                    a, c = ((pe >> p) & 1, (po >> p) & 1), ((e >> p) & 1, (o >> p) & 1)
                    if a == c:
                        continue
                    if a[0] != c[0] and a[1] != c[1]:
                        if (a, c) == ((0, 1), (1, 0)):
                            seen["two_bits"] += 1
                        else:
                            bad.append((get_sim_time("ns"), p, a, c))
                    elif (a, c) == ((0, 0), (0, 1)):
                        seen["up"] += 1
                    elif (a, c) == ((1, 1), (0, 1)):
                        seen["down"] += 1
                    else:
                        seen["one_bit"] += 1
            po, pe = o, e

    async def rec(p):
        while True:
            await Edge(b.line(p))
            edges[p].append((get_sim_time("ps"), b.level(p)))

    cocotb.start_soon(pads())
    for p in range(8):
        cocotb.start_soon(rec(p))
    await b.run_program(text=PAD_PROG, harts=3)
    await Timer(30, "us")
    await b.xfer([0x01, 4])   # soft reset with P6 and P7 driven high, P2 low
    await ClockCycles(dut.clk, 1)
    await b.xfer([0x01, 3])   # the same program, started one clock later
    await Timer(30, "us")
    await b.xfer([0x01, 4])
    await ClockCycles(dut.clk, 10)
    pulses = {p: [t for (t, _), (u, _) in zip(ev, ev[1:]) if t == u] for p, ev in edges.items()}
    pulses = {p: v for p, v in pulses.items() if v}
    dut._log.info(f"DUAL pad moves {seen}, two-bit errors {bad[:4]}, zero-width pulses "
                  f"{ {p: (len(v), v[:2]) for p, v in pulses.items()} }")
    assert not bad, f"pad output and enable changed together: {bad[:4]}"
    assert not pulses, f"zero-width pulses (ps): {pulses}"
    assert seen["up"] > 0 and seen["down"] > 0 and seen["two_bits"] > 0, seen
    assert int(dut.uio_oe.value) == 0 and int(dut.uio_out.value) == 0, "released after the soft reset"
    lows = [(u - t) // CLK_PS for (t, lt), (u, lu) in zip(edges[3], edges[3][1:]) if lt == 0 and lu == 1]
    assert len(lows) >= 30 and set(lows) == {10}, lows[:8]



async def rmii_kick(b):
    """A 60-byte frame from the host with the CRC appended (TX_EN, TXD0, TXD1 all move)."""
    data = bytes((i * 37 + 11) & 0xFF for i in range(60))
    await b.xfer([0x40, 0] + list(data))
    await b.xfer([0x41, 60])


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_pad_one_bit_per_edge_line_units(dut):
    """RMII at 10 and 100 Mb/s on the Protocol Block (firmware/rmii_pb.pe with the host procedure
    of test_su_lmod; TX_EN P0, TXD0 P1, TXD1 P2) while it sends a frame: no uio pad changes its
    output bit and its enable at one edge (but (0, 1) -> (1, 0)), no bus line shows a
    zero-width pulse, and TX_EN, TXD0 and TXD1 did change (docs/rmii.md). The pe_rmii unit on
    uo_out[7:5] that this test ran before step 4 was removed."""
    from test_su_lmod import setup_pb
    for cfg in (0x24, 0x44):
        b, _ = await setup_pb(dut, cfg)
        bad, edges, seen = [], {p: [] for p in range(8)}, {"moves": 0}

        async def pads():
            po = pe = None
            while True:
                await RisingEdge(dut.clk)
                await ReadOnly()
                o, e = int(dut.uio_out.value), int(dut.uio_oe.value)
                if po is not None:
                    for p in range(8):
                        a, c = ((pe >> p) & 1, (po >> p) & 1), ((e >> p) & 1, (o >> p) & 1)
                        if a == c:
                            continue
                        seen["moves"] += 1
                        if a[0] != c[0] and a[1] != c[1] and (a, c) != ((0, 1), (1, 0)):
                            bad.append((get_sim_time("ns"), p, a, c))
                po, pe = o, e

        async def rec(p):
            while True:
                await Edge(b.line(p))
                edges[p].append(get_sim_time("ps"))

        tasks = [cocotb.start_soon(pads())] + [cocotb.start_soon(rec(p)) for p in range(8)]
        await rmii_kick(b)
        await Timer(30 if cfg & 0x40 else 150, "us")
        for k in tasks:
            k.cancel()
        pulses = {p: [t for t, u in zip(ev, ev[1:]) if t == u] for p, ev in edges.items()}
        pulses = {p: v for p, v in pulses.items() if v}
        dut._log.info(f"DUAL RMII PB cfg {cfg:#04x}: pad moves {seen['moves']}, two-bit errors {bad[:4]}, "
                      f"edges { {p: len(v) for p, v in edges.items()} }, zero-width pulses {pulses}")
        assert not bad, f"pad output and enable changed together: {bad[:4]}"
        assert not pulses, f"zero-width pulses on the bus (ps): {pulses}"
        assert all(len(edges[p]) >= 2 for p in (0, 1, 2)), {p: len(edges[p]) for p in (0, 1, 2)}


# ------------------------------------------------------------------ fault injection

def glitch_settings(n, d, w):
    return {8: [n, d >> 8, d & 0xFF, w >> 8, w & 0xFF, 0]}


async def target_and_glitch(b, n, d, w, regs0=None):
    """hart 1: I2C target (defaults, address 0x42) on P0/P1; hart 0: the injector on SDA
    triggered by SCL. Returns the bus and its monitor."""
    bus = Bus(b, SCL, SDA)
    mon = Monitor(bus)
    s = glitch_settings(n, d, w)
    s[0x10] = list(regs0 or [0xFF] * 16)
    await boot_pair(b, "glitch.pe", "i2c_target_gen.pe",
                    {"SCL": SCL, "SDA": SDA, "TRIG": SCL, "VICTIM": SDA}, s)
    await ClockCycles(b.dut.clk, 400)
    return bus, mon


def fault_delay(ev, n):
    """ns from the n-th SCL fall after the first START to the next SDA fall."""
    k, t_n = 0, None
    started = False
    for (_, s0, d0), (t, s1, d1) in zip(ev, ev[1:]):
        if not started:
            started = s0 == 1 and s1 == 1 and d0 == 1 and d1 == 0
            continue
        if s0 == 1 and s1 == 0:
            k += 1
            if k == n:
                t_n = t
        elif t_n is not None and d0 == 1 and d1 == 0:
            return t - t_n
    return None


# Standard-mode controller model: LOW and HIGH 5 us. The pulse starts 3 us after the
# chosen SCL fall (inside the LOW phase, after the controller has set SDA) and lasts
# 9 us, so it covers the sampling rise and ends in the next LOW phase (no false STOP).
LOW_NS = HIGH_NS = 5000
D_TICKS, W_TICKS = 3000 // TICK_NS, 9000 // TICK_NS


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_fault_write_bit_arbitration(dut):
    """hart 0 pulls SDA low across the 21st SCL HIGH: bit D5 of the second data byte, a 1
    that the controller sends. The controller model sees SDA low where it released it and
    reports arbitration lost (UM10204 3.1.8). Without the fault (control, next test) the
    same write completes."""
    b = Bench(dut)
    await b.start()
    bus, mon = await target_and_glitch(b, 21, D_TICKS, W_TICKS)
    mon.clear()
    c = Controller(bus, LOW_NS, HIGH_NS)
    acks = await c.write(ADDR, [0, 0xFF, 0xFF])
    await Timer(30, unit="us")
    tokens, _ = mon.analyze()
    delay = fault_delay(mon.ev, 21)
    done = (await data_r(b, 0x0D, 1))[0]
    dut._log.info(f"DUAL fault write: acks {acks} lost {c.lost} tokens {tokens} "
                  f"pulse {delay} ns after fall 21, injector done {done}")
    assert c.lost and acks == [True, True, None], (c.lost, acks)
    assert done == 1
    # Bit 21 is the third bit of the byte after address and pointer: the monitor sees
    # 0xFF arrive as 1, 1 then 0 at that bit.
    # The pulse ends with SCL released by the controller that lost: a STOP on the bus,
    # which also ends the transfer for the target (UM10204 3.1.10).
    assert tokens == ["S", (ADDR << 1, "A"), (0, "A"), ("bits", (1, 1, 0)), "P"], tokens
    lat = delay - D_TICKS * TICK_NS
    assert 40 <= lat <= 240, f"injector latency {lat} ns"
    b.dut._log.info(f"DUAL injector latency {lat} ns (pulse start - fall - D x 40 ns)")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_fault_none_control(dut):
    """Control: the injector counts more falls than the transfer has, so it never fires;
    the same write and a read back complete, and the target holds the bytes."""
    b = Bench(dut)
    await b.start()
    bus, mon = await target_and_glitch(b, 250, D_TICKS, W_TICKS)
    c = Controller(bus, LOW_NS, HIGH_NS)
    acks = await c.write(ADDR, [0, 0xFF, 0xFF])
    assert not c.lost and acks == [True, True, True, True], acks
    acks, out = await c.read(ADDR, 2, ptr=0)
    assert acks == [True, True, True] and out == [0xFF, 0xFF], (acks, out)
    assert (await data_r(b, 0x0D, 1))[0] == 0, "injector fired"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_fault_read_bit(dut):
    """The target sends 0xFF; hart 0 pulls SDA low across the 31st SCL HIGH (bit D5 of the
    first byte read after Sr). The controller model reads 0xDF and the check against the
    register value the host preset catches it; the second byte is untouched. The pulse
    starts the same latency after its fall as in the write test (fixed timing)."""
    b = Bench(dut)
    await b.start()
    bus, mon = await target_and_glitch(b, 31, D_TICKS, W_TICKS)
    mon.clear()
    c = Controller(bus, LOW_NS, HIGH_NS)
    acks, out = await c.read(ADDR, 2, ptr=0)
    delay = fault_delay(mon.ev, 31)
    dut._log.info(f"DUAL fault read: acks {acks} data {[hex(x) for x in out]} pulse {delay} ns after fall 31")
    assert acks == [True, True, True], acks
    assert out == [0xDF, 0xFF], [hex(x) for x in out]
    lat = delay - D_TICKS * TICK_NS
    assert 40 <= lat <= 240, f"injector latency {lat} ns"
