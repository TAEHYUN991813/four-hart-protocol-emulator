# 칩에 통합한 hart 별 분수 tick 생성기(tfn/tfk/tfm/twait.f)를 핀에서 재어 닫힌 식과 대조하고, 0xF 해독과 late, soft reset, 정지를 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The fractional tick generator of each hart in the chip (int6, docs/tickgen.md).

Every expectation comes from the definition in docs/tickgen.md, not from the RTL: tick i
of a generator started with N, k, M ends at edge i N + floor(i k / M) after the start, and a
hart that waits in twait.f ends the wait 1 or 2 clocks after the tick's edge (the pending
flag is a register and the hart owns every second clock). A pin written right after the
twait.f therefore changes at a fixed delay after the tick, plus 0 or 1 clock: for one start,
the offsets (pin edge minus closed form) take at most two neighbouring values, and M
consecutive ticks span M N + k clocks to within one clock.

- test_tick_square_waves: hart 0 toggles P1 on every tick at 921,600 bit/s (54 + 73/288) and
  hart 3 (core 1) toggles P2 at the I2S 48 kHz x 64 BCLK half period (8 + 53/384), at the
  same time; more than M ticks each.
- test_tick_uart_921600: the UART transmitter of docs/tickgen.md on P0 (tfn restarts the
  grid for every frame): three bytes, every edge on the frame's grid, the bytes decode.
- test_tick_decode: the words of the generator's group (tfn, tfk, tfm with every register
  pair, reserved words) and the free words 1111 0xxx 1100 1xxx leave r0 to r7 and the delay
  line registers alone; dlyw, dlyr and dlyr.cal still work (before int6 the free words and
  tfm, twait.f were decoded as dlyw and tfn, tfk as dlyr).
- test_tick_decode_all: all 2,048 opcode 0xF words with bit 11 clear run once; the operation
  the RTL decoder gives each one (read from its control signals) is the one of the allocation
  table in tools/tickgen_model.py (int7_expect: pbread and pbwrite built in int7). Hart 1 owns the
  shift unit in that run, so hart 0's pbread/pbwrite reach nothing and never stall; a second run with
  hart 0 as the owner executes every SU word that cannot stall there (the .nb forms, and the
  blocking forms of registers other than TXD, TXO, RXW, RAW writes, RXD and SYNC) and reads pbread/pbwrite from
  the SU port itself.
- test_tick_late_reset_stop: ticks not taken set the hart's late flag (STATUS byte 3); a soft
  reset clears it and stops the generator; a halted hart's generator and one whose run bit
  is clear do not count.
"""
import os

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench, CLK_PS, assemble
from test_core1 import load1, run as run_cores
import tickgen_model as tm  # noqa: E402 (tools/ is on the path through test)

GL = os.environ.get("GATES") == "yes"


def closed_form(n, k, m, i):
    """Edge of tick i after the start edge (docs/tickgen.md, Definition)."""
    return i * n + ((i * k) // m if 0 < k < m else 0)


async def edges_of(dut, line, store):
    while True:
        await Edge(line)
        store.append(round(get_sim_time("ps")) // CLK_PS)


def config(n, k, m):
    """ldi/tfk/tfm lines that set k and M (r2, r3), and the N bytes for a later tfn r2, r3."""
    return (f"        ldi r2, {k >> 8}\n        ldi r3, {k & 0xFF}\n        tfk r2, r3\n"
            f"        ldi r2, {m >> 8}\n        ldi r3, {m & 0xFF}\n        tfm r2, r3\n"
            f"        ldi r2, {n >> 8}\n        ldi r3, {n & 0xFF}\n")


def square(n, k, m, pin, periods):
    """Drive `pin` low (it idles high through the pull-up), then toggle it on every tick for
    2 x periods ticks, then halt."""
    return (config(n, k, m) + f"        low {pin}\n        ldi r1, {periods}\n        tfn r2, r3\n"
            f"sq:     twait.f\n        high {pin}\n        twait.f\n        low {pin}\n"
            f"        djnz r1, sq\n        halt\n")


def check_grid(name, edges, n, k, m, log):
    """edges[j] is the pin edge after tick j + 1 of one start. Offsets from the closed form
    within two neighbouring values; M ticks span M N + k clocks to within one."""
    offs = [e - closed_form(n, k, m, j + 1) for j, e in enumerate(edges)]
    assert max(offs) - min(offs) <= 1, f"{name}: offsets {sorted(set(offs))}"
    spans = {edges[j + m] - edges[j] for j in range(len(edges) - m)}
    assert spans and spans <= {m * n + k - 1, m * n + k, m * n + k + 1}, (name, spans)
    gaps = sorted({b - a for a, b in zip(edges, edges[1:])})
    mean = (edges[-1] - edges[0]) / (len(edges) - 1)
    log(f"TICK {name}: {len(edges)} edges, offsets from the closed form {sorted(set(offs))}, "
        f"spans of {m} ticks {sorted(spans)} (M N + k = {m * n + k}), edge gaps {gaps}, "
        f"mean {mean:.4f} clocks (N + k/M = {n + k / m:.4f})")
    return offs, spans


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_tick_square_waves(dut):
    """Two generators at once, on two cores: 921,600 bit/s on hart 0 and the 48 kHz BCLK half
    period on hart 3; every edge on its own closed form."""
    b = Bench(dut)
    await b.start()
    w0, _ = assemble(square(54, 73, 288, 1, 160))
    w1, l1 = assemble("        halt\nhart3:\n" + square(8, 53, 384, 2, 200))
    e1, e2 = [], []
    t1 = cocotb.start_soon(edges_of(dut, b.line(1), e1))
    t2 = cocotb.start_soon(edges_of(dut, b.line(2), e2))
    await b.xfer([0x01, 0])
    await b.load(w0)
    await load1(b, w1, l1["hart3"])
    await run_cores(b, 1, 2)                 # hart 0 of core 0, hart 3 of core 1
    await ClockCycles(dut.clk, 160 * 2 * 55 + 400)
    t1.kill()
    t2.kill()
    # the first edge of each is the low before the start
    assert len(e1) == 321 and len(e2) == 401, (len(e1), len(e2))
    e1, e2 = e1[1:], e2[1:]
    check_grid("921600 bit/s, hart 0, P1", e1, 54, 73, 288, dut._log.info)
    check_grid("I2S 48 kHz BCLK half, hart 3, P2", e2, 8, 53, 384, dut._log.info)
    st = await b.status()
    assert st[0] & 0x40, f"hart 0 did not halt: {st}"


# The firmware sketch of docs/tickgen.md, with the generator stopped while the hart waits for
# the next byte (tfn with N = 0): left running, its ticks pile up during rxb and set the late
# flag (a tick lost). The next tfn restarts the grid, so the stop bit still lasts one period.
UART_TX = config(54, 73, 288) + """
        ldi r4, 0
        high 0
tx:     rxb r0
        tfn r2, r3          ; start the grid
        twait.f             ; the start bit begins on a tick
        low 0
        ldi r1, 8
bit:    twait.f
        shout.lsb r0, 0
        djnz r1, bit
        twait.f
        high 0              ; stop bit
        tfn r4, r4          ; stop the generator until the next byte
        jmp tx
"""


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_tick_uart_921600(dut):
    """UART 8N1 at 921,600 bit/s (54 + 73/288 clocks per bit) on P0, the firmware sketch of
    docs/tickgen.md: per frame every edge is on the grid of its tfn, and the bytes decode
    when sampled in the middle of the ideal bits."""
    n, k, m = 54, 73, 288
    b = Bench(dut)
    await b.start()
    edges, levels = [], []

    async def rec():
        while True:
            await Edge(b.line(0))
            edges.append(round(get_sim_time("ps")) // CLK_PS)
            levels.append(b.level(0))

    t = cocotb.start_soon(rec())
    await b.run_program(text=UART_TX)
    data = [0x55, 0xA3, 0x0F]
    await ClockCycles(dut.clk, 50)
    edges.clear()
    levels.clear()
    for byte in data:
        await b.xfer([0x20, byte])
        await ClockCycles(dut.clk, 12 * 55)
    t.kill()
    # frames: a falling edge starts one; the next starts at the first falling edge more than
    # 9.5 bit periods after it (the stop bit lasts until the next start)
    frames, start = [], None
    for e, lv in zip(edges, levels):
        if start is None or (lv == 0 and e - start > 9.5 * (n + k / m)):
            start = e
            frames.append([])
        frames[-1].append((e, lv))
    assert len(frames) == len(data), f"{len(frames)} frames: {edges}"
    got = []
    for f, byte in zip(frames, data):
        start = f[0][0]
        bits = [(byte >> i) & 1 for i in range(8)]
        want = [0] + bits + [1]                     # level from tick 1 (start) to tick 10 (stop)
        ticks = [1] + [j for j in range(2, 11) if want[j - 1] != want[j - 2]]
        assert len(ticks) == len(f), (hex(byte), ticks, f)
        offs = [e - closed_form(n, k, m, j) for (e, _), j in zip(f, ticks)]
        assert max(offs) - min(offs) <= 1, (hex(byte), offs)

        def level(t):
            lv = 1
            for e, l in f:
                if e > t:
                    break
                lv = l
            return lv
        v = sum(level(start + (i + 1.5) * (n + k / m)) << i for i in range(8))
        got.append(v)
        dut._log.info(f"TICK UART {byte:#04x}: edges at ticks {ticks}, offsets {sorted(set(offs))}")
    assert got == data, [hex(x) for x in got]


# Registers r0..r7 = 11h..88h, delay line register 2 = 0Ah (enable 0), then the words under
# test (patched in at the nops), then r0..r7 and all eight delay registers to the host.
DECODE = """
        ldi r0, 0x0A
        dlyw 2, r0
        ldi r0, 0x11
        ldi r1, 0x22
        ldi r2, 0x33
        ldi r3, 0x44
        ldi r4, 0x55
        ldi r5, 0x66
        ldi r6, 0x77
        ldi r7, 0x88
""" + "        nop\n" * 32 + """
        txb r0
        txb r1
        txb r2
        txb r3
        txb r4
        txb r5
        txb r6
        txb r7
""" + "".join(f"        dlyr r0, {s}\n        txb r0\n" for s in range(8)) + """
        dlyr.cal r0
        txb r0
        halt
"""


async def run_words(b, words, harts=1):
    """Load words on core 0 and run them from word 0, as Bench.run_program does."""
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_tick_decode(dut):
    """Opcode 0xF words of the tick generator group and the free words change no register
    and no delay line register: 32 words per run, three runs."""
    words, _ = assemble(DECODE)
    first = words.index(0x0000, 10)
    tests = [
        # tfn, tfk, tfm on several register pairs (before int6: dlyr into ra, dlyw ra)
        [0xF028 | (ra << 8) | rb for ra in range(8) for rb in (0, 3, 7, 5)][:32],
        [0xF068 | (ra << 8) | rb for ra in range(8) for rb in (1, 6, 2, 4)][:16]
        + [0xF0A8 | (ra << 8) | rb for ra in range(8) for rb in (0, 7)],
        # reserved words of the group, the free words 1111 0xxx 1100 1xxx, and twait.f.nb
        [0xF0EA, 0xF0EB, 0xF0EF, 0xF1E8, 0xF3E9, 0xF7EF, 0xF5EC, 0xF2ED]
        + [0xF0C8 | (s << 8) | c for s in range(8) for c in (0, 2, 7)][:23] + [0xF0E9],
    ]
    rf = [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88]
    b = Bench(dut)
    await b.start()
    for i, ws in enumerate(tests):
        assert len(ws) == 32, (i, len(ws))
        prog = list(words)
        prog[first:first + len(ws)] = ws
        await run_words(b, prog)
        got = await b.recv(17, timeout_ms=10)
        dut._log.info(f"TICK decode run {i}: {len(ws)} words, regs {[hex(x) for x in got[:8]]}, "
                      f"delay registers {[hex(x) for x in got[8:16]]}")
        assert got[:8] == rf, f"run {i}: registers {[hex(x) for x in got[:8]]}"
        assert got[8:16] == [0, 0, 0x0A, 0, 0, 0, 0, 0], f"run {i}: delay registers {got[8:16]}"


def rtl_op(u, port=False):
    """The operation the core's decoder gives the word hart 0 executes now, read from its
    control signals (tick generator write and its select, take, delay register write, memory
    access, shift unit decode, register write), not from the word; two at once are joined
    with '+'. port: pbread/pbwrite are read from the shift unit's port (su_rd, su_wr), which only the
    owner hart drives."""
    ops = []
    if int(u.tf_wr_c.value):
        ops.append(("tfn", "tfk", "tfm", "tf?")[int(u.g_tg.u_tg0.wsel.value)])
    if int(u.tf_take_c.value):
        ops.append("twait.f.nb" if int(u.ins.value) & 1 else "twait.f")
    if int(u.dly_we_c.value):
        ops.append("dlyw")
    if int(u.is_mem.value):
        ops.append("stx" if int(u.dm_we_c.value) else "ldx")
    su_port = int(u.su_wr.value) or int(u.su_rd.value)
    if port:
        if int(u.su_wr.value):
            ops.append("pbwrite")
        if int(u.su_rd.value):
            ops.append("pbread")
    else:
        if int(u.su_op.value):
            ops.append("pbwrite" if int(u.ins.value) & 0x80 else "pbread")
        if su_port:
            ops.append("su port driven by a hart that does not own the unit")
    if not ops and int(u.rf_we.value):
        ops.append("dlyr")
    return "+".join(ops) or "nop"


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
async def test_tick_decode_all(dut):
    """Every opcode 0xF word with bit 11 clear (2,048 words: all but ljmp and lcall) runs once on
    hart 0, and the operation the RTL decoder gives it equals the row of the allocation table
    (tools/tickgen_model.py ALLOC_0XF, int7_expect). Each word is followed by ldi rd, 0, so the
    registers stay 0: tfn starts no generator, twait.f never waits, and a load or dlyr result
    is cleared before the next word. Hart 1 owns the shift unit in this run (SU_OWN 0x46), so
    hart 0's pbread/pbwrite never stall; then hart 0 owns it and runs every SU word that cannot stall,
    read from the SU port."""
    ldi = [assemble(f"        ldi r{d}, 0\n")[0][0] for d in range(8)]
    halt = assemble("        halt\n")[0][0]
    u = dut.user_project.u_core
    seen = {}
    port = [False]

    async def watch():
        while True:
            await FallingEdge(dut.clk)
            if int(u.exec.value) and not int(u.slot.value):
                ins = int(u.ins.value)
                if ins >> 11 == 0x1E:
                    seen.setdefault(ins, []).append(rtl_op(u, port[0]))

    async def run_all(todo):
        for part in range(0, len(todo), 250):    # 501 words: the PC steps within a 512-word segment
            ws = todo[part:part + 250]
            prog = [x for word in ws for x in (word, ldi[(word >> 8) & 7])] + [halt]
            await run_words(b, prog)
            await ClockCycles(dut.clk, 2 * len(prog) + 100)
            st = await b.status()
            assert st[0] & 0x40, (f"words {ws[0]:#06x}..: hart 0 not halted, STATUS {st}, pc0 "
                                  f"{int(u.pc0.value)}, {len(seen)} words seen, last {max(seen, default=0):#06x}")

    def compare(what):
        bad = [(hex(x), ops, tm.int7_expect(x & 0xFFF)) for x, ops in seen.items()
               if ops != [tm.int7_expect(x & 0xFFF)]]
        count = {}
        for ops in seen.values():
            count[ops[0]] = count.get(ops[0], 0) + 1
        dut._log.info(f"TICK decode all ({what}): {len(seen)} words, RTL operations "
                      f"{dict(sorted(count.items()))}, {len(bad)} differ from the table")
        assert not bad, bad[:8]

    b = Bench(dut)
    await b.start()
    w = cocotb.start_soon(watch())
    await b.xfer([0x46, 1])                   # hart 1 owns the shift unit
    todo = list(range(0xF000, 0xF800))
    await run_all(todo)
    assert sorted(seen) == todo, f"{len(seen)} words seen"
    compare("hart 1 owns the shift unit, decode")
    # hart 0 owns it: the SU words that cannot stall (no push register: TXD, TXO, RXW, RAW;
    # no RXD, no SYNC unless .nb), whose operation is read from the SU port
    seen.clear()
    port[0] = True
    await b.xfer([0x01, 4])                   # soft reset: the SU starts empty
    await b.xfer([0x46, 0])
    # sel 31 (RAW, int9_line G4) is a push register too: a blocking pbwrite RAW stalls on a full TX
    # FIFO, and with the unit off nothing drains it (hart 0 then never halts)
    su_words = [x for x in todo if x & 0x10 and
                (x & 0x40 or ((x >> 1) & 0x10 | x & 0xF) not in (16, 17, 18, 19, 22)) and
                not (x & 0x80 and not x & 0x40 and ((x >> 1) & 0x10 | x & 0xF) == 31)]
    await run_all(su_words)
    w.kill()
    assert sorted(seen) == su_words, f"{len(seen)} of {len(su_words)} words seen"
    compare("hart 0 owns the shift unit, SU port")


LATE = """
        ldi r2, 0
        ldi r3, 10
        tfn r2, r3          ; a tick every 10 clocks, none taken
        ldi r1, 60
w:      djnz r1, w
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_tick_late_reset_stop(dut):
    """Untaken ticks set the hart's late flag (STATUS byte 3 bit 3); a soft reset clears it
    and stops the generator. A halted hart's generator does not count, nor one whose run bit
    is clear."""
    b = Bench(dut)
    await b.start()
    tg = dut.user_project.u_core.g_tg.u_tg0
    await b.run_program(text=LATE)
    await ClockCycles(dut.clk, 400)
    st = await b.status()
    assert st[0] & 0x40 and st[3] & 0x08, f"halted and late expected: STATUS {st}"
    cnt = int(tg.cnt.value)
    await ClockCycles(dut.clk, 37)
    assert int(tg.cnt.value) == cnt and int(tg.n.value) == 10, "a halted hart's generator counted"
    b.late_seen = 0                           # late on purpose above
    await b.xfer([0x01, 4])                   # soft reset
    st = await b.status()
    assert not st[3] & 0x88 and int(tg.n.value) == 0, f"after soft reset: STATUS {st}, N {int(tg.n.value)}"
    # run bit clear: the generator keeps its count
    await b.run_program(text=LATE.replace("halt", "jmp w"))
    await ClockCycles(dut.clk, 20)
    await b.xfer([0x01, 0])
    cnt = int(tg.cnt.value)
    await ClockCycles(dut.clk, 41)
    assert int(tg.cnt.value) == cnt, "the generator counted with the run bit clear"
    b.late_seen = 0
    await b.xfer([0x01, 4])
    dut._log.info("TICK late flag set by untaken ticks, cleared by soft reset; frozen while halted "
                  "and while the run bit is clear")
