# PlayStation 패드 링크의 콘솔 펌웨어(psx_host.pe)와 패드 펌웨어(psx_pad.pe)를 psx-spx 원문에서 쓴 패드·콘솔 모형으로 판정하는 cocotb 시험(블라인드 3 과제 psx_pad)
# SPDX-License-Identifier: Apache-2.0
"""Tests for the third blind round's pick `psx_pad`, both sides of the link:
firmware/psx_host.pe (the chip is the console) and firmware/psx_pad.pe (the chip is the
pad). Run from a private run directory with COCOTB_TEST_MODULES=test_psx_pad;
PSX_HOST_FW and PSX_PAD_FW select other firmware files (planted-bug controls).

The other side of the link is modelled here from the source of test/psx_pad_model.py
(psx-spx, no$psx v2.3), not from any firmware; every rule is judged afterwards on the
recorded edges by psx_pad_model.check_console, check_pad and check_idle.

Pins (both roles): P0 /SEL, P1 CLK, P2 CMD, P3 DAT, P4 /ACK. The console drives /SEL, CLK
and CMD; the pad pulls DAT and /ACK low or releases them (the bench's pull-up makes a
released line high, the Hi-Z of the source).

Host interface of firmware/psx_host.pe (the chip is the console), through the host FIFO:
- [0x42, mot0, mot1] -> one access with CMD 01h 42h 00h mot0 mot1 00h..., as many bytes
  as the ID asks; answer [0xA0, ID low, switches low, switches high, adc0..] (all bytes
  after 5Ah); [0xE1] when a byte other than the last got no /ACK within 100 us (no
  pad); [0xE2, byte] when the third byte read is not 5Ah.
Host interface of firmware/psx_pad.pe (the chip is the pad):
- data memory before the run (DATA_W): byte 0 the ID low byte (41h digital, 73h analog),
  1 and 2 the switches (low, high; 0 = pressed), 3 to 6 adc0 to adc3;
- [0x53, low, high] -> [0xA0]: new switches for the next access;
- [0x41, adc0, adc1, adc2, adc3] -> [0xA0]: new analog values;
- [0x4D] -> [0xA0, mot0, mot1, n]: the two MOT bytes of the last access to this pad and
  the number of accesses answered (modulo 256).
Tolerances the source does not give are the model's (its module text).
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
from psx_pad_model import (ACK, ANALOG, CLK, CMD, DAT, DIGITAL, SEL, check_console, check_idle,  # noqa: E402
                           check_pad, console_cmd, decode, pad_reply)
from test import Bench  # noqa: E402

HOST_FW = os.environ.get("PSX_HOST_FW", os.path.join(HERE, "..", "firmware", "psx_host.pe"))
PAD_FW = os.environ.get("PSX_PAD_FW", os.path.join(HERE, "..", "firmware", "psx_pad.pe"))
OK, E_NOPAD, E_ID = 0xA0, 0xE1, 0xE2


def text(path):
    with open(path, encoding="utf8") as f:
        return f.read()


class Recorder:
    """Every edge of the five lines, (ns, pin, level)."""

    def __init__(self, b):
        self.b, self.edges = b, []
        self.start = {p: b.level(p) for p in (SEL, CLK, CMD, DAT, ACK)}
        self.t0 = get_sim_time("ns")
        self.tasks = [cocotb.start_soon(self._watch(p)) for p in (SEL, CLK, CMD, DAT, ACK)]

    async def _watch(self, pin):
        line = self.b.line(pin)
        while True:
            await Edge(line)
            self.edges.append((get_sim_time("ns"), pin, int(line.value)))

    def accesses(self):
        acc, w = decode(self.edges, self.start)
        return acc, w


class PadModel:
    """A pad on the port (chip = console): answers an access that starts with 01h
    [C] with Hi-Z, ID low, 5Ah and the halfwords; DAT changed dat_delay after each
    falling edge of CLK, /ACK pulled low ack_after after the 8th rising edge for ack_ns,
    for every byte but the last it sends; acks = the set of byte numbers it acknowledges
    (None: all). Reads CMD at the rising edges."""

    def __init__(self, b, id_lo=DIGITAL, switches=0xFFFF, adc=(0x80,) * 4, ack_after=10_000,
                 ack_ns=3_000, dat_delay=200, acks=None, third=0x5A):
        self.b = b
        self.id_lo, self.switches, self.adc = id_lo, switches, adc
        self.ack_after, self.ack_ns, self.dat_delay, self.acks = ack_after, ack_ns, dat_delay, acks
        self.third = third
        self.cmds = []            # the CMD bytes of each access
        self.task = cocotb.start_soon(self.run())

    def stop(self):
        self.task.cancel()
        self.b.drive(DAT, None)
        self.b.drive(ACK, None)

    async def _ack(self):
        await Timer(self.ack_after, unit="ns")
        if self.b.level(SEL):
            return                    # the console gave up and deselected: no late /ACK
        self.b.drive(ACK, 0)
        await Timer(self.ack_ns, unit="ns")
        self.b.drive(ACK, None)

    async def run(self):
        b = self.b
        while True:
            await FallingEdge(b.line(SEL))
            reply = pad_reply(self.id_lo, self.switches, self.adc)
            reply[2] = self.third
            cmd, k, mine, byte, i = [], 0, True, 0, 0
            while True:
                fell = FallingEdge(b.line(CLK))
                if await First(fell, RisingEdge(b.line(SEL))) is not fell:
                    break                 # /SEL high: the access is over
                if mine and 0 < k < len(reply):
                    await Timer(self.dat_delay, unit="ns")
                    b.drive(DAT, 0 if not (reply[k] >> i) & 1 else None)
                await RisingEdge(b.line(CLK))
                byte |= b.level(CMD) << i
                i += 1
                if i < 8:
                    continue
                cmd.append(byte)
                if k == 0 and byte != 0x01:
                    mine = False          # 81h: a memory card access, not for the pad
                if mine and k + 1 < len(reply) and (self.acks is None or k in self.acks):
                    cocotb.start_soon(self._ack())
                k, byte, i = k + 1, 0, 0
            b.drive(DAT, None)
            self.cmds.append(cmd)


class ConsoleModel:
    """A console on the port (chip = pad): /SEL low, sel_delay, then per byte 8 CLK
    cycles of half ns with CMD set after the falling edge, DAT read at the rising edge;
    after a byte it waits up to 100 us for /ACK [S] and goes on gap ns after /ACK
    rises; it ends the access when no /ACK comes, or after `n` bytes."""

    def __init__(self, b, half=2_000, sel_delay=20_000, gap=3_000):
        self.b, self.half, self.sel_delay, self.gap = b, half, sel_delay, gap
        b.drive(SEL, 1)
        b.drive(CLK, 1)
        b.drive(CMD, 1)

    async def access(self, cmd):
        b, h = self.b, self.half
        b.drive(SEL, 0)
        await Timer(self.sel_delay, unit="ns")
        got, acked = [], 0
        for k, byte in enumerate(cmd):
            v = 0
            for i in range(8):
                b.drive(CLK, 0)
                await Timer(100, unit="ns")
                b.drive(CMD, (byte >> i) & 1)
                await Timer(h - 100, unit="ns")
                b.drive(CLK, 1)
                v |= b.level(DAT) << i
                await Timer(h, unit="ns")
            got.append(v)
            if k + 1 == len(cmd):
                break
            t0 = get_sim_time("ns")
            while b.level(ACK) == 1 and get_sim_time("ns") - t0 < 100_000:
                await Timer(100, unit="ns")
            if b.level(ACK) == 1:
                break
            acked += 1
            while b.level(ACK) == 0 and get_sim_time("ns") - t0 < 200_000:
                await Timer(100, unit="ns")
            await Timer(self.gap, unit="ns")
        b.drive(CMD, 1)
        await Timer(5_000, unit="ns")
        b.drive(SEL, 1)
        await Timer(20_000, unit="ns")
        return got, acked


async def start_host(dut, **pad):
    b = Bench(dut)
    await b.start()
    rec = Recorder(b)
    p = PadModel(b, **pad) if pad.pop("present", True) else None
    await load(b, text(HOST_FW), 1)
    return b, rec, p


async def start_pad(dut, id_lo=DIGITAL, switches=0xFFFF, adc=(0x80,) * 4, **con):
    b = Bench(dut)
    await b.start()
    c = ConsoleModel(b, **con)
    rec = Recorder(b)
    data = {0: id_lo, 1: switches & 0xFF, 2: switches >> 8}
    data.update({3 + i: v for i, v in enumerate(adc)})
    await load(b, text(PAD_FW), 1, data=data)
    await Timer(20, unit="us")
    return b, rec, c


async def ask(b, cmd, n, ms=5):
    await b.send(cmd)
    return await b.recv(n, timeout_ms=ms)


def judge_console(rec, n_acks):
    acc, w = rec.accesses()
    assert len(acc) == len(n_acks), (acc, n_acks)
    for a, n in zip(acc, n_acks):
        check_console(a, w, n_ack=n)
    check_idle(w, 0, float("inf"))
    return acc


# --- the chip is the console ---------------------------------------------------------------
@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_psx_pad_model(dut):
    """The model alone against its source (byte orders, ID lengths, each timing rule
    broken once on a synthetic waveform); no firmware involved."""
    from psx_pad_model import selftest
    dut._log.info(selftest())


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_psx_host_digital(dut):
    """Digital pad 5A41h [C, D]: Start and Select pressed (FFF6h), then Square and Up
    (7FEFh); MOT bytes 00h FFh and 40h 01h reach the pad at bytes 3 and 4; every access
    keeps the console rules (CLK 2 us halves, 15 us after /SEL, CMD steady at the rising
    edges, next byte after /ACK) and the pad answered 5 bytes."""
    b, rec, p = await start_host(dut, switches=0xFFF6)
    assert await ask(b, [0x42, 0x00, 0xFF], 4) == [OK, 0x41, 0xF6, 0xFF]
    p.switches = 0x7FEF
    assert await ask(b, [0x42, 0x40, 0x01], 4) == [OK, 0x41, 0xEF, 0x7F]
    assert p.cmds == [console_cmd((0x00, 0xFF)), console_cmd((0x40, 0x01))], p.cmds
    acc = judge_console(rec, [4, 4])
    dut._log.info(f"psx host digital: {len(acc)} accesses, first CLK "
                  f"{(acc[0].falls[0][0] - acc[0].t_sel) / 1000:.1f} us after /SEL, access "
                  f"{(acc[0].t_rel - acc[0].t_sel) / 1000:.1f} us long")


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_psx_host_analog(dut):
    """Analog pad 5A73h [C, D]: three halfwords, 9 bytes in all; the console reads the
    switches and adc0 to adc3 (right X, right Y, left X, left Y) and stops after them."""
    b, rec, p = await start_host(dut, id_lo=ANALOG, switches=0xBFFD, adc=(0x00, 0xFF, 0x80, 0x3C))
    assert await ask(b, [0x42, 0x00, 0x00], 8) == [OK, 0x73, 0xFD, 0xBF, 0x00, 0xFF, 0x80, 0x3C]
    assert p.cmds == [console_cmd((0, 0), ANALOG)], p.cmds
    judge_console(rec, [8])


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_psx_host_ack_boundary(dut):
    """/ACK at the limits of [S]: 95 us after the byte and 2.1 us wide is read; DAT set
    1.5 us after the falling edge (0.5 us before the rising edge) is read; an /ACK 105 us
    late is no connection (E1h) with /SEL released; no /ACK at all to 01h is E1h; a
    third byte other than 5Ah is E2h."""
    b, rec, p = await start_host(dut, ack_after=95_000, ack_ns=2_100, dat_delay=1_500, switches=0xFF7F)
    assert await ask(b, [0x42, 0, 0], 4, ms=10) == [OK, 0x41, 0x7F, 0xFF]
    p.ack_after = 105_000
    assert await ask(b, [0x42, 0, 0], 1, ms=10) == [E_NOPAD]
    p.ack_after, p.acks = 10_000, set()
    assert await ask(b, [0x42, 0, 0], 1, ms=10) == [E_NOPAD]
    p.acks, p.third = None, 0x5B
    assert await ask(b, [0x42, 0, 0], 2, ms=10) == [E_ID, 0x5B]
    acc, w = rec.accesses()
    assert len(acc) == 4, acc
    check_console(acc[0], w, n_ack=4)
    check_console(acc[1], w)
    check_console(acc[2], w, n_ack=0)
    check_idle(w, 0, float("inf"))
    assert len(acc[1].cmd) == 1 and len(acc[2].cmd) == 1, (acc[1], acc[2])
    dut._log.info(f"psx host /ACK: 95 us read; 105 us and none -> E1h, /SEL released "
                  f"{(acc[1].t_rel - acc[1].rises[-1][-1]) / 1000:.1f} us after the byte")


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_psx_host_no_pad(dut):
    """Nothing on the port: DAT and /ACK stay high, the first byte gets no /ACK, E1h."""
    b, rec, _ = await start_host(dut, present=False)
    assert await ask(b, [0x42, 0, 0], 1, ms=10) == [E_NOPAD]
    judge_console(rec, [0])


# --- the chip is the pad -----------------------------------------------------------------------
@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_psx_pad_digital(dut):
    """The chip as a digital pad 5A41h: Hi-Z, 41h, 5Ah, switches FFFEh (Select pressed);
    switches changed by the host to 6FFFh between accesses; the MOT bytes and the
    access count read back; an 81h (memory card) access is not answered: no /ACK, DAT
    released. Every access keeps the pad rules (DAT changes only while CLK is low,
    /ACK > 2 us within 100 us, none after the last byte)."""
    b, rec, c = await start_pad(dut, switches=0xFFFE)
    got, n = await c.access(console_cmd((0x12, 0x34)))
    assert got == pad_reply(DIGITAL, 0xFFFE) and n == 4, ([hex(x) for x in got], n)
    assert await ask(b, [0x53, 0xFF, 0x6F], 1) == [OK]
    got, n = await c.access(console_cmd((0x00, 0x00)))
    assert got == pad_reply(DIGITAL, 0x6FFF) and n == 4, ([hex(x) for x in got], n)
    got, n = await c.access([0x81, 0x52, 0x00, 0x00])
    assert got[0] == 0xFF and n == 0, ([hex(x) for x in got], n)
    assert await ask(b, [0x4D], 4) == [OK, 0x00, 0x00, 2]
    acc, w = rec.accesses()
    assert len(acc) == 3, acc
    for a, r in zip(acc, (5, 5, 0)):
        check_pad(a, w, r)
    check_idle(w, 0, float("inf"))
    ack = [(f2 - f1) for a in acc for f1, f2 in a.acks]
    dut._log.info(f"psx pad digital: /ACK widths {min(ack)}..{max(ack)} ns, first /ACK "
                  f"{(acc[0].acks[0][0] - acc[0].rises[0][-1]) / 1000:.2f} us after byte 0")


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_psx_pad_analog(dut):
    """The chip as an analog pad 5A73h: 9 bytes with adc0..adc3 from data memory, then
    new analog values from the host; MOT bytes read back."""
    b, rec, c = await start_pad(dut, id_lo=ANALOG, switches=0xFFFF, adc=(0x80, 0x7F, 0x01, 0xFE))
    got, n = await c.access(console_cmd((0xAA, 0x55), ANALOG))
    assert got == pad_reply(ANALOG, 0xFFFF, (0x80, 0x7F, 0x01, 0xFE)) and n == 8, [hex(x) for x in got]
    assert await ask(b, [0x41, 0x10, 0x20, 0x30, 0x40], 1) == [OK]
    got, n = await c.access(console_cmd((0, 0), ANALOG))
    assert got == pad_reply(ANALOG, 0xFFFF, (0x10, 0x20, 0x30, 0x40)) and n == 8, [hex(x) for x in got]
    assert await ask(b, [0x4D], 4) == [OK, 0x00, 0x00, 2]
    acc, w = rec.accesses()
    for a in acc:
        check_pad(a, w, 9)
    check_idle(w, 0, float("inf"))


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_psx_pad_boundary(dut):
    """The console at the edges the pad must meet: CLK halves of 1.6 us (the fastest the
    model allows) and of 2.4 us; the first byte 4 us after /SEL ([P]: digital pads work
    without the delay); the next byte 1 us after /ACK rises; two accesses 50 us apart.
    Every reply right and every pad rule kept."""
    b, rec, c = await start_pad(dut, switches=0xEDCB)
    rows = []
    for half, sel_delay, gap in ((1_600, 4_000, 1_000), (2_400, 4_000, 1_000), (2_000, 20_000, 1_000)):
        c.half, c.sel_delay, c.gap = half, sel_delay, gap
        got, n = await c.access(console_cmd((0, 0)))
        rows.append((half, sel_delay, [hex(x) for x in got], n))
        assert got == pad_reply(DIGITAL, 0xEDCB) and n == 4, rows[-1]
        await Timer(30, unit="us")
    acc, w = rec.accesses()
    for a in acc:
        check_pad(a, w, 5)
    check_idle(w, 0, float("inf"))
    dut._log.info(f"psx pad boundary (half ns, /SEL to CLK ns, reply, acks): {rows}")
