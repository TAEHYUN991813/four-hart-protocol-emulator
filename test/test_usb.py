# USB low-speed 송수신 펌웨어(usb_ls.pe)를 사양서 기반의 독립 선로 모델로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run: make -B COCOTB_TEST_MODULES=test_usb

The line model below is written from the USB 2.0 specification, not from the firmware:
  NRZI 7.1.8, bit stuffing 7.1.9 / 7.1.9.1, SYNC 7.1.10, EOP 7.1.7.4.1 and 7.1.13.2.1,
  data rate 7.1.11 / Table 7-10, CRC5 / CRC16 8.3.5, token format 8.4.1.
CRC examples are the published ones from the USB-IF white paper "Cyclic Redundancy
Checks in USB" (crcdes.pdf), given there as NRZ bit strings in wire order.
Results are printed as 'USB ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Edge, First, ReadOnly, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peasm import assemble  # noqa: E402

CLK_PS = 20000
SPI_HALF = 4  # clk/8, the fastest host SPI
DP, DM = 0, 1
T_BIT = 1e12 / 1.5e6  # 666666.67 ps
FW = os.environ.get("USB_FW", os.path.join(HERE, "..", "firmware", "usb_ls.pe"))

# ---------------------------------------------------------------- line model (spec)
J, K, SE0 = "J", "K", "0"
LEVELS = {J: (0, 1), K: (1, 0), SE0: (0, 0)}  # (D+, D-), low-speed: Table 7-2
SYNC_BITS = [0, 0, 0, 0, 0, 0, 0, 1]  # 7.1.10: KJKJKJKK after NRZI


def bits_lsb(data):
    return [(b >> i) & 1 for b in data for i in range(8)]


def crc5(bits):
    """8.3.5 / 8.3.5.1: seed all ones, G = 00101b, send inverted, MSb first."""
    rem = 0x1F
    for b in bits:
        top = (rem >> 4) & 1
        rem = (rem << 1) & 0x1F
        if top ^ b:
            rem ^= 0x05
    return [((rem ^ 0x1F) >> (4 - i)) & 1 for i in range(5)]


def crc16(bits):
    """8.3.5.2: seed all ones, G = 1000000000000101b, send inverted, MSb first."""
    rem = 0xFFFF
    for b in bits:
        top = (rem >> 15) & 1
        rem = (rem << 1) & 0xFFFF
        if top ^ b:
            rem ^= 0x8005
    return [((rem ^ 0xFFFF) >> (15 - i)) & 1 for i in range(16)]


def pack_lsb(bits):
    assert len(bits) % 8 == 0
    return [sum(bits[i + j] << j for j in range(8)) for i in range(0, len(bits), 8)]


def token(pid, addr, endp):
    field = [(addr >> i) & 1 for i in range(7)] + [(endp >> i) & 1 for i in range(4)]
    return [pid | ((~pid & 0xF) << 4)] + pack_lsb(field + crc5(field))


def data_packet(pid, payload):
    return [pid | ((~pid & 0xF) << 4)] + list(payload) + pack_lsb(crc16(bits_lsb(payload)))


def stuff(bits):
    """7.1.9: a 0 after every six consecutive 1s, counting from the SYNC."""
    out, ones = [], 0
    for b in bits:
        out.append(b)
        ones = ones + 1 if b else 0
        if ones == 6:
            out.append(0)
            ones = 0
    return out


def encode(packet):
    """Bus states, one per bit time, from SYNC to the J after EOP (7.1.7.4.1)."""
    state, states = J, []
    for b in stuff(SYNC_BITS + bits_lsb(packet)):
        if b == 0:
            state = K if state == J else J
        states.append(state)
    return states + [SE0, SE0, J]


def decode(states):
    """Inverse of encode with checks. Returns (packet bytes, stuffed bit count)."""
    end = states.index(SE0)
    assert states[end:end + 3] == [SE0, SE0, J], f"EOP {states[end:end + 3]}"
    prev, raw = J, []
    for s in states[:end]:
        raw.append(1 if s == prev else 0)
        prev = s
    data, ones, nstuff, i = [], 0, 0, 0
    while i < len(raw):
        data.append(raw[i])
        ones = ones + 1 if raw[i] else 0
        if ones == 6:
            assert i + 1 < len(raw) and raw[i + 1] == 0, "missing stuffed bit"
            i += 1
            nstuff += 1
            ones = 0
        i += 1
    assert data[:8] == SYNC_BITS, f"SYNC {data[:8]}"
    assert (len(data) - 8) % 8 == 0, f"{len(data) - 8} bits after SYNC"
    return pack_lsb(data[8:]), nstuff


def nrz_string(s):
    """crcdes.pdf packet string: SYNC, fields in wire order, then XX1 (EOP)."""
    assert s.startswith("00000001") and s.endswith("XX1")
    return pack_lsb([int(c) for c in s[8:-3]])


# crcdes.pdf "Examples of CRC computation"
PUB_SETUP = nrz_string("00000001101101001010100011110111XX1")  # setup addr 15 endp e
PUB_OUT = nrz_string("00000001100001110101110010111100XX1")  # out addr 3a endp a
PUB_IN = nrz_string("00000001100101100000111001001110XX1")  # in addr 70 endp 4
PUB_DATA0 = nrz_string(
    "0000000111000011000000001000000001000000110000001111011101011110XX1")  # 00 01 02 03
PUB_DATA1 = nrz_string(
    "0000000111010010110001001010001011100110100100010111000000111000XX1")  # 23 45 67 89

PID_OUT, PID_IN, PID_SETUP, PID_DATA0, PID_DATA1 = 0x1, 0x9, 0xD, 0x3, 0xB


def model_self_check():
    assert token(PID_SETUP, 0x15, 0xE) == PUB_SETUP
    assert token(PID_OUT, 0x3A, 0xA) == PUB_OUT
    assert token(PID_IN, 0x70, 0x4) == PUB_IN
    assert data_packet(PID_DATA0, [0, 1, 2, 3]) == PUB_DATA0
    assert data_packet(PID_DATA1, [0x23, 0x45, 0x67, 0x89]) == PUB_DATA1
    for p in (PUB_SETUP, PUB_DATA1, data_packet(PID_DATA0, [0xFF] * 8)):
        assert decode(encode(p))[0] == p


model_self_check()


# ---------------------------------------------------------------- bench
class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.ui = 0b00000010
        self.oe = 0
        self.out = 0

    async def start(self):
        dut = self.dut
        cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
        dut.ena.value = 1
        dut.ui_in.value = self.ui
        self.line(J)  # the far end holds the idle J (its pull-up)
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)

    def line(self, state):
        dp, dm = LEVELS[state]
        self.oe = 0b11
        self.out = dp | (dm << 1)
        self.dut.ext_oe.value = self.oe
        self.dut.ext_out.value = self.out

    def bus(self):
        v = int(self.dut.uio_in.value)
        return {(0, 1): J, (1, 0): K, (0, 0): SE0}.get((v & 1, (v >> 1) & 1), "1")

    async def _sck(self, level):
        self.ui = (self.ui & ~1) | level
        self.dut.ui_in.value = self.ui
        await ClockCycles(self.dut.clk, SPI_HALF)

    async def xfer(self, data):
        dut = self.dut
        self.ui &= ~2
        dut.ui_in.value = self.ui
        await ClockCycles(dut.clk, SPI_HALF)
        rx = []
        for byte in data:
            value = 0
            for bit in range(7, -1, -1):
                self.ui = (self.ui & ~4) | (4 if (byte >> bit) & 1 else 0)
                dut.ui_in.value = self.ui
                await ClockCycles(dut.clk, SPI_HALF)
                value = (value << 1) | (int(dut.uo_out.value) & 1)
                await self._sck(1)
                await self._sck(0)
            rx.append(value)
        self.ui |= 2
        dut.ui_in.value = self.ui
        await ClockCycles(dut.clk, SPI_HALF)
        return rx

    async def run_program(self, text):
        words, labels = assemble(text)
        await self.xfer([0x01, 0])
        await self.xfer([0x10, 0] + [x for w in words for x in (w >> 8, w & 0xFF)])
        await self.xfer([0x02, labels.get("hart1", 0)])
        await self.xfer([0x01, 4])
        await self.xfer([0x01, 1])
        return words

    async def counts(self):
        """Short STATUS read: (bytes waiting for the core, bytes waiting for the host)."""
        c = (await self.xfer([0x03, 0, 0, 0, 0]))[4]
        return (c >> 4) & 7, c & 7

    async def send_stream(self, data):
        """Keep the core FIFO topped up: poll, then write all free slots in one burst."""
        data = list(data)
        while data:
            free = 4 - (await self.counts())[0]
            if free:
                await self.xfer([0x20] + data[:free])
                data = data[free:]

    async def recv(self, n, timeout_us=2000):
        got = []
        deadline = get_sim_time("us") + timeout_us
        while len(got) < n:
            assert get_sim_time("us") < deadline, f"timeout, got {[hex(x) for x in got]}"
            k = (await self.counts())[1]
            if k:
                got += (await self.xfer([0x21] + [0] * k))[1:]
        return got


async def load(dut, fw=FW):
    b = Bench(dut)
    await b.start()
    with open(fw, encoding="utf8") as f:
        words = await b.run_program(f.read())
    dut._log.info(f"USB firmware {len(words)} words")
    return b


# ---------------------------------------------------------------- TX
async def capture_tx(b, stop):
    """Bus state changes with ps time stamps, plus the time the chip releases the pins."""
    dut = b.dut
    changes, release = [], []
    last = b.bus()
    while not stop["done"]:
        await First(Edge(dut.p0), Edge(dut.p1), Edge(dut.uio_oe))
        await ReadOnly()
        now = get_sim_time("ps")
        s = b.bus()
        if s != last:
            changes.append((now, s))
            last = s
        if (int(dut.uio_oe.value) & 3) == 0 and changes:
            release.append(now)
            if changes[-1][1] == J:
                stop["done"] = True
    return changes, release


def analyse_tx(changes, release):
    """Rebuild one state per bit from edge times (nominal bit time), then decode."""
    t0 = changes[0][0]
    assert changes[0][1] == K, "SOP must be J to K"
    states, idx, edges = [], 0, []
    for (t, s), (tn, _) in zip(changes, changes[1:] + [(release[0], None)]):
        n = round((tn - t) / T_BIT)
        assert n >= 1, f"short state {tn - t} ps"
        edges.append((t, idx))
        states += [s] * n
        idx += n
    edges.append((release[0], idx))
    packet, nstuff = decode(states)
    end = states.index(SE0)
    se0_t = [t for t, i in edges if i == end][0]
    j_t = [t for t, i in edges if i == end + 2][0]
    span_t, span_n = j_t - t0, end + 2
    rate_err = (T_BIT * span_n / span_t - 1) * 100
    grid = max(abs(t - (t0 + i * T_BIT)) for t, i in edges[:-1])
    # best-fit line through all edges (phase and period free)
    n = len(edges) - 1
    xs, ys = [i for _, i in edges[:-1]], [t for t, _ in edges[:-1]]
    mx, my = sum(xs) / n, sum(ys) / n
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    fit = max(abs(y - (my + slope * (x - mx))) for x, y in zip(xs, ys))
    interval = max(abs((t2 - t1) - (i2 - i1) * T_BIT)
                   for (t1, i1), (t2, i2) in zip(edges[:-1], edges[1:-1]))
    # data transitions (before the SE0 of the EOP): consecutive and paired (USB 2.0
    # 7.1.13.1.1: J-to-K to the next J-to-K, so every second transition), as interval minus
    # N bit times
    data = [(t, i) for t, i in edges[:-1] if i < end]
    cons = max(abs((t2 - t1) - (i2 - i1) * T_BIT) for (t1, i1), (t2, i2) in zip(data, data[1:]))
    paired = max(abs((t2 - t1) - (i2 - i1) * T_BIT) for (t1, i1), (t2, i2) in zip(data, data[2:]))
    return dict(packet=packet, nstuff=nstuff, rate_err=rate_err, grid_ns=grid / 1000,
                fit_ns=fit / 1000, interval_ns=interval / 1000, se0_ns=(j_t - se0_t) / 1000,
                j_ns=(release[0] - j_t) / 1000, bits=idx, cons_ns=cons / 1000,
                paired_ns=paired / 1000)


async def tx_packet(b, packet):
    stop = {"done": False}
    mon = cocotb.start_soon(capture_tx(b, stop))
    await b.send_stream([len(packet)] + packet)
    deadline = get_sim_time("us") + 400
    while not stop["done"]:
        assert get_sim_time("us") < deadline, "no end of packet"
        await ClockCycles(b.dut.clk, 50)
    changes, release = await mon
    return analyse_tx(changes, release)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_usb_tx(dut):
    b = await load(dut)
    cases = [
        ("SETUP 15/e", PUB_SETUP),
        ("ACK", [0xD2]),
        ("DATA1 23..89", PUB_DATA1),
        ("DATA0 8xFF", data_packet(PID_DATA0, [0xFF] * 8)),  # 11 bytes, stuffing
        ("DATA0 7E..", data_packet(PID_DATA0, [0x7E, 0xFC, 0x3F, 0xFF, 0x00, 0x80, 0x01, 0xFE])),
    ]
    worst = {"rate": 0, "grid": 0, "fit": 0, "interval": 0}
    for name, packet in cases:
        r = await tx_packet(b, packet)
        dut._log.info(
            f"USB TX {name}: {len(packet)} B, {r['bits']} bits, {r['nstuff']} stuffed, "
            f"rate err {r['rate_err']:+.4f} %, edge vs nominal grid {r['grid_ns']:.1f} ns, "
            f"vs best fit {r['fit_ns']:.1f} ns, interval err {r['interval_ns']:.1f} ns, "
            f"SE0 {r['se0_ns']:.0f} ns, J {r['j_ns']:.0f} ns")
        assert r["packet"] == packet, f"{name}: sent {packet} decoded {r['packet']}"
        assert 1250 <= r["se0_ns"] <= 1500, "TLEOPT, Table 7-10"
        assert abs(r["j_ns"] - T_BIT / 1000) < 30, "J for one bit time, 7.1.7.4.1"
        assert abs(r["rate_err"]) < 1.5, "TLDRATE, 7.1.11"
        assert r["grid_ns"] <= 27 and r["interval_ns"] <= 27
        worst["rate"] = max(worst["rate"], abs(r["rate_err"]))
        worst["grid"] = max(worst["grid"], r["grid_ns"])
        worst["fit"] = max(worst["fit"], r["fit_ns"])
        worst["interval"] = max(worst["interval"], r["interval_ns"])
        assert int(dut.uio_oe.value) & 3 == 0, "pins released"
        await Timer(5, unit="us")
    dut._log.info(f"USB TX worst: rate {worst['rate']:.4f} %, grid {worst['grid']:.1f} ns, "
                  f"best fit {worst['fit']:.1f} ns, interval {worst['interval']:.1f} ns")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_usb_tx_h(dut):
    """usb_ls_h.pe (bit boundaries with .h, docs/usb_ls.md): the packets of test_usb_tx
    decode, with the same SE0, J and rate checks, and every data transition is within the
    source jitter of a low-speed host, USB 2.0 Table 7-10: TDDJ1 +-25 ns consecutive, TDDJ2
    +-14 ns paired; every edge within 7 ns of the nominal grid. usb_ls.pe runs the same
    packets first for comparison (reported: its 34, 34, 32 clocks give 26.7 ns)."""
    cases = [
        ("SETUP 15/e", PUB_SETUP),
        ("ACK", [0xD2]),
        ("DATA1 23..89", PUB_DATA1),
        ("DATA0 8xFF", data_packet(PID_DATA0, [0xFF] * 8)),
        ("DATA0 7E..", data_packet(PID_DATA0, [0x7E, 0xFC, 0x3F, 0xFF, 0x00, 0x80, 0x01, 0xFE])),
    ]
    worst = {}
    for fw in ("usb_ls.pe", "usb_ls_h.pe"):
        b = await load(dut, os.path.join(HERE, "..", "firmware", fw))
        w = {"grid": 0, "cons": 0, "paired": 0, "rate": 0}
        for name, packet in cases:
            r = await tx_packet(b, packet)
            dut._log.info(f"USB TX {fw} {name}: grid {r['grid_ns']:.1f} ns, consecutive {r['cons_ns']:.1f} ns, "
                          f"paired {r['paired_ns']:.1f} ns, SE0 {r['se0_ns']:.0f} ns, J {r['j_ns']:.0f} ns")
            assert r["packet"] == packet, f"{fw} {name}: sent {packet} decoded {r['packet']}"
            assert 1250 <= r["se0_ns"] <= 1500, "TLEOPT, Table 7-10"
            assert abs(r["j_ns"] - T_BIT / 1000) < 30, f"{fw}: J {r['j_ns']:.0f} ns, 7.1.7.4.1"
            assert abs(r["rate_err"]) < 1.5, "TLDRATE, 7.1.11"
            assert int(dut.uio_oe.value) & 3 == 0, "pins released"
            w = {"grid": max(w["grid"], r["grid_ns"]), "cons": max(w["cons"], r["cons_ns"]),
                 "paired": max(w["paired"], r["paired_ns"]), "rate": max(w["rate"], abs(r["rate_err"]))}
            await Timer(5, unit="us")
        worst[fw] = w
        dut._log.info(f"USB TX {fw}: {len(cases)} packets decoded; worst edge vs grid {w['grid']:.1f} ns, "
                      f"consecutive {w['cons']:.1f} ns (TDDJ1 25), paired {w['paired']:.1f} ns (TDDJ2 14), "
                      f"rate {w['rate']:.4f} %")
    h = worst["usb_ls_h.pe"]
    assert h["cons"] <= 25 and h["paired"] <= 14, f"usb_ls_h.pe: {h}"
    assert h["grid"] <= 7, f"usb_ls_h.pe: edges {h['grid']:.1f} ns from the grid"


# ---------------------------------------------------------------- RX
async def drive_packet(b, packet, rate=0.0, jitter_ns=0.0, seed=1):
    """Drive encode(packet) with bit time T_BIT / (1 + rate) and uniform edge jitter."""
    rng = random.Random(seed)
    bit = T_BIT / (1 + rate)
    states = encode(packet)
    t0 = get_sim_time("ps")
    prev = J
    for i, s in enumerate(states):
        if s != prev:
            t = t0 + i * bit + (rng.uniform(-jitter_ns, jitter_ns) * 1000 if i else 0)
            wait = int(round(t - get_sim_time("ps")))
            if wait > 0:
                await Timer(wait, unit="ps")
            b.line(s)
            prev = s
    end = t0 + len(states) * bit
    await Timer(int(round(end - get_sim_time("ps"))), unit="ps")
    b.line(J)


RX_CASES = [
    ("SETUP 15/e", PUB_SETUP),
    ("OUT 3a/a", PUB_OUT),
    ("IN 70/4", PUB_IN),
    ("DATA0 00..03", PUB_DATA0),
    ("DATA1 23..89", PUB_DATA1),
    ("DATA0 8xFF", data_packet(PID_DATA0, [0xFF] * 8)),
    ("DATA1 3F..", data_packet(PID_DATA1, [0x3F, 0x7E, 0xFC, 0xF8, 0x80, 0xFF, 0x01, 0x00])),
]


async def rx_try(b, packet, **kw):
    """Drive one packet while the host drains its FIFO; returns everything read."""
    drv = cocotb.start_soon(drive_packet(b, packet, **kw))
    got = []
    while not drv.done():
        k = (await b.counts())[1]
        if k:
            got += (await b.xfer([0x21] + [0] * k))[1:]
    end = get_sim_time("us") + 20
    while get_sim_time("us") < end:
        k = (await b.counts())[1]
        if k:
            got += (await b.xfer([0x21] + [0] * k))[1:]
    return got


async def rx_one(b, packet, **kw):
    drv = cocotb.start_soon(drive_packet(b, packet, **kw))
    got = await b.recv(len(packet) + 1)
    await drv
    await Timer(3, unit="us")
    return got


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_usb_rx(dut):
    b = await load(dut)
    await Timer(2, unit="us")
    for rate in (0.0, 0.015, -0.015):
        for name, packet in RX_CASES:
            got = await rx_one(b, packet, rate=rate)
            assert got == packet + [len(packet)], (
                f"{name} rate {rate:+.3f}: {[hex(x) for x in got]}")
        dut._log.info(f"USB RX rate {rate * 100:+.1f} %: {len(RX_CASES)} packets OK")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_usb_rx_margin(dut):
    """Rate offset plus random edge jitter; prints the range that still decodes."""
    b = await load(dut)
    await Timer(2, unit="us")
    packet = data_packet(PID_DATA0, [0xFF] * 8)
    ok = {}
    for jit in (0, 75, 150):
        for rate in (-0.06, -0.045, -0.03, -0.015, 0.015, 0.03, 0.045, 0.06):
            good = True
            for seed in range(3):
                got = await rx_try(b, packet, rate=rate, jitter_ns=jit, seed=seed)
                good &= got == packet + [len(packet)]
            ok[(jit, rate)] = good
        line = " ".join(f"{r * 100:+.1f}%:{'ok' if ok[(jit, r)] else 'FAIL'}"
                        for (j, r) in ok if j == jit)
        dut._log.info(f"USB RX margin jitter +-{jit} ns: {line}")
    for jit in (0, 75, 150):
        for rate in (-0.015, 0.015):
            assert ok[(jit, rate)], f"spec point jitter {jit} ns rate {rate}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_usb_rx_fifo_limit(dut):
    """Host does not read during the packet: 4 bytes fit, longer packets lose bytes
    but the trailer still gives the true count."""
    b = await load(dut)
    await Timer(2, unit="us")
    for packet in (PUB_SETUP, [0x4B, 0x00, 0x00, 0x00], PUB_DATA1):
        await drive_packet(b, packet)
        await Timer(5, unit="us")
        got = await b.recv(min(len(packet), 4) + 1)
        assert got[:-1] == packet[:4] and got[-1] == len(packet), [hex(x) for x in got]
        dut._log.info(f"USB RX no host read, {len(packet)} B packet: host got "
                      f"{len(got) - 1} B + trailer {got[-1]}")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_usb_rx_stuff_error(dut):
    """Seven 1s in a row (no stuffed bit) sets bit 7 of the trailer, 7.1.9.1."""
    b = await load(dut)
    await Timer(2, unit="us")
    packet = data_packet(PID_DATA0, [0xFF, 0xFF])
    states = encode(packet)
    # Remove the first stuffed transition: from there on the levels are inverted,
    # which keeps every later bit valid NRZI but leaves seven bits without an edge.
    raw_prev, ones, cut = J, 0, None
    for i, s in enumerate(states[:-3]):
        ones = ones + 1 if s == raw_prev else 0
        if ones == 6:
            cut = i + 1
            break
        raw_prev = s
    flip = {J: K, K: J, SE0: SE0}
    bad = states[:cut] + [flip[s] for s in states[cut + 1:-3]] + states[-3:]
    t0 = get_sim_time("ps")
    for i, s in enumerate(bad):
        wait = int(round(t0 + i * T_BIT - get_sim_time("ps")))
        if wait > 0:
            await Timer(wait, unit="ps")
        b.line(s)
    await Timer(int(T_BIT), unit="ps")
    b.line(J)
    await Timer(5, unit="us")
    got = await b.recv(1)
    while (await b.counts())[1]:
        got += (await b.xfer([0x21, 0]))[1:]
    assert got[-1] & 0x80, [hex(x) for x in got]
    dut._log.info(f"USB RX stuffing error: host got {[hex(x) for x in got]}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_usb_tx_burst_limit(dut):
    """Host writes L and the packet in one SPI burst at clk/8, with no FIFO polling.
    Up to the limit the packet goes out intact. Past it a byte arrives while the FIFO
    is full, is dropped, and the firmware stalls mid-packet waiting for it."""
    b = await load(dut)
    with open(FW, encoding="utf8") as f:
        text = f.read()
    ok = {}
    for n in range(1, 10):
        await b.run_program(text)  # fresh start after a broken packet
        packet = [0xC3] + [0xA5 ^ i for i in range(n - 1)]
        stop = {"done": False}
        mon = cocotb.start_soon(capture_tx(b, stop))
        await b.xfer([0x20, n] + packet)
        await Timer(20 + 6 * n, unit="us")
        if stop["done"]:
            changes, release = await mon
            ok[n] = analyse_tx(changes, release)["packet"] == packet
        else:
            mon.cancel()
            ok[n] = False
            assert int(dut.uio_oe.value) & 3 == 3, "stalled while driving"
    limit = max(n for n in ok if all(ok[m] for m in range(1, n + 1)))
    dut._log.info("USB TX one-burst host: " + " ".join(
        f"{n}B:{'ok' if v else 'stall'}" for n, v in ok.items()) + f" -> limit {limit} B")
    assert limit == 6, "one-burst limit changed: update docs/usb_ls.md"
