# 칩에 넣은 shift 장치(SU)를 펌웨어 pbread/pbwrite 로 움직여 칩 핀에서 SPI master, Quad SPI flash 읽기, WS2812, UART 송수신을 기존 상대 모델로 판정하고, 소유 hart, .nb, soft reset, MBIST 중 동작을 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The shift unit (src/pe_pblock.v, docs/pblock.md) in the chip (int7): core 0 has one, used by the
hart that the host names with SU_OWN (0x46, bit 0: 0 hart 0, 1 hart 1).

The firmware runs on the harts and reaches the unit with pbread/pbwrite only; the pins are the
chip's (uio, through the pad registers of core 0). The other side of every protocol is a
model already in test/ written from its definition: SpiSlave and QspiFlash of test_su.py,
Ws2812Line of test_ws2812.py, LineMonitor, frame_levels and drive_levels of test_uart.py.
Every test also watches the pads at every rising edge: no pad changes its output and its
enable bit at one edge, except (enable 0, output 1) -> (1, 0) (docs/dual_role.md, Pad
timing), and no line has two edges at one time. One case of two edges at one time is the
bench's and not the chip's: the bus expression of test/tb.v has a static hazard when a pad
drops its enable with its output bit at 1 while the bench drives the same line high (the
line is high before and after; the int6 RTL shows the same with harts alone, see
docs/pblock.md). Such a pulse, at an edge where the pad changed its enable bit only and the
bench drives the pad's output level, is counted as a bench hazard and not as a failure.

- test_su_chip_spi_master: SPI modes 0 to 3 at SCK 12.5 MHz (DIVI 2) and 25 MHz (DIVI 1),
  every sample delay SMP 0 to 3: MOSI bytes at the slave, MISO bytes in data memory, SCK half
  periods, continuous SCK at 12.5 MHz with the firmware loop.
- test_su_chip_qspi_flash: W25Q 6Bh (one lane for instruction, address and 8 dummy clocks,
  then IO3..IO0) at SCK 12.5 MHz, 32 bytes with a four-instruction loop (pbread, st, addi, djnz):
  bytes right, no SCK pause in the data phase, no overrun.
- test_su_chip_ws2812: table mode, three LEDs from data memory: the bits decode with
  WS2812B-V5 widths, exactly 300/900 and 700/600 ns, no gap (no underrun with CTRL.frame).
- test_su_chip_uart: UART 8N1 at 921,600 bit/s (27 + 73/576 clocks a half bit): bytes sent as
  two five-bit entries each (start, d0..d3; d4..d7, stop), received with one RXW push after
  the hart sees the start bit; the partner's frames are back to back.
- test_su_chip_wired_and: the unit and a hart on the same pin (docs/dual_role.md): the unit
  driving low against the hart driving high is low, the unit driving high against the hart
  driving low is low, the unit alone high is high.
- test_su_chip_owner: the hart that is not the owner: pbread writes 0, .nb sets Z, neither
  stalls, the unit's registers do not change; with SU_OWN bit 0 = 1 the roles swap. .nb of the
  owner: a push into a full FIFO and a pop from an empty one are refused with Z = 1 and change
  nothing. The same on core 1's unit with harts 2 and 3 (SU_OWN bit 1), while core 0's unit
  keeps what its owner left in it.
- test_su_chip_reset_mbist: a soft reset in the middle of a burst clears the unit and releases
  its pins (enable at the pad two clocks after the reset clock, output bit one later), the
  owner stays; an SRAM self test with the harts stopped leaves the unit running (its clock
  pin keeps toggling) and its state as it was.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench, CLK_PS  # noqa: E402
from test_core1 import load0, load1, run as run_cores  # noqa: E402
from test_su import QspiFlash, SpiSlave, bits_to_bytes_msb  # noqa: E402
import test_ws2812 as ws  # noqa: E402
from test_uart import LineMonitor, drive_levels, frame_levels  # noqa: E402

GL = os.environ.get("GATES") == "yes"
SU_OWN = 0x46
DATA_W, DATA_R = 0x12, 0x13
# SU register bit fields (docs/pblock.md, Register map)
EN, M_CLK, M_TBL, M_EXT = 0x80, 0x00, 0x20, 0x40
L1, L2, L4 = 0x00, 0x08, 0x10
LSB, OD, FRAME = 0x04, 0x02, 0x01


class PadWatch:
    """The pad rule at every rising edge, and zero-width pulses on the lines."""

    def __init__(self, b):
        self.dut = b.dut
        self.bad, self.pulses, self.hazards = [], [], []
        self.moves = {"up": 0, "down": 0, "two_bits": 0, "one_bit": 0}
        self.last = [None] * 8
        self.prev = None    # (out, oe) of the pads after the last edge
        self.tasks = [cocotb.start_soon(self._pads())] + [cocotb.start_soon(self._line(b, p)) for p in range(8)]

    async def _pads(self):
        dut = self.dut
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
                            self.moves["two_bits"] += 1
                        else:
                            self.bad.append((get_sim_time("ns"), p, a, c))
                    elif (a, c) == ((0, 0), (0, 1)):
                        self.moves["up"] += 1
                    elif (a, c) == ((1, 1), (0, 1)):
                        self.moves["down"] += 1
                    else:
                        self.moves["one_bit"] += 1
            po, pe = o, e
            self.prev = (o, e)

    async def _line(self, b, p):
        while True:
            await Edge(b.line(p))
            t = get_sim_time("ps")
            if self.last[p] == t:
                self.pulses.append((t, p))
                d = self.dut
                o, e = int(d.uio_out.value) >> p & 1, int(d.uio_oe.value) >> p & 1
                xo, xe = int(d.ext_out.value) >> p & 1, int(d.ext_oe.value) >> p & 1
                if self.prev is not None:
                    po, pe = self.prev[0] >> p & 1, self.prev[1] >> p & 1
                    if po == o and pe != e and xe and xo == o:
                        self.pulses.pop()
                        self.hazards.append((t, p))
            self.last[p] = t

    def check(self, log, what):
        for t in self.tasks:
            t.cancel()
        log(f"SU CHIP pads ({what}): moves {self.moves}, violations {len(self.bad)}, zero-width pulses "
            f"{len(self.pulses)}, bench hazards (tb.v bus expression) {len(self.hazards)}")
        assert not self.bad, f"pad rule broken: {self.bad[:5]}"
        assert not self.pulses, f"zero-width pulses: {self.pulses[:5]}"


async def start_fw(b, text, data=(), owner=0, harts=1):
    """Stop, data memory bytes (data: (address, bytes) pairs, DATA_W), SU_OWN, then load and
    start (soft reset)."""
    await b.xfer([0x01, 0])
    for at, block in data:
        await b.xfer([DATA_W, at] + list(block))
    await b.xfer([SU_OWN, owner])
    return await b.run_program(text=text, harts=harts)


async def wait_halt(b, mask=0x40, timeout_us=400):
    t_end = get_sim_time("us") + timeout_us
    while True:
        st = await b.status()
        if st[0] & mask == mask:
            return st
        assert get_sim_time("us") < t_end, f"harts not halted: STATUS {st}"
        await ClockCycles(b.dut.clk, 200)


async def mem(b, addr, n):
    return (await b.xfer([DATA_R, addr] + [0] * n))[2:]


def clock_of(t_ps):
    return round(t_ps / CLK_PS)


async def edges(b, pin, store):
    while True:
        await Edge(b.line(pin))
        store.append((clock_of(get_sim_time("ps")), b.level(pin)))


def su_regs(dut, unit="u_pblock"):
    u = getattr(dut.user_project, unit)
    return {n: int(getattr(u, n).value) for n in ("ctrl", "pins", "pin2", "clkc", "divi", "tcnt", "rqc",
                                                   "act", "under", "over", "lost", "serr")}


# ------------------------------------------------------------------ SPI master
# Data memory: 0x00 CLKC, 0x01 DIVI, 0x02 SMP, 0x03 byte count n (2 or more); bytes to send at
# 0xA0, received bytes stored from 0xC0. MOSI P0, MISO P1, SCK P2 (driven by the SU), CS P3 (by
# the hart). Two pushes ahead, then per byte: push byte i + 2, pop byte i.
# Shared: test_four_protocols.spi_fw() reads this text, and the core 0 hart 0 image of
# fpga/zcu104_demo/four_harts (images.json, images_v2.json, stamped .ots) is built from it.
# A change here changes those images: add the word to the accepted list in test/four_image_diff.py.
SPI_FW = """
        ldi r0, 0x01
        pbwrite PINS, r0        ; MOSI P0, MISO P1
        ldi r0, 0x0A
        pbwrite PIN2, r0        ; SCK on P2, driven
        ld r0, 0
        pbwrite CLKC, r0
        ld r0, 1
        pbwrite DIVI, r0
        ld r0, 2
        pbwrite SMP, r0
        ldi r0, 0x00
        pbwrite LEN, r0
        ldi r0, 0x80
        pbwrite CTRL, r0        ; on, clocked, one lane, MSB first
        low 3               ; CS
        ldi r2, 0xA0
        ldi r4, 0xC0
        ld r5, 3
        addi r5, -2
        ld r1, [r2]
        addi r2, 1
        pbwrite TXD, r1
        ld r1, [r2]
        addi r2, 1
        pbwrite TXD, r1
loop:   ld r1, [r2]
        addi r2, 1
        pbwrite TXD, r1         ; waits for room
        pbread r1, RXD         ; waits for the byte
        st r1, [r4]
        addi r4, 1
        djnz r5, loop
        pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        pbread r1, RXD
        st r1, [r4]
        pbread r0, SYNC
        high 3
        halt
"""


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_spi_master(dut):
    """SPI master through the chip pins in modes 0 to 3 at 12.5 and 25 MHz: MOSI and MISO
    bytes right for a window of sample delays; SCK half periods of DIVI clocks and, at 12.5
    MHz, no pause between the bytes."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    MOSI, MISO, SCK, CS = 0, 1, 2, 3
    n = 8
    out = [(i * 73 + 21) & 0xFF for i in range(n)]
    windows = {}
    for divi in (2, 1):
        for mode in range(4):
            ok = []
            for smp in range(4):
                inn = [(i * 151 + 7 * mode + 3 * smp + divi) & 0xFF for i in range(n)]
                clkc = (mode >> 1) << 7 | (mode & 1) << 6 | 0x10
                # the bench holds SCK at CPOL while the SU does not drive it, and the unit is
                # released (soft reset) before the slave starts: enabling it makes no edge
                b.drive(SCK, mode >> 1)
                await b.xfer([0x01, 4])
                slave = SpiSlave(b, mode, SCK, MOSI, MISO, inn)
                slave.start()
                sck = []
                rec = cocotb.start_soon(edges(b, SCK, sck))
                await start_fw(b, SPI_FW, [(0x00, [clkc, divi, smp, n]), (0xA0, out)])
                await wait_halt(b)
                rec.cancel()
                slave.stop()
                got = await mem(b, 0xC0, n)
                mosi = bits_to_bytes_msb(slave.got)
                assert mosi == out, f"mode {mode} DIVI {divi} SMP {smp}: MOSI {mosi}"
                sck_edges = [t for t, _ in sck]
                halves = sorted({y - x for x, y in zip(sck_edges, sck_edges[1:])})
                assert len(sck_edges) == 16 * n, f"mode {mode} DIVI {divi}: {len(sck_edges)} SCK edges"
                assert sck[0][1] != (mode >> 1) and b.level(SCK) == mode >> 1, "SCK idle level"
                if divi == 2:
                    assert halves == [2], f"mode {mode} SMP {smp}: SCK half periods {halves} clocks"
                else:
                    assert halves[0] == 1, f"mode {mode} SMP {smp}: SCK half periods {halves} clocks"
                if got == inn:
                    ok.append(smp)
            windows[(divi, mode)] = ok
            dut._log.info(f"SU CHIP SPI mode {mode} SCK {50 / (2 * divi):.1f} MHz: MOSI right, MISO right "
                          f"for SMP {ok}, SCK half periods {halves} clocks")
    assert all(windows[(2, m)] for m in range(4)), f"12.5 MHz: {windows}"
    assert all(windows[(1, m)] for m in range(4)), f"25 MHz: {windows}"
    b.drive(SCK, None)
    pads.check(dut._log.info, "SPI master")


# ------------------------------------------------------------------ Quad SPI flash read
# Data memory: 0x00 SMP, 0x01..0x03 address (high first), 0x04 bytes n. IO0..IO3 = P0..P3, SCK
# P4, CS P5. 6Bh, the address and 8 dummy clocks on one lane (TXO), then four lanes and one
# RXW push of n words; the loop takes one byte every four instructions.
QSPI_FW = """
        ldi r0, 0x00
        pbwrite PINS, r0        ; lanes from P0, in from P0
        ldi r0, 0x0C
        pbwrite PIN2, r0        ; SCK on P4, driven
        ldi r0, 0x10
        pbwrite CLKC, r0        ; mode 0, data idle 1
        ldi r0, 2
        pbwrite DIVI, r0        ; SCK 12.5 MHz
        ld r0, 0
        pbwrite SMP, r0
        ldi r0, 0x00
        pbwrite LEN, r0
        ldi r0, 0x80
        pbwrite CTRL, r0        ; one lane
        low 5               ; CS
        ldi r0, 0x6B
        pbwrite TXO, r0
        ld r0, 1
        pbwrite TXO, r0
        ld r0, 2
        pbwrite TXO, r0
        ld r0, 3
        pbwrite TXO, r0
        ldi r0, 0xFF
        pbwrite TXO, r0         ; 8 dummy clocks
        ldi r0, 0x90
        pbwrite CTRL, r0        ; four lanes for the next push
        ld r3, 4
        mov r0, r3
        addi r0, -1
        pbwrite RXW, r0         ; n words, lanes released
        ldi r2, 0xA0
loop:   pbread r1, RXD
        st r1, [r2]
        addi r2, 1
        djnz r3, loop
        pbread r0, SYNC
        high 5
        pbread r0, FLAG
        st r0, 0x10
        halt
"""


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_qspi_flash(dut):
    """W25Q 6Bh read at SCK 12.5 MHz on four lanes, 32 bytes: right for a window of sample
    delays, every SCK period 4 clocks from the instruction to the last byte, no overrun."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    IO, SCK, CS = [0, 1, 2, 3], 4, 5
    b.drive(SCK, 0)                     # CPOL 0 while the SU does not drive SCK
    mem_f = [(i * 37 + 11) & 0xFF for i in range(256)]
    n, addr = 32, 0x000043
    ok = []
    for smp in range(4):
        flash = QspiFlash(b, SCK, CS, IO, mem_f)
        sck = []
        rec = cocotb.start_soon(edges(b, SCK, sck))
        await start_fw(b, QSPI_FW, [(0x00, [smp, addr >> 16, (addr >> 8) & 0xFF, addr & 0xFF, n])])
        await wait_halt(b)
        rec.cancel()
        flash.task.cancel()
        got = await mem(b, 0xA0, n)
        flags = (await mem(b, 0x10, 1))[0]
        rises = [t for t, lv in sck if lv == 1]
        periods = sorted({y - x for x, y in zip(rises, rises[1:])})
        assert flash.log == [(0x6B, addr)], flash.log
        assert len(rises) == 40 + 2 * n, f"SMP {smp}: {len(rises)} SCK periods"
        assert periods == [4], f"SMP {smp}: SCK periods {periods} clocks (a pause)"
        assert flags == 0, f"SMP {smp}: FLAG {flags:#04x}"
        right = got == mem_f[addr:addr + n]
        if right:
            ok.append(smp)
        dut._log.info(f"SU CHIP QSPI 6Bh SMP {smp}: {'right' if right else 'WRONG'}, SCK periods {periods} "
                      f"clocks, {rises[-1] - rises[40]} clocks for the {n} bytes after the dummy clocks, "
                      f"FLAG {flags:#04x}")
    assert ok, "no sample delay reads the flash"
    pads.check(dut._log.info, "QSPI")


# ------------------------------------------------------------------ WS2812
WS_FW = """
        ldi r0, 0x00
        pbwrite PINS, r0        ; DIN = P0
        ldi r0, 0x00
        pbwrite CLKC, r0        ; idle low
        ldi r0, 1
        pbwrite DIVI, r0        ; unit = one clock
        ldi r0, 15
        pbwrite W00, r0         ; 0: 300 ns high
        ldi r0, 45
        pbwrite W01, r0         ;    900 ns low
        ldi r0, 35
        pbwrite W10, r0         ; 1: 700 ns high
        ldi r0, 30
        pbwrite W11, r0         ;    600 ns low
        ldi r0, 0x11
        pbwrite LVL, r0         ; high, low for both bit values
        ldi r0, 0x00
        pbwrite LEN, r0
        ldi r0, 0xA1
        pbwrite CTRL, r0        ; on, table, MSB first, running out of words is an underrun
        ldi r2, 0xA0
        ld r3, 0
loop:   ld r1, [r2]
        addi r2, 1
        pbwrite TXO, r1
        djnz r3, loop
        ldi r0, 0xA0
        pbwrite CTRL, r0        ; the last push is in: no underrun at the end
        pbread r0, SYNC
        pbread r0, FLAG
        st r0, 0x10
        halt
"""


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_ws2812(dut):
    """Three LEDs (nine bytes) from data memory in table mode: the WS2812B-V5 receiver model
    decodes the 72 bits with no width error; widths are exactly 15/45 and 35/30 clocks."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    leds = [(0x12, 0xA5, 0xFF), (0x00, 0x80, 0x01), (0x7E, 0x3C, 0xC3)]
    data = [x for led in leds for x in led]
    b.drive(ws.DIN, 0)                  # the line idles low (a pull-down) while the SU does not drive it
    await ClockCycles(dut.clk, 2)
    line = ws.Ws2812Line(b)
    await start_fw(b, WS_FW, [(0x00, [len(data)]), (0xA0, data)])
    await wait_halt(b)
    await Timer(ws.RES // 1000 + 20, "us")
    line.stop()
    frames = line.frames()
    flags = (await mem(b, 0x10, 1))[0]
    assert len(frames) == 1, f"{len(frames)} frames"
    bits, errors, widths = frames[0]
    assert not errors, errors[:4]
    assert ws.chain(bits, 3) == leds, ws.chain(bits, 3)
    exact = {(round(h), round(lw)) for h, lw in widths if lw is not None}
    assert exact <= {(300, 900), (700, 600)}, exact
    assert flags == 0, f"FLAG {flags:#04x} (an underrun is a gap between bytes)"
    dut._log.info(f"SU CHIP WS2812: {len(bits)} bits decoded as {leds}, high/low widths {sorted(exact)} ns, FLAG 0")
    pads.check(dut._log.info, "WS2812")


# ------------------------------------------------------------------ UART
BAUD = 921_600
HALF_N, HALF_K, HALF_M = 27, 73, 576      # 50 MHz / 921,600 / 2 = 27 + 73/576 clocks
UART_CFG = f"""
        ldi r0, 0x01
        pbwrite PINS, r0        ; TX P0, RX P1
        ldi r0, 0x00
        pbwrite PIN2, r0        ; no clock pin
        ldi r0, 0x10
        pbwrite CLKC, r0        ; data idle 1
        ldi r0, {HALF_N}
        pbwrite DIVI, r0
        ldi r0, {HALF_K & 0xFF}
        pbwrite DIVK, r0
        ldi r0, {HALF_M & 0xFF}
        pbwrite DIVM, r0
        ldi r0, {(HALF_M >> 8) << 4 | HALF_K >> 8}
        pbwrite DIVH, r0
        ldi r0, 0x55
        pbwrite LEN, r0         ; five-bit entries and words
        ldi r0, 0x84
        pbwrite CTRL, r0        ; on, clocked, one lane, LSB first
"""
# Send: data memory 0x00 = n, bytes at 0xA0. Each byte is two entries, LSB first:
# {d3..d0, start 0} and {stop 1, d7..d4}.
UART_TX_FW = UART_CFG + """
        ldi r2, 0xA0
        ld r3, 0
        ldi r6, 0x1F
        ldi r7, 0x10
tx:     ld r1, [r2]
        addi r2, 1
        mov r4, r1
        shl r4
        and r4, r6
        pbwrite TXO, r4
        shr r1
        shr r1
        shr r1
        shr r1
        or r1, r7
        pbwrite TXO, r1
        djnz r3, tx
        pbread r0, SYNC
        halt
"""
# Receive: n frames; per frame the hart waits for the start bit and pushes one RXW of two
# five-bit words (start, d0..d3; d4..d7, stop), stored raw at 0xA0; after the last frame it
# puts the bytes together at 0xC0.
UART_RX_FW = UART_CFG + """
        ldi r4, 0xA0
        ld r5, 0
        mov r3, r5
        ldi r0, 1
rx:     waitp 1, 0
        pbwrite RXW, r0
        pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        djnz r5, rx
        ldi r4, 0xA0
        ldi r6, 0xC0
        ldi r7, 0x0F
pk:     ld r1, [r4]
        addi r4, 1
        ld r2, [r4]
        addi r4, 1
        shr r1
        and r2, r7
        shl r2
        shl r2
        shl r2
        shl r2
        or r1, r2
        st r1, [r6]
        addi r6, 1
        djnz r3, pk
        halt
"""


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_uart(dut):
    """UART 8N1 at 921,600 bit/s: eight bytes sent (the line model decodes them, every edge
    within one clock of the ideal time from the frame's start), then eight frames received
    back to back from the partner model."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    TX, RX = 0, 1
    bit_ps = round(1e12 / BAUD)
    data = [0x55, 0x00, 0xFF, 0xA3, 0x0F, 0x81, 0x7E, 0x3C]
    b.drive(RX, 1)
    mon = LineMonitor(b, TX)
    await start_fw(b, UART_TX_FW, [(0x00, [len(data)]), (0xA0, data)])
    await wait_halt(b)
    await Timer(2 * bit_ps, "ps")
    frames = mon.decode(bit_ps, 8, 0, 1)
    mon.stop()
    got = [f["value"] for f in frames]
    assert got == data and all(f["start"] and f["stop"] for f in frames), frames
    # every edge against the ideal grid of its frame (exact average: within one clock)
    err = 0
    for f in frames:
        for t, _ in mon.edges:
            if f["t"] < t < f["t"] + 10 * bit_ps:
                k = round((t - f["t"]) / bit_ps)
                err = max(err, abs(t - f["t"] - k * 1e12 / BAUD))
    assert err <= CLK_PS, f"edge error {err} ps"
    dut._log.info(f"SU CHIP UART TX {BAUD} bit/s: {len(frames)} frames {[hex(x) for x in got]}, "
                  f"largest edge error {err / 1000:.1f} ns from the frame's ideal grid")
    # receive
    rx = [0xC5, 0x00, 0xFF, 0x5A, 0x01, 0x80, 0x99, 0x66]
    await start_fw(b, UART_RX_FW, [(0x00, [len(rx)])])
    await ClockCycles(dut.clk, 200)
    levels = [lv for v in rx for lv in frame_levels(v, 8, 0, 1)]
    await drive_levels(b, levels + [1, 1], bit_ps)
    await wait_halt(b)
    got = await mem(b, 0xC0, len(rx))
    assert got == rx, [hex(x) for x in got]
    dut._log.info(f"SU CHIP UART RX {BAUD} bit/s: {len(rx)} frames back to back received {[hex(x) for x in got]}")
    pads.check(dut._log.info, "UART")


# ------------------------------------------------------------------ wired AND with a hart
# Hart 0 owns the unit and drives P0 with it (no word: the data lane idles at CLKC.didle);
# hart 1 drives the same pin; the level hart 1 reads (rdp, bit 0) goes to data memory 0..2.
WAND_FW = """
        ldi r0, 0x00
        pbwrite PINS, r0        ; data lane P0
        pbwrite CLKC, r0        ; data idle 0
        ldi r0, 0x80
        pbwrite CTRL, r0        ; on, clocked: P0 driven at 0
        evs 4
        ldi r1, 0x20
        waite r1            ; hart 1 has read the pin
        ldi r0, 0x10
        pbwrite CLKC, r0        ; data idle 1: the unit drives P0 high
        evs 6
        halt
hart1:  ldi r0, 0x10
        waite r0            ; the unit drives P0 low
        high 0              ; hart 1 drives it high: low wins
        nop
        nop
        nop
        rdp r2
        st r2, 0
        evs 5
        ldi r0, 0x40
        waite r0            ; the unit drives P0 high
        low 0               ; hart 1 drives it low: low wins
        nop
        nop
        nop
        rdp r2
        st r2, 1
        rel 0               ; the unit alone: high
        nop
        nop
        nop
        rdp r2
        st r2, 2
        halt
"""


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_wired_and(dut):
    """The unit's drive is one more driver of the wired AND: low wins over a hart's high, a
    hart's low wins over the unit's high, the unit alone drives high."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    await start_fw(b, WAND_FW, harts=3)
    await wait_halt(b, 0xC0)
    got = [x & 1 for x in await mem(b, 0x00, 3)]
    dut._log.info(f"SU CHIP wired AND on P0: unit low + hart high -> {got[0]}, unit high + hart low -> "
                  f"{got[1]}, unit high alone -> {got[2]}")
    assert got == [0, 0, 1], got
    pads.check(dut._log.info, "wired AND")


# ------------------------------------------------------------------ ownership and .nb
# Every SU form once on the hart under test; results stored at base: r values and Z after
# each .nb form (1 = Z set). The unit is configured first by the owner (OWNER_FW).
OWNER_FW = """
        ldi r0, 0x07
        pbwrite DIVI, r0        ; a value to find again
        ldi r0, 0x00
        pbwrite CTRL, r0        ; off: pushes stay in the FIFO
        evs 4               ; tell the other hart
        halt
"""


def probe_fw(base, label):
    return f"""
{label}:
        ldi r1, 0x55
        pbread r1, DIVI        ; owner: 7, other: 0
        st r1, {base}
        ldi r1, 0x55
        pbread.nb r1, DIVI
        st r1, {base + 1}
        ldi r6, 0
        jnz {label}a
        ldi r6, 1
{label}a: st r6, {base + 2}         ; Z after pbread.nb DIVI
        ldi r1, 0x66
        pbwrite TXD, r1
        pbwrite TXD, r1
        pbwrite.nb TXD, r1      ; owner: refused (full), Z = 1
        ldi r6, 0
        jnz {label}b
        ldi r6, 1
{label}b: st r6, {base + 3}
        ldi r1, 0x77
        pbread.nb r1, RXD      ; empty: owner refused (r1 kept), other writes 0
        st r1, {base + 4}
        ldi r6, 0
        jnz {label}c
        ldi r6, 1
{label}c: st r6, {base + 5}
        pbread r1, TXD         ; counts {{0, tx, 0, rx}}: owner 0x20, other 0
        st r1, {base + 6}
        ldi r1, 0x09
        pbwrite DIVI, r1        ; owner: 9, other: nothing
        pbread r1, DIVI
        st r1, {base + 7}
        halt
"""


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_owner(dut):
    """Owner hart 0, then hart 1 of core 0's unit; then owner hart 2, then hart 3 of core 1's
    unit: the hart that owns the unit reads 7, its .nb push into the full FIFO and its .nb pop
    from the empty FIFO are refused with Z = 1 and change nothing; the other hart's pbread gives 0,
    its .nb forms set Z, its blocking pushes never stall and the unit's registers stay as the
    owner left them. While core 0 runs, core 1's unit stays as reset left it; while core 1 runs,
    core 0's unit keeps DIVI 7 and no push from hart 0."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    want_owner = [7, 7, 0, 1, 0x77, 1, 0x20, 9]
    want_other = [0, 0, 1, 1, 0, 1, 0, 0]
    for owner in (0, 1):
        # the owner configures, then probes; the other hart waits for event 4, then probes
        own, other = ("h0", "h1") if owner == 0 else ("h1", "h0")
        o_text = OWNER_FW.replace("        halt\n", "") + probe_fw(0x00, own + "p")
        x_text = "        ldi r0, 0x10\n        waite r0\n" + probe_fw(0x08, other + "p")
        text = (o_text + "hart1:\n" + x_text) if owner == 0 else (x_text + "hart1:\n" + o_text)
        await start_fw(b, text, owner=owner, harts=3)
        await wait_halt(b, 0xC0)
        r_own, r_other = await mem(b, 0x00, 8), await mem(b, 0x08, 8)
        regs = su_regs(dut)
        dut._log.info(f"SU CHIP owner hart {owner}: owner {[hex(x) for x in r_own]}, other hart "
                      f"{[hex(x) for x in r_other]}, unit {regs}")
        assert r_own == want_owner, f"owner hart {owner}: {r_own}"
        assert r_other == want_other, f"the other hart (owner {owner}): {r_other}"
        assert regs["divi"] == 9 and regs["ctrl"] == 0 and regs["tcnt"] == 2 and regs["rqc"] == 0, regs
        regs1 = su_regs(dut, "u_pblock1")
        assert regs1["divi"] == 0 and regs1["tcnt"] == 0, f"core 0 reached core 1's unit: {regs1}"
    # core 1 (harts 2 and 3) has its own unit (u_pblock1), owned by the hart that SU_OWN bit 1
    # names: the same probes there, while hart 0 (core 0's owner) sets DIVI 7 in core 0's unit
    # and leaves it off
    for owner in (0, 1):
        own, other = ("c2", "c3") if owner == 0 else ("c3", "c2")
        o_text = OWNER_FW.replace("        halt\n", "") + probe_fw(0x00, own + "p")
        x_text = "        ldi r0, 0x10\n        waite r0\n" + probe_fw(0x08, other + "p")
        text = (o_text + "hart1:\n" + x_text) if owner == 0 else (x_text + "hart1:\n" + o_text)
        await b.xfer([0x01, 0])
        await b.xfer([SU_OWN, owner << 1])
        await load0(b, assemble(OWNER_FW)[0])
        w1, l1 = assemble(text)
        await load1(b, w1, l1["hart1"])
        await run_cores(b, 1, 3)
        for _ in range(100):
            await ClockCycles(dut.clk, 200)
            st0 = (await b.xfer([0x03] + [0] * 8))[1:]
            st1 = (await b.xfer([0x05] + [0] * 8))[1:]
            if st0[0] & 0x40 and st1[0] & 0xC0 == 0xC0:
                break
        assert st0[0] & 0x40 and st1[0] & 0xC0 == 0xC0, f"not halted: STATUS {st0}, STATUS2 {st1}"
        r_own = (await b.xfer([0x17, 0x00] + [0] * 8))[2:]
        r_other = (await b.xfer([0x17, 0x08] + [0] * 8))[2:]
        regs1, regs = su_regs(dut, "u_pblock1"), su_regs(dut)
        dut._log.info(f"SU CHIP core 1 owner hart {2 + owner}: owner {[hex(x) for x in r_own]}, other hart "
                      f"{[hex(x) for x in r_other]}, core 1's unit {regs1}, core 0's unit {regs}")
        assert r_own == want_owner, f"core 1 owner hart {2 + owner}: {r_own}"
        assert r_other == want_other, f"the other hart of core 1 (owner {2 + owner}): {r_other}"
        assert regs1["divi"] == 9 and regs1["ctrl"] == 0 and regs1["tcnt"] == 2 and regs1["rqc"] == 0, regs1
        assert regs["divi"] == 7 and regs["tcnt"] == 0, f"core 1 reached core 0's unit: {regs}"
    pads.check(dut._log.info, "owner")


# ------------------------------------------------------------------ soft reset and MBIST
BURST_FW = """
        ldi r0, 0x01
        pbwrite PINS, r0
        ldi r0, 0x0A
        pbwrite PIN2, r0        ; SCK on P2
        ldi r0, 4
        pbwrite DIVI, r0
        ldi r0, 0x00
        pbwrite LEN, r0
        ldi r0, 0x80
        pbwrite CTRL, r0
        ldi r0, 255
loop:   pbwrite RXW, r0         ; 256 words each, over and over
        jmp loop
"""


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_reset_mbist(dut):
    """A burst runs (SCK on P2); an SRAM self test of the program memory with the harts
    stopped keeps the unit running and its registers as they were; then a soft reset clears
    the unit: P2 released two clocks after the reset clock, the owner kept."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    SCK = 2
    text = "        halt\nhart1:\n" + BURST_FW
    await start_fw(b, text, owner=1, harts=2)
    await ClockCycles(dut.clk, 300)
    sck = []
    rec = cocotb.start_soon(edges(b, SCK, sck))
    await b.xfer([0x01, 0])                       # stop the harts; the unit keeps clocking
    before = su_regs(dut)
    u = dut.user_project
    n0 = len(sck)
    r = await b.xfer([0x48, 0x00, 0])             # MBIST, macro 0 (core 0's program memory)
    assert r[2] == 0x80, f"MBIST not started: {r}"
    busy = 0
    while int(u.mb_busy.value):
        busy += 1
        await ClockCycles(dut.clk, 1)
    n1 = len(sck)
    during = su_regs(dut)
    assert n1 - n0 > 100, f"SCK edges during the self test: {n1 - n0}"
    assert during["ctrl"] == before["ctrl"] and during["divi"] == before["divi"] and during["act"] == 1
    dut._log.info(f"SU CHIP MBIST: {busy} clocks busy, {n1 - n0} SCK edges meanwhile, unit registers kept")
    # soft reset in the middle of the burst
    await RisingEdge(dut.clk)
    oe_seen = []

    async def watch_oe():
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            oe_seen.append((int(u.soft_rst.value), (int(dut.uio_oe.value) >> SCK) & 1,
                            (int(dut.uio_out.value) >> SCK) & 1))

    w = cocotb.start_soon(watch_oe())
    await b.xfer([0x01, 4])
    await ClockCycles(dut.clk, 4)
    w.cancel()
    rec.cancel()
    k = next(i for i, s in enumerate(oe_seen) if s[0])
    after = [(e, o) for _, e, o in oe_seen[k - 1:k + 4]]
    regs = su_regs(dut)
    assert all(v == 0 for n, v in regs.items()), regs
    # after[0]: the clock before the reset clock (SCK driven), after[1]: the reset clock;
    # the pad takes 'released' at the edge that ends the reset clock
    assert after[0][0] == 1, f"P2 not driven before the reset: {after}"
    assert all(e == 0 for e, _ in after[2:]) and all(o == 0 for _, o in after[3:]), \
        f"P2 (enable, output) from the clock before the reset clock: {after}"
    assert int(u.su_owner.value) == 1, "soft reset changed the owner"
    dut._log.info(f"SU CHIP soft reset: P2 (enable, output) from the clock before the reset clock {after}, "
                  f"unit registers 0, owner kept")
    pads.check(dut._log.info, "reset and MBIST")


# ------------------------------------------------------------------ half-clock edges at the pads
def half_fw(clkc):
    return f"""
        ldi r0, 0x40
        pbwrite PINS, r0        ; data out on P4
        ldi r0, 0x0D
        pbwrite PIN2, r0        ; clock driven on P5
        ldi r0, 5
        pbwrite DIVI, r0
        ldi r0, {clkc}
        pbwrite CLKC, r0        ; bit 1: half-clock units
        ldi r0, 0x84
        pbwrite CTRL, r0        ; on, clocked, one lane, LSB first
        ldi r0, 0x55
        pbwrite TXD, r0
        pbwrite TXD, r0
        pbwrite TXD, r0
        pbread r1, SYNC        ; waits until the unit is idle
        halt
"""


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_half_clock_pads(dut):
    """Half-clock units reach the pads (pe_pad, PE_SU_ABSORB_PLAN 21.6): with CLK bit 1 and
    DIVI 5 the clock pin P5 changes every 2.5 clocks, every other change half a clock after a
    rising edge; with bit 1 clear every 5 clocks on rising edges. The pad rule holds and no
    line shows a zero-width pulse."""
    res = {}
    b = Bench(dut)
    await b.start()
    for clkc in (0x00, 0x02):
        pads = PadWatch(b)
        ts = []

        async def watch():
            while True:
                await Edge(b.line(5))
                ts.append(get_sim_time("ps"))
        w = cocotb.start_soon(watch())
        await start_fw(b, half_fw(clkc))
        await wait_halt(b)
        w.cancel()
        pads.check(dut._log.info, f"half clock, CLKC {clkc:#04x}")
        res[clkc] = ts
    half = CLK_PS // 2
    # gaps between changes in half clocks, from the second change on (the first one follows the
    # pin's enable); the gaps between bytes are whole multiples of the unit
    gl = {c: [round((y - x) / half) for x, y in zip(t[1:], t[2:])] for c, t in res.items()}
    gaps = {c: sorted(set(g)) for c, g in gl.items()}
    falls = {c: sum(1 for t in ts if round((t - ts[1]) / half) % 2) for c, ts in res.items()}
    dut._log.info(f"SU CHIP half-clock pads: P5 changes {[len(t) for t in res.values()]}, gaps in half "
                  f"clocks {gaps}, changes half a clock off the second one {falls}")
    assert len(res[0x02]) >= 16 and all(g % 5 == 0 for g in gl[0x02]), gaps
    assert max(set(gl[0x02]), key=gl[0x02].count) == 5, gaps
    assert all(g % 10 == 0 for g in gl[0x00]) and max(set(gl[0x00]), key=gl[0x00].count) == 10, gaps
    assert falls[0x00] == 0 and falls[0x02] >= len(res[0x02]) // 2 - 2, falls



@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_half_clock_residue(dut):
    """A falling-edge part (pin_x) left over across a soft reset and a frame without half-clock
    units (Hermes G4 review R2): firmware A sends with CLKC bit 1 and DIVI 5 and halts; then
    a new start (soft reset, which clears the unit but not pin_x) runs firmware B with bit 1
    clear. Through both, at the pads (uio, after pe_pad): the pad rule holds, no zero-width
    pulse, and B's byte is right on P4 at the rising edges of P5. A byte for A is chosen that
    leaves pin_x != 0 (coverage, read inside u_pblock)."""
    b = Bench(dut)
    await b.start()
    left = None
    for v in (0x01, 0x07, 0x2B, 0x55):
        # table mode, one-segment bits of one unit (2.5 clocks), NRZ codes: every other bit
        # boundary is on a falling edge, so a byte can leave P4's falling-edge part set
        fw_a = f"""
        ldi r0, 0x40
        pbwrite PINS, r0        ; data out on P4
        ldi r0, 5
        pbwrite DIVI, r0
        ldi r0, 1
        pbwrite W00, r0
        pbwrite W10, r0
        ldi r0, 0
        pbwrite W01, r0
        pbwrite W11, r0
        ldi r0, 0x10
        pbwrite LVL, r0         ; bit 0 low, bit 1 high
        ldi r0, 0x12
        pbwrite CLKC, r0        ; idle 1, half-clock units
        ldi r0, 0xA4
        pbwrite CTRL, r0        ; on, table mode, one lane, LSB first
        ldi r0, {v:#04x}
        pbwrite TXD, r0
        pbread r1, SYNC
        halt
"""
        await start_fw(b, fw_a)
        await wait_halt(b)
        left = int(dut.user_project.u_pblock.pin_x.value)
        if left:
            break
    assert left, "no byte left pin_x set"
    pads = PadWatch(b)
    bits = []

    async def sample():
        while True:
            await RisingEdge(b.line(5))
            bits.append(int(b.line(4).value))
    t = cocotb.start_soon(sample())
    await start_fw(b, half_fw(0x00).replace("ldi r0, 0x55", "ldi r0, 0xA5").replace(
        "        pbwrite TXD, r0\n        pbwrite TXD, r0\n        pbwrite TXD, r0\n", "        pbwrite TXD, r0\n"))
    await wait_halt(b)
    t.cancel()
    pads.check(dut._log.info, f"pin_x {left:#04x} left over, then whole-clock units")
    got = bits[-8:]
    dut._log.info(f"SU CHIP half-clock residue: pin_x {left:#04x} after A, B's P4 at P5 rises {bits}")
    assert got == [(0xA5 >> i) & 1 for i in range(8)], bits



def midw_fw(write, nops=0, at="after"):
    """Two frames of two bytes 0x55 on P4, table mode, one-segment bits of DIVI 5 whole-clock
    units (10 half clocks a bit). With write, CLKC bit 1 is set after the first frame's pushes
    (nops after them): inside that frame, or at its start, or before it, by nops."""
    w = "        nop\n" * nops + "        ldi r0, 0x12\n        pbwrite CLKC, r0        ; half-clock units on\n"
    mid = w if write and at == "after" else ""
    pre = w if write and at == "before" else ""
    one = w if write and at == "between" else ""
    if write and at == "between_suw":       # r0 loaded before the first push: the write one slot after it
        pre, one = "        ldi r0, 0x12\n", "        pbwrite CLKC, r0        ; half-clock units on\n"
    tail = "" if write else "        ldi r0, 0x12\n        pbwrite CLKC, r0\n"
    return f"""
        ldi r0, 0x40
        pbwrite PINS, r0        ; data out on P4
        ldi r0, 5
        pbwrite DIVI, r0
        ldi r0, 1
        pbwrite W00, r0
        pbwrite W10, r0
        ldi r0, 0
        pbwrite W01, r0
        pbwrite W11, r0
        ldi r0, 0x10
        pbwrite LVL, r0         ; bit 0 low, bit 1 high
        pbwrite CLKC, r0        ; idle 1, whole-clock units
        ldi r0, 0xA4
        pbwrite CTRL, r0        ; on, table mode, one lane, LSB first
        ldi r1, 0x55
{pre}        pbwrite TXD, r1
{one}        pbwrite TXD, r1
{mid}        pbread r2, SYNC        ; the first frame ends
{tail}        pbwrite TXD, r1
        pbwrite TXD, r1
        pbread r2, SYNC
        halt
"""


async def run_midw(b, fw):
    """P4 edges (half clocks) of the two frames, and the clocks of the first frame start and of
    the CLKC write inside the unit (coverage of the timing case only)."""
    dut, half = b.dut, CLK_PS // 2
    su = dut.user_project.u_pblock
    ts, marks = [], {}

    async def edges():
        while True:
            await Edge(b.line(4))
            ts.append(round(get_sim_time("ps") / half))

    async def watch():
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            if int(su.start_m.value) and "start" not in marks:
                marks["start"] = round(get_sim_time("ps") / CLK_PS)
            if int(su.wr.value) and not int(su.stall.value) and int(su.sel.value) == 3:
                marks.setdefault("writes", []).append(round(get_sim_time("ps") / CLK_PS))
    t1, t2 = cocotb.start_soon(edges()), cocotb.start_soon(watch())
    await start_fw(b, fw)
    await wait_halt(b)
    t1.cancel()
    t2.cancel()
    gaps = [(y - x, i) for i, (x, y) in enumerate(zip(ts, ts[1:]))]
    cut = max(gaps)[1] + 1                 # the idle time between the two frames
    f1, f2 = ts[:cut], ts[cut:]
    return [t - f1[0] for t in f1], [y - x for x, y in zip(f2, f2[1:])], marks


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_half_clock_write_in_frame(dut):
    """CLKC bit 1 written while a frame is active (Hermes G4 review of ba4a7119), at the pads
    (uio, after pe_pad): the first frame keeps whole-clock units, edge for edge the same as a
    run without the write, and the next frame has half-clock units (5 half clocks a bit). The
    write lands 0 to 3 nops after the pushes; by docs/pblock.md 'Settings during a frame' a write
    registered before the clock the frame starts in applies to that frame, one at that clock or
    later to the next frame. Each case is classified by the clocks of the frame start and of the
    write (read inside u_pblock for coverage only) and its first frame checked against that rule."""
    b = Bench(dut)
    await b.start()
    base1, base2, _ = await run_midw(b, midw_fw(False))
    seen = []
    for at, k in (("before", 0), ("between_suw", 0), ("between", 0), ("after", 0), ("after", 1), ("after", 2), ("after", 3)):
        f1, f2, m = await run_midw(b, midw_fw(True, k, at))
        wclk = max(m.get("writes", [0]))   # the CLKC write after the pushes is the last one
        case = "before" if wclk < m["start"] else "same" if wclk == m["start"] else "inside"
        g1 = sorted(set(y - x for x, y in zip(f1, f1[1:])))
        seen.append((at, k, case, wclk - m["start"], g1, sorted(set(f2))))
        if case == "before":
            assert all(g % 5 == 0 for g in g1) and 5 in g1, (k, case, g1)   # half-clock units at once
        else:
            assert f1 == base1, (k, case, f1[:6], base1[:6])                # unchanged first frame
        assert 5 in f2 and all(g % 5 == 0 for g in f2), (k, case, sorted(set(f2)))
    dut._log.info(f"SU CHIP CLKC write in a frame: base first-frame gaps {sorted(set(y - x for x, y in zip(base1, base1[1:])))}, "
                  f"base second frame {sorted(set(base2))}; cases (write position, nops, case, write - start clocks, first-frame gaps, second-frame gaps) {seen}")
    assert {"before", "same", "inside"} <= set(c for _, _, c, *_ in seen), seen


# ------------------------------------------------------------------ fine edges from the fraction residue
FINE_SET = """
        dlyr.cal r0
        shl r0                  ; C = in range, r0 = 2 cal
        jnc fs_off
        mov r2, r0
        addi r0, 4
        ldi r1, 0
fs_b:   cmpi r0, 6
        jc fs_bd
        addi r0, 250            ; - 6
        addi r1, 1
        jmp fs_b
fs_bd:  dlyw 1, r1              ; register 1: 2/3 of a half clock
        addi r2, 7
        ldi r1, 0xC0
fs_a:   cmpi r2, 12
        jc fs_ad
        addi r2, 244            ; - 12
        addi r1, 1
        jmp fs_a
fs_ad:  dlyw 0, r1              ; register 0: on, fine bit, 1/3 of a half clock
fs_off:
"""


def fine_fw(clkc, dpin=0, cpin=1, fpins=0x3):
    return FINE_SET + f"""
        ldi r0, {dpin << 4}
        pbwrite PINS, r0        ; data out on P{dpin}
        ldi r0, {0x08 | cpin}
        pbwrite PIN2, r0        ; clock driven on P{cpin}
        ldi r0, 8
        pbwrite DIVI, r0
        ldi r0, 1
        pbwrite DIVK, r0
        ldi r0, 3
        pbwrite DIVM, r0
        ldi r0, 2
        pbwrite 29, r0          ; finit 2: units of 9, 8, 8 half clocks
        ldi r0, {fpins << 4}
        pbwrite 30, r0          ; [7:4]: the pins of P0..P3 that take the fine taps
        ldi r0, {clkc}
        pbwrite CLKC, r0        ; bit 1 half-clock units, bit 0 fine edges
        ldi r0, 0x84
        pbwrite CTRL, r0
        ldi r0, 0x55
        pbwrite TXD, r0
        pbwrite TXD, r0
        pbwrite TXD, r0
        pbwrite TXD, r0
        pbread r1, SYNC
        halt
"""


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_chip_fine_edges(dut):
    """G4 tap address: with CLK bits 1 and 0 (half-clock units of 25/3 and fine edges) and the
    delay line taps at 1/3 and 2/3 of a half clock (the firmware of the USB fine edges), the
    data changes on P0 sit on the ideal bit grid of 50/3 half clocks (166.667 ns) within 1 ns.
    The pins that take the fine taps are a setting (sel 30 [7:4]): P0 with P0, P1 selected,
    and P2 with P2 alone selected (data on P2, clock on P3). Control: bit 0 clear, the
    changes are on the half-clock grid, up to 6.67 ns off."""
    b = Bench(dut)
    await b.start()
    dut.user_project.u_dly.tap_ps.value = 770
    await ClockCycles(dut.clk, 140)               # two calibration rounds
    spread = {}
    for key, clkc, dpin, cpin, fpins in (("p0", 0x03, 0, 1, 0x3), ("p2", 0x03, 2, 3, 0x4),
                                         ("off", 0x02, 0, 1, 0x3)):
        ts = []

        async def watch():
            while True:
                await Edge(b.line(dpin))
                ts.append(get_sim_time("ps"))
        w = cocotb.start_soon(watch())
        await start_fw(b, fine_fw(clkc, dpin, cpin, fpins))
        await wait_halt(b)
        w.cancel()
        bit = 500000 / 3                          # ps
        # the data changes: one bit (150 to 180 ns) after the change before them (this drops the
        # pin being enabled and what the program load left on the pin)
        e = [t for p, t in zip(ts, ts[1:]) if 150000 <= t - p <= 180000]
        # the phases of the changes on the bit period; the spread is the shortest arc holding
        # them all (no reference change needed)
        ph = sorted((t - e[0]) % bit for t in e)
        gap = max([b - a for a, b in zip(ph, ph[1:])] + [ph[0] + bit - ph[-1]])
        spread[key] = (len(e), bit - gap)
        dut._log.info(f"SU CHIP fine edges {key}: gaps ns {[round((y - x) / 1000, 2) for x, y in zip(ts, ts[1:])][:8]}")
    dut._log.info(f"SU CHIP fine edges: (changes, spread ps against the 166.667 ns grid) {spread}")
    assert all(spread[k][0] >= 20 and spread[k][1] <= 1000 for k in ("p0", "p2")), spread
    assert spread["off"][1] >= 6000, spread
