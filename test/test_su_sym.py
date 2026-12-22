# 칩 uio 핀에서 Protocol Block 의 두 lane 부호(한쪽이 안 바뀌면 다른 쪽 반전)와 기호층 연결을 외부 파형 기준으로 판정하는 시험
"""G12 hook-up (PE_SU_ABSORB_PLAN 28.4): the lane pair and the symbol layer, checked at the chip's
uio pins against references written here, not from the RTL.

Settings (docs/pblock.md, page 2 = LEN bit 3): sel 27 SLNK {pair_rx, pair_tx, sym_rx, sym_tx}, sel 28
reads bits 9..8 of the RX FIFO head; the symbol layer (pe_sym) is module 2 of the window
(XIDX 0x80 | register). Lane pair, transmit: lane txp carries the bit (table mode, one segment a
bit), lane txp + 1 changes when lane txp does not, so exactly one lane changes per bit; receive:
a bit is lane rxp, sampled when lane rxp XOR lane rxp + 1 changes.

- test_su_sym_pair_bytes: bytes through the lane pair both ways with no symbol layer (the bench
  loops P4/P5 back to P6/P7): the G12 end condition "the pair is a lane function, not a protocol".
- test_su_sym_tx: symbols queued by the firmware go out through the layer and the pair; the bench
  decodes the pins (XOR change = bit, value = P4) and compares the bits with the generic symbol
  model of test_pe_sym (settings g1: two-bit marker at bit 2, lengths 4/6/8/10, even parity over
  this symbol's first three bits and the whole previous symbol; not SpaceWire).
- test_su_sym_rx: the bench drives that model's bit stream on P6/P7 with the pair code at a rate
  unrelated to the clock; the firmware reads the symbols (RXD and sel 28) and they must be the
  model's decode, 10 bits each.
Run: make -B COCOTB_TEST_MODULES=test_su_sym"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from test import Bench  # noqa: E402
from test_su_chip import GL, PadWatch, mem, start_fw, wait_halt  # noqa: E402
import test_pe_sym as ps  # noqa: E402

TXP, RXP = 4, 6
PINS = TXP << 4 | RXP
CFG = ps.GEN["g1"]
# table mode, one segment a bit of 4 clocks: bit 0 low, bit 1 high
TABLE = """
        ldi r0, 4
        pbwrite DIVI, r0
        ldi r0, 1
        pbwrite W00, r0
        pbwrite W10, r0
        ldi r0, 0
        pbwrite W01, r0
        pbwrite W11, r0
        ldi r0, 0xDC
        pbwrite LVL, r0
"""


def xw(addr, val):
    """Firmware: write register addr of the symbol layer (page 2 already selected)."""
    return f"        ldi r0, {0x80 | addr}\n        pbwrite 24, r0\n        ldi r0, {val}\n        pbwrite 25, r0\n"


def sym_setup(c):
    regs = c.regs()
    return xw(ps.A_CTRL, 0) + "".join(xw(a, v) for a, v in regs[1:])


def pair_bits(o_prev, o, e):
    """Bits the pins show between two clocks: XOR change of P4/P5 gives P4."""
    x0 = (o_prev >> TXP ^ o_prev >> (TXP + 1)) & 1
    x1 = (o >> TXP ^ o >> (TXP + 1)) & 1
    both = ((o_prev ^ o) >> TXP & 3) == 3
    return (o >> TXP & 1) if x0 != x1 else None, both, (e >> TXP & 3) == 3


async def watch_pair(dut, out, stats):
    o_prev = None
    while True:
        await RisingEdge(dut.clk)
        await ReadOnly()
        o, e = int(dut.uio_out.value), int(dut.uio_oe.value)
        if o_prev is not None:
            b, both, driven = pair_bits(o_prev, o, e)
            if b is not None:
                out.append(b)
                stats["undriven"] += 0 if driven else 1
            stats["both"] += both
        o_prev = o


async def loopback(b):
    """Copy P4/P5 (when driven) to P6/P7 half a clock later."""
    dut = b.dut
    while True:
        await RisingEdge(dut.clk)
        await ReadOnly()
        o, e = int(dut.uio_out.value), int(dut.uio_oe.value)
        await Timer(5, "ns")
        for k in range(2):
            b.drive(RXP + k, (o >> (TXP + k) & 1) if (e >> (TXP + k) & 1) else 0)


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_sym_pair_bytes(dut):
    """Bytes 0x3C 0xA5 0x0F 0x81 0x00 0xFF through the pair, back as six RXD words, exactly (frames end between bytes, the levels stay); one
    lane changes per bit and both lanes stay driven."""
    data = [0x3C, 0xA5, 0x0F, 0x81, 0x00, 0xFF]
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    b.drive(RXP, 0)
    b.drive(RXP + 1, 0)
    fw = (f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n" + TABLE
          + "        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2, 8-bit words\n"
          + "        ldi r0, 0x0C\n        pbwrite 27, r0          ; SLNK pair_tx, pair_rx\n"
          + "        ldi r0, 0xA4\n        pbwrite CTRL, r0        ; on, table, LSB first\n"
          + "        ldi r4, 0xC0\n"
          # one byte out, its word back: the RX FIFO holds two words, so the firmware keeps pace
          + "".join(f"        ldi r0, {v}\n        pbwrite TXD, r0\n        pbread r1, RXD\n        st r1, [r4]\n"
                    "        addi r4, 1\n" for v in data)
          + "        halt\n")
    bits, stats = [], {"both": 0, "undriven": 0}
    await start_fw(b, fw)
    lb = cocotb.start_soon(loopback(b))
    w = cocotb.start_soon(watch_pair(dut, bits, stats))
    await wait_halt(b, timeout_us=200)
    got = await mem(b, 0xC0, len(data))
    lb.cancel()
    w.cancel()
    want_bits = [v >> i & 1 for v in data for i in range(8)]
    dut._log.info(f"SU SYM pair bytes: sent {[hex(v) for v in data]}, read {[hex(v) for v in got]}, "
                  f"pin bits {len(bits)}, both lanes changed {stats['both']}, undriven {stats['undriven']}")
    pads.check(dut._log.info, "pair bytes")
    assert got == data, got
    assert bits[:len(want_bits)] == want_bits and stats["both"] == 0 and stats["undriven"] == 0, stats


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_sym_tx(dut):
    """Queued symbols leave through the layer and the pair bit for bit as the generic model."""
    rnd = random.Random(1201)
    vals = ps.rand_values(rnd, 14)
    c = CFG
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    fw = (f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n" + TABLE
          + "        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2\n" + sym_setup(c)
          + "        ldi r0, 0x05\n        pbwrite 27, r0          ; SLNK pair_tx, sym_tx\n"
          + "        ldi r0, 0xA4\n        pbwrite CTRL, r0        ; on, table, LSB first\n"
          + xw(ps.A_CTRL, c.ctrl))
    for n, v in enumerate(vals):
        fw += (f"w{n}:     ldi r0, {0x80 | ps.A_STAT}\n        pbwrite 24, r0\n        pbread r1, 25\n"
               f"        ldi r6, 2\n        and r1, r6\n        jnz w{n}\n"
               + f"        ldi r0, {0x80 | ps.A_TQL}\n        pbwrite 24, r0\n        ldi r0, {v & 0xFF}\n        pbwrite 25, r0\n"
               + f"        ldi r0, {v >> 8}\n        pbwrite 25, r0\n")
    fw += "        halt\n"
    exp = ps.encode(vals, c)
    bits, stats = [], {"both": 0, "undriven": 0}
    await start_fw(b, fw)
    w = cocotb.start_soon(watch_pair(dut, bits, stats))
    await wait_halt(b, timeout_us=400)
    await ClockCycles(dut.clk, 8 * 12)
    w.cancel()
    dut._log.info(f"SU SYM tx: {len(vals)} symbols, model {len(exp)} bits, pins {len(bits)} bits, "
                  f"first difference {ps.first_diff(bits, exp)}, both lanes changed {stats['both']}, "
                  f"undriven {stats['undriven']}")
    pads.check(dut._log.info, "sym tx")
    assert bits == exp, ps.first_diff(bits, exp)
    assert stats["both"] == 0 and stats["undriven"] == 0, stats


async def drive_pair(b, bits, period_ps, state=(0, 0)):
    """Drive the bits with the pair code from lane levels state = (d, s); return the levels after."""
    d, s = state
    for v in bits:
        if v != d:
            d = v
            b.drive(RXP, d)
        else:
            s ^= 1
            b.drive(RXP + 1, s)
        await Timer(period_ps, "ps")
    return d, s


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_sym_rx(dut):
    """The model's bit stream on the pair (73 ns a bit, not a clock multiple) comes back as the
    model's symbols, with bits 9..8 from sel 28 (read before RXD: it is the head's)."""
    rnd = random.Random(1202)
    vals = ps.rand_values(rnd, 16)
    c = CFG
    bits = ps.encode(vals, c)
    m_out, m_err, _, _ = ps.decode(bits, c)
    assert m_err == 0
    n = len(m_out)
    b = Bench(dut)
    await b.start()
    b.drive(RXP, 0)
    b.drive(RXP + 1, 0)
    fw = (f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n"
          + "        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2\n" + sym_setup(c)
          + "        ldi r0, 0x0A\n        pbwrite 27, r0          ; SLNK pair_rx, sym_rx\n"
          + "        ldi r0, 0x84\n        pbwrite CTRL, r0        ; on\n"
          + xw(ps.A_CTRL, c.ctrl)
          + f"        ldi r4, 0xC0\n        ldi r5, 0xA0\n        ldi r3, {n}\n"
          + "rd:     pbread r1, STAT\n        ldi r6, 4\n        and r1, r6\n        jnz rd          ; wait for a word\n"
          + "        pbread r1, 28          ; bits 9..8 of the head, before RXD pops it\n        st r1, [r5]\n"
          + "        pbread r1, RXD\n        st r1, [r4]\n"
          + "        addi r4, 1\n        addi r5, 1\n        djnz r3, rd\n        halt\n")
    await start_fw(b, fw)
    await ClockCycles(dut.clk, 800)
    await drive_pair(b, bits, 73_000)
    await wait_halt(b, timeout_us=400)
    lo = await mem(b, 0xC0, n)
    hi = await mem(b, 0xA0, n)
    got = [h << 8 | v for v, h in zip(lo, hi)]
    dut._log.info(f"SU SYM rx: {len(bits)} bits, model {n} symbols, read {n}, equal {got == m_out}")
    assert got == m_out, (got, m_out)


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_sym_resync(dut):
    """Parity history after a restart (review of 5cf765ee, Hermes (2)): settings g1 (the parity
    covers the whole previous symbol). Stream A, then an RX flush (s_sync), then stream B encoded
    from an empty history: B's symbols come out as the model decodes them, and the layer's parity
    error flag (STAT bit 4) stays 0. Without the restart the history of A would fail B's first
    parity (control sym_no_resync)."""
    rnd = random.Random(1203)
    c = CFG
    va, vb = ps.rand_values(rnd, 6), ps.rand_values(rnd, 6)
    ba, bb = ps.encode(va, c), ps.encode(vb, c)
    oa, ea, _, _ = ps.decode(ba, c)
    ob, eb_, _, _ = ps.decode(bb, c)
    assert ea == 0 and eb_ == 0
    b = Bench(dut)
    await b.start()
    b.drive(RXP, 0)
    b.drive(RXP + 1, 0)
    read = lambda n, tag: (f"        ldi r3, {n}\n{tag}:   pbread r1, STAT\n        ldi r6, 4\n        and r1, r6\n        jnz {tag}\n"
                           f"        pbread r1, 28\n        st r1, [r5]\n        pbread r1, RXD\n        st r1, [r4]\n"
                           f"        addi r4, 1\n        addi r5, 1\n        djnz r3, {tag}\n")
    fw = (f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n"
          + "        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2\n" + sym_setup(c)
          + "        ldi r0, 0x0A\n        pbwrite 27, r0          ; SLNK pair_rx, sym_rx\n"
          + "        ldi r0, 0x84\n        pbwrite CTRL, r0\n" + xw(ps.A_CTRL, c.ctrl)
          + "        ldi r4, 0xC0\n        ldi r5, 0xA0\n" + read(len(oa), "ra")
          + "        ldi r0, 0x02\n        pbwrite CMD, r0         ; RX flush: s_sync restarts the history\n"
          + read(len(ob), "rb")
          + f"        ldi r0, {0x80 | ps.A_STAT}\n        pbwrite 24, r0\n        pbread r1, 25\n        ldi r4, 0xBF\n        st r1, [r4]\n        halt\n")
    await start_fw(b, fw)
    await ClockCycles(dut.clk, 800)
    st = await drive_pair(b, ba, 73_000)
    await Timer(5, "us")
    await drive_pair(b, bb, 73_000, st)
    await wait_halt(b, timeout_us=400)
    n = len(oa) + len(ob)
    lo, hi = await mem(b, 0xC0, n), await mem(b, 0xA0, n)
    stat = (await mem(b, 0xBF, 1))[0]
    got = [h << 8 | v for v, h in zip(lo, hi)]
    dut._log.info(f"SU SYM resync: A {len(oa)} symbols, B {len(ob)} symbols, equal {got == oa + ob}, "
                  f"layer STAT {stat:#04x} (bit 4 parity error)")
    assert got == oa + ob and not stat & 0x10, (got, oa + ob, hex(stat))


def xq(v):
    """Firmware: queue value v (TQL, TQH)."""
    return xw(ps.A_TQL, v & 0xFF) + xw(ps.A_TQH, v >> 8)


def xu(cl, v, more=0):
    """Firmware: value v into class cl (TUL, TUH = {cls, more, bits 9..8}); TXPRI v2."""
    return xw(ps.A_TUL, v & 0xFF) + xw(ps.A_TUH, cl << 6 | more << 5 | v >> 8)


async def class_run(dut, body, slow):
    """SpaceWire character settings, Nulls as fill, the pair on P4/P5: run the writes in body
    and decode the pins with the 5.4.3 decoder (every parity checked)."""
    c = ps.SPW_CFG
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    fw = (f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n" + TABLE.replace("ldi r0, 4\n", f"ldi r0, {slow}\n", 1)
          + "        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2\n" + sym_setup(c)
          + "        ldi r0, 0x05\n        pbwrite 27, r0          ; SLNK pair_tx, sym_tx\n"
          + "        ldi r0, 0xA4\n        pbwrite CTRL, r0        ; on, table, LSB first\n"
          + xw(ps.A_CTRL, c.ctrl) + body + "        halt\n")
    bits, stats = [], {"both": 0, "undriven": 0}
    await start_fw(b, fw)
    w = cocotb.start_soon(watch_pair(dut, bits, stats))
    await wait_halt(b, timeout_us=400)
    await ClockCycles(dut.clk, slow * 120)
    w.cancel()
    chars, _ = ps.spw_decode(bits)
    names = [("ESC" if ch == ps.ESC else "FCT" if ch == ps.FCT else "C") if ch[0] == "C" else ch[1] for ch in chars]
    pads.check(dut._log.info, "sym class")
    assert stats["both"] == 0 and stats["undriven"] == 0, stats
    return names


def no_nulls(names):
    out, i = [], 0
    while i < len(names):
        if names[i] == "ESC" and i + 1 < len(names) and names[i + 1] == "FCT":
            i += 2
            continue
        out.append(names[i])
        i += 1
    return out


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_sym_class_pass_queue(dut):
    """TXPRI v2 at the pins: two N-Chars fill the queue, then a time-code (ESC + data, one class H
    unit) is written, all while the first Null is on the line; the time-code goes out before the
    two queued N-Chars, its ESC and data back to back."""
    D1, D2, TC = ps.spw_value(("D", 0x5A)), ps.spw_value(("D", 0xC3)), ps.spw_value(("D", 0x15))
    E = ps.spw_value(ps.ESC)
    names = await class_run(dut, xq(D1) + xq(D2) + xu(1, E, more=1) + xu(1, TC), 12)
    n = no_nulls(names)
    dut._log.info(f"SU SYM class pass queue: line (Nulls removed) {n[:8]}")
    # the writes land during the first Null (bits of 12 clocks), so the H unit is first
    assert n[:4] == ["ESC", 0x15, 0x5A, 0xC3], n


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_sym_class_fct_then_timecode(dut):
    """TXPRI v2 at the pins (R8 a): an N-Char queued, an FCT written into class M first, a
    time-code into class H after it (all while the first Null is on the line): the time-code
    goes out first, then the FCT, then the N-Char (5.5.6 a to e)."""
    D1, TC = ps.spw_value(("D", 0x5A)), ps.spw_value(("D", 0x15))
    E, F = ps.spw_value(ps.ESC), ps.spw_value(ps.FCT)
    names = await class_run(dut, xq(D1) + xu(2, F) + xu(1, E, more=1) + xu(1, TC), 12)
    dut._log.info(f"SU SYM class fct then timecode: line {names[:12]}")
    n = no_nulls(names)
    # all writes land during the first Null: H, then M, then the queue
    assert n[:4] == ["ESC", 0x15, "FCT", 0x5A], n
