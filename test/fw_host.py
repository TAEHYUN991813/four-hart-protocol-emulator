# 펌웨어 시험들이 함께 쓰는 호스트 쪽 도구: 펌웨어 적재, data memory 읽기/쓰기, FIFO 담당 coroutine, 핀 edge 기록
# SPDX-License-Identifier: Apache-2.0
"""Host-side helpers for the firmware tests added with arinc429.pe and the later
protocol firmwares (test_arinc429.py, test_mil1553.py, ...). Everything goes through the
host SPI commands of docs/architecture.md and the pins; nothing reads the RTL hierarchy."""
import cocotb
from cocotb.triggers import ClockCycles, Lock
from cocotb.utils import get_sim_time

from peasm import assemble
from test import CLK_PS


def now_clk():
    """Simulation time in clocks of 20 ns, rounded."""
    return round(get_sim_time("ps") / CLK_PS)


async def load(b, text, harts, defines=None, data=None):
    """Stop, load, set the hart 1 start, soft reset, write data memory bytes ({address:
    value}, DATA_W works only while both harts are stopped), then run `harts` (1, 2, 3).
    Returns (words, labels)."""
    words, labels = assemble(text, defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels.get("hart1", 0)
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    for addr, val in sorted((data or {}).items()):
        await b.xfer([0x12, addr, val & 0xFF])
    await b.xfer([0x01, harts])
    return words, labels


async def mem(b, addr, n=1):
    """DATA_R: n bytes of the data memory from addr."""
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late(b):
    """Sticky late flags (hart 0, hart 1)."""
    s = (await b.status())[3]
    return (s >> 3) & 1, (s >> 7) & 1


async def rtl_rev(b):
    """STATUS byte 11: the RTL revision (RTL_REV in src/pe_hostif.v), or None on an RTL
    from before the byte, which answers the filler 0x50 there."""
    r = (await b.xfer([0x03] + [0] * 12))[12]
    return None if r == 0x50 else r


async def dropped(b):
    """Sticky flag (STATUS byte 6 bit 4): a PROG_W word or a DATA_W byte was dropped since
    the last soft reset because a hart of the core it was for was running."""
    return ((await b.xfer([0x03] + [0] * 7))[7] >> 4) & 1


class Host:
    """One coroutine owns the host SPI while it runs: it writes queued bytes when the
    input FIFO has room and drains the output FIFO into `got`. Other host transfers go
    through xfer(), mem() and late() of this object, which take turns with the loop."""

    def __init__(self, b):
        self.b, self.out, self.got, self.on = b, [], [], True
        self.lock = Lock()
        self.task = cocotb.start_soon(self._run())

    async def xfer(self, data):
        async with self.lock:
            return await self.b.xfer(data)

    async def mem(self, addr, n=1):
        return (await self.xfer([0x13, addr] + [0] * n))[2:]

    async def late(self):
        s = (await self.xfer([0x03, 0, 0, 0, 0, 0, 0]))[4]
        return (s >> 3) & 1, (s >> 7) & 1

    async def _run(self):
        b = self.b
        while self.on:
            async with self.lock:
                st = (await b.status())[3]
                n_out, n_in = st & 7, (st >> 4) & 7
                if n_out:
                    self.got += (await b.xfer([0x21] + [0] * n_out))[1:]
                if self.out and n_in < 4:
                    await b.xfer([0x20, self.out.pop(0)])
            if not n_out and not self.out:
                await ClockCycles(b.dut.clk, 200)

    async def wait_got(self, n, timeout_us):
        t0 = get_sim_time("us")
        while len(self.got) < n:
            assert get_sim_time("us") - t0 < timeout_us, f"host got {len(self.got)} of {n} bytes: {self.got}"
            await ClockCycles(self.b.dut.clk, 500)

    async def wait_sent(self, timeout_us):
        t0 = get_sim_time("us")
        while self.out:
            assert get_sim_time("us") - t0 < timeout_us, "host bytes not taken"
            await ClockCycles(self.b.dut.clk, 500)

    async def stop(self):
        self.on = False
        await self.task


class Edges:
    """(clock, level) of every change of a protocol line; `init` is the level at start."""

    def __init__(self, b, pin):
        self.line = b.line(pin)
        self.init = int(self.line.value)
        self.ev = []
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await self.line.value_change
            self.ev.append((now_clk(), int(self.line.value)))

    def level_at(self, clock):
        lv = self.init
        for c, v in self.ev:
            if c > clock:
                break
            lv = v
        return lv

    def pulses(self, level=1):
        """(start, end) clocks of every stretch at `level` that has both edges."""
        out, start = [], None
        for c, v in self.ev:
            if v == level and start is None:
                start = c
            elif v != level and start is not None:
                out.append((start, c))
                start = None
        return out
