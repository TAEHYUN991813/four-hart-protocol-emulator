# DMX512 규격 자료로 쓴 수신 모델과 모델 controller 로 512 slot 펌웨어(dmx512_tx.pe, dmx512_rx.pe)를 참조 모델과 RTL 에서 검증하는 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/dmx512.md), COCOTB_TEST_MODULES=test_dmx512.

The line rules are those of test_dmx.py, whose receiver model (`decode`) and transmitter
limits (`check_tx_packets`) judge the controller here: [AN] Microchip AN1076, Figure 1 and
Table 2, and [OLP] Open Lighting Project, timing table (1 to 512 slots after the start code;
a receiver must take a break of 88 us and a mark after break of 8 us). The packets the
fixture gets are built from Figure 1 in packet().

A packet of 512 slots lasts 22.7 ms, more than 5 minutes of the RTL simulator. The whole
packets at 250 kbit/s therefore run on the reference model of the core (iss_fast.py); the RTL
runs short packets at 250 kbit/s, compared with the model edge by edge, and whole packets
with 512 slots at four times the speed (BIT 25), from one core of the chip to the other.
Every test counts the slots seen on the line. Slots are counted from 1 as in the standard
(slot 0 is the start code); the named slots are checked in both ways of counting. Results
are printed as 'D512 ...' lines.
"""
import os
import random
import re
import sys

import cocotb
from cocotb.triggers import Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from iss_fast import FastCore  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402
import test_dmx as dmx  # noqa: E402

FWDIR = os.path.join(HERE, "..", "firmware")
T_FW = os.environ.get("D512_TX", os.path.join(FWDIR, "dmx512_tx.pe"))
R_FW = os.environ.get("D512_RX", os.path.join(FWDIR, "dmx512_rx.pe"))
OLD = os.path.join(FWDIR, "dmx.pe")
TX, RX = 0, 1
US = 50  # clocks
NS = 512
# Host interface (docs/dmx512.md)
NSLOT, BRK, MAB, MBB, NSLOTH, HOLD, SC = 0, 1, 2, 3, 4, 5, 0x1F
FADRH, FADRL, FCNT, FPKT, FALT, FERR, FCNTH, FOUT = 4, 5, 6, 7, 8, 9, 0x0C, 0x10
FAST = 4
FASTC = {"BIT": 25, "HALF": 12, "BRKDET": 500, "BRKREST": 262}  # everything at 1/4 of the time


def text(path):
    with open(path, encoding="utf8") as f:
        return f.read()


def universe(seed, n=NS):
    """Start code 0 and n slots. A slot differs from the slots 1, 2, 32, 128, 224, 225 and
    256 before it, so a value taken from a neighbour or a wrapped address shows."""
    rng, u = random.Random(seed), [0]
    for k in range(1, n + 1):
        near = {u[k - d] for d in (1, 2, 32, 128, 224, 225, 256) if k >= d}
        u.append(rng.choice([v for v in range(1, 256) if v not in near]))
    return u


def blocks(n, values):
    """FIFO messages that make universe byte n, n+1, ... the values (at most 256 each)."""
    out = []
    for i in range(0, len(values), 256):
        v = values[i:i + 256]
        out.append([(n + i) >> 8, (n + i) & 0xFF, len(v) & 0xFF] + v)
    return out


def judge(what, got, want):
    """Whole lists (start code first) equal; the message names the slots 0, 223, 224 and 511
    of the count from 0 (the first slot after the start code is 0) and the last one."""
    assert len(got) == len(want), f"{what}: {len(got) - 1} slots, not {len(want) - 1}"
    bad = [k for k in range(len(want)) if got[k] != want[k]]
    if bad:
        named = ", ".join(f"{k} {'wrong' if k + 1 in bad else 'right'}" for k in (0, 223, 224, 511) if k + 1 < len(want))
        raise AssertionError(f"{what}: {len(bad)} slots wrong; counted from 0: {named}")


def show(got):
    """The named slots, counted from 0 and from 1, for the log."""
    return " ".join(f"{k}:{got[k]:02x}" for k in (0, 1, 223, 224, 225, 256, 257, 511, 512) if k < len(got))


# ---------------------------------------------------------------- the line
class Edges(dmx.Line):
    """Recorded (clock, level) edges for test_dmx.decode, in ps; scale 4 for BIT 25."""

    def __init__(self, edges, scale=1):
        self.times = [0] + [c * CLK_PS * scale for c, _ in edges]
        self.levels = [1 - edges[0][1]] + [v for _, v in edges]


def whole(edges, now):
    """The end of what can be decoded: a low that is still going on may become a break."""
    return now if edges[-1][1] else edges[-1][0]


def packet(slots, start=0, brk=176, mab=12, bit=4, mtbs=0, mbb=100, bad_stop=None):
    """[AN] Figure 1 as (level, us): break, mark after break, start code, slots (start bit,
    8 bits LSB first, 2 stop bits), mark before break. bad_stop: slot with a low first stop
    bit."""
    s = [(0, brk), (1, mab)]
    for k, v in enumerate([start] + list(slots)):
        s += [(0, bit)] + [(v >> i & 1, bit) for i in range(8)] + [(0 if k == bad_stop else 1, bit), (1, bit + mtbs)]
    return s + [(1, mbb)]


def spec_mbb(n, brk, mab):
    """Mark before break (bits) that fills the packet to 1204 us, at least one bit."""
    return max(1, 301 - brk - mab - 11 * (n + 1))


# ---------------------------------------------------------------- the two files on the model
class Controller:
    def __init__(self, src, uni=None, n=NS, brk=0, mab=0, consts=None, old_layout=False, **kw):
        """uni: sent through the FIFO before the first packet (HOLD), or, with old_layout,
        written by the host where dmx.pe has slots 1 to 224."""
        w, lab = assemble(src, consts)
        self.scale = 100 // (consts or {}).get("BIT", 100)
        msg = blocks(0, uni) if uni and not old_layout else []
        self.set = {NSLOT: n & 0xFF, NSLOTH: n >> 8, BRK: brk, MAB: mab, HOLD: len(msg)}
        if old_layout:
            self.set.update({0x1F + k: v for k, v in enumerate(uni[:225])})
        self.c = FastCore(w, run=3, start1=lab["hart1"], data=self.set, **kw)
        self.c.host_out.extend(b for m in msg for b in m)
        self.load = 82 * sum(map(len, msg)) + 5000
        self.nn = n if 1 <= n <= NS else NS
        self.brk = 44 if brk == 0 else max(brk, 23)
        self.mab = 4 if mab == 0 else max(mab, 3)
        self.mbb = spec_mbb(self.nn, self.brk, self.mab)
        self.len = (self.brk + self.mab + 11 * (self.nn + 1) + self.mbb) * 200 // self.scale

    def packets(self, k):
        """Run until k packets are over; every whole packet on the line, judged by [AN]."""
        self.c.run_to(self.load + (k + 1) * self.len)
        return self.judge()

    def judge(self):
        e = self.c.edges[TX]
        assert len(e) > 1, "nothing on the line"
        pk, err = dmx.decode(Edges(e, self.scale), whole(e, self.c.now()) * CLK_PS * self.scale)
        dmx.check_tx_packets(pk, err, self.nn, None, "controller")
        bit = 4 * dmx.US
        for p in pk:
            assert (p["break"], p["mab"], p["mbb"]) == (self.brk * bit, self.mab * bit, self.mbb * bit), "break, MAB or MBB"
            assert p["b2b"] == self.len * CLK_PS * self.scale, "packet length"
            assert set(p["bits"]) == {bit} and set(p["mtbs"]) <= {0}, "bit time"
        assert self.c.late() == (0, 0), "late flag"
        return pk


class Fixture:
    def __init__(self, src, addr=1, count=NS, run=3, consts=None, **kw):
        w, lab = assemble(src, consts)
        self.scale = 100 // (consts or {}).get("BIT", 100)
        self.addr, self.nn = addr or 1, count if 1 <= count <= NS else NS
        self.c = FastCore(w, run=run, start1=lab["hart1"], drive={RX: 1}, data={
            FADRH: addr >> 8, FADRL: addr & 0xFF, FCNT: count & 0xFF, FCNTH: count >> 8}, **kw)
        self.t = 5000  # end of what is driven so far
        self.starts = 0

    def send(self, slots, **kw):
        self.t = max(self.t, self.c.now() + 1000)
        for lv, d in packet(slots, **kw):
            self.c.drive(round(self.t), RX, lv)
            self.t += d * US / self.scale

    def settle(self):
        self.c.run_to(round(self.t))

    def ask(self, k, n):
        self.c.host_out.extend([k >> 8, k & 0xFF, n & 0xFF])

    def read(self, k, n):
        """n channels from channel k through the FIFO, as a host gets them."""
        first = len(self.c.got)
        self.ask(k, n)
        end = self.c.now() + 200 * n + 5000
        while len(self.c.got) < first + n:
            assert self.c.now() < end, f"no answer to a request of {n} channels: {len(self.c.got) - first} bytes"
            self.c.run_to(self.c.now() + 500)
        return [v for _, v in self.c.got[first:first + n]]

    def channels(self):
        a = self.read(1, 256) + self.read(257, 256)
        assert a[:128] == self.c.mem(0x20, 128), "CAP_R and the FIFO disagree"
        assert a[:15] == self.c.mem(FOUT, 15), "0x10 to 0x1E and the FIFO disagree"
        return a

    def counters(self):
        return tuple(self.c.mem(FPKT, 3))

    def in_use(self):
        h, l = self.c.mem(FCNTH)[0], self.c.mem(FCNT)[0]
        return h << 8 | l


def expect(channels, addr, count, slots):
    """Channels after a packet: slot addr + k - 1 in channel k, up to the packet's end."""
    ch = list(channels)
    for k in range(count):
        if addr - 1 + k < len(slots):
            ch[k] = slots[addr - 1 + k]
    return ch


# ---------------------------------------------------------------- what is judged
def tx_full(src, consts=None, old_layout=False, seed=1, k=2):
    u = universe(seed)
    s = Controller(src, u, consts=consts, old_layout=old_layout)
    pk = s.packets(k)
    for p in pk:
        judge("packet", p["slots"], u)
    return s, pk


def rx_full(src, **kw):
    s, u = Fixture(src, 0, 0), universe(2)  # 0: address 1 and as many channels as it has
    s.send(u[1:], **kw)
    s.settle()
    assert s.in_use() == NS, f"the fixture takes {s.in_use()} channels, not {NS}"
    judge("channels", [0] + s.channels(), u)
    assert s.counters() == (1, 0, 0) and s.c.late() == (0, 0), s.counters()
    assert s.c.m.gpo == u[1] >> 2, "gpo is not channel 1, bits 7 to 2"
    return s, u


def rx_address(src, addr, count, n=NS):
    s = Fixture(src, addr, count)
    u = universe(addr + count, n)
    s.send(u[1:])
    s.settle()
    want = expect([0] * NS, s.addr, s.nn, u[1:])
    judge(f"address {addr}, {count} channels", [0] + s.channels(), [0] + want)
    assert s.in_use() == s.nn and s.counters() == (1, 0, 0), (s.in_use(), s.counters())
    return min(s.nn, NS + 1 - s.addr), want


# ---------------------------------------------------------------- on the model
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_d512_model(dut):
    """The judges themselves: a packet of 512 slots built from Figure 1 is read back whole by
    the receiver model; one with 511 slots, one wrong slot, or two slots swapped is not
    taken. The core model with and without skipped waits gives the same edges."""
    u = universe(3)

    def line(slots):
        t, e = 5000, []
        for lv, d in packet(slots) + [(0, 176), (1, 100)]:
            if not e or e[-1][1] != lv:
                e.append((t, lv))
            t += d * US
        pk, err = dmx.decode(Edges(e), t * CLK_PS)
        assert not err and len(pk) == 1
        return pk[0]["slots"]

    judge("model", line(u[1:]), u)
    for name, s in (("511 slots", u[1:-1]), ("slot 512 wrong", u[1:-1] + [u[-1] ^ 1]), ("two swapped", u[1:300] + [u[301], u[300]] + u[302:])):
        try:
            judge(name, line(s), u)
        except AssertionError as e:
            dut._log.info(f"D512 model: {e}")
        else:
            raise AssertionError(f"{name}: not caught")
    e = []
    for skip in (True, False):
        s = Controller(text(T_FW), u[:4], n=3, skip=skip)
        s.packets(1)
        f = Fixture(text(R_FW), 2, 3, skip=skip)
        f.send(u[1:6])
        f.settle()
        e.append((s.c.edges[TX], f.read(1, 4), f.c.got))
    assert e[0] == e[1] and e[0][1] == u[2:5] + [0], e[0][1]
    dut._log.info(f"D512 model: {len(u) - 1} slots read back; {len(e[0][0])} edges equal with and without skipped waits")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_d512_tx_full(dut):
    """512 slots loaded through the FIFO before the first packet: three whole packets, each
    slot, break, marks, bit times and packet length."""
    s, pk = tx_full(text(T_FW), k=3)
    assert len(pk) >= 3
    dut._log.info(f"D512 controller: {len(pk)} packets of {len(pk[0]['slots']) - 1} slots after the start code; "
                  f"slots {show(pk[0]['slots'])}; {dmx.summary(pk)}")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_d512_tx_lengths(dut):
    """Every kind of slot count: 1, around the 1204 us minimum (23 to 28), around 224 and 256,
    511, 512, and 0, 513 and 65535 (512); the break and the mark after break as in dmx.pe."""
    seen = []
    for n, brk, mab in ((1, 0, 0), (2, 23, 3), (23, 0, 0), (24, 0, 0), (25, 5, 1), (26, 23, 3), (27, 0, 0), (28, 0, 0),
                        (100, 255, 255), (223, 0, 0), (224, 0, 0), (225, 0, 0), (255, 0, 0), (256, 0, 0), (257, 0, 0),
                        (511, 0, 0), (512, 23, 3), (0, 0, 0), (513, 0, 0), (65535, 0, 0)):
        u = universe(n)
        s = Controller(text(T_FW), u, n, brk, mab)
        for p in s.packets(1):
            judge(f"NSLOT {n}", p["slots"], u[:s.nn + 1])
        use = s.c.mem(0, 5)
        assert use == [s.nn & 0xFF, s.brk, s.mab, s.mbb, s.nn >> 8], f"NSLOT {n}: settings in use {use}"
        seen.append(f"{n}:{s.nn}/{s.len / US:.0f}us")
    dut._log.info(f"D512 controller NSLOT:slots on the line/packet {' '.join(seen)}")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_d512_tx_updates(dut):
    """FIFO messages while the controller sends: across slots 224/225 and 256/257, the last
    slot, a message that runs past 512 (the rest dropped), messages beyond 512, the start
    code. The timing does not move and nothing else changes."""
    u = universe(7)
    s = Controller(text(T_FW), u)
    s.packets(1)
    r = random.Random(7)
    for n, k in ((222, 6), (255, 4), (512, 1), (510, 8), (513, 3), (767, 4), (1023, 2), (0xFFFF, 1), (0, 2), (100, 1)):
        v = [r.randrange(256) for _ in range(k)]
        for m in blocks(n, v):
            s.c.host_out.extend(m)
        for i, x in enumerate(v):
            if n + i <= NS:
                u[n + i] = x
    t = s.c.now() + 82 * 80  # all of them taken
    s.c.run_to(t + 2 * s.len + 1000)
    pk = s.judge()
    last = [p for p in pk if p["t"] > t * CLK_PS]
    assert last and not s.c.host_out
    for p in last:
        judge("after the updates", p["slots"], u)
    assert s.c.mem(0, 6) == [0, 44, 4, 1, 2, 0], s.c.mem(0, 6)
    dut._log.info(f"D512 controller updates: 10 messages while sending, {len(last)} later packet(s) right, {len(pk)} packets on time")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_d512_rx_full(dut):
    """Packets of 512 slots into 512 channels: the typical timing, the receiver minimums of
    [OLP], the bit times 3.92 and 4.02 us, marks between slots."""
    for name, kw in (("typical", {}), ("break 88, MAB 8 us", {"brk": 88, "mab": 8}), ("bit 3.92 us", {"bit": 3.92}),
                     ("bit 4.02 us", {"bit": 4.02}), ("88/8 us, bit 3.92 us", {"brk": 88, "mab": 8, "bit": 3.92}),
                     ("3 us between slots", {"mtbs": 3})):
        s, u = rx_full(text(R_FW), **kw)
        dut._log.info(f"D512 fixture {name}: {s.in_use()} channels right, slots {show(u)}")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_d512_rx_addresses(dut):
    """Start addresses and channel counts at the ends and across 224 and 256."""
    seen = []
    for addr, count in ((1, 1), (1, 15), (1, 16), (0, 0), (2, 511), (224, 2), (225, 32), (256, 2), (257, 256), (300, 512), (512, 1), (1, 513), (1, 256), (1, 257)):
        n, _ = rx_address(text(R_FW), addr, count)
        seen.append(f"{addr}/{count}:{n}")
    dut._log.info(f"D512 fixture address/channels:taken {' '.join(seen)}")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_d512_rx_packets(dut):
    """512 channels: a packet with another start code changes nothing, one of 300 slots
    changes 300, one with a framing error in slot 400 changes 399; a full one after each."""
    s = Fixture(text(R_FW))
    ch, cnt = [0] * NS, [0, 0, 0]
    for name, n, kw, add in (("full", 512, {}, (1, 0, 0)), ("start code 0xCC", 512, {"start": 0xCC}, (0, 1, 0)), ("300 slots", 300, {}, (1, 0, 0)),
                             ("full", 512, {}, (1, 0, 0)), ("stop bit of slot 400 low", 512, {"bad_stop": 400}, (1, 0, 1)), ("full", 512, {}, (1, 0, 0))):
        u = universe(sum(cnt) + 20, n)
        s.send(u[1:], **kw)
        s.settle()
        if "start" not in kw:
            ch = expect(ch, 1, NS, u[1:kw.get("bad_stop", n + 1)])
        cnt = [a + b for a, b in zip(cnt, add)]
        judge(name, [0] + s.channels(), [0] + ch)
        assert list(s.counters()) == cnt, (name, s.counters(), cnt)
    dut._log.info(f"D512 fixture packets: (FPKT, FALT, FERR) {tuple(cnt)}, 512 channels right after each of 6 packets")


STREAM = ("f_take: call f_rx\n        jz f_bad\n", "f_take: call f_rx\n        jz f_bad\n        txb r0\n")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_d512_rx_host_reads(dut):
    """Does a host that reads through the FIFO cost slots? The fixture hart never touches the
    FIFO, so: a host that reads all the time, one that asks and never reads, and none. Then,
    for comparison, a fixture that sends each slot to the FIFO itself: the longest pause of
    the host without a lost slot."""
    for host in ("none", "reads all the time", "asks and never reads"):
        s = Fixture(text(R_FW))
        old, lost, seen = [0] * NS, 0, [0, 0, 0]
        for k in range(2):
            u = universe(30 + k)
            s.send(u[1:])
            first = len(s.c.got)
            s.c.reading = host != "asks and never reads"
            asked = 0
            while s.c.now() < s.t:
                if host != "none" and not s.c.host_out and (s.c.reading and len(s.c.got) - first == 256 * asked or asked == 0):
                    s.ask(1 + 256 * (asked % 2), 256)
                    asked += 1
                s.c.run_to(min(s.c.now() + 2000, round(s.t)))
            for i, (_, v) in enumerate(s.c.got[first:]):
                j = i % NS
                seen[0 if v == u[1:][j] else 1 if v == old[j] else 2] += 1
            s.c.reading = True
            while len(s.c.got) - first < 256 * asked:
                s.c.run_to(s.c.now() + 2000)
            got = s.channels()
            lost += sum(a != b for a, b in zip(got, u[1:]))
            old = u[1:]
        assert lost == 0 and s.counters() == (2, 0, 0) and s.c.late() == (0, 0), (host, lost, s.counters())
        assert seen[2] == 0, f"{seen[2]} bytes neither of this packet nor of the one before"
        dut._log.info(f"D512 fixture, host {host}: 2 packets, {lost} of 1024 slots lost; bytes read during them: "
                      f"{seen[0]} of the packet, {seen[1]} of the one before, {seen[2]} others")

    def stream(pause):
        """Slots lost when the fixture hart sends every slot and the host pauses once."""
        s = Fixture(swap(text(R_FW), *STREAM), run=2)
        u = universe(40)
        s.send(u[1:])
        s.c.run_to(200 * 44 * US)
        s.c.reading = False
        s.c.run_to(s.c.now() + round(pause * US))
        s.c.reading = True
        s.settle()
        g = [v for _, v in s.c.got]
        return NS - next((i for i, (a, b) in enumerate(zip(g, u[1:])) if a != b), min(len(g), NS))

    lo, hi = 40, 1000
    assert stream(lo) == 0 and stream(hi) > 0
    while hi - lo > 4:
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if stream(mid) == 0 else (lo, mid)
    dut._log.info(f"D512 a fixture that sends the slots to the FIFO itself: a pause of the host of {lo:.0f} us loses none, "
                  f"{hi:.0f} us loses {stream(hi)} of the packet's 512")


# ---------------------------------------------------------------- the RTL
def clock():
    return round(get_sim_time("ps") / CLK_PS)


async def until(c):
    d = round(c) - clock()
    if d > 0:
        await Timer(d * CLK_PS, unit="ps")


async def record(line, store):
    while True:
        await Edge(line)
        store.append((clock(), int(line.value)))


async def wire(b):
    while True:
        b.drive(RX, b.level(TX))
        await Edge(b.line(TX))


def prog(cmd, words):
    return [cmd, 0] + [x for w in words for x in (w >> 8, w & 0xFF)]


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_d512_rtl_tx_250k(dut):
    """The controller at 250 kbit/s on the RTL: 3 slots, loaded through the FIFO while it sends;
    the edges are the model's to two clocks."""
    s = Controller(text(T_FW), n=3)
    w, lab = assemble(text(T_FW))
    b = Bench(dut)
    await b.start()
    await b.xfer([0x01, 0])
    await b.xfer(prog(0x10, w))
    await b.xfer([0x12, 0, 3, 0, 0, 0, 0, 0])
    await b.xfer([0x02, lab["hart1"]])
    await b.xfer([0x01, 4])
    e = []
    cocotb.start_soon(record(b.line(TX), e))
    await b.xfer([0x01, 3])
    t0 = clock()
    await until(t0 + 900 * US)
    m = blocks(1, [0xA5, 0x3C, 0x81])[0]
    await b.xfer([0x20] + m)
    s.c.run_to(900 * US)
    s.c.host_out.extend(m)
    end = 836 * US + 2 * 1204 * US + 300 * US
    s.c.run_to(end)
    await until(t0 + end)
    want = s.c.edges[TX]
    t1, f1 = (next(c for c, v in x if v == 0) for x in (e, want))  # the first break
    got, want = [(c - t1, v) for c, v in e if c >= t1], [(c - f1, v) for c, v in want if c >= f1]
    d = [a - c for (a, _), (c, _) in zip(got, want)]
    assert [v for _, v in got] == [v for _, v in want] and max(map(abs, d)) <= 2, (len(got), len(want), min(d), max(d))
    pk = s.judge()
    judge("RTL", pk[-1]["slots"], [0, 0xA5, 0x3C, 0x81])
    dut._log.info(f"D512 RTL controller 250 kbit/s: {len(got)} edges within {min(d)} to {max(d)} clocks of the model's, "
                  f"{len(pk)} packets, {dmx.summary(pk)}")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_d512_rtl_rx_250k(dut):
    """The fixture at 250 kbit/s on the RTL: the [OLP] minimum break and mark, 24 slots, start
    address 3; the channels through the FIFO, CAP_R and DATA_R."""
    w, lab = assemble(text(R_FW))
    b = Bench(dut)
    await b.start()
    b.drive(RX, 1)
    await b.xfer([0x01, 0])
    await b.xfer(prog(0x10, w))
    await b.xfer([0x12, FADRH, 0, 3, 0])
    await b.xfer([0x02, lab["hart1"]])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    u = universe(11, 24)
    t = clock() + 1000
    for lv, us in packet(u[1:], brk=88, mab=8, mbb=20):
        await until(t)
        b.drive(RX, lv)
        t += us * US
    await until(t)
    await b.xfer([0x20, 0, 1, 24])
    fifo = (await b.xfer([0x21] + [0] * 24))[1:]
    cap = (await b.xfer([0x32, 0] + [0] * 24))[2:]
    dat = (await b.xfer([0x13, FCNT] + [0] * 25))[2:]
    want = u[3:] + [0, 0]
    assert fifo == cap == want, (fifo, cap, want)
    assert dat[:4] == [0, 1, 0, 0] and dat[6] == 2 and dat[10:25] == want[:15], dat
    dut._log.info(f"D512 RTL fixture 250 kbit/s, break 88 us, MAB 8 us: 22 channels from slot 3 right in FIFO, CAP_R and DATA_R")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_d512_rtl_universe(dut):
    """512 slots on the RTL, all of the chip: the host loads core 0 through its FIFO, core 0
    sends (BIT 25, 1 Mbit/s), P0 is wired to P1, core 1 receives, and the host reads core 1
    through its FIFO during the packet and after it."""
    u = universe(12)
    wt, lt = assemble(text(T_FW), FASTC)
    wr, lr = assemble(text(R_FW), FASTC)
    msg = blocks(0, u)
    b = Bench(dut)
    await b.start()
    await b.xfer([0x01, 0])
    await b.xfer(prog(0x10, wt))
    await b.xfer(prog(0x14, wr))
    await b.xfer([0x12, 0, 0, 0, 0, 0, 0, len(msg)])
    await b.xfer([0x16, FADRH, 0, 1, 0])
    await b.xfer([0x02, lt["hart1"]])
    await b.xfer([0x04, lr["hart1"]])
    await b.xfer([0x01, 4])
    e = []
    cocotb.start_soon(record(b.line(TX), e))
    await b.xfer([0x01, 0x1B])
    cocotb.start_soon(wire(b))
    await until(clock() + 5000)
    await b.xfer([0x20] + [x for m in msg for x in m])
    t = clock()
    size = (44 + 4 + 11 * 513 + 1) * 50  # clocks
    during, k = [], 0
    while clock() < t + size - 30000:
        await b.xfer([0x22, k, 1, 0])  # channels 1 to 256, 257 to 512
        during += list(zip(range(256 * k + 1, 256 * k + 257), (await b.xfer([0x23] + [0] * 256))[1:]))
        k ^= 1
    new = sum(v == u[n] for n, v in during)
    assert all(v in (0, u[n]) for n, v in during), "a byte neither 0 nor of the packet"
    await until(t + size + 3000)
    got = [0]
    for k in (0, 1):
        await b.xfer([0x22, k, 1, 0])
        got += (await b.xfer([0x23] + [0] * 256))[1:]
    cnt = (await b.xfer([0x17, FPKT, 0, 0, 0]))[2:]
    judge("RTL, core 1", got, u)
    assert cnt[0] in (1, 2) and cnt[1:] == [0, 0], cnt
    await until(t + size + 12000)
    pk, err = dmx.decode(Edges(e, FAST), whole(e, clock()) * CLK_PS * FAST)
    dmx.check_tx_packets(pk, err, NS, u, "RTL, line")
    dut._log.info(f"D512 RTL universe: {len(pk)} packet(s) of {len(pk[0]['slots']) - 1} slots on the line, slots {show(pk[0]['slots'])}; "
                  f"512 channels right in core 1; {len(during)} bytes read during the packet ({new} already new), 0 slots lost")


# ---------------------------------------------------------------- controls
def swap(src, old, new, count=1):
    assert src.count(old) == count, (old, src.count(old))
    return src.replace(old, new)


def must_fail(dut, name, fn, *args, match, **kw):
    try:
        fn(*args, **kw)
    except AssertionError as e:
        assert re.search(match, str(e)), f"control {name}: failed elsewhere: {e}"
        dut._log.info(f"D512 control {name}: caught, {str(e)[:170]}")
        return
    raise AssertionError(f"control {name}: not caught by {fn.__name__}")


def updates_beyond(src):
    s = Controller(src, universe(8))
    s.c.run_to(s.load)
    s.c.host_out.extend(blocks(513, [0xEE] * 200)[0])
    s.packets(2)
    judge("messages beyond 512", s.judge()[-1]["slots"], universe(8))


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_d512_controls(dut):
    """The same judges on dmx.pe and on copies of the new files with one error each."""
    t, r, old = text(T_FW), text(R_FW), text(OLD)
    must_fail(dut, "dmx.pe as controller", tx_full, old, old_layout=True, match="224 slots, not 512")
    must_fail(dut, "dmx.pe as fixture", rx_full, old, match="takes 15 channels, not 512")
    wrap = swap(swap(t, "ldi r2, 0xFF          ; the byte before slot 1", "ldi r2, SC            ; the byte before slot 1"),
                "c_a1:   cmpi r3, 2\n        jnz c_a3\n        ldx r0, 2:[r2]", "c_a1:   ld r0, [r2]")
    must_fail(dut, "controller, 8-bit address 0x1F + n", tx_full, wrap, old_layout=True, match="0 right, 223 right, 224 wrong, 511 wrong")
    must_fail(dut, "controller, page bit ignored", tx_full, swap(t, "        jnz c_a3\n", "        nop\n"), match="224 right, 511 wrong")
    must_fail(dut, "controller, one slot late", tx_full, swap(t, "ldi r2, 0xFF          ; the byte before slot 1", "ldi r2, 0xFE          ; the byte before slot 1"),
              match="0 wrong, 223 wrong, 224 wrong, 511 wrong")
    must_fail(dut, "loader, one slot early", tx_full, swap(t, "l_n1:   addi r2, -1 ", "l_n1:   addi r2, -2 "), match="223 wrong, 224 wrong, 511 wrong")
    must_fail(dut, "controller, 511 slots", tx_full, swap(t, "        ldi r4, 0             ; 512, or more: 512\n        ldi r5, 2\n",
              "        ldi r4, 0xFF\n        ldi r5, 1\n"), match="511 slots, not 512")
    must_fail(dut, "controller, one stop bit", tx_full, swap(t, "c_s2:   twait\n", "c_s2:   nop\n"), match="stop bit|us into the slot")
    must_fail(dut, "loader stores beyond 512", updates_beyond, swap(t, "        cmpi r3, 1\n        jnz l_next\n        st r0, SC ", "        cmpi r3, 1\n        jnz l_p2\n        st r0, SC "), match="slots wrong")
    must_fail(dut, "fixture, page bit ignored", rx_full, swap(r, "        jnz f_p3\n", "        nop\n"), match="511 wrong")
    must_fail(dut, "fixture, one slot late", rx_address, swap(r, "        addi r5, -1           ; skip = address - 1", "        addi r5, 0            ; skip = address - 1"), 1, NS,
              match="0 wrong, 223 wrong, 224 wrong, 511 wrong")
    must_fail(dut, "reader, page bit ignored", rx_full, swap(r, "        jnz s_out\n        ldx r0, 3:[r2]", "        jnz s_out\n        ldx r0, 2:[r2]"), match="511 wrong")
