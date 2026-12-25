# TM1638 을 구동하는 칩 펌웨어(tm1638.pe)를 Titan Micro 데이터시트 V1.3 에서 쓴 장치 모형으로 판정하는 cocotb 시험(블라인드 3 과제 tm1638)
# SPDX-License-Identifier: Apache-2.0
"""Tests for the third blind round's pick `tm1638`: firmware/tm1638.pe makes the chip the
microcontroller of a TM1638 (it drives STB and CLK, writes DIO and reads the key bytes).
Run from a private run directory with COCOTB_TEST_MODULES=test_tm1638; TM1638_FW selects
another firmware file (planted-bug controls).

The TM1638 is modelled here from its data sheet (test/tm1638_model.py), not from any
firmware: it reads DIO at the rising edges of CLK while STB is low, decodes the
instructions, keeps the 16 display bytes, and after a read command pulls DIO low (or
releases it) after each falling edge of CLK for the key bytes. Every transfer is then
judged on the recorded edges by tm1638_model.check_host (XII timing, Twait, the chip not
driving DIO while the key bytes are clocked out) and the register state by
tm1638_model.Tm1638 (V, 5.1 to 5.3, VI, VIII, X: no rule broken).

Pins: P0 STB, P1 CLK, P2 DIO (the TM1638 output is open drain; the bench's pull-up makes
a released line high).

Host interface of firmware/tm1638.pe, through the host FIFO (each answer first byte A0h
for done, E1h for a request outside the data sheet, sent without any transfer):
- [0x57, addr, n, b0..b(n-1)] -> [0xA0]: data command 40h (write, auto increment), then
  address command C0h|addr with the n bytes in the same STB period (X (1)); E1h when
  addr + n > 16 or n = 0 (5.2: addresses from 10H are ignored).
- [0x46, addr, b] -> [0xA0]: data command 44h (fixed address), then C0h|addr with b
  (X (2)); E1h when addr > 15.
- [0x44, c] -> [0xA0]: display control 80h|c, c = B3 display on and B2..B0 pulse width
  (5.3); E1h when c > 0Fh.
- [0x4B] -> [0xA0, BYTE1, BYTE2, BYTE3, BYTE4]: data command 42h and the four key bytes
  in the same STB period (X (3)), as Figure (4) gives them.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import load  # noqa: E402
from test import Bench  # noqa: E402
from tm1638_model import CLK, DIO, STB, ModelError, Tm1638, check_host, decode, key_bytes  # noqa: E402

FW = os.environ.get("TM1638_FW", os.path.join(HERE, "..", "firmware", "tm1638.pe"))
OK, E_ARG = 0xA0, 0xE1
DIGITS = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F]   # VII: 0 is 3Fh


def text(path):
    with open(path, encoding="utf8") as f:
        return f.read()


class Device:
    """The TM1638 on the three lines. tplz: delay from a falling edge of CLK to its DIO
    output (XII: tPLZ <= 300 ns, tPZL <= 100 ns; one value for both here)."""

    def __init__(self, b, dut, tplz=200):
        self.b, self.dut, self.tplz = b, dut, tplz
        self.state = Tm1638()
        self.pressed = set()
        self.transfers = []          # (written bytes, key bytes read)
        self.edges, self.oe = [], []
        self.start = {p: b.level(p) for p in (STB, CLK, DIO)}
        for p in (STB, CLK, DIO):
            cocotb.start_soon(self._watch(p))
        cocotb.start_soon(self._watch_oe())
        cocotb.start_soon(self.run())

    async def _watch(self, pin):
        line = self.b.line(pin)
        while True:
            await Edge(line)
            self.edges.append((get_sim_time("ns"), pin, int(line.value)))

    async def _watch_oe(self):
        sig = self.dut.uio_oe
        while True:
            await Edge(sig)
            v = sig.value
            if v.is_resolvable:
                self.oe.append((get_sim_time("ns"), (int(v) >> DIO) & 1))

    async def _out(self, bit):
        await Timer(self.tplz, unit="ns")
        self.b.drive(DIO, 0 if bit == 0 else None)

    async def run(self):
        b = self.b
        while True:
            if b.level(STB):
                await FallingEdge(b.line(STB))
            written, n_read, byte, i, keys, reading = [], 0, 0, 0, [], False
            while True:
                await First(FallingEdge(b.line(CLK)), RisingEdge(b.line(STB)))
                if b.level(STB):
                    break
                if reading and n_read < 4:
                    cocotb.start_soon(self._out((keys[n_read] >> i) & 1))
                await First(RisingEdge(b.line(CLK)), RisingEdge(b.line(STB)))
                if b.level(STB):
                    break
                if not reading:
                    byte |= b.level(DIO) << i
                i += 1
                if i < 8:
                    continue
                if reading:
                    n_read += 1
                else:
                    written.append(byte)
                    if len(written) == 1 and byte & 0xC3 == 0x42:
                        reading, keys = True, key_bytes(self.pressed)
                byte, i = 0, 0
            b.drive(DIO, None)
            self.state.transfer(written, n_read)
            self.transfers.append((written, n_read))

    def judge(self):
        """All transfers so far: the timing of the chip and the rules of the data sheet."""
        trs, e, st = decode(self.edges, self.start)
        assert len(trs) == len(self.transfers), (trs, self.transfers)
        read_after = [1 if t.values and t.values[0] & 0xC3 == 0x42 else None for t in trs]
        check_host(trs, e, st, read_after=read_after, oe_edges=self.oe)
        assert self.state.violations == [], self.state.violations
        return trs


async def start(dut, **dev):
    b = Bench(dut)
    await b.start()
    d = Device(b, dut, **dev)
    await load(b, text(FW), 1)
    return b, d


async def ask(b, cmd, n, ms=10):
    await b.send(cmd)
    return await b.recv(n, timeout_ms=ms)


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_tm1638_model(dut):
    """The model alone against its source (key byte layout, instruction decoding, each
    XII timing rule broken once on a synthetic waveform); no firmware involved."""
    from tm1638_model import selftest
    dut._log.info(selftest())


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_tm1638_display(dut):
    """VI note and X (1): clear the 16 display bytes, write 0..7 to the eight grids
    (common cathode, VII), turn the display on at 14/16 (8Fh); the device holds exactly
    those bytes, every instruction and every timing rule is kept, and the 16-byte write
    is one STB period."""
    b, d = await start(dut)
    assert await ask(b, [0x57, 0, 16] + [0] * 16, 1) == [OK]
    assert d.state.display == [0] * 16, d.state.display
    for g in range(8):
        assert await ask(b, [0x57, 2 * g, 1, DIGITS[g]], 1) == [OK]
    assert await ask(b, [0x44, 0x0F], 1) == [OK]
    assert d.state.display[0::2] == DIGITS[:8] and d.state.display[1::2] == [0] * 8, d.state.display
    assert d.state.on and d.state.pulse == 7
    trs = d.judge()
    assert [0xC0] + [0] * 16 in [t.values for t in trs], [t.values for t in trs]
    clk = [r for t in trs for bt in t.bytes for r in bt.rises]
    per = min(b2 - b1 for b1, b2 in zip(clk, clk[1:]) if b2 - b1 < 50_000)
    dut._log.info(f"tm1638 display: {len(trs)} transfers, shortest CLK period {per} ns")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_tm1638_fixed_and_control(dut):
    """5.1 B2 and X (2): fixed address writes to 0FH and 00H; 5.3 the pulse widths 1/16
    (88h) and display off (80h|7); arguments outside the data sheet (address 10H, 15 + 2
    bytes, n = 0, control 10h) are E1h with no transfer at all."""
    b, d = await start(dut)
    assert await ask(b, [0x46, 0x0F, 0x80], 1) == [OK]
    assert await ask(b, [0x46, 0x00, 0x3F], 1) == [OK]
    assert d.state.display[15] == 0x80 and d.state.display[0] == 0x3F and d.state.fixed
    assert await ask(b, [0x44, 0x08], 1) == [OK]
    assert d.state.on and d.state.pulse == 0
    assert await ask(b, [0x44, 0x07], 1) == [OK]
    assert not d.state.on and d.state.pulse == 7
    n0 = len(d.transfers)
    for bad in ([0x46, 0x10, 1], [0x57, 15, 2, 1, 2], [0x57, 3, 0], [0x44, 0x10]):
        assert await ask(b, bad, 1) == [E_ARG], bad
    assert len(d.transfers) == n0, d.transfers[n0:]
    d.judge()


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_tm1638_keys(dut):
    """VIII Figure (4): no key, then K1 on KS1 (BYTE1 B2), K3 on KS2 (BYTE1 B4), K2 on KS5
    (BYTE3 B1), then the note's combination K1 and K2 on KS8 (BYTE4 B5 and B6); the
    four bytes read in one STB period with Twait >= 2 us after the command and DIO
    released by the chip while they are clocked out."""
    b, d = await start(dut)
    rows = []
    for keys in (set(), {(1, 1)}, {(3, 2)}, {(2, 5)}, {(1, 8), (2, 8)}, {(1, 1), (3, 2), (2, 5), (3, 7)}):
        d.pressed = keys
        got = await ask(b, [0x4B], 5)
        rows.append((sorted(keys), got))
        assert got == [OK] + key_bytes(keys), rows[-1]
    trs = d.judge()
    reads = [t for t in trs if t.values and t.values[0] == 0x42]
    assert len(reads) == 6 and all(len(t.bytes) == 5 for t in reads), reads
    tw = min(t.bytes[1].falls[0] - t.bytes[0].rises[-1] for t in reads)
    dut._log.info(f"tm1638 keys: {rows}; shortest Twait {tw} ns")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_tm1638_slow_dio(dut):
    """XII Switching Characteristics: the device's DIO output at its slowest, 300 ns after
    each falling edge of CLK (tPLZ maximum), every key bit alternating; the bytes are
    still read right, so the chip reads DIO at the rising edge and not sooner."""
    b, d = await start(dut, tplz=300)
    for keys in ({(3, 1), (1, 1), (2, 2), (3, 3), (1, 3), (2, 4), (3, 5), (1, 5), (2, 6), (3, 7), (1, 7), (2, 8)},
                 {(2, 1), (3, 2), (1, 2), (2, 3), (3, 4), (1, 4), (2, 5), (3, 6), (1, 6), (2, 7), (3, 8), (1, 8)}):
        d.pressed = keys
        assert await ask(b, [0x4B], 5) == [OK] + key_bytes(keys), key_bytes(keys)
    d.judge()


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_tm1638_stb_idle(dut):
    """IV: when STB is high, CLK is ignored and the bus is idle: after the requests above
    STB, CLK and DIO are high, and no CLK edge happens while STB is high (a firmware that
    clocks with STB high would send nothing the device sees)."""
    b, d = await start(dut)
    assert await ask(b, [0x57, 4, 2, 0x5B, 0x4F], 1) == [OK]
    d.pressed = {(1, 4)}
    assert await ask(b, [0x4B], 5) == [OK] + key_bytes({(1, 4)})
    await Timer(20, unit="us")
    assert (b.level(STB), b.level(CLK), b.level(DIO)) == (1, 1, 1)
    trs = d.judge()
    for t, pin, _ in d.edges:
        if pin == CLK and not any(tr.t0 < t < tr.t1 for tr in trs):
            raise ModelError(f"IV: CLK edge at {t / 1000:.3f} us while STB was high")
