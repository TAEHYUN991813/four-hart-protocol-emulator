# pe_pblock 단독에서 TX flush(CMD bit 0) 뒤 비운 항목의 비트가 나가지 않는지 보는 시험(BMC 반례 재생과 직접 자극)
"""TX flush leaves no stale next bit (pe_pblock alone, tb_su.v):

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_flush

A CMD write with bit 0 flushes the TX FIFO and stops the line (docs/pblock.md CMD). Judged in every
test (property P_FL): after the flush acts (tflush) no bit starts (t_bit) until the next push is
taken.

- test_su_flush_replay: three BMC traces that end in a flush with an entry at the FIFO head
  (C and E: table mode with the lane pair, a raw entry, then CMD flush; P_FL: device mode, a TXD
  entry, CMD flush), replayed clock for clock: the hart port inputs and the pin inputs (pins_in, pins_pre, pins_fin forced on
  tb_su's synchronizer outputs) per BMC step from 1, after the reset.
- test_su_flush_master: clocked mode and table mode with the pair, the unit on and idle, a push
  (TXD; RAW then TXD) and the CMD flush in the next clocks: no bit starts, the pins keep their levels;
  and a flush inside a running frame: no bit after it until a new push, whose bits then go out.
"""
import cocotb
from cocotb.handle import Force, Release
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from test_su import CTRL, CMD, DIVI, TXD, Su, ctrl, L1, M_CLK, M_TBL
from test_su_fast import R_RAW, raw_write, setup, setup_tbl, push_bytes

# per BMC step from 1: (wr, rd, sel, wdata, clear, sl_v, sl_b, pins_in, pins_pre, pins_fin)
REPLAY = {
    "C": [(1, 0, 0, 160, 0, 0, 0, 0, 0, 0), (1, 1, 10, 1, 0, 0, 0, 1, 1, 0), (1, 0, 31, 9, 0, 0, 0, 11, 1, 5), (1, 1, 13, 8, 0, 0, 0, 3, 0, 0), (1, 0, 4, 1, 0, 0, 0, 0, 0, 1), (1, 1, 27, 37, 0, 0, 0, 0, 0, 1), (1, 1, 23, 5, 0, 1, 0, 1, 1, 0), (1, 1, 16, 64, 0, 0, 1, 0, 1, 1), (0, 0, 0, 32, 0, 0, 1, 9, 0, 1), (0, 0, 16, 0, 0, 0, 1, 12, 0, 1), (1, 0, 13, 162, 1, 0, 0, 3, 1, 1), (1, 0, 0, 1, 0, 0, 0, 0, 0, 1)],
    "E": [(1, 0, 12, 220, 0, 0, 0, 0, 1, 1), (1, 0, 0, 172, 0, 0, 0, 0, 0, 1), (1, 0, 13, 56, 0, 0, 1, 6, 0, 0), (1, 1, 8, 1, 0, 0, 0, 6, 0, 0), (1, 0, 31, 195, 0, 0, 0, 3, 1, 1), (1, 0, 10, 1, 0, 0, 0, 6, 1, 0), (1, 0, 27, 134, 0, 0, 1, 14, 1, 1), (1, 1, 23, 129, 0, 0, 0, 0, 0, 1), (0, 0, 19, 16, 0, 0, 0, 6, 0, 1), (0, 0, 12, 98, 0, 0, 0, 1, 0, 0), (0, 0, 17, 96, 0, 0, 0, 2, 1, 0), (1, 0, 12, 1, 0, 0, 0, 6, 0, 1)],
    "P_FL": [(1, 0, 16, 130, 0, 0, 0, 0, 1, 0), (1, 0, 0, 192, 0, 0, 0, 1, 0, 0), (1, 0, 23, 9, 0, 0, 0, 6, 0, 1), (0, 1, 19, 1, 0, 0, 0, 7, 0, 0), (0, 0, 29, 9, 0, 0, 0, 5, 0, 1), (1, 0, 16, 9, 0, 0, 0, 0, 0, 0)],
}
PUSH_SEL = (TXD, TXD + 1, TXD + 2, R_RAW)   # TXD, TXO, RXW, RAW


class FlushWatch:
    """Per clock after the edge: the unit's tflush, t_bit and tpush. Counts bit starts between a
    flush and the next push taken (stale bits)."""

    def __init__(self, dut):
        self.dut, self.pend, self.stale, self.flushes = dut, False, [], 0
        cocotb.start_soon(self._run())

    async def _run(self):
        u = self.dut.dut
        n = 0
        while True:
            await RisingEdge(self.dut.clk)
            await ReadOnly()
            n += 1
            fl = int(u.tflush.value)
            if fl:
                self.pend, self.flushes = True, self.flushes + 1
            elif self.pend and int(u.t_bit.value):
                self.stale.append(n)
            if int(u.tpush.value) and not fl:   # a push in the flush clock is dropped with the FIFO
                self.pend = False


@cocotb.test(timeout_time=1, timeout_unit="ms")
async def test_su_flush_replay(dut):
    """BMC counterexamples C, E (master, table mode, pair) and P_FL (device mode) replayed: no bit
    starts after the flush before the next push."""
    su = Su(dut)
    await su.start()
    w = FlushWatch(dut)
    res = []
    for name, ins in REPLAY.items():
        dut.rst_n.value = 0
        for _ in range(3):
            await RisingEdge(dut.clk)
        dut.rst_n.value = 1
        for _ in range(2):
            await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        w.stale, w.flushes, w.pend = [], 0, False
        for wr, rd, sel, wd, cl, slv, slb, pin, pre, fin in ins:
            dut.wr.value, dut.rd.value, dut.sel.value, dut.wdata.value = wr, rd, sel, wd
            dut.clear.value, dut.sl_v.value, dut.sl_b.value = cl, slv, slb
            dut.pins_s.value, dut.pins_m.value, dut.pins_fs.value = Force(pin), Force(pre), Force(fin)
            await RisingEdge(dut.clk)
            await FallingEdge(dut.clk)
        dut.wr.value, dut.rd.value, dut.clear.value, dut.sl_v.value = 0, 0, 0, 0
        dut.pins_s.value, dut.pins_m.value, dut.pins_fs.value = Release(), Release(), Release()
        await RisingEdge(dut.clk)
        res.append((name, w.flushes, w.stale))
    dut._log.info(f"SU flush replay (counterexample, flushes, clocks of a bit start after a flush before a push): {res}")
    assert all(f >= 1 for _, f, _ in res), f"a replay did not flush: {res}"
    assert not any(s for _, _, s in res), f"a flushed entry's bit started: {res}"


@cocotb.test(timeout_time=1, timeout_unit="ms")
async def test_su_flush_master(dut):
    """The unit on and idle; a push (TXD, or RAW then TXD) and the CMD flush in the clocks right
    after it, so the frame cannot start before the flush (a write the clock before holds the start):
    clocked one lane and table mode with the pair, DIVI 1 and 3. Expected: no bit starts and the
    pins keep their levels. Then a flush inside a running clocked frame: no bit after it until a
    new push."""
    su = Su(dut)
    await su.start()
    w = FlushWatch(dut)
    res = []
    for dv in (1, 3):
        for kind in ("clk_txd", "tbl_raw", "tbl_txd"):
            if kind == "clk_txd":
                await setup(su, en=1, lanes=L1)
            else:
                await setup_tbl(su, sym=0)
            await su.w(DIVI, dv)
            await su.wait_clocks(4)
            su.record(True)
            await FallingEdge(dut.clk)
            if kind == "tbl_raw":
                await raw_write(dut, R_RAW, 0x03)
            await raw_write(dut, TXD, 0xA5)
            await raw_write(dut, CMD, 1)
            w.stale, w.flushes = [], 0
            await su.wait_clocks(40 * dv)
            su.record(False)
            moved = len({(out & 3) for _, _, _, out in su.trace})
            res.append((kind, dv, w.flushes, w.stale[:3], moved))
    # a flush inside a running frame
    await setup(su, en=1, lanes=L1)
    await su.w(DIVI, 3)
    await push_bytes(su, [0x0F, 0xF0])
    await su.wait_clocks(10)
    w.stale, w.flushes = [], 0
    await su.w(CMD, 1)
    await su.wait_clocks(60)
    mid = list(w.stale)
    res.append(("in frame", 3, w.flushes, mid, None))
    dut._log.info(f"SU flush master (case, DIVI, flushes, bit starts after the flush before a push, lane values seen): {res}")
    assert all(r[2] == 1 for r in res), f"a case did not flush: {res}"
    assert not any(r[3] for r in res), f"a flushed entry's bit started: {res}"
    assert all(r[4] == 1 for r in res[:-1]), f"the pins moved after the flush: {res}"


class BitWatch:
    """Per clock after the edge: t_bit and pin_out lane 0; bits() = lane 0 after each bit start."""

    def __init__(self, dut):
        self.dut, self.on, self.s = dut, False, []
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await RisingEdge(self.dut.clk)
            await ReadOnly()
            if self.on:
                self.s.append((int(self.dut.dut.t_bit.value), int(self.dut.pin_out.value) & 1))

    def bits(self):
        return [self.s[i][1] for i in range(1, len(self.s)) if self.s[i - 1][0]]


@cocotb.test(timeout_time=1, timeout_unit="ms")
async def test_su_flush_cases(dut):
    """Clocked mode, one lane, LSB first, DIVI 1 and 3, the unit on and idle; the flush CMD write
    in the clock after the pushes (so no frame starts before it). Cases: FIFO empty; one TXD; two
    TXD (full); RAW then TXD; a TXD push in the clock the flush acts (tflush: dropped with the FIFO,
    docs/pblock.md CMD). Expected: no bit starts after the flush. Then a new byte is pushed (resume):
    the bits that go out are exactly that byte's (LSB first), none of a flushed entry."""
    su = Su(dut)
    await su.start()
    w = FlushWatch(dut)
    bw = BitWatch(dut)
    res = []
    new = 0x5A
    for dv in (1, 3):
        for case in ("empty", "one", "full", "raw_data", "push_in_flush"):
            await setup(su, en=1, lanes=L1)
            await su.w(DIVI, dv)
            await su.wait_clocks(4)
            await FallingEdge(dut.clk)
            if case == "one":
                await raw_write(dut, TXD, 0xFF)
            elif case == "full":
                await raw_write(dut, TXD, 0xFF)
                await raw_write(dut, TXD, 0xF0)
            elif case == "raw_data":
                await raw_write(dut, R_RAW, 0x01)
                await raw_write(dut, TXD, 0xFF)
            w.stale, w.flushes = [], 0
            bw.s, bw.on = [], True
            await raw_write(dut, CMD, 1)
            if case == "push_in_flush":
                await raw_write(dut, TXD, 0xFF)     # lands in the tflush clock
            await su.wait_clocks(40 * dv)
            stale = list(w.stale)
            await push_bytes(su, [new])
            await su.wait_clocks(30 * dv)
            bw.on = False
            got = bw.bits()
            want = [new >> k & 1 for k in range(8)]
            res.append((case, dv, w.flushes, stale[:3], got == want or got))
    dut._log.info(f"SU flush cases (case, DIVI, flushes, bit starts after the flush before a push, resume bits = the new byte): {res}")
    assert all(r[2] == 1 for r in res), f"a case did not flush: {res}"
    assert not any(r[3] for r in res), f"a flushed entry's bit started: {res}"
    assert all(r[4] is True for r in res), f"the bits after the flush are not exactly the new byte: {res}"
