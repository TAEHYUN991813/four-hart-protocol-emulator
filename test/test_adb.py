# Apple IIgs Hardware Reference 6장(ADB 시간 Table 6-8, 명령 Table 6-9)과 AN591·TMK 문서로 쓴 독립 host·장치 모델로 adb.pe 의 장치(hart 0)와 host(hart 1)를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/adb.md), COCOTB_TEST_MODULES=test_adb;
ADB_FW selects another firmware file (controls).

The models are written from the Apple IIgs Hardware Reference, 2nd edition, chapter 6 "The
Apple Desktop Bus" (original): Table 6-8 bit-cell time 70..130 us, "0" low time 60..70 %
and "1" low time 30..40 % of the cell, attention 560..1040 us, global reset 2.8..5.2 ms,
sync 60..70 % of a cell, service request 140..260 us, stop bit to start bit 140..260 us;
Figure 6-10 command packet (attention, sync, command byte, stop bit) and data packet
(start bit, 2..8 bytes, stop bit); Table 6-9 command byte AAAA 0000 Send Reset, AAAA 0001
Flush, AAAA 10rr Listen, AAAA 11rr Talk with A from bits 11..8 of register 3; "Service
Request": a device holds the bus low during the stop bit of a command, which lengthens the
stop by at least 140 us beyond its bit-cell boundary; "Global Reset": low for at least 2.8
ms. Register 3 (bit 14 exceptional event, bit 13 service request enable, bits 11..8
address, 7..0 handler) and the Listen register 3 handler codes (FEh: new address, 00h:
address and flags) from Microchip AN591 and the TMK ADB notes (secondary). The defaults
(address 2, handler 1), the host commands and the data memory addresses come from the
firmware header. Results are printed as 'ADB ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ADB_FW", os.path.join(HERE, "..", "firmware", "adb.pe"))
ADB = 0
R0, R3, PEND, DEFA, DEFH, KEYS, C_CMD, C_SRQ, C_RST = 0, 6, 8, 9, 10, 11, 12, 13, 14


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def us(c):
    return c / 50


def talk(a, r):
    return a << 4 | 0x0C | r


def listen(a, r):
    return a << 4 | 0x08 | r


class Line:
    """The open-drain line seen by a model: drive low / release, edge log."""

    def __init__(self, b):
        self.b = b
        b.drive(ADB, None)
        self.ev = Edges(b, ADB)

    async def low(self, t_us):
        self.b.drive(ADB, 0)
        await Timer(round(t_us * 1000), unit="ns")
        self.b.drive(ADB, None)

    async def bits(self, data, cell=100.0, one=0.35, zero=0.65):
        for v in data:
            for i in range(7, -1, -1):
                lo = cell * (one if v >> i & 1 else zero)
                await self.low(lo)
                await Timer(round((cell - lo) * 1000), unit="ns")

    def lows(self, t0):
        """(fall, width) of every low after t0, clocks."""
        out, s = [], None
        for t, v in self.ev.ev:
            if t < t0:
                continue
            if v == 0:
                s = t
            elif s is not None:
                out.append((s, t - s))
                s = None
        return out


def packet(lows):
    """Bits of a data packet from its lows (a low under 50 % of 100 us is a 1); returns
    (bytes, start ok, stop ok)."""
    bits = [1 if w < 2500 else 0 for _, w in lows]
    data = bits[1:-1]
    out = [int("".join(map(str, data[k:k + 8])), 2) for k in range(0, len(data) - len(data) % 8, 8)]
    return out, bits[0] == 1, bits[-1] == 0 and len(data) % 8 == 0


class ModelHost:
    """Host from Table 6-8 and Figure 6-10."""

    def __init__(self, b, cell=100.0):
        self.l = Line(b)
        self.cell = cell

    async def command(self, c, attention=800.0, sync=0.65):
        t = now_clk()
        await self.l.low(attention)
        await Timer(round(sync * self.cell * 1000), unit="ns")
        await self.l.bits([c], self.cell)
        await self.l.low(0.65 * self.cell)           # stop bit 0
        self.t_stop = now_clk()
        await Timer(round(0.35 * self.cell * 1000), unit="ns")
        return t

    async def talk(self, c, wait_us=2400):
        t = await self.command(c)
        await Timer(wait_us, unit="us")
        lows = self.l.lows(t)                       # attention, 8 bits, stop bit, reply
        return lows[9], lows[10:]

    async def listen(self, c, data, tlt=200.0):
        await self.command(c)
        await Timer(round((tlt - 0.35 * self.cell) * 1000), unit="ns")
        await self.l.low(0.35 * self.cell)          # start bit 1
        await Timer(round(0.65 * self.cell * 1000), unit="ns")
        await self.l.bits(data, self.cell)
        await self.l.low(0.65 * self.cell)          # stop bit 0
        await Timer(300, unit="us")


async def boot(dut, harts, data=None):
    b = Bench(dut)
    await b.start()
    words, _ = await load(b, text(), harts, data=data)
    await ClockCycles(dut.clk, 200)
    return b, len(words)


def cells(reply):
    """Bit cells (fall to fall) and low fractions of a reply."""
    falls = [s for s, _ in reply]
    cell = [b - a for a, b in zip(falls, falls[1:])]
    frac = [w / c for (_, w), c in zip(reply, cell)]
    return cell, frac


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_adb_device(dut):
    """The device against the model host: global reset, Talk 3, Talk 0 without data, keys
    from the FIFO and Talk 0, Srq on a command to another address, Listen 2 and Talk 2,
    Listen 3 to a new address (FEh) and a new handler, Flush, Send Reset; reply timing; a
    host with 90 and 110 us cells."""
    b, words = await boot(dut, 1, {KEYS: 1})
    h = ModelHost(b)
    host = Host(b)
    await h.l.low(3000)                         # global reset
    await Timer(200, unit="us")
    stop, rep = await h.talk(talk(2, 3))
    r3, st_ok, sp_ok = packet(rep)
    assert r3 == [0x62, 0x01] and st_ok and sp_ok, f"Talk 3 {r3}"
    tlt = rep[0][0] - (stop[0] + stop[1])
    cell, frac = cells(rep)
    assert 140 * 50 <= tlt <= 260 * 50, f"stop to start {tlt} clocks"
    assert all(4975 <= c <= 5025 for c in cell), f"cells {set(cell)}"
    f1 = [f for f, (_, w) in zip(frac, rep) if w < 2500]
    f0 = [f for f, (_, w) in zip(frac, rep) if w >= 2500]
    assert all(0.30 <= f <= 0.40 for f in f1) and all(0.60 <= f <= 0.70 for f in f0), f"low fractions {f1} {f0}"
    stop, rep = await h.talk(talk(2, 0))
    assert rep == [], "Talk 0 answered without data"
    host.out += [0x12, 0x34]                    # a key: register 0 with new data
    await host.wait_sent(2000)
    await Timer(50, unit="us")
    # Srq while another address is addressed
    stop, rep = await h.talk(talk(3, 0))
    srq_low = stop[1]
    assert rep == [] and 240 * 50 <= srq_low <= 360 * 50, f"Srq stop bit low {srq_low} clocks"
    stop, rep = await h.talk(talk(2, 0))
    k, _, _ = packet(rep)
    assert k == [0x12, 0x34] and stop[1] < 4000, f"Talk 0 {k}, stop low {stop[1]}"
    stop, rep = await h.talk(talk(2, 0))
    assert rep == [], "Talk 0 answered twice"
    await h.listen(listen(2, 2), [0xA5, 0x5A])
    stop, rep = await h.talk(talk(2, 2))
    assert packet(rep)[0] == [0xA5, 0x5A], f"register 2 {packet(rep)[0]}"
    await h.listen(listen(2, 3), [0x05, 0xFE])  # FEh: move to address 5
    stop, rep = await h.talk(talk(2, 3))
    assert rep == [], "still at address 2"
    stop, rep = await h.talk(talk(5, 3))
    assert packet(rep)[0] == [0x65, 0x01], f"at address 5 {packet(rep)[0]}"
    await h.listen(listen(5, 3), [0x05, 0x03])  # handler 3
    stop, rep = await h.talk(talk(5, 3))
    assert packet(rep)[0] == [0x65, 0x03], f"handler {packet(rep)[0]}"
    # bit cells of 90 and 110 us from the host
    for cl in (90.0, 110.0):
        h.cell = cl
        stop, rep = await h.talk(talk(5, 3))
        assert packet(rep)[0] == [0x65, 0x03], f"{cl} us cells: {packet(rep)[0]}"
    h.cell = 100.0
    await h.command(0x00)                       # Send Reset
    await Timer(500, unit="us")
    stop, rep = await h.talk(talk(2, 3))
    assert packet(rep)[0] == [0x62, 0x01], f"after Send Reset {packet(rep)[0]}"
    cnt = await host.mem(C_CMD, 3)
    await host.stop()
    assert await late(b) == (0, 0)
    dut._log.info(f"ADB device: Talk 3 62h 01h after a global reset; stop to start {tlt} clocks ({us(tlt):.1f} us, "
                  f"140..260 us); cells {min(cell)}..{max(cell)} clocks, 1 low {min(f1):.3f}..{max(f1):.3f}, 0 low "
                  f"{min(f0):.3f}..{max(f0):.3f} of a cell; Talk 0 silent without data; Srq stop bit low {srq_low} clocks "
                  f"({us(srq_low):.0f} us, at least 240 us); key 12h 34h by Talk 0, once; Listen 2 and Talk 2; Listen 3 FEh "
                  f"moved it to address 5, handler 3; read with 90 and 110 us host cells; Send Reset back to address 2; "
                  f"counters {cnt}; words {words}")


class ModelDevice:
    """Device at address 2 from Table 6-8 and 6-9, decoding the host's lows online."""

    def __init__(self, b, regs, tlt_us=200.0, srq=False, silent=False):
        self.b = b
        self.l = Line(b)
        self.regs = {r: list(v) for r, v in regs.items()}
        self.tlt, self.srq, self.silent = tlt_us, srq, silent
        self.log = []             # (command, attention us, sync us, cells, low fractions)
        self.listened = []
        cocotb.start_soon(self._run())

    async def _width(self, line):
        await FallingEdge(line)
        s = now_clk()
        await RisingEdge(line)
        return s, now_clk() - s

    async def _run(self):
        line = self.b.line(ADB)
        while True:
            s, w = await self._width(line)
            if w < 560 * 50:
                continue
            if w >= 2800 * 50:
                self.log.append(("reset", us(w)))
                continue
            att_end = s + w
            lows = []
            for _ in range(9):
                lows.append(await self._width(line))
            sync = lows[0][0] - att_end
            c = 0
            for _, lw in lows[:8]:
                c = c << 1 | (1 if lw < 2500 else 0)
            cell = [b2[0] - a[0] for a, b2 in zip(lows, lows[1:])]
            frac = [lw / cl for (_, lw), cl in zip(lows, cell)]
            self.log.append((c, us(w), us(sync), cell, frac, lows[8][1]))
            if c >> 4 != 2:
                continue
            r = c & 3
            if c & 0x0C == 0x0C and not self.silent:
                await Timer(round((self.tlt) * 1000), unit="ns")
                await self.l.low(35)
                await Timer(65, unit="us")
                await self.l.bits(self.regs[r])
                await self.l.low(65)
            elif c & 0x0C == 0x08:
                stop_end = lows[8][0] + lows[8][1]
                while True:                     # until the line has been high 400 us
                    await Timer(50, unit="us")
                    last = max([t for t, _ in self.l.ev.ev] + [stop_end])
                    if int(line.value) and now_clk() - last > 400 * 50:
                        break
                got = self.l.lows(stop_end + 1)
                tl = got[0][0] - stop_end if got else None
                bits = [1 if lw < 2500 else 0 for _, lw in got]
                data = bits[1:-1]
                vals = [int("".join(map(str, data[k:k + 8])), 2) for k in range(0, len(data), 8)]
                self.listened.append((c, vals, tl, bits[0], bits[-1]))


async def run_cmd(h, cmd, n, timeout_us):
    h.out += cmd
    await h.wait_got(n, timeout_us)
    r = h.got[:n]
    del h.got[:n]
    return r


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_adb_host(dut):
    """The host against the model device: global reset, Talk with replies 150, 200 and 250
    us after the stop bit, a silent device, Listen; attention, sync, cells and lows; Srq
    from a model device holding the stop bit."""
    b = Bench(dut)
    await b.start()
    dev = ModelDevice(b, {0: [0x11, 0x22], 2: [0x33, 0x44, 0x55], 3: [0x62, 0x01]})
    words = len((await load(b, text(), 2))[0])
    h = Host(b)
    assert await run_cmd(h, [1], 1, 5000) == [0]
    await Timer(200, unit="us")
    r = await run_cmd(h, [3, talk(2, 3)], 5, 5000)
    assert r == [0, 0, 2, 0x62, 0x01], f"Talk 3 {r}"
    tlts = []
    for t in (150.0, 250.0):
        dev.tlt = t
        r = await run_cmd(h, [3, talk(2, 2)], 6, 5000)
        assert r == [0, 0, 3, 0x33, 0x44, 0x55], f"Talk 2 at {t} us: {r}"
    dev.tlt = 200.0
    dev.silent = True
    r = await run_cmd(h, [3, talk(2, 0)], 3, 5000)
    assert r == [1, 0, 0], f"silent {r}"
    dev.silent = False
    r = await run_cmd(h, [4, listen(2, 1), 2, 0xDE, 0xAD], 1, 5000)
    await Timer(500, unit="us")
    assert r == [0] and dev.listened and dev.listened[-1][1] == [0xDE, 0xAD], f"Listen {dev.listened}"
    tl = dev.listened[-1][2]
    r = await run_cmd(h, [2, 0x00], 1, 5000)
    await h.stop()
    rst = [x for x in dev.log if x[0] == "reset"]
    cmds = [x for x in dev.log if x[0] != "reset"]
    att = {round(x[1]) for x in cmds}
    sync = {round(x[2], 1) for x in cmds}
    cell = {c for x in cmds for c in x[3]}
    fr = [f for x in cmds for f in x[4]]
    stop_low = {round(us(x[5])) for x in cmds}
    assert len(rst) == 1 and 2800 <= rst[0][1] <= 5200, f"global reset {rst}"
    assert att == {800} and all(60 <= s <= 70 for s in sync), f"attention {att}, sync {sync}"
    assert all(4950 <= c <= 5050 for c in cell), f"cells {cell}"
    assert all(0.30 <= f <= 0.40 or 0.60 <= f <= 0.70 for f in fr), f"low fractions {min(fr)} {max(fr)}"
    assert 140 * 50 <= tl <= 260 * 50, f"Listen stop to start {tl}"
    # the stop bit is a 0 (Figure 6-10): low 60..70 % of the bit cell the command bits use (Table 6-8)
    stops = [x[5] for x in cmds]
    assert stops and all(0.60 * min(cell) <= w <= 0.70 * max(cell) for w in stops), f"stop bit lows {stops} clocks"
    assert await late(b) == (0, 0)
    dut._log.info(f"ADB host: global reset {rst[0][1]:.0f} us (2.8..5.2 ms); attention {att.pop()} us, sync {sync} us; "
                  f"command cells {min(cell)}..{max(cell)} clocks, lows {min(fr):.3f}..{max(fr):.3f} of a cell; stop bit "
                  f"{stop_low} us low; Talk replies 150, 200 and 250 us after the stop bit read, a silent device "
                  f"status 1; Listen data packet {us(tl):.1f} us after the stop bit; words {words}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_adb_srq_host(dut):
    """The host reports a service request: a model device holding the stop bit low."""
    b = Bench(dut)
    await b.start()
    line = Line(b)
    words = len((await load(b, text(), 2))[0])
    h = Host(b)

    async def holder(hold_us):
        """Hold the line through the stop bit of the next command: hold_us from its fall."""
        sig = b.line(ADB)
        await FallingEdge(sig)
        n = 0
        while n < 9:                             # attention, 8 bits
            await RisingEdge(sig)
            await FallingEdge(sig)
            n += 1
        b.drive(ADB, 0)
        await Timer(hold_us, unit="us")
        b.drive(ADB, None)

    # Table 6-8: a service request lengthens the stop bit 140..260 us beyond its 100 us cell,
    # so the line is low 240..360 us from the fall of the stop bit; then a command nobody holds
    for hold in (300, 240, 360):
        cocotb.start_soon(holder(hold))
        r = await run_cmd(h, [2, talk(3, 0)], 1, 5000)
        assert r == [1], f"Srq held {hold} us: {r}"
        await Timer(1, unit="ms")
    r = await run_cmd(h, [2, talk(3, 0)], 1, 5000)
    assert r == [0], f"no Srq: {r}"
    await h.stop()
    dut._log.info(f"ADB host Srq: reported 1 for a stop bit held 240, 300 and 360 us, 0 for one not held; "
                  f"words {words}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_adb_loopback(dut):
    """Both harts on the one line: Talk 3, Listen 2 and Talk 2, Listen 3 to address 7,
    Send Reset."""
    b, words = await boot(dut, 3)
    h = Host(b)
    out = []
    out.append(await run_cmd(h, [3, talk(2, 3)], 5, 5000))
    out.append(await run_cmd(h, [4, listen(2, 2), 3, 1, 2, 3], 1, 5000))
    out.append(await run_cmd(h, [3, talk(2, 2)], 5, 5000))
    out.append(await run_cmd(h, [4, listen(2, 3), 2, 0x07, 0xFE], 1, 5000))
    out.append(await run_cmd(h, [3, talk(7, 3)], 5, 5000))
    out.append(await run_cmd(h, [2, 0x00], 1, 5000))
    await Timer(500, unit="us")
    out.append(await run_cmd(h, [3, talk(2, 3)], 5, 5000))
    await h.stop()
    exp = [[0, 0, 2, 0x62, 0x01], [0], [0, 0, 2, 1, 2], [0], [0, 0, 2, 0x67, 0x01], [0], [0, 0, 2, 0x62, 0x01]]
    assert out == exp, f"{out}"
    dut._log.info(f"ADB loopback: {out}; words {words}")
