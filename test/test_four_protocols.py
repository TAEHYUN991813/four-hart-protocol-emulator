# 네 hart 가 서로 다른 프로토콜(SPI by shift unit, UART, I2C, DShot600)을 동시에 돌려 각 모델이 맞게 받고, 핀 edge 가 혼자 돌 때와 같은 clock 에 오는지 보는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Four harts, four protocols at once, on the RTL in src/.

| hart | firmware (from) | pins | other side |
|---|---|---|---|
| core 0 hart 0 | SPI master through the shift unit (`SPI_FW` of test_su_chip.py) | P0 MOSI, P1 MISO, P2 SCK, P3 CS | `SpiSlave` of test_su.py |
| core 0 hart 1 | UART transmitter (hart 0 of firmware/uart.pe, TX = 4) | P4 | `uart_recv` of test.py |
| core 1 hart 2 | I2C master (firmware/i2c_master.pe, SCL = 5, SDA = 6) | P5, P6 | `I2cTarget` below |
| core 1 hart 3 | DShot600 transmitter (firmware/dshot.pe, DP = 7; the value from data memory instead of the host FIFO, a gap between frames) | P7 | `DshotRx` below |

Each core's image is the two firmware texts with their labels and .equ names prefixed
(they share names such as BIT and loop), the second behind `hart1:`. The host's sequence is
the same in every run: load both cores, data memory, SU_OWN, soft reset and run with a set
of run bits, then the bytes for the UART (core 0 FIFO) and the I2C write (core 1 FIFO), then
a fixed wait. Nothing is read from the chip until the wait is over.

Judged:
1. each other side receives its bytes: SPI MOSI and MISO (the chip's stored bytes), the
   UART bytes, the I2C address and data (and the master's ACK reply), every DShot frame
   with the right value and checksum and clock-exact widths;
2. with all four harts running, every edge of each protocol's pins comes at the same clock
   (counted from the run command) as when its hart runs alone;
3. no late flag on core 0 or on the DShot hart (the I2C master's hart may show the flag of
   its wait for host bytes, as in test_i2c_master of test.py), and the pad rule at every
   edge (PadWatch of test_su_chip.py);
4. control: the same joint run with one `nop` in front of the DShot hart's program moves
   its edges, and check 2 reports it.
Results are printed as 'FOUR ...' lines.
"""
import os
import re
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import late_only_by_wait

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peasm import assemble  # noqa: E402
from test import Bench, CLK_PS, uart_recv  # noqa: E402
from test_core1 import load0, load1, run, status, recv1, FIFO_W1, DATA_W1  # noqa: E402
from test_su import SpiSlave, bits_to_bytes_msb  # noqa: E402
from test_dshot import csum  # noqa: E402
from test_su_chip import PadWatch  # noqa: E402

GL = os.environ.get("GATES") == "yes"
SU_OWN, DATA_W, DATA_R = 0x46, 0x12, 0x13
MOSI, MISO, SCK, CS, UTX, SCL, SDA, DP = range(8)
PINS = {"spi": (MOSI, MISO, SCK, CS), "uart": (UTX,), "i2c": (SCL, SDA), "dshot": (DP,)}
WAIT_US = 400
SPI_OUT = [0x3C, 0xA5, 0x0F, 0xF0, 0x55, 0xAA, 0x81, 0x7E]
SPI_IN = [0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0xDE, 0xF1]
UART_MSG = list(b"4hrt")
I2C_ADDR, I2C_DATA = 0x50, [0x11, 0x22]
DSHOT_V = (1046 << 1) | 0       # throttle 1046, the brushlesswhoop example


def fw(name):
    with open(os.path.join(HERE, "..", "firmware", name), encoding="utf8") as f:
        return f.read()


def spi_fw():
    with open(os.path.join(HERE, "test_su_chip.py"), encoding="utf8") as f:
        return re.search(r'SPI_FW = """(.*?)"""', f.read(), re.S).group(1)


def uart_tx_fw():
    return fw("uart.pe").split("\nhart1:")[0]


def dshot_fw():
    """dshot.pe with BIDIR 0; each frame's value is read from data memory 0x10 (bits 11..8 in
    3..0) and 0x11 after a gap of GAP ticks, instead of two host FIFO bytes."""
    t = fw("dshot.pe")
    old = "cmd:    rxb r1\n        rxb r2\n"
    assert t.count(old) == 1
    return (t.replace(old, "cmd:    tset GAP\n        twait\n        ld r1, VHI\n        ld r2, VLO\n")
            + "\n.equ GAP, 2500\n.equ VHI, 0x10\n.equ VLO, 0x11\n")


def prefixed(text, pfx):
    """Comments removed; every label and .equ name of the text renamed with a prefix."""
    lines = [l.split(";")[0].rstrip() for l in text.splitlines()]
    names = set()
    for l in lines:
        m = re.match(r"\s*(\w+):", l)
        if m:
            names.add(m.group(1))
        m = re.match(r"\s*\.equ\s+(\w+)\s*,", l)
        if m:
            names.add(m.group(1))
    out = []
    for l in lines:
        for n in sorted(names, key=len, reverse=True):
            l = re.sub(rf"\b{n}\b", pfx + n, l)
        out.append(l)
    return "\n".join(out) + "\n"


def images(dshot_nop=False):
    t0 = prefixed(spi_fw(), "S_") + "hart1:\n" + prefixed(uart_tx_fw(), "U_")
    t1 = prefixed(fw("i2c_master.pe"), "I_") + "hart1:\n" + ("        nop\n" if dshot_nop else "") \
        + prefixed(dshot_fw(), "D_")
    w0, l0 = assemble(t0, {"U_TX": UTX})
    w1, l1 = assemble(t1, {"I_SCL": SCL, "I_SDA": SDA, "D_DP": DP})
    return w0, l0["hart1"], w1, l1["hart1"]


class I2cTarget:
    """A 7-bit address I2C target on any two pins: ACKs its address and every written byte
    and records them (address byte first); open drain (drives SDA low or releases it).
    START and STOP are SDA edges while SCL is high."""

    def __init__(self, b, scl, sda, addr):
        self.b, self.scl, self.sda, self.addr = b, scl, sda, addr
        self.bytes = []
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        b = self.b
        lscl, lsda = b.line(self.scl), b.line(self.sda)
        active = acking = False
        n = cur = 0
        first = True
        prev_scl, prev_sda = b.level(self.scl), b.level(self.sda)
        while True:
            await First(Edge(lscl), Edge(lsda))
            scl, sda = b.level(self.scl), b.level(self.sda)
            if scl == 1 and prev_scl == 1 and sda != prev_sda:
                if sda == 0:                       # START (or repeated START)
                    active, acking, n, cur, first = True, False, 0, 0, True
                else:                              # STOP
                    active = False
            elif active and scl != prev_scl:
                if scl == 1 and n < 8:             # a data bit
                    cur = (cur << 1) | sda
                    n += 1
                elif scl == 0 and n == 8 and not acking:
                    if first and (cur >> 1) != self.addr:
                        active = False
                    else:
                        self.bytes.append(cur)
                        first = False
                        b.drive(self.sda, 0)       # ACK
                        acking = True
                elif scl == 0 and acking and n == 9:
                    b.drive(self.sda, None)
                    acking, n, cur = False, 0, 0
                elif scl == 1 and acking:
                    n = 9                          # the ACK clock
            prev_scl, prev_sda = scl, b.level(self.sda)


class DshotRx:
    """Decodes DShot (BIDIR 0) frames on a pin by pulse width: 16 bits, a 1 is 62 clocks
    high, a 0 is 32, bit starts 84 clocks apart."""

    def __init__(self, b, pin):
        self.b, self.pin = b, pin
        self.frames = []
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        line = self.b.line(self.pin)
        while True:
            starts, widths = [], []
            for _ in range(16):
                await RisingEdge(line)
                t0 = get_sim_time("ps")
                starts.append(round(t0 / CLK_PS))
                await FallingEdge(line)
                widths.append(round((get_sim_time("ps") - t0) / CLK_PS))
            v = 0
            for w in widths:
                v = (v << 1) | (1 if w > 47 else 0)
            gaps = sorted({b - a for a, b in zip(starts, starts[1:])})
            self.frames.append((v, sorted(set(widths)), gaps))


async def edges_of(b, pins, t0_ps, store):
    async def one(p):
        while True:
            await Edge(b.line(p))
            store.append((p, round((get_sim_time("ps") - t0_ps) / CLK_PS), b.level(p)))
    return [cocotb.start_soon(one(p)) for p in pins]


async def one_run(dut, harts0, harts1, dshot_nop=False, pads=False):
    """One run with run bits harts0 (core 0) and harts1 (core 1); returns the edges per
    protocol, what each other side got, and the late flags."""
    b = Bench(dut)
    await b.start()
    for p in (MOSI, UTX, SCL, SDA, CS):
        b.drive(p, None)
    # SCK held at its idle level (mode 0) by the bench, as test_su_chip does, so the unit's
    # first drive makes no edge
    b.drive(SCK, 0)
    w0, h0, w1, h1 = images(dshot_nop)
    await b.xfer([0x01, 0])
    await load0(b, w0, h0)
    await load1(b, w1, h1)
    await b.xfer([DATA_W, 0x00, 0x10, 2, 1, len(SPI_OUT)])       # CLKC mode 0, DIVI 2, SMP 1, n
    await b.xfer([DATA_W, 0xA0] + SPI_OUT)
    await b.xfer([DATA_W1, 0x10, DSHOT_V >> 8, DSHOT_V & 0xFF])
    await b.xfer([SU_OWN, 0])
    slave = SpiSlave(b, 0, SCK, MOSI, MISO, SPI_IN)
    slave.start()
    tgt = I2cTarget(b, SCL, SDA, I2C_ADDR)
    esc = DshotRx(b, DP)
    uart_got = []

    async def uart_rx():
        for _ in UART_MSG:
            uart_got.append(await uart_recv(b, UTX, 100 * CLK_PS))
    pw = PadWatch(b) if pads else None
    await run(b, harts0, harts1)
    t0 = get_sim_time("ps")
    rec = []
    tasks = await edges_of(b, range(8), t0, rec)
    ut = cocotb.start_soon(uart_rx())
    await b.xfer([0x20] + UART_MSG)
    await b.xfer([FIFO_W1, I2C_ADDR << 1, len(I2C_DATA)] + I2C_DATA)
    await Timer(WAIT_US, unit="us")
    for t in tasks + [esc.task]:          # edges and DShot frames of the window only
        t.cancel()
    if pw:
        pw.check(dut._log.info, "four protocols")
    st0 = await status(b)
    st1 = await status(b, True)
    late = (st0[3] & 0x88, st1[3] & 0x88)
    spi_rx = (await b.xfer([DATA_R, 0xC0] + [0] * len(SPI_OUT)))[2:] if harts0 & 1 else None
    i2c_reply = (await recv1(b, 1)) if harts1 & 1 else None
    slave.stop()
    for t in (tgt.task, ut):
        t.cancel()
    by = {k: [(p, c, v) for (p, c, v) in rec if p in pins] for k, pins in PINS.items()}
    got = dict(spi=(bits_to_bytes_msb(slave.got)[:len(SPI_OUT)], spi_rx), uart=uart_got, i2c=(tgt.bytes, i2c_reply),
               dshot=esc.frames)
    return by, got, late


def check_got(name, got):
    if name == "spi":
        mosi, miso = got
        return mosi == SPI_OUT and miso == SPI_IN, f"MOSI {mosi}, MISO {miso}"
    if name == "uart":
        return got == UART_MSG, f"{bytes(got)!r}"
    if name == "i2c":
        data, reply = got
        return data == [I2C_ADDR << 1] + I2C_DATA and reply == [0xA0], f"target {data}, master reply {reply}"
    frames = got
    want = (DSHOT_V << 4) | csum(DSHOT_V)
    ok = len(frames) >= 2 and all(v == want and w == [32, 62] and g == [84] for v, w, g in frames)
    return ok, f"{len(frames)} frames, values {sorted({hex(v) for v, _, _ in frames})}"


SOLO = {"spi": (1, 0), "uart": (2, 0), "i2c": (0, 1), "dshot": (0, 2)}


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
# i2c_master.pe (hart 2) waits for host bytes (rxb) with the period timer running, as in
# test_i2c_master of test.py; the test reads the flags itself: none on core 0 or the DShot hart
@late_only_by_wait
async def test_four_protocols_at_once(dut):
    """Each protocol alone, then all four at once: the other sides receive their bytes, and
    each protocol's edges are at the same clocks as alone; no late flag, the pad rule."""
    solo = {}
    for name, (h0, h1) in SOLO.items():
        by, got, late = await one_run(dut, h0, h1)
        ok, txt = check_got(name, got[name])
        dut._log.info(f"FOUR solo {name}: {'right' if ok else 'WRONG'} {txt}; {len(by[name])} edges; late {late}")
        assert ok, f"{name} alone: {txt}"
        assert by[name], f"{name} alone made no edge"
        solo[name] = by[name]
    by, got, late = await one_run(dut, 3, 3, pads=True)
    for name in PINS:
        ok, txt = check_got(name, got[name])
        same = by[name] == solo[name]
        dut._log.info(f"FOUR joint {name}: {'right' if ok else 'WRONG'} {txt}; {len(by[name])} edges, "
                      f"{'the same clocks as alone' if same else 'DIFFERENT clocks from alone'}")
        assert ok, f"{name} with the others: {txt}"
        assert same, f"{name}: first difference at " \
            f"{next((a, b) for a, b in zip(by[name] + [None], solo[name] + [None]) if a != b)}"
    dut._log.info(f"FOUR joint: late flags core 0 {late[0]:#x}, core 1 {late[1]:#x} (0x08: the I2C master's "
                  f"wait for host bytes, the same alone)")
    assert late[0] == 0 and late[1] & 0x80 == 0 and late[1] in (0, 0x08), late
    # control: one nop in front of the DShot hart moves its edges, and the comparison sees it
    by_c, got_c, _ = await one_run(dut, 3, 3, dshot_nop=True)
    moved = by_c["dshot"] != solo["dshot"]
    shift = sorted({c2 - c1 for (_, c1, _), (_, c2, _) in zip(solo["dshot"], by_c["dshot"])})
    dut._log.info(f"FOUR control (a nop in front of DShot): edges {'moved' if moved else 'NOT moved'} by {shift} clocks; "
                  f"the other three {'unchanged' if all(by_c[n] == solo[n] for n in ('spi', 'uart', 'i2c')) else 'CHANGED'}")
    assert moved, "the control did not move the DShot edges"
    assert all(by_c[n] == solo[n] for n in ("spi", "uart", "i2c"))
