# Kvaser, Wikipedia, Renesas AN1990 의 SAE J1708/J1587 설명(2차 자료 세 곳)으로 쓴 독립 노드 모델로 j1708.pe 의 송신기(hart 0)와 수신기(hart 1)를 bit 시간 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/j1708.md), COCOTB_TEST_MODULES=test_j1708;
J1708_FW selects another firmware file (controls).

SAE J1708 and J1587 are sold by SAE and were not read. The model follows two public
secondary sources that agree: Kvaser, "Introduction to SAE J1708" and "Introduction to
SAE J1587" (kvaser.com), and Wikipedia, "SAE J1708":
- 9600 bit/s, characters of a start bit, eight data bits LSB first and a stop bit; the
  bus idles high and a low bit is dominant (RS-485 transceivers driven through the
  driver enable).
- A message: MID, data bytes, checksum; at most 21 bytes; the 8-bit sum of all its bytes
  is 0; no more than two bit times between its bytes.
- Every message has a priority 1 (highest) to 8; before it the bus is idle at least the
  bus access time, 10 bit times plus twice the priority. A node watches the bus while it
  sends the MID; when another MID wins, both wait a bus access time again.
A third public source, Renesas AN1990 Rev.0.00 (Feb 7, 2018), sections 3 to 5, gives the
same rules (2 to 21 characters, idle line of 10 high bits plus a priority delay of 2P bit
times, the driver enable as data so low is dominant) and the collision procedure: a node
that reads back a 0 for a 1 it sent keeps sending to the end of the MID character, then
relinquishes the bus and waits a bus access time; both nodes may detect it (Figures 5, 6).
- J1587: MID 128..255, PIDs 0..127 with one data byte, 128..191 with two, 192..253 with a
  count byte and that many bytes, 254 manufacturer specific, 255 an extended PID.
The host byte layout, the status codes and the data memory addresses come from the
firmware header. Results are printed as 'J1708 ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("J1708_FW", os.path.join(HERE, "..", "firmware", "j1708.pe"))
BUS = 0
C_SENT, C_COL, C_RX = 4, 5, 6
BIT_NS = 1e9 / 9600
BIT_CLK = 5208          # the firmware's 2604 ticks


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def checksum(msg):
    return -sum(msg) & 0xFF


def j1587_ok(msg):
    """PID layout of a J1587 message (MID, PIDs and data, checksum)."""
    i, end = 1, len(msg) - 1
    while i < end:
        pid = msg[i]
        if pid >= 254:
            return True
        i += 2 if pid < 128 else 3 if pid < 192 else 2 + msg[i + 1]
    return i == end


class Node:
    """A J1708 node at the logic level of the bus (open drain, low dominant)."""

    def __init__(self, b):
        self.b = b
        b.drive(BUS, None)
        self.ev = Edges(b, BUS)

    async def char(self, v, stop=1):
        bits = [0] + [v >> i & 1 for i in range(8)] + [stop]
        for x in bits:
            self.b.drive(BUS, None if x else 0)
            await Timer(round(BIT_NS), unit="ns")
        self.b.drive(BUS, None)

    async def message(self, msg, gap_bits=0.0):
        for k, v in enumerate(msg):
            await self.char(v)
            if gap_bits and k < len(msg) - 1:
                await Timer(round(gap_bits * BIT_NS), unit="ns")

    async def access(self, bits):
        """Wait until no character has been on the bus for `bits` bit times, counted from
        the end of the last stop bit (a fall outside a character is a start bit; the
        character ends 10 bit times after it); 2 us steps."""
        step, char_end, quiet = 100, 0, now_clk()
        while True:
            await ClockCycles(self.b.dut.clk, step)
            t, lv = now_clk(), self.b.level(BUS)
            if lv == 0:
                if t >= char_end:
                    char_end = t + 10 * BIT_CLK
                quiet = char_end
            elif t >= char_end and t - quiet >= bits * BIT_CLK:
                return

    async def checked(self, msg):
        """Send a message watching the MID (AN1990 section 5): on a 0 read for a 1 sent,
        finish the MID character and return False."""
        lost = False
        for k, x in enumerate([0] + [msg[0] >> i & 1 for i in range(8)] + [1]):
            self.b.drive(BUS, None if x else 0)
            await Timer(round(BIT_NS / 2), unit="ns")
            if 1 <= k <= 8 and x and not self.b.level(BUS):
                lost = True
            await Timer(round(BIT_NS / 2), unit="ns")
        self.b.drive(BUS, None)
        if lost:
            return False
        for v in msg[1:]:
            await self.char(v)
        return True

    def decode(self, t0=0):
        """Characters seen on the bus after t0 from the edge log: (start clock, byte)."""
        chars, ev = [], [(t, v) for t, v in self.ev.ev if t >= t0]
        lvl = lambda t: self._level(t)
        i = 0
        while i < len(ev):
            t, v = ev[i]
            if v == 0:
                byte = 0
                for k in range(8):
                    byte |= lvl(t + round((1.5 + k) * BIT_CLK)) << k
                stop = lvl(t + round(9.5 * BIT_CLK))
                chars.append((t, byte, stop))
                end = t + 10 * BIT_CLK - BIT_CLK // 2
                while i < len(ev) and ev[i][0] < end:
                    i += 1
                continue
            i += 1
        return chars

    def _level(self, t):
        return self.ev.level_at(t)


def messages(chars, gap_clk=3 * BIT_CLK):
    """Group characters: a new message after more than gap_clk from one stop bit's end."""
    out = []
    for t, v, s in chars:
        if out and t - out[-1][-1][0] - 10 * BIT_CLK <= gap_clk - BIT_CLK:
            out[-1].append((t, v, s))
        else:
            out.append([(t, v, s)])
    return out


async def run_cmd(h, cmd, n, timeout_us):
    h.out += cmd
    await h.wait_got(n, timeout_us)
    r = h.got[:n]
    del h.got[:n]
    return r


async def report(h, timeout_us=50000):
    """One receiver report: [status, n, n bytes]."""
    await h.wait_got(2, timeout_us)
    n = h.got[1]
    return await run_cmd(h, [], 2 + n, timeout_us)


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_j1708_tx(dut):
    """The transmitter against the model node: checksum, no gap between bytes, the idle
    time before each message 10 + 2 x priority bit times for priorities 1, 4, 8; bit
    times; arbitration lost to a model node starting together with a lower MID bit."""
    b = Bench(dut)
    await b.start()
    node = Node(b)
    words = len((await load(b, text(), 1))[0])
    h = Host(b)
    sent = []
    t_prev_end = None
    idle = {}
    for pri, msg in ((1, [128, 84, 0x40]), (4, [128, 190, 0x20, 0x4E, 84, 0x37]), (8, [136, 21, 0x55])):
        await Timer(1, unit="ms")
        t_cmd = now_clk()
        h.out += [pri, len(msg)] + msg
        await Timer(round((10 + 2 * pri + 4 + 10 * (len(msg) + 1)) * BIT_NS / 1000), unit="us")
        chars = node.decode(t_cmd)
        full = [v for _, v, _ in chars]
        assert full == msg + [checksum(msg)], f"priority {pri}: {full}"
        assert all(s == 1 for _, _, s in chars)
        gaps = [b2[0] - a[0] - 10 * BIT_CLK for a, b2 in zip(chars, chars[1:])]
        assert all(-10 <= g <= 20 for g in gaps), f"gaps {gaps}"
        idle[pri] = (chars[0][0] - t_cmd) / BIT_CLK
        assert idle[pri] >= 10 + 2 * pri, f"idle before priority {pri}: {idle[pri]:.2f} bit times"
        sent.append(full)
    # collision 1: a rival node starts with the chip's start bit; its MID 80h reads back
    # right (80h AND 88h = 80h), the chip loses at bit 3, finishes its MID, retries (P3)
    rmsg = [0x80, 84, 0x10, checksum([0x80, 84, 0x10])]
    won = []

    async def rival1():
        await FallingEdge(b.line(BUS))
        won.append(await node.checked(rmsg))
    t_arb = now_clk()
    cocotb.start_soon(rival1())
    h.out += [3, 2, 0x88, 0x05]
    await Timer(round((10 + 6 + 40 + 10 + 6 + 30 + 10) * BIT_NS / 1000), unit="us")
    chars = node.decode(t_arb)
    seq = [v for _, v, _ in chars]
    assert won == [True] and seq == rmsg + [0x88, 0x05, checksum([0x88, 0x05])], f"collision 1 {won} {seq}"
    assert all(s == 1 for _, _, s in chars)
    retry1 = (chars[4][0] - chars[3][0] - 10 * BIT_CLK) / BIT_CLK
    assert retry1 >= 10 + 6, f"retry after {retry1:.2f} bit times"
    # collision 2 (AN1990 Figures 5, 6): the rival's MID 91h (P5) against the chip's 88h
    # (P2): the rival loses at bit 0, the chip at bit 3; both finish the MID character, so
    # bit 4 is the chip's 0 (80h on the bus; 90h if the chip stopped at bit 3); the chip
    # goes first after 14 idle bit times, the rival after 20
    rmsg2 = [0x91, 84, 0x22, checksum([0x91, 84, 0x22])]
    tries = []

    async def rival2():
        await FallingEdge(b.line(BUS))
        ok = await node.checked(rmsg2)
        tries.append(ok)
        while not ok:
            await node.access(10 + 2 * 5)
            ok = await node.checked(rmsg2)
            tries.append(ok)
    await Timer(3, unit="ms")
    t_arb2 = now_clk()
    cocotb.start_soon(rival2())
    h.out += [2, 2, 0x88, 0x06]
    await Timer(round((14 + 40 + 20 + 40 + 20 + 40 + 10) * BIT_NS / 1000), unit="us")
    chars = node.decode(t_arb2)
    seq = [v for _, v, _ in chars]
    mine = [0x88, 0x06, checksum([0x88, 0x06])]
    assert tries == [False, True] and seq == [0x80] + mine + rmsg2, f"collision 2 {tries} {seq}"
    assert all(s == 1 for _, _, s in chars), "a stop bit missing"
    gap_chip = (chars[1][0] - chars[0][0] - 10 * BIT_CLK) / BIT_CLK
    gap_rival = (chars[4][0] - chars[3][0] - 10 * BIT_CLK) / BIT_CLK
    assert 14 <= gap_chip < 20 and gap_rival >= 20, f"retries {gap_chip:.2f} {gap_rival:.2f}"
    cnt = await h.mem(C_SENT, 2)
    assert cnt == [5, 2], f"sent, collisions {cnt}"
    # Busy bus: the host's packet arrives while another node's last character is on the bus,
    # after that character's last falling edge (checksum FFh: a start bit, then high to the
    # end). The bus access time (10 + 2 x 4 bit times) is idle time after the character,
    # so the chip's MID may start 18 bit times after the end of its stop bit at the
    # earliest. Judged at the end of the test.
    rmsg3 = [0x80, 84, 0x2D, 0xFF]
    assert checksum(rmsg3[:3]) == 0xFF
    await Timer(3, unit="ms")
    t_busy = now_clk()
    cocotb.start_soon(node.message(rmsg3))
    await Timer(round(31 * BIT_NS), unit="ns")           # one bit time into the last character
    h.out += [4, 2, 0x88, 0x07]
    await h.wait_sent(2000)
    t_taken = (now_clk() - t_busy) / BIT_CLK
    await Timer(round((9 + 18 + 30 + 10) * BIT_NS / 1000), unit="us")
    chars = node.decode(t_busy)
    seq3 = [v for _, v, _ in chars]
    idle3 = (chars[4][0] - chars[3][0] - 10 * BIT_CLK) / BIT_CLK if len(chars) > 4 else None
    await h.stop()
    assert await late(b) == (0, 0)
    dut._log.info(f"J1708 transmitter: 3 messages with checksums, no gap between bytes; idle before the MID "
                  f"{', '.join(f'P{p} {v:.2f}' for p, v in idle.items())} bit times (10 + 2P after the command); "
                  f"collision 1: the rival MID 80h read back right, the chip lost at bit 3, finished its MID and sent "
                  f"88h {retry1:.2f} bit times after the rival's message (16 for P3); collision 2: both lost, MID 80h "
                  f"on the bus with its stop bit, the chip (P2) again after {gap_chip:.2f} bit times, the rival (P5) "
                  f"after {gap_rival:.2f}; counters {cnt}; words {words}")
    assert seq3 == rmsg3 + [0x88, 0x07, checksum([0x88, 0x07])], f"busy bus: {seq3}"
    assert t_taken < 39, f"busy bus: the packet was taken {t_taken:.2f} bit times in, after the character"
    assert idle3 >= 10 + 2 * 4, (f"busy bus: the chip's MID {idle3:.2f} bit times after the other node's last "
                                 f"character (packet taken {t_taken:.2f} bit times into that 40-bit message), "
                                 f"want 18")
    dut._log.info(f"J1708 busy bus: the host packet was taken {t_taken:.2f} bit times into the other node's 40-bit "
                  f"message; the chip's MID started {idle3:.2f} bit times after its last character (18 for P4)")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_j1708_rx(dut):
    """The receiver against the model node: a J1587 message with 1-, 2- and n-byte PIDs,
    a 2 bit time gap inside a message, a 4 bit time gap splitting two, a bad checksum, a
    missing stop bit, 22 bytes, a wrong J1587 layout."""
    b = Bench(dut)
    await b.start()
    node = Node(b)
    words = len((await load(b, text(), 2))[0])
    h = Host(b)
    good = [128, 84, 0x40, 190, 0x20, 0x4E, 194, 3, 1, 2, 3]
    good += [checksum(good)]
    assert j1587_ok(good)
    res = []

    async def send(msg, **kw):
        await Timer(round(12 * BIT_NS / 1000), unit="us")
        await node.message(msg, **kw)

    await send(good)
    res.append(await report(h))
    await send(good, gap_bits=2.0)
    res.append(await report(h))
    two = [130, 21, 0x60]
    two += [checksum(two)]
    await node.message(two[:2])
    await Timer(round(4 * BIT_NS), unit="ns")
    await node.message(two[2:])
    r1 = await report(h)
    r2 = await report(h)
    bad = list(good)
    bad[3] ^= 1
    await send(bad)
    res.append(await report(h))
    await Timer(round(12 * BIT_NS / 1000), unit="us")
    await node.char(128)
    await node.char(84, stop=0)
    await node.char(0x40)
    r_fr = await report(h)
    long = [128] + [84, 0] * 10 + [0]
    long[-1] = checksum(long[:-1])
    await send(long)
    r_long = await report(h, 80000)
    lay = [128, 190, 0x20, 0x4E, 84]
    lay += [checksum(lay)]
    assert not j1587_ok(lay)
    await send(lay)
    r_lay = await report(h)
    await h.stop()
    assert res[0] == [0, len(good)] + good and res[1] == [0, len(good)] + good, f"good {res[:2]}"
    assert r1[:2] == [1, 2] and r2[:2] == [1, 2], f"split by 4 bit times: {r1} {r2}"
    assert res[2][0] == 1, f"checksum {res[2]}"
    assert r_fr[0] == 2, f"stop bit {r_fr}"
    assert r_long[:2] == [3, 21], f"22 bytes {r_long[:2]}"
    assert r_lay[0] == 4, f"layout {r_lay}"
    assert await late(b) == (0, 0)
    dut._log.info(f"J1708 receiver: J1587 message with PIDs 84, 190, 194 status 0, also with 2 bit times between bytes; "
                  f"4 bit times split one message into two (each status 1, checksum); bad checksum 1, missing stop bit 2, "
                  f"22 bytes 3 (21 kept), PID 84 without its byte 4; words {words}")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_j1708_loopback(dut):
    """Both harts on the one line: what hart 0 sends hart 1 receives."""
    b = Bench(dut)
    await b.start()
    words = len((await load(b, text(), 3))[0])
    h = Host(b)
    msg = [128, 84, 0x31, 190, 0x10, 0x27]
    r = await run_cmd(h, [2, len(msg)] + msg, 2 + len(msg) + 1, 80000)
    await h.stop()
    assert r == [0, len(msg) + 1] + msg + [checksum(msg)], f"{r}"
    dut._log.info(f"J1708 loopback: {r}; words {words}")
