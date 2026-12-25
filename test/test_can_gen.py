# CAN 2.0A/2.0B 펌웨어(can_gen.pe)를 ISO 11898-1 / Bosch CAN 2.0 기반 독립 버스·노드 모델로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run (own build directory, see the brief): COCOTB_TEST_MODULES=test_can_gen

Model, written from the specification and not from the firmware (Bosch CAN 2.0 Part B,
ISO 11898-1 has the same classic frame):
  standard and extended data and remote frames (SOF, 11-bit ID, RTR, IDE, r0 / 11-bit
  base ID, SRR, IDE, 18-bit ID, RTR, r1, r0; DLC; 0..8 data bytes, none for RTR),
  CRC-15 over SOF..data, bit stuffing after five equal bits from SOF to the end of the
  CRC sequence, CRC delimiter, ACK slot and delimiter, 7 EOF bits, 3 intermission bits,
  wired-AND arbitration, error flags (6 dominant bits) and the error conditions that
  start them (bit, stuff, CRC, form, ACK).
CRC-15 and stuffing are the functions of test_can.py (crc15, stuff); the CRC model is
checked there against a plain polynomial division.
The bus is the wired-AND of the chip's TXD (after a 120 ns transceiver loop) and the
model node. Results are printed as 'CANG ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Edge, Event, FallingEdge, Lock, SimTimeoutError, Timer, with_timeout
from cocotb.utils import get_sim_time
import late_check
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_can import crc15, stuff  # noqa: E402

TICK_NS = 40
LOOP_NS = 120
# bus -> chip RXD delay in ns (CAN_RXD_NS, default 0): only the chip's P1 is late, the model
# nodes see the bus level at once (CanBench.bus, CanBench.fall)
RXD_NS = int(os.environ.get("CAN_RXD_NS", "0"))
FW = os.environ.get("CAN_GEN_FW", os.path.join(HERE, "..", "firmware", "can_gen.pe"))  # controls
REC_LEN = 18


# ---------------------------------------------------------------- frame model (spec)
def frame_fields(ident, data=(), ide=0, rtr=0, dlc=None):
    """Destuffed bits SOF .. end of the data field."""
    dlc = len(data) if dlc is None else dlc
    bits = [0]
    if ide:
        base, ext = ident >> 18, ident & 0x3FFFF
        bits += [(base >> (10 - i)) & 1 for i in range(11)] + [1, 1]       # SRR, IDE
        bits += [(ext >> (17 - i)) & 1 for i in range(18)] + [rtr, 0, 0]   # RTR, r1, r0
    else:
        bits += [(ident >> (10 - i)) & 1 for i in range(11)] + [rtr, 0, 0]  # RTR, IDE, r0
    bits += [(dlc >> (3 - i)) & 1 for i in range(4)]
    if not rtr:
        for byte in list(data)[:min(dlc, 8)]:
            bits += [(byte >> (7 - i)) & 1 for i in range(8)]
    return bits


def frame_bits(fields, bad_crc=False):
    """Stuffed SOF..CRC, the CRC and the stuff count."""
    crc = crc15(fields) ^ (1 if bad_crc else 0)
    s, n = stuff(fields + [(crc >> (14 - i)) & 1 for i in range(15)])
    return s, crc, n


def bits_to_int(bits):
    v = 0
    for b in bits:
        v = (v << 1) | b
    return v


def decode_fields(bits):
    """Destuffed SOF..CRC bits -> fields; None while the bits are too few."""
    if len(bits) < 19:
        return None
    ide = bits[13]
    if ide:
        if len(bits) < 39:
            return None
        ident = (bits_to_int(bits[1:12]) << 18) | bits_to_int(bits[14:32])
        rtr, hdr = bits[32], 39
    else:
        ident, rtr, hdr = bits_to_int(bits[1:12]), bits[12], 19
    dlc = bits_to_int(bits[hdr - 4:hdr])
    n = 0 if rtr else min(dlc, 8)
    end = hdr + 8 * n + 15
    if len(bits) < end:
        return None
    data = [bits_to_int(bits[hdr + 8 * j:hdr + 8 * j + 8]) for j in range(n)]
    crc = bits_to_int(bits[end - 15:end])
    return dict(id=ident, ide=ide, rtr=rtr, dlc=dlc, data=data, crc=crc,
                crc_ok=crc15(bits[:end - 15]) == crc, nbits=end)


def model_self_check():
    # extended frame: 29-bit ID round trip and the field lengths of the specification
    f = frame_fields(0x1ABCDEF5, [1, 2, 3], ide=1)
    assert len(f) == 39 + 24 and f[12] == 1 and f[13] == 1
    d = decode_fields(f + [(crc15(f) >> (14 - i)) & 1 for i in range(15)])
    assert d["id"] == 0x1ABCDEF5 and d["data"] == [1, 2, 3] and d["crc_ok"]
    r = frame_fields(0x123, ide=0, rtr=1, dlc=4)
    assert len(r) == 19 and r[12] == 1
    assert decode_fields(r + [0] * 15)["data"] == []


model_self_check()


def request(ident, data=(), ide=0, rtr=0, dlc=None):
    """Host -> chip TX request: n, then the frame bits SOF..data packed MSB first."""
    bits = frame_fields(ident, data, ide, rtr, dlc)
    bits += [0] * (-len(bits) % 8)
    body = [bits_to_int(bits[i:i + 8]) for i in range(0, len(bits), 8)]
    return [len(body)] + body


REC_ADDR = 0x40  # record buffer address in the chip; record byte 0 is an address in it


def record_bits(rec):
    """Chip -> host record: end, bits left, status, 15 bytes. end - 0x43 bytes are full,
    then 8 - left bits sit in the low bits of the next byte. Returns (status, bits)."""
    end, left, status = rec[0], rec[1], rec[2]
    full = end - REC_ADDR - 3
    bits = []
    for b in rec[3:3 + full]:
        bits += [(b >> (7 - i)) & 1 for i in range(8)]
    if full < 15 and left < 8:
        last, k = rec[3 + full], 8 - left
        bits += [(last >> (k - 1 - i)) & 1 for i in range(k)]
    return status, bits


# ---------------------------------------------------------------- timing settings
def settings(bit, sp, sjw, filt=None, rb=None):
    """Data memory image (DATA_W at 0): timer values with this firmware's path delays
    subtracted (docs/can.md), the filter (value, mask pairs), TXREQ = 0, the counts the
    chip clears itself (19 to 23) and TT2 at 24. rb: the transmit readback point in ticks
    after the bit start (default sp, the sample point): the deciding read of the bus is
    rb + 1 ticks after the instruction that drives TXD, so it takes the level rb ticks
    after the TXD edge (two-flop pin synchronizer)."""
    rb = sp if rb is None else rb
    win = bit - sp + sjw - 4
    rst = bit - 7 - win
    vals = [sp - 6, win, rst, rb - 3, bit]
    img = []
    for v in vals:
        assert 0 < v < 0x10000, vals
        img += [v >> 8, v & 0xFF]
    img += list(filt or [0] * 8)
    # BIT - rb < 10 misses the transmit budget; below 9 the formula gives no period at all
    # (1 Mbit/s), and 1 tick is written: the transmitter is then late, as it must be
    tt2 = max(bit - rb - 8, 1)
    return img + [0] * 6 + [tt2 >> 8, tt2 & 0xFF]


def filt_for(ident, ide, exact=True):
    """Filter (value, mask) pairs for record bytes 0..3 that accept one identifier."""
    f = frame_fields(ident, [0] * 8, ide)
    val = f[:32]
    if ide:
        mask = [0] + [1] * 31          # SOF don't care; ID28..18, SRR, IDE, ID17..0
    else:
        mask = [0] + [1] * 11 + [0, 1] + [0] * 18   # ID10..0 and IDE
    if not exact:
        mask = [0] * 32
    out = []
    for i in range(4):
        out += [bits_to_int(val[8 * i:8 * i + 8]), bits_to_int(mask[8 * i:8 * i + 8])]
    return out


RATES = {125: 200, 250: 100, 333: 75, 500: 50, 1000: 25}
# Late resync window (SJW, ticks) per bit time, a receive setting (RX needs SP - SJW >= 31
# ticks, docs/can.md). 250 kbit/s keeps the 16 ticks it took when the transmit readback
# was tied to SP - SJW; 333.3 kbit/s takes the 22 ticks of test_can_gen_limit.
SJW = {200: 25, 100: 16, 75: 22, 50: 6, 25: 3}


# ---------------------------------------------------------------- bench, bus and host
class CanBench(Bench):
    """test.Bench plus a CAN bus: wired-AND of the chip's TXD (P0, after the
    transceiver loop) and the model node; P1 is RXD."""

    def __init__(self, dut):
        super().__init__(dut)
        self.T = 200 * TICK_NS * 1000
        self.node = 1
        self.chip = 1
        self.p0_edges = []
        self.got = []
        self.outq = []
        self.lock = Lock()
        self.falls = Event()
        self.lvl = 1                 # the bus as the model nodes see it (RXD_NS)
        late_check.hold_host.append(self.lock.acquire)  # stops _host before the late read

    async def xfer(self, data):
        async with self.lock:
            return await super().xfer(data)

    async def start(self):
        await super().start()
        self.dut.ext_oe.value = 0b10
        self.update()
        cocotb.start_soon(self._follow())

    def update(self):
        lvl = self.chip & self.node
        if not RXD_NS:
            self.dut.ext_out.value = lvl << 1
            return
        if lvl < self.lvl:
            self.falls.set()
            self.falls = Event()
        self.lvl = lvl
        cocotb.start_soon(self._rxd_later(lvl))

    async def _rxd_later(self, lvl):
        await Timer(RXD_NS, unit="ns")
        self.dut.ext_out.value = lvl << 1

    async def _follow(self):
        while True:
            await Edge(self.dut.p0)
            lvl = int(self.dut.p0.value)
            self.p0_edges.append((get_sim_time("ps"), lvl))
            cocotb.start_soon(self._chip_after(lvl))

    async def _chip_after(self, lvl):
        await Timer(LOOP_NS, unit="ns")
        self.chip = lvl
        self.update()

    def drive(self, level):  # noqa: D102 (the model node on the bus)
        self.node = level
        self.update()

    def bus(self):
        return self.lvl if RXD_NS else int(self.dut.p1.value)

    async def fall(self):
        """The next falling edge of the bus as the model nodes see it."""
        if RXD_NS:
            await self.falls.wait()
        else:
            await FallingEdge(self.dut.p1)

    async def load(self, bit, sp=None, sjw=None, filt=None):
        """Stop, load can_gen.pe, write the settings, run both harts. CAN_TX_RB_EARLY=n
        moves the transmit readback n ticks before the sample point (a control of
        test/controls_can_tx.sh; n = SJW + 1 is where it was before 2026-11-18)."""
        sp = round(bit * 0.75) if sp is None else sp
        sjw = SJW[bit] if sjw is None else sjw
        rb = sp - int(os.environ.get("CAN_TX_RB_EARLY", "0"))
        self.T = bit * TICK_NS * 1000
        with open(FW, encoding="utf8") as f:
            words, labels = assemble(f.read())
        assert len(words) <= 1024  # the program memory (1024 words since branch int5)
        await self.xfer([0x01, 0])
        await self.xfer([0x10, 0] + [x for w in words for x in (w >> 8, w & 0xFF)])
        await self.xfer([0x02, labels["hart1"]])
        await self.xfer([0x01, 4])
        img = settings(bit, sp, sjw, filt, rb)
        await self.xfer([0x12, 0] + img)
        assert (await self.xfer([0x13, 0] + [0] * len(img)))[2:] == img
        await self.xfer([0x01, 3])
        self.got, self.outq = [], []
        if not hasattr(self, "host"):
            self.host = cocotb.start_soon(self._host())
        await Timer(13 * self.T // 1000, unit="ns")  # bus integration (11 bits)
        return len(words)

    async def _host(self):
        """One task owns the host SPI: drain records, keep the FIFO topped up."""
        while True:
            st = await self.xfer([0x03, 0, 0, 0, 0])
            c = st[4]
            to_core, to_host = (c >> 4) & 7, c & 7
            if to_host:
                self.got += (await self.xfer([0x21] + [0] * to_host))[1:]
            free = 4 - to_core
            if free and self.outq:
                chunk, self.outq = self.outq[:free], self.outq[free:]
                await self.xfer([0x20] + chunk)

    def send(self, data):
        self.outq += list(data)

    def records(self):
        return [self.got[i:i + REC_LEN] for i in range(0, len(self.got) - REC_LEN + 1, REC_LEN)]

    async def wait_records(self, n, timeout_us=20000):
        deadline = get_sim_time("us") + timeout_us
        while len(self.records()) < n:
            assert get_sim_time("us") < deadline, f"timeout, records {self.records()}"
            await Timer(20, unit="us")
        return self.records()

    async def late(self):
        st = await self.xfer([0x03, 0, 0, 0, 0])
        return (st[4] >> 7) & 1

    async def idle_bits(self, n=12):
        await Timer(n * self.T // 1000, unit="ns")


# ---------------------------------------------------------------- model node
async def bus_quiet(b, nbits):
    """Wait until the bus has been recessive for nbits bit times."""
    while True:
        if b.bus() == 0:
            await Edge(b.dut.p1)
            continue
        try:
            await with_timeout(FallingEdge(b.dut.p1), int(nbits * b.T), "ps")
        except SimTimeoutError:
            return


async def model_rx(b, ack=True, sp=0.75, tail=True):
    """Receive one frame with the spec bit timing (hard sync on SOF, sample at sp of a
    bit). Drives the ACK slot if ack and the CRC is good. Checks stuffing, the CRC and
    the fixed-form bits (with tail; without, it returns after the ACK slot)."""
    T = b.T
    await b.fall()
    t0 = get_sim_time("ps")
    k, last, run, nstuff, bits = 0, None, 0, 0, []

    async def sample():
        nonlocal k
        await Timer(int(round(t0 + (k + sp) * T - get_sim_time("ps"))), unit="ps")
        k += 1
        return b.bus()

    while True:
        v = await sample()
        if run == 5:
            assert v != last, f"stuff error at bus bit {k - 1}"
            last, run, nstuff = v, 1, nstuff + 1
            continue
        run = run + 1 if v == last else 1
        last = v
        bits.append(v)
        f = decode_fields(bits)
        if f and len(bits) == f["nbits"]:
            break
    if run == 5:  # stuff bit after the last CRC bit
        v = await sample()
        assert v != last, "stuff error after CRC"
        nstuff += 1
    assert await sample() == 1, "CRC delimiter"
    t_slot = t0 + k * T
    if ack and f["crc_ok"]:
        await Timer(int(round(t_slot - get_sim_time("ps"))), unit="ps")
        b.drive(0)
    await sample()
    await Timer(int(round(t_slot + T - get_sim_time("ps"))), unit="ps")
    b.drive(1)
    if not tail:
        return dict(f, nstuff=nstuff, bits=bits)
    assert await sample() == 1, "ACK delimiter"
    for i in range(7):
        assert await sample() == 1, f"EOF bit {i}"
    return dict(f, nstuff=nstuff, bits=bits)


async def model_tx(b, bits, rate=0.0, sp=0.75, start_on_chip_sof=False, tail=True,
                   force=None):
    """Send stuffed SOF..CRC (bit time T / (1 + rate)), then the delimiter, a recessive
    ACK slot, ACK delimiter and EOF. Stops sending when it loses arbitration. force =
    (bus bit index, level): override one bit (error injection). Returns the ACK sample,
    the slot start, the bit time and the index where arbitration was lost (or None)."""
    T = b.T / (1 + rate)
    if start_on_chip_sof:
        await FallingEdge(b.dut.p0)
    t0 = get_sim_time("ps")
    seq = list(bits) + ([1, 1, 1] + [1] * 7 if tail else [])
    i_ack = len(bits) + 1
    acked, lost = None, None
    for i, v in enumerate(seq):
        if force and force[0] == i:
            v = force[1]
        wait = int(round(t0 + i * T - get_sim_time("ps")))
        if wait > 0:
            await Timer(wait, unit="ps")
        b.drive(v if lost is None else 1)
        await Timer(int(round(t0 + (i + sp) * T - get_sim_time("ps"))), unit="ps")
        r = b.bus()
        if i == i_ack:
            acked = r == 0
        elif i < len(bits) and lost is None and r != v:
            assert v == 1, f"model bit error at bit {i}"
            lost = i
    await Timer(int(round(t0 + len(seq) * T - get_sim_time("ps"))), unit="ps")
    b.drive(1)
    return acked, t0 + i_ack * T, T, lost


def chip_low_pulses(b, t_from, min_bits=5.5):
    """Chip TXD low intervals that start after t_from and last at least min_bits."""
    out, tf = [], None
    for t, v in b.p0_edges:
        if t < t_from:
            continue
        if v == 0:
            tf = t
        elif tf is not None:
            if t - tf >= min_bits * b.T:
                out.append((tf, t))
            tf = None
    return out


def ack_timing(b, t_slot, T, sp=0.75):
    """Chip ACK (TXD low) relative to the slot: start and end, in bits, at the bus."""
    fall = [t for t, v in b.p0_edges if v == 0 and t_slot - T < t < t_slot + T]
    assert fall, "chip did not drive the ACK slot"
    tf = fall[0]
    tr = [t for t, v in b.p0_edges if v == 1 and t > tf][0]
    d = LOOP_NS * 1000
    s = t_slot + sp * T
    assert tf + d < s < tr + d, f"ACK misses the sample point {(tf + d - t_slot) / T:.2f}"
    assert tr + d < t_slot + T + sp * T, "ACK covers the ACK delimiter sample"
    return (tf + d - t_slot) / T, (tr + d - t_slot - T) / T


def check_record(rec, status, fields_bits=None, crc=None):
    st, bits = record_bits(rec)
    assert st == status, f"status {st:#04x} != {status:#04x}, record {rec}"
    if fields_bits is not None:
        want = fields_bits + [(crc >> (14 - i)) & 1 for i in range(15)] + [1]
        assert bits == want, f"record bits {len(bits)} != {len(want)}\n{bits}\n{want}"


# ---------------------------------------------------------------- frames used below
FRAMES = [
    ("std 0x123 DEADBEEF", dict(ident=0x123, data=[0xDE, 0xAD, 0xBE, 0xEF])),
    ("std 0x000 8x00", dict(ident=0x000, data=[0] * 8)),
    ("std 0x7EF 8xFF", dict(ident=0x7EF, data=[0xFF] * 8)),
    ("std 0x555 DLC0", dict(ident=0x555, data=[])),
    ("std 0x2A5 RTR DLC3", dict(ident=0x2A5, rtr=1, dlc=3)),
    ("ext 0x1ABCDEF5 3B", dict(ident=0x1ABCDEF5, ide=1, data=[0x12, 0x34, 0x56])),
    ("ext 0x00000000 8x00", dict(ident=0, ide=1, data=[0] * 8)),
    ("ext 0x1FFFFFFF 8xFF", dict(ident=0x1FFFFFFF, ide=1, data=[0xFF] * 8)),
    ("ext 0x0C0FFEE0 RTR DLC8", dict(ident=0x0C0FFEE0, ide=1, rtr=1, dlc=8)),
]


def fields_of(kw):
    return frame_fields(kw["ident"], kw.get("data", ()), kw.get("ide", 0), kw.get("rtr", 0),
                        kw.get("dlc"))


async def chip_tx(b, kw, ack=True):
    n0 = len(b.records())
    rx = cocotb.start_soon(model_rx(b, ack=ack))
    b.send(request(kw["ident"], kw.get("data", ()), kw.get("ide", 0), kw.get("rtr", 0),
                   kw.get("dlc")))
    f = await rx
    recs = await b.wait_records(n0 + 1)
    return f, recs[n0]


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_can_gen_tx(dut):
    """Chip sends standard and extended data and remote frames at 250 kbit/s; the model
    decodes them with its own CRC and destuffing and ACKs; record = echo, status 0x81."""
    b = CanBench(dut)
    await b.start()
    nw = await b.load(RATES[250])
    dut._log.info(f"CANG firmware {nw} words")
    for name, kw in FRAMES:
        f, rec = await chip_tx(b, kw)
        fl = fields_of(kw)
        _, crc, nst = frame_bits(fl)
        dut._log.info(f"CANG TX {name}: model got id {f['id']:#x} ide {f['ide']} rtr {f['rtr']} "
                      f"dlc {f['dlc']} {bytes(f['data']).hex()} crc ok {f['crc_ok']}, "
                      f"stuff bits {f['nstuff']}, status {rec[2]:#04x}")
        assert f["crc_ok"] and f["bits"] == fl + [(crc >> (14 - i)) & 1 for i in range(15)]
        assert f["nstuff"] == nst
        check_record(rec, 0x81, fl, crc)
        await b.idle_bits()
    assert not await b.late()


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_can_gen_rx(dut):
    """Model sends every frame kind at -1, 0, +1 % bit rate at 250 kbit/s; the chip
    decodes, checks the CRC and ACKs; records match the model frame, status 0x01."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[250])
    worst = [0, -1]
    for rate in (0.0, 0.01, -0.01):
        for name, kw in FRAMES:
            fl = fields_of(kw)
            bits, crc, _ = frame_bits(fl)
            n0 = len(b.records())
            b.p0_edges.clear()
            acked, t_slot, T, lost = await model_tx(b, bits, rate=rate)
            rec = (await b.wait_records(n0 + 1))[n0]
            check_record(rec, 0x01, fl, crc)
            assert acked and lost is None, f"{name} {rate}: ACK {acked}"
            s, e = ack_timing(b, t_slot, T)
            worst = [max(worst[0], s), max(worst[1], e)]
            await b.idle_bits(4)
        dut._log.info(f"CANG RX rate {rate * 100:+.0f} %: {len(FRAMES)} frames OK")
    dut._log.info(f"CANG RX ACK at 250 kbit/s, latest start {worst[0] * 100:.1f} % of the slot, "
                  f"latest end {worst[1] * 100:+.1f} % vs the slot end")
    assert not await b.late()


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_can_gen_filter(dut):
    """Receive filter from the data memory: an exact standard-ID filter, then an exact
    extended-ID filter. Every good frame is ACKed; only matching frames reach the host."""
    b = CanBench(dut)
    await b.start()
    sent = [dict(ident=0x123, data=[1]), dict(ident=0x124, data=[2]),
            dict(ident=0x123 << 18 | 0x55, ide=1, data=[3]), dict(ident=0x0ABCDEF, ide=1, data=[4]),
            dict(ident=0x0ABCDEE, ide=1, data=[5]), dict(ident=0x123, data=[6], rtr=0)]
    for flt, want in ((filt_for(0x123, 0), [0, 5]), (filt_for(0x0ABCDEF, 1), [3])):
        await b.load(RATES[250], filt=flt)
        for kw in sent:
            bits, _, _ = frame_bits(fields_of(kw))
            acked, _, _, _ = await model_tx(b, bits)
            assert acked
            await b.idle_bits(4)
        await b.wait_records(len(want), timeout_us=2000)
        await b.idle_bits(60)  # time for a record that should not come
        got = [record_bits(r)[1] for r in b.records()]
        exp = [fields_of(sent[i]) for i in want]
        ids = [hex(decode_fields(g)["id"]) for g in got]
        dut._log.info(f"CANG filter {flt}: {len(got)} of {len(sent)} frames forwarded {ids}")
        assert [g[:len(e)] for g, e in zip(got, exp)] == exp and len(got) == len(exp)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_can_gen_arbitration(dut):
    """Chip and model start together. The chip loses (lower ID wins; a standard frame
    beats an extended one with the same base ID, also a remote one, at IDE), receives and
    ACKs the winner (status 0x21) and retransmits by itself (0x81) without a new request.
    The chip counts each bit before reading it back, so the losing bit is taken back into
    the CRC, the record byte (ID0 of the third case completes a byte) and, at IDE, the
    header length (docs/can.md, Timing)."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[250])
    cases = [("std 0x125 vs model std 0x120", dict(ident=0x125, data=[1, 2, 3, 4, 5, 6]),
              dict(ident=0x120, data=[0xA5])),
             ("ext base 0x120 vs model std 0x120", dict(ident=0x120 << 18 | 7, ide=1, data=[9]),
              dict(ident=0x120, data=[0x5A])),
             ("ext 0x1ABCDEF5 vs model ext 0x1ABCDEF4", dict(ident=0x1ABCDEF5, ide=1, data=[1]),
              dict(ident=0x1ABCDEF4, ide=1, data=[2, 3])),
             ("ext base 0x120 vs model std remote 0x120 (IDE)", dict(ident=0x120 << 18 | 0x2A, ide=1, data=[7]),
              dict(ident=0x120, rtr=1, dlc=2))]
    for name, mine, other in cases:
        n0 = len(b.records())
        ob = fields_of(other)
        bits, ocrc, _ = frame_bits(ob)
        mt = cocotb.start_soon(model_tx(b, bits, start_on_chip_sof=True))
        b.send(request(mine["ident"], mine.get("data", ()), mine.get("ide", 0)))
        acked, _, _, lost = await mt
        assert acked and lost is None, f"{name}: model ACK {acked} lost {lost}"
        rx = cocotb.start_soon(model_rx(b))
        f = await rx
        recs = await b.wait_records(n0 + 2)
        check_record(recs[n0], 0x21, ob, ocrc)
        mb = fields_of(mine)
        _, mcrc, _ = frame_bits(mb)
        check_record(recs[n0 + 1], 0x81, mb, mcrc)
        assert f["crc_ok"] and f["id"] == mine["ident"]
        dut._log.info(f"CANG arbitration {name}: chip lost, record 0x21, retransmitted, 0x81")
        await b.idle_bits()


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_can_gen_errors(dut):
    """Errors are detected, sent as error flags and reported:
    CRC error (flag after the ACK delimiter, no ACK), stuff error (six equal bits),
    form error (dominant CRC delimiter), an error flag of another node in the data
    field, ACK error and bit error of an own frame, each followed by retransmission."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[250])
    T = b.T
    fl = fields_of(dict(ident=0x3C5, data=[0x11, 0x22]))
    good, crc, _ = frame_bits(fl)

    async def rx_case(name, bits, status, force=None, tail=True):
        n0 = len(b.records())
        b.p0_edges.clear()
        t0 = get_sim_time("ps")
        acked, t_slot, _, _ = await model_tx(b, bits, force=force, tail=tail)
        await b.idle_bits(25)
        rec = (await b.wait_records(n0 + 1))[n0]
        st, rbits = record_bits(rec)
        flags = chip_low_pulses(b, t0)
        dut._log.info(f"CANG error {name}: status {st:#04x}, chip error flag "
                      f"{[(round((s - t0) / T, 2), round((e - s) / T, 2)) for s, e in flags]} bits")
        assert st == status, f"{name}: {st:#04x}"
        assert flags, f"{name}: no error flag"
        return acked, t_slot, flags, t0

    # CRC error: no ACK, flag from the ACK delimiter on (one bit early, docs/can.md)
    bad, _, _ = frame_bits(fl, bad_crc=True)
    acked, t_slot, flags, t0 = await rx_case("CRC", bad, 0x03)
    assert not acked
    start = (flags[0][0] + LOOP_NS * 1000 - t_slot) / T
    dut._log.info(f"CANG error CRC: flag starts {start:.2f} bits after the ACK slot start")
    assert 0.9 < start < 1.6, f"CRC flag starts {start:.2f} bits after the ACK slot"
    # stuff error: a sixth equal bit inside the identifier
    st_bits = list(good)
    i = next(j for j in range(1, len(st_bits) - 6) if st_bits[j:j + 5] == [st_bits[j]] * 5)
    acked, _, flags, t0 = await rx_case("stuff", st_bits, 0x02, force=(i + 5, st_bits[i]), tail=False)
    # form error: dominant ACK delimiter; a dominant CRC delimiter reports a CRC error
    acked, _, flags, t0 = await rx_case("form (ACK delimiter)", good, 0x04, force=(len(good) + 2, 0))
    assert acked
    await rx_case("dominant CRC delimiter", good, 0x03, force=(len(good), 0))
    # error flag of another node in the data field: six dominant bits
    k = len(good) - 20
    ef = good[:k] + [0] * 6
    await rx_case("foreign error flag", ef, 0x02, tail=False)
    await b.idle_bits(10)

    # ACK error of an own frame: model does not ACK; chip flags, retries; ACK the retry
    n0 = len(b.records())
    req = dict(ident=0x10A, data=[0xC3])
    rx = cocotb.start_soon(model_rx(b, ack=False, tail=False))
    b.send(request(0x10A, [0xC3]))
    await rx
    await bus_quiet(b, 6)
    f = await model_rx(b, ack=True)
    recs = await b.wait_records(n0 + 2)
    _, mcrc, _ = frame_bits(fields_of(req))
    dut._log.info(f"CANG error ACK: records {[hex(r[2]) for r in recs[n0:]]}")
    assert recs[n0][2] == 0x86 and f["crc_ok"]
    check_record(recs[n0 + 1], 0x81, fields_of(req), mcrc)
    await b.idle_bits()

    # bit error of an own frame: model forces one recessive data bit dominant
    n0 = len(b.records())
    req = dict(ident=0x2F0, data=[0xFF, 0x00])
    rbits, rcrc, _ = frame_bits(fields_of(req))
    idx = next(j for j in range(24, len(rbits)) if rbits[j] == 1)

    async def corrupt():
        await FallingEdge(b.dut.p0)
        t0 = get_sim_time("ps")
        await Timer(int(t0 + (idx + 0.1) * T - get_sim_time("ps")), unit="ps")
        b.drive(0)
        await Timer(int(0.8 * T), unit="ps")
        b.drive(1)

    c = cocotb.start_soon(corrupt())
    b.send(request(req["ident"], req["data"]))
    await c
    await bus_quiet(b, 6)
    f = await model_rx(b, ack=True)
    recs = await b.wait_records(n0 + 2)
    dut._log.info(f"CANG error bit: records {[hex(r[2]) for r in recs[n0:]]}")
    assert recs[n0][2] == 0x85 and f["crc_ok"]
    check_record(recs[n0 + 1], 0x81, fields_of(req), rcrc)
    assert not await b.late()


RATE_FRAMES = (dict(ident=0x0F0, data=[0x0F, 0xF0, 0x83, 0xE0, 0x7C, 0x1F, 0x00, 0xFF]),
               dict(ident=0x1ABCDEF5, ide=1, data=[0] * 8))
# The longest transmit paths before a readback (docs/can.md, Timing): DLC 0 with a stuff bit
# right after the last DLC bit (0x008: stuff after bits 4, 13 and 18; extended 0: after 38).
LONG_FRAMES = (dict(ident=0x008, data=[]), dict(ident=0, ide=1, data=[])) + RATE_FRAMES


async def rate_tx(b, rate, frames=RATE_FRAMES):
    """Chip sends the frames (a standard and an extended 8-byte frame); the model ACKs."""
    for kw in frames:
        fl = fields_of(kw)
        _, crc, _ = frame_bits(fl)
        f, rec = await with_timeout(chip_tx(b, kw), 3, "ms")
        check_record(rec, 0x81, fl, crc)
        assert f["crc_ok"]
        await b.idle_bits(4)


async def rate_rx(b, rx_rates=(0.01, -0.01), sp=0.75):
    """Model sends both frames at the rate offsets, sampling at sp of its bit (also the
    ACK slot); the chip records and ACKs them. Returns the ACK position per frame."""
    res = []
    for kw in (dict(ident=0x0F0, data=[0x0F, 0xF0, 0x83, 0xE0, 0x7C, 0x1F, 0x00, 0xFF]),
               dict(ident=0x1ABCDEF5, ide=1, data=[0] * 8)):
        fl = fields_of(kw)
        bits, crc, _ = frame_bits(fl)
        for r in rx_rates:
            n0 = len(b.records())
            b.p0_edges.clear()
            acked, t_slot, T, _ = await with_timeout(model_tx(b, bits, rate=r, sp=sp), 3, "ms")
            rec = (await b.wait_records(n0 + 1, timeout_us=1000))[n0]
            check_record(rec, 0x01, fl, crc)
            assert acked, "no ACK"
            s, e = ack_timing(b, t_slot, T, sp=sp)
            res.append((r, s, e))
            await b.idle_bits(4)
    return res


async def try_part(dut, label, coro):
    try:
        out = await coro
        return True, out
    except (AssertionError, SimTimeoutError) as e:
        dut._log.info(f"CANG {label}: {type(e).__name__} {str(e)[:160]}")
        return False, None


@cocotb.test(timeout_time=200, timeout_unit="ms")
# the sweep goes on to 1 Mbit/s, which is late on purpose; the test reads the flag per rate
@late_on_purpose
async def test_can_gen_rates(dut):
    """125, 250, 333.3, 500 kbit/s and 1 Mbit/s from the data memory (no reassembly),
    sample point 75 % (SP 38 ticks of 50 at 500 kbit/s): TX with ACK, RX at +-1 %, standard
    and extended 8-byte frames, and the late flag. Records the measured limits; TX and RX
    must pass with the late flag of hart 1 clear from 125 to 500 kbit/s."""
    b = CanBench(dut)
    await b.start()
    result = {}
    for rate in (125, 250, 333, 500, 1000):
        await b.load(RATES[rate])
        tx_ok, _ = await try_part(dut, f"{rate} kbit/s TX", rate_tx(b, rate))
        late_tx = await b.late()
        await b.idle_bits(30)
        await b.load(RATES[rate])
        rx_ok, res = await try_part(dut, f"{rate} kbit/s RX", rate_rx(b))
        late_rx = await b.late()
        for r, s, e in res or []:
            dut._log.info(f"CANG {rate} kbit/s RX {r * 100:+.0f} %: ACK {s * 100:.1f} % .. "
                          f"{e * 100:+.1f} % of the slot")
        tx_ok = tx_ok and not late_tx
        rx_ok = rx_ok and not late_rx
        if not rx_ok:  # same frames, a transmitter that samples at 87.5 % (CiA 301 setting)
            await b.idle_bits(30)
            await b.load(RATES[rate])
            rx2, res = await try_part(dut, f"{rate} kbit/s RX, model SP 87.5 %", rate_rx(b, sp=0.875))
            late2 = await b.late()
            for r, s, e in res or []:
                dut._log.info(f"CANG {rate} kbit/s RX {r * 100:+.0f} % (model SP 87.5 %): ACK "
                              f"{s * 100:.1f} % .. {e * 100:+.1f} % of the slot")
            dut._log.info(f"CANG {rate} kbit/s: RX with a transmitter sampling at 87.5 %: "
                          f"{'PASS' if rx2 and not late2 else 'FAIL'} (late {late2})")
        result[rate] = (tx_ok, rx_ok)
        dut._log.info(f"CANG {rate} kbit/s: TX {'PASS' if tx_ok else 'FAIL'} (late {late_tx}), "
                      f"RX {'PASS' if rx_ok else 'FAIL'} (late {late_rx})")
        await b.idle_bits(30)
    assert all(all(result[r]) for r in (125, 250, 333, 500)), result
    assert not any(result[1000]), result[1000]   # docs/can.md: 1 Mbit/s fails both ways


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_can_gen_sample_points(dut):
    """Bit timing from the data memory: sample point 62.5 % with SJW 1/8 bit and
    87.5 % with SJW 1/4 bit at 125 kbit/s; TX and RX at +-1 %, no late flag."""
    b = CanBench(dut)
    await b.start()
    for sp, sjw in ((125, 25), (175, 50)):
        await b.load(200, sp, sjw)
        await rate_tx(b, 125)
        res = await rate_rx(b)
        for r, s, e in res:
            dut._log.info(f"CANG 125 kbit/s SP {sp / 200 * 100:.1f} % SJW {sjw}: RX {r * 100:+.0f} %: "
                          f"ACK {s * 100:.1f} % .. {e * 100:+.1f} %")
        assert not await b.late()
        await b.idle_bits(20)


@cocotb.test(timeout_time=200, timeout_unit="ms")
# four of the eight settings miss the tick budget on purpose; the test reads the flag per setting
@late_on_purpose
async def test_can_gen_limit(dut):
    """The tick budget (docs/can.md, Timing): RX needs SP - SJW >= 31 ticks; TX needs
    SP >= 36 and BIT - SP >= 10 ticks (the readback at the sample point). Must pass:
    333.3 kbit/s (75 ticks, SP 56, SJW 22) TX and RX at +-1 %, and 500 kbit/s TX at SP 36
    and at SP 40 with frames that take the longest paths (LONG_FRAMES). Logged only: 500
    kbit/s TX at SP 35 and at SP 41 (one tick outside the budget), 357 kbit/s (70 ticks,
    SP 52, SJW 22: RX misses 31 by one tick), 250 kbit/s with SJW 12 (the setting whose TX
    missed the budget while the readback was tied to SP - SJW) and 125 kbit/s, SP 62.5 %,
    SJW 12 ticks (6 %): the late window is shorter than the drift of a -1 % transmitter
    over the 8 bits before its first falling edge."""
    b = CanBench(dut)
    await b.start()
    out = {}
    for sp in (35, 36, 40, 41):
        await b.load(50, sp, 6)
        ok, _ = await try_part(dut, f"500 kbit/s SP {sp} TX", rate_tx(b, 0, LONG_FRAMES))
        late = await b.late()
        out[f"500 TX SP {sp}"] = ok and not late
        dut._log.info(f"CANG limit 500 kbit/s SP {sp} ({sp * 2} % of the bit), BIT-SP {50 - sp}: TX "
                      f"{len(LONG_FRAMES)} frames {'PASS' if ok and not late else 'FAIL'} (late {late})")
        await b.idle_bits(30)
    for name, bit, sp, sjw in (("333.3 kbit/s SP 56 SJW 22", 75, 56, 22),
                               ("357 kbit/s SP 52 SJW 22", 70, 52, 22),
                               ("250 kbit/s SP 75 SJW 12", 100, 75, 12),
                               ("125 kbit/s SP 125 SJW 12", 200, 125, 12)):
        await b.load(bit, sp, sjw)
        tx_ok, _ = await try_part(dut, f"{name} TX", rate_tx(b, 0))
        tx_ok = tx_ok and not await b.late()
        await b.idle_bits(30)
        await b.load(bit, sp, sjw)
        rx_ok, res = await try_part(dut, f"{name} RX", rate_rx(b))
        rx_ok = rx_ok and not await b.late()
        for r, s, e in res or []:
            dut._log.info(f"CANG {name} RX {r * 100:+.0f} %: ACK {s * 100:.1f} % .. {e * 100:+.1f} %")
        out[name] = (tx_ok, rx_ok)
        dut._log.info(f"CANG limit {name}: SP {sp}, BIT-SP {bit - sp}, SP-SJW {sp - sjw}: "
                      f"TX {'PASS' if tx_ok else 'FAIL'}, RX {'PASS' if rx_ok else 'FAIL'}")
        await b.idle_bits(30)
    assert all(out["333.3 kbit/s SP 56 SJW 22"]) and out["500 TX SP 36"] and out["500 TX SP 40"], out


OVR_ADDR = 23  # data memory: records dropped (can_gen.pe OVR)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_can_gen_overrun(dut):
    """Record overrun (docs/can.md, Overrun count): while the host does not read, the model
    sends five standard frames back to back (3 bits of intermission) at 250 kbit/s. Hart 0
    takes the first record and blocks on the full FIFO to the host, the second stays in the
    record buffer, the other three go to the drop buffer: all five are ACKed and OVR (data
    memory 23, DATA_R while the harts run) is 3. When the host reads again it gets the
    first two records and no more; a sixth frame after that is delivered and OVR stays 3."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[250])
    assert (await b.xfer([0x13, OVR_ADDR, 0]))[2] == 0
    sent = []
    async with b.lock:  # the host task waits for the lock: nothing is read from the FIFO
        for k in range(5):
            fl = fields_of(dict(ident=0x100 + k, data=[0x10 * k + i for i in range(4)]))
            bits, crc, _ = frame_bits(fl)
            acked, _, _, lost = await model_tx(b, bits)
            assert acked and lost is None, f"frame {k}: ACK {acked}, lost {lost}"
            sent.append((fl, crc))
            await b.idle_bits(3)
        await b.idle_bits(10)
        held = (await Bench.xfer(b, [0x13, OVR_ADDR, 0]))[2]
    dut._log.info(f"CANG overrun: 5 frames while the host was held, OVR {held}")
    recs = await b.wait_records(2)
    await b.idle_bits(40)
    recs = b.records()
    dut._log.info(f"CANG overrun: {len(recs)} records after the host read again")
    assert held == 3, f"OVR {held} != 3"
    assert len(recs) == 2, f"{len(recs)} records, want the first two"
    for rec, (fl, crc) in zip(recs, sent):
        check_record(rec, 0x01, fl, crc)
    fl = fields_of(dict(ident=0x1FF, data=[0xA5]))
    bits, crc, _ = frame_bits(fl)
    acked, _, _, lost = await model_tx(b, bits)
    assert acked and lost is None
    check_record((await b.wait_records(3))[2], 0x01, fl, crc)
    ovr = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
    dut._log.info(f"CANG overrun: a sixth frame delivered, OVR {ovr}")
    assert ovr == 3, f"OVR {ovr} != 3 after a delivered frame"


# ---------------------------------------------------------------- SOF gap (intermission)
TECL_ADDR, STATE_ADDR = 19, 22  # data memory: transmit error count low byte, state
GAP_RATES = [int(x) for x in os.environ.get("CAN_GAP_RATES", "125,250,500").split(",")]


def chip_sofs(b, t_from):
    """Chip SOF times on the bus (TXD fall + transceiver loop) after t_from."""
    return [t + LOOP_NS * 1000 for t, v in b.p0_edges if v == 0 and t > t_from]


async def own_pair(b, kws):
    """Queue requests for kws (all at once); the model receives and ACKs each. Returns the
    chip SOF times and the stuffed lengths (SOF..CRC) of the frames."""
    t_from = get_sim_time("ps")
    n0 = len(b.records())
    lens = []
    for kw in kws:
        b.send(request(kw["ident"], kw.get("data", ())))
        lens.append(len(frame_bits(fields_of(kw))[0]))
    for _ in kws:
        f = await model_rx(b)
        assert f["crc_ok"], f
    await b.wait_records(n0 + len(kws))
    return chip_sofs(b, t_from), lens


async def sof_gaps(b, rate):
    """The chip's SOF after the end of the previous frame on four paths (bits):
    rx: after a frame of the model node, a request held; own: after its own frame, the next
    request held; error: after its active ACK error flag, the retransmission (from the flag's
    end: 8 delimiter + 3 intermission bits); passive: error passive, after its own frame, the
    next request (3 intermission + 8 suspend bits). Spec minimum 3, 3, 11, 11."""
    T = b.T
    out = {}
    # rx
    node = fields_of(dict(ident=0x400, data=[0x55] * 8))
    nb, _, _ = frame_bits(node)
    b.send(request(0x7F0, [0xA0, 0x0F]))
    acked, t_slot, _, lost = await model_tx(b, nb)
    assert acked and lost is None
    f = await model_rx(b)
    assert f["id"] == 0x7F0 and f["crc_ok"]
    out["rx"] = (chip_sofs(b, t_slot + 1.5 * T)[0] - (t_slot + 9 * T)) / T
    await b.idle_bits(20)
    # own: two requests, the second sent right after the first
    s, lens = await own_pair(b, [dict(ident=0x111, data=[1]), dict(ident=0x112, data=[2])])
    eof_end = s[0] + (lens[0] + 10) * T
    out["own"] = (min(t for t in s if t > s[0] + (lens[0] + 3) * T) - eof_end) / T
    await b.idle_bits(20)
    # error: no ACK once, then ACK the retransmission
    t_from = get_sim_time("ps")
    b.send(request(0x222, [3]))
    await model_rx(b, ack=False, tail=False)
    await b.idle_bits(8)                      # the flag (6 bits) is over
    fl = chip_low_pulses(b, t_from)
    assert fl, "no active error flag"
    fl_end = fl[0][1] + LOOP_NS * 1000
    f = await model_rx(b)
    assert f["id"] == 0x222 and f["crc_ok"]
    out["error"] = (chip_sofs(b, fl_end)[0] - fl_end) / T
    await b.idle_bits(20)
    # passive: TEC 200 written while the harts are stopped (bus idle), then two requests
    await b.xfer([0x01, 0])
    await b.xfer([0x12, TECL_ADDR, 200])
    await b.xfer([0x01, 3])
    s, lens = await own_pair(b, [dict(ident=0x333, data=[4]), dict(ident=0x334, data=[5])])
    st = (await b.xfer([0x13, STATE_ADDR, 0]))[2]
    assert st == 1, f"STATE {st}, want 1 (error passive)"
    eof_end = s[0] + (lens[0] + 10) * T
    out["passive"] = (min(t for t in s if t > s[0] + (lens[0] + 3) * T) - eof_end) / T
    return out


@cocotb.test(timeout_time=400, timeout_unit="ms")
async def test_can_gen_sof_gap(dut):
    """Intermission (Bosch CAN 2.0 Part A 3.1.5 and 9.1, docs/can.md 'Spec references'): the
    chip's SOF comes at least 3 bits after the EOF of a received or its own frame, at least
    8 + 3 after its error flag and 3 + 8 (suspend) after its own frame while error passive,
    at 125, 250 and 500 kbit/s (CAN_GAP_RATES; 500 is the highest rate the firmware runs,
    'Measured rates'). Printed as 'CANG gap ...'."""
    b = CanBench(dut)
    await b.start()
    want = dict(rx=3, own=3, error=11, passive=11)
    bad = []
    for kb in GAP_RATES:
        await b.load(RATES[kb])
        g = await sof_gaps(b, kb)
        dut._log.info(f"CANG gap {kb} kbit/s: " + ", ".join(f"{k} {v:.3f}" for k, v in g.items())
                      + " bits (min " + ", ".join(f"{k} {v}" for k, v in want.items()) + ")")
        bad += [f"{kb} {k} {v:.3f}" for k, v in g.items() if v < want[k]]
    assert not bad, f"SOF too early: {bad}"


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_can_gen_sof_third_bit(dut):
    """A node SOF in the third intermission bit is a SOF (Bosch CAN 2.0 Part A 9.1, as
    docs/can.md 'Spec references' records it): the model sends frame B
    2.5 bits after the EOF of its frame A, once with the bus otherwise idle and once with a
    request of the chip held; the chip ACKs B and records it (status 0x01); the held
    request goes out after B. At 125, 250 and 500 kbit/s."""
    b = CanBench(dut)
    await b.start()
    for kb in GAP_RATES:
        await b.load(RATES[kb])
        T = b.T
        for held in (False, True):
            n0 = len(b.records())
            fa = fields_of(dict(ident=0x101, data=[0x11]))
            fb = fields_of(dict(ident=0x102, data=[0x22, 0x33]))
            ba, _, _ = frame_bits(fa)
            bb, crc_b, _ = frame_bits(fb)
            if held:
                b.send(request(0x7A0, [0x44]))
            acked, t_slot, _, lost = await model_tx(b, ba)
            assert acked and lost is None
            await Timer(int(round(t_slot + 11.5 * T - get_sim_time("ps"))), unit="ps")
            acked_b, _, _, lost_b = await model_tx(b, bb)
            rx = cocotb.start_soon(model_rx(b)) if held else None  # before the chip's SOF
            recs = await b.wait_records(n0 + 2)
            if held:
                f = await rx
                assert f["id"] == 0x7A0 and f["crc_ok"]
                recs = await b.wait_records(n0 + 3)
            dut._log.info(f"CANG third bit {kb} kbit/s, request held {held}: B ACK {acked_b}, "
                          f"lost {lost_b}, records " + " ".join(f"{r[2]:#04x}" for r in recs[n0:]))
            assert acked_b and lost_b is None, f"B: ACK {acked_b}, lost {lost_b}"
            check_record(recs[n0 + 1], 0x01, fb, crc_b)
            await b.idle_bits(20)
