# DMX512 규격 자료(AN1076 표 2, 그림 1)로 쓴 독립 수신 모델과 모델 controller 로 dmx.pe 의 controller 와 fixture 를 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/dmx.md), COCOTB_TEST_MODULES=test_dmx.

ANSI E1.11 (USITT DMX512-A) itself was not available (ESTA gives it out only after a
sign-in with contact details). The models follow:
- [AN] Microchip AN1076, "Using a PIC Microcontroller for DMX512 Communication"
  (DS01076A, 2007), which cites E1.11-2004: Figure 1 (break, mark after break, start
  code, slots of 1 start bit, 8 data bits LSB first and 2 stop bits, mark before break)
  and Table 2 (break at least 92 us, typical 176 us; mark after break at least 12 us and
  under 1 s; bit time 3.92 to 4.02 us; packet 1204 us to 1 s). These are what a
  transmitter must send. The receiver section: a start code other than 0 is not dimmer
  data and the packet is ignored.
- [OLP] Open Lighting Project wiki, "DMX" timing table (summarising DMX512-A 2004):
  what a receiver must accept, break at least 88 us and mark after break at least 8 us
  (4 us for DMX512/1986 equipment); 1 to 512 slots after the start code.
The receiver model decodes the controller's line from its recorded edges and checks the
[AN] transmitter limits, the two stop bits, the start code and the slot count and values.
The model controller drives the fixture at any timing, including the [OLP] receiver
minimums, other start codes, short packets and broken slots. Only the host interface
(data memory addresses, FIFO pairs, the gpo use) comes from dmx.pe's document. Results
are printed as 'DMX ...' lines.
"""
import bisect
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("DMX_FW", os.path.join(HERE, "..", "firmware", "dmx.pe"))
TX, RX = 0, 1
US = 1_000_000  # ps
BIT = 4 * US

# [AN] Table 2, transmitter
TX_BREAK_MIN = 92 * US
TX_MAB_MIN = 12 * US
TX_BIT_MIN, TX_BIT_MAX = 3.92 * US, 4.02 * US
TX_PACKET_MIN, TX_PACKET_MAX = 1204 * US, 1_000_000 * US
# [OLP] receiver
RX_BREAK_MIN = 88 * US
RX_MAB_MIN = 8 * US

# Host interface of dmx.pe (docs/dmx.md)
NSLOT, BRK, MAB, MBB, FADRH, FADRL, FCNT, FPKT, FALT, FERR = range(10)
FOUT, SC, SLOT1, SLOT129 = 0x10, 0x1F, 0x20, 0xA0
MAXSLOT = 224


def now():
    return get_sim_time("ps")


async def wait_until(t):
    dt = round(t - now())
    if dt > 0:
        await Timer(dt, unit="ps")


class Line:
    """Every edge of one pin, for the decoder."""

    def __init__(self, b, pin):
        self.line = b.line(pin)
        self.times = [now()]
        self.levels = [int(self.line.value)]
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.times.append(now())
            self.levels.append(int(self.line.value))

    def level_at(self, t):
        i = bisect.bisect_right(self.times, t) - 1
        return self.levels[i] if i >= 0 else 1

    def next_fall(self, t):
        i = bisect.bisect_left(self.times, t)
        while i < len(self.times):
            if self.levels[i] == 0 and (i == 0 or self.levels[i - 1] == 1):
                return self.times[i]
            i += 1
        return None

    def next_edge(self, t):
        i = bisect.bisect_right(self.times, t)
        return self.times[i] if i < len(self.times) else None

    def edges_in(self, t0, t1):
        i = bisect.bisect_right(self.times, t0)
        j = bisect.bisect_left(self.times, t1)
        return self.times[i:j]


# ---------------------------------------------------------------- receiver model
def decode(line, t_end):
    """Packets on the line up to t_end. A low of RX_BREAK_MIN or more is a break; the
    first falling edge after it starts the start code slot; each slot is sampled in the
    middle of its 11 bits from its own start edge, and every edge inside a slot must lie
    on a bit boundary. Returns (packets, errors). A packet: dict with break, mab, slots
    (start code first), bits (measured bit times), mtbs, mbb, b2b (ps)."""
    packets, errors = [], []
    t = line.next_fall(line.times[0])
    cur = None
    while t is not None and t < t_end:
        nxt = line.next_edge(t)
        low = (nxt if nxt is not None else t_end) - t
        if low >= RX_BREAK_MIN:
            if nxt is None:
                break  # the break has not ended yet
            if cur is not None:
                cur["mbb"] = t - cur["end"]
                cur["b2b"] = t - cur["t"]
                packets.append(cur)
            cur = {"t": t, "break": low, "slots": [], "bits": [], "mtbs": [], "end": None}
            s = line.next_fall(nxt)
            if s is None or s >= t_end:
                break
            cur["mab"] = s - nxt
            t = s
            continue
        if cur is None:  # data before the first break: not part of a packet
            t = line.next_fall(t + 1)
            continue
        if t + 11 * BIT > t_end:
            break
        # one slot from its start edge t
        v = 0
        if line.level_at(t + BIT // 2) != 0:
            errors.append((t, "start bit not low in its middle"))
        for k in range(8):
            v |= line.level_at(t + (k + 1) * BIT + BIT // 2) << k
        for k in (9, 10):
            if line.level_at(t + k * BIT + BIT // 2) != 1:
                errors.append((t, f"stop bit {k - 8} low", len(cur["slots"])))
        for e in line.edges_in(t, t + 11 * BIT - BIT // 4):
            k = round((e - t) / BIT)
            if not 1 <= k <= 9 or abs(e - t - k * BIT) > BIT // 8:
                errors.append((t, f"edge {(e - t) / US:.3f} us into the slot"))
            else:
                cur["bits"].append((e - t) / k)
        if cur["end"] is not None:
            cur["mtbs"].append(t - cur["end"])
        cur["slots"].append(v)
        cur["end"] = t + 11 * BIT
        t = line.next_fall(t + 10 * BIT)
    return packets, errors


def check_tx_packets(packets, errors, nslot, universe, what, dut=None):
    """[AN] Table 2 and Figure 1 for each whole packet; universe = start code + slots."""
    assert not errors, f"{what}: {errors[:5]}"
    assert packets, f"{what}: no whole packet"
    for p in packets:
        assert p["break"] >= TX_BREAK_MIN, f"{what}: break {p['break'] / US} us"
        assert TX_MAB_MIN <= p["mab"] < 1_000_000 * US, f"{what}: MAB {p['mab'] / US} us"
        assert all(TX_BIT_MIN <= x <= TX_BIT_MAX for x in p["bits"]), f"{what}: bit times"
        assert TX_PACKET_MIN <= p["b2b"] <= TX_PACKET_MAX, f"{what}: packet {p['b2b'] / US} us"
        assert min(p["mtbs"] + [0]) >= 0 and p["mbb"] >= 0
        assert len(p["slots"]) == nslot + 1, f"{what}: {len(p['slots']) - 1} slots, not {nslot}"
        if universe is not None:
            assert p["slots"] == universe[:nslot + 1], f"{what}: data {p['slots'][:12]}"


def summary(packets):
    bits = [x for p in packets for x in p["bits"]]
    mtbs = [x for p in packets for x in p["mtbs"]]
    return (f"break {min(p['break'] for p in packets) / US:.3f} us, MAB {min(p['mab'] for p in packets) / US:.3f} us, "
            f"bit {min(bits) / US:.4f}..{max(bits) / US:.4f} us, mark between slots "
            f"{min(mtbs) / US:.3f}..{max(mtbs) / US:.3f} us, MBB {min(p['mbb'] for p in packets) / US:.3f} us, "
            f"packet {min(p['b2b'] for p in packets) / US:.3f}..{max(p['b2b'] for p in packets) / US:.3f} us, "
            f"{len(packets[0]['slots']) - 1} slots")


# ---------------------------------------------------------------- model controller
class ModelController:
    """Drives RX with DMX packets. Defaults: [AN] typical break 176 us, MAB 12 us,
    4 us bits, two stop bits, no mark between slots, 100 us mark before break."""

    def __init__(self, b):
        self.b = b
        b.drive(RX, 1)

    async def segments(self, segs):
        t = now()
        for lv, d in segs:
            self.b.drive(RX, lv)
            t += d
            await wait_until(t)
        self.b.drive(RX, 1)

    def slot(self, v, bit=BIT, stop=(1, 1), mtbs=0):
        segs = [(0, bit)] + [((v >> k) & 1, bit) for k in range(8)]
        segs += [(s, bit) for s in stop]
        if mtbs:
            segs.append((1, mtbs))
        return segs

    async def packet(self, slots, start=0, brk=176 * US, mab=12 * US, bit=BIT, mtbs=0,
                     mbb=100 * US, bad_stop=None):
        segs = [(0, brk), (1, mab)]
        for k, v in enumerate([start] + list(slots)):
            stop = (0, 1) if bad_stop == k else (1, 1)
            segs += self.slot(v, bit, stop, mtbs)
        segs.append((1, mbb))
        await self.segments(segs)


# ---------------------------------------------------------------- bench helpers
async def start(dut, harts, data=None, slots=None, gpi=0):
    """Load dmx.pe, write the settings and the universe, run the given harts."""
    b = Bench(dut)
    await b.start()
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await write_settings(b, data, slots)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    return b


async def write_settings(b, data=None, slots=None):
    """data: {address: byte}. slots: the universe, start code first (index = slot n)."""
    mem = [0] * 0x20
    for a, v in (data or {}).items():
        mem[a] = v
    if slots is not None:
        mem[SC] = slots[0]
    await b.xfer([0x12, 0x00] + mem)
    if slots is not None:
        u = list(slots[1:]) + [0] * (MAXSLOT - len(slots) + 1)
        fb = u[:128]
        await b.xfer([0x40, 0] + fb)  # frame byte 2k = hi byte of word k
        await b.xfer([0x12, SLOT129] + u[128:MAXSLOT])


async def restart(b, harts, data=None, slots=None):
    await b.xfer([0x01, 0])
    await write_settings(b, data, slots)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])


async def data_r(b, addr, n):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


def gpo_of(b):
    return (int(b.dut.uo_out.value) >> 2) & 0x3F


async def late_flags(b):
    st = (await b.status())[3]
    return (st >> 3) & 1, (st >> 7) & 1


# ---------------------------------------------------------------- controller tests
@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_dmx_controller_timing(dut):
    """Controller alone, 8 slots, break and MAB at their defaults (0 in the data memory):
    every packet against [AN] Table 2 and Figure 1, start code 0, the slot values, the
    packet padded to at least 1204 us, the settings written back, late flag clear."""
    rng = random.Random(1)
    uni = [0] + [rng.randrange(256) for _ in range(MAXSLOT)]
    b = await start(dut, 1, {NSLOT: 8}, uni)
    line = Line(b, TX)
    await Timer(4500 * US, unit="ps")
    pk, err = decode(line, now())
    check_tx_packets(pk, err, 8, uni, "8 slots")
    used = await data_r(b, 0, 4)
    assert used == [8, 44, 4, 301 - 44 - 4 - 99], f"settings in use {used}"
    assert all(p["break"] == 176 * US and p["mab"] == 16 * US for p in pk)
    assert all(p["b2b"] == 1204 * US for p in pk), [p["b2b"] for p in pk]
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"DMX controller 8 slots: {len(pk)} packets, {summary(pk)}")


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_dmx_controller_settings(dut):
    """Slot counts 1, 2, 24, 25 and 100, break and MAB at the [AN] minimums (23 and 3 bit
    times), below them (raised to the minimum), long (255 bit times, 1020 us) and the
    default; slot counts 0 and 250 (in use: 224, settings read back only; 224 slots on the
    line are in test_dmx_controller_full_universe)."""
    rng = random.Random(2)
    uni = [0] + [rng.randrange(256) for _ in range(MAXSLOT)]
    b = None
    for n, brk, mab in ((0, 0, 0), (250, 30, 2)):
        if b is None:
            b = await start(dut, 1, {NSLOT: n, BRK: brk, MAB: mab}, uni)
        else:
            await restart(b, 1, {NSLOT: n, BRK: brk, MAB: mab}, uni)
        await Timer(200 * US, unit="ps")
        used = await data_r(b, 0, 4)
        assert used == [MAXSLOT, 44 if brk == 0 else brk, 4 if mab == 0 else 3, 1], used
        dut._log.info(f"DMX controller NSLOT {n} BRK {brk} MAB {mab}: in use {used}")
    cases = [(1, 23, 3), (2, 0, 0), (24, 0, 0), (25, 5, 1), (100, 255, 255)]
    for n, brk, mab in cases:
        if b is None:
            b = await start(dut, 1, {NSLOT: n, BRK: brk, MAB: mab}, uni)
        else:
            await restart(b, 1, {NSLOT: n, BRK: brk, MAB: mab}, uni)
        nn = n if 1 <= n <= MAXSLOT else MAXSLOT
        eb = 44 if brk == 0 else max(brk, 23)
        em = 4 if mab == 0 else max(mab, 3)
        line = Line(b, TX)
        mbb = max(1, 301 - eb - em - 11 * (nn + 1))
        b2b = eb + em + 11 * (nn + 1) + mbb
        await Timer((mbb + 2 * b2b + eb + 2) * BIT, unit="ps")  # two whole packets
        pk, err = decode(line, now())
        line.task.cancel()
        check_tx_packets(pk, err, nn, uni, f"n {n} brk {brk} mab {mab}")
        assert all(p["break"] == eb * BIT and p["mab"] == em * BIT for p in pk)
        used = await data_r(b, 0, 4)
        assert used[:3] == [nn, eb, em], used
        assert await late_flags(b) == (0, 0)
        dut._log.info(f"DMX controller NSLOT {n} BRK {brk} MAB {mab}: in use {used}, "
                      f"{len(pk)} packets, {summary(pk)}")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_dmx_controller_fifo_updates(dut):
    """Slot changes from the host FIFO while the controller sends: slot pairs (n, v),
    the start code (n = 0), the last slot, and pairs with n above 224 (dropped). The
    values must show in later packets and the timing must not change."""
    uni = [0] + [0x11 * (k % 15) for k in range(1, MAXSLOT + 1)]
    b = await start(dut, 1, {NSLOT: 12}, uni)
    line = Line(b, TX)
    await Timer(1500 * US, unit="ps")
    changes = [(1, 0xA5), (12, 0x3C), (7, 0xFF), (0, 0xCC), (225, 0x99), (255, 0x77),
               (2, 0x00), (MAXSLOT, 0x5A)]
    for n, v in changes:
        await b.send([n, v])
        if n <= MAXSLOT:
            uni[n] = v
    while ((await b.status())[3] >> 4) & 7:
        await ClockCycles(dut.clk, 100)
    t_done = now()
    await Timer(3000 * US, unit="ps")
    pk, err = decode(line, now())
    later = [p for p in pk if p["t"] > t_done]
    check_tx_packets(pk, err, 12, None, "FIFO updates")
    assert later and all(p["slots"] == uni[:13] for p in later), \
        f"after the updates: {later[0]['slots'] if later else None}, want {uni[:13]}"
    assert (await data_r(b, SLOT129 + MAXSLOT - 129, 1)) == [0x5A], "slot 224 stored"
    # 0x1F + n wraps: n = 225 would land on 0x00 (NSLOT), n = 255 on 0x1E
    assert (await data_r(b, 0x00, 1)) == [12], "n 225 dropped"
    assert (await data_r(b, SC - 1, 1)) == [0], "n 255 dropped"
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"DMX controller FIFO: {len(changes)} pairs, start code now 0xCC, "
                  f"{len(later)} later packets right; {summary(pk)}")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_dmx_controller_full_universe(dut):
    """All 224 slots (the data memory default, NSLOT 0), slots 1..128 from the frame
    buffer and 129..224 from the data memory."""
    rng = random.Random(4)
    uni = [0] + [rng.randrange(256) for _ in range(MAXSLOT)]
    b = await start(dut, 1, {}, uni)
    line = Line(b, TX)
    await Timer(21500 * US, unit="ps")
    pk, err = decode(line, now())
    check_tx_packets(pk, err, MAXSLOT, uni, "224 slots")
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"DMX controller 224 slots: {len(pk)} packets, {summary(pk)}")


# ---------------------------------------------------------------- fixture tests
async def fixture_state(b):
    d = await data_r(b, 0, 0x1F)
    return d[FOUT:FOUT + d[FCNT]], d[FPKT], d[FALT], d[FERR], d[FCNT]


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_dmx_fixture_timing(dut):
    """Fixture alone at address 5, 6 channels: packets at [AN] typical timing, at the
    [OLP] receiver minimums (break 88 us, MAB 8 us), at bit times 3.92 and 4.02 us, with
    marks between slots, with the DMX512/1986 MAB of 4 us, and a long break."""
    b = await start(dut, 2, {FADRL: 5, FCNT: 6})
    mc = ModelController(b)
    await ClockCycles(dut.clk, 50)
    rng = random.Random(5)
    cases = [
        ("typical", {}),
        ("break 88 us, MAB 8 us", {"brk": RX_BREAK_MIN, "mab": RX_MAB_MIN}),
        ("bit 3.92 us", {"bit": int(TX_BIT_MIN)}),
        ("bit 4.02 us", {"bit": int(TX_BIT_MAX)}),
        ("88/8 and bit 4.02 us", {"brk": RX_BREAK_MIN, "mab": RX_MAB_MIN, "bit": int(TX_BIT_MAX)}),
        ("mark between slots 3 us", {"mtbs": 3 * US}),
        ("mark between slots 100 us", {"mtbs": 100 * US}),
        ("MAB 4 us (DMX512/1986)", {"mab": 4 * US}),
        ("break 1 ms, MAB 1 ms", {"brk": 1000 * US, "mab": 1000 * US}),
    ]
    pkts = 0
    for name, kw in cases:
        slots = [rng.randrange(256) for _ in range(16)]
        await mc.packet(slots, **kw)
        pkts += 1
        await Timer(20 * US, unit="ps")
        out, n_pkt, n_alt, n_err, _ = await fixture_state(b)
        assert out == slots[4:10], f"{name}: {out} != {slots[4:10]}"
        assert gpo_of(b) == slots[4] >> 2, f"{name}: gpo {gpo_of(b):#x}"
        assert (n_pkt, n_alt, n_err) == (pkts, 0, 0), (name, n_pkt, n_alt, n_err)
        dut._log.info(f"DMX fixture {name}: channels 5..10 {out}, gpo {gpo_of(b):#04x}")
    assert await late_flags(b) == (0, 0)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_dmx_fixture_start_codes_and_short(dut):
    """Packets with start codes 0xCC (RDM), 0x17 (text), 0x91 and 0xFF are ignored and
    counted; short packets (fewer slots than the fixture's last channel) change only the
    channels they reach; a packet with one slot; and the next full packet after each."""
    b = await start(dut, 2, {FADRL: 10, FCNT: 4})
    mc = ModelController(b)
    await ClockCycles(dut.clk, 50)
    full = [0x40 + k for k in range(20)]
    await mc.packet(full)
    await Timer(20 * US, unit="ps")
    out, n_pkt, n_alt, n_err, _ = await fixture_state(b)
    assert out == full[9:13] and n_pkt == 1
    for sc in (0xCC, 0x17, 0x91, 0xFF):
        await mc.packet([0xEE] * 20, start=sc)
    await Timer(20 * US, unit="ps")
    out, n_pkt, n_alt, n_err, _ = await fixture_state(b)
    assert out == full[9:13], f"alternate start codes changed the channels: {out}"
    assert (n_pkt, n_alt, n_err) == (1, 4, 0), (n_pkt, n_alt, n_err)
    dut._log.info("DMX fixture: start codes CC 17 91 FF ignored and counted")
    short = [0x80 + k for k in range(11)]  # reaches channels 10 and 11 of 10..13
    await mc.packet(short)
    await Timer(20 * US, unit="ps")
    out, n_pkt, *_ = await fixture_state(b)
    assert out == [0x89, 0x8A] + full[11:13], f"short packet: {out}"
    await mc.packet([0x01])  # one slot
    await mc.packet([0x02] * 9)  # ends just before the address
    await Timer(20 * US, unit="ps")
    out, n_pkt, n_alt, n_err, _ = await fixture_state(b)
    assert out == [0x89, 0x8A] + full[11:13] and (n_pkt, n_err) == (4, 0), (out, n_pkt, n_err)
    await mc.packet(full)
    await Timer(20 * US, unit="ps")
    out, n_pkt, *_ = await fixture_state(b)
    assert out == full[9:13] and n_pkt == 5
    assert gpo_of(b) == full[9] >> 2
    assert await late_flags(b) == (0, 0)
    dut._log.info("DMX fixture: short packets of 11, 1 and 9 slots keep the channels they "
                  "do not reach; full packets after them right")


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_dmx_fixture_addresses(dut):
    """Start addresses 1, 2, 256, 300 (16-bit skip count across the byte boundary) and
    512 (one channel) and 0 (as 1), with channel counts 1, 2, 15 and 0 (as 15), on packets
    long enough to reach them (up to 512 slots)."""
    rng = random.Random(6)
    b = None
    for addr, cnt in ((1, 1), (2, 15), (256, 2), (300, 0), (0, 2), (512, 1)):
        data = {FADRH: addr >> 8, FADRL: addr & 0xFF, FCNT: cnt}
        if b is None:
            b = await start(dut, 2, data)
            mc = ModelController(b)
        else:
            await restart(b, 2, data)
        await ClockCycles(dut.clk, 50)
        a = addr or 1
        c = cnt if 1 <= cnt <= 15 else 15
        n = min(512, a + c - 1 + 2)
        slots = [rng.randrange(256) for _ in range(n)]
        await mc.packet(slots)
        await Timer(20 * US, unit="ps")
        out, n_pkt, n_alt, n_err, fcnt = await fixture_state(b)
        assert fcnt == c and out == slots[a - 1:a - 1 + c], (addr, cnt, out, slots[a - 1:a - 1 + c])
        assert n_pkt == 1 and gpo_of(b) == slots[a - 1] >> 2
        dut._log.info(f"DMX fixture address {addr} count {cnt}: channels {out} from a "
                      f"{n}-slot packet")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_dmx_fixture_errors(dut):
    """A first stop bit low before the fixture's channels (framing error: counted, the
    rest of the packet dropped), the same in the start code, a 1 us glitch in the mark
    before break, and lows of 76 to 88 us: which are taken as a break (88 us must be)."""
    b = await start(dut, 2, {FADRL: 3, FCNT: 2})
    mc = ModelController(b)
    await ClockCycles(dut.clk, 50)
    good = [0x10, 0x20, 0x30, 0x40]
    await mc.packet(good)
    await Timer(20 * US, unit="ps")
    assert (await fixture_state(b))[0] == [0x30, 0x40]
    await mc.packet([0x55, 0x66, 0x77, 0x88], bad_stop=1)  # slot 1's first stop bit low
    await Timer(20 * US, unit="ps")
    out, n_pkt, n_alt, n_err, _ = await fixture_state(b)
    assert out == [0x30, 0x40] and (n_pkt, n_err) == (2, 1), (out, n_pkt, n_err)
    await mc.packet([0x55, 0x66, 0x77, 0x88], bad_stop=0)  # in the start code
    await Timer(20 * US, unit="ps")
    out, n_pkt, n_alt, n_err, _ = await fixture_state(b)
    assert out == [0x30, 0x40] and (n_pkt, n_err) == (2, 2), (out, n_pkt, n_err)
    # glitch of 1 us in the mark before the break, then a good packet
    await mc.segments([(1, 50 * US), (0, 1 * US), (1, 50 * US)])
    await mc.packet([1, 2, 0x99, 0xAA])
    await Timer(20 * US, unit="ps")
    out, n_pkt, n_alt, n_err, _ = await fixture_state(b)
    assert out == [0x99, 0xAA] and (n_pkt, n_err) == (3, 2), (out, n_pkt, n_err)
    dut._log.info("DMX fixture errors: framing error in slot 1 and in the start code "
                  "counted and dropped, 1 us glitch ignored")
    # break threshold: a low of L us, then MAB and a packet that would change the channels
    taken = {}
    for k, low_us in enumerate((76, 78, 79, 80, 81, 82, 84, 86, 88)):
        v = [0, 0, 0x60 + k, 0x70 + k]
        await mc.packet(v, brk=low_us * US, mab=12 * US)
        await Timer(20 * US, unit="ps")
        out = (await fixture_state(b))[0]
        taken[low_us] = out == v[2:]
        # a normal packet in between puts the channels back
        await mc.packet(good)
        await Timer(20 * US, unit="ps")
    dut._log.info(f"DMX fixture break threshold, low (us): taken {taken}")
    assert taken[88] and not taken[76], taken
    assert taken[82] and not taken[79], taken  # measured: 81 us and more taken, 80 us and less not; 1 us of room
    assert await late_flags(b) == (0, 0)


# ---------------------------------------------------------------- both harts
@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_dmx_loopback(dut):
    """Both harts, P0 wired to P1 outside the chip (the test copies P0 to P1): the
    controller sends 40 slots, the fixture takes 8 from address 30. Slot changes from the
    FIFO reach the fixture; start code 0x55 set through the FIFO makes the fixture ignore
    the packets; start code 0 again. The receiver model checks the line meanwhile."""
    rng = random.Random(8)
    uni = [0] + [rng.randrange(256) for _ in range(MAXSLOT)]
    b = await start(dut, 3, {NSLOT: 40, FADRL: 30, FCNT: 8}, uni)

    async def wire():
        while True:
            b.drive(RX, b.level(TX))
            await Edge(b.line(TX))

    w = cocotb.start_soon(wire())
    line = Line(b, TX)
    await Timer(5000 * US, unit="ps")
    out, n_pkt, n_alt, n_err, _ = await fixture_state(b)
    assert out == uni[30:38] and n_pkt >= 2 and n_err == 0, (out, n_pkt, n_err)
    assert gpo_of(b) == uni[30] >> 2
    for n in (30, 33, 37, 38):
        uni[n] = rng.randrange(256)
        await b.send([n, uni[n]])
    await Timer(5000 * US, unit="ps")
    out, n_pkt2, n_alt, n_err, _ = await fixture_state(b)
    assert out == uni[30:38] and n_err == 0, (out, uni[30:38])
    await b.send([0, 0x55])
    await Timer(3000 * US, unit="ps")
    await b.send([31, 0xEE])
    await Timer(3000 * US, unit="ps")
    out, n_pkt3, n_alt3, n_err, _ = await fixture_state(b)
    assert out == uni[30:38] and n_alt3 >= 2, (out, n_alt3)
    await b.send([0, 0])
    uni[31] = 0xEE
    await Timer(3000 * US, unit="ps")
    out, n_pkt4, n_alt4, n_err, _ = await fixture_state(b)
    assert out == uni[30:38] and n_pkt4 > n_pkt3 and n_err == 0, (out, uni[30:38])
    pk, err = decode(line, now())
    check_tx_packets(pk, err, 40, None, "loopback")
    w.cancel()
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"DMX loopback: {len(pk)} packets on the wire, fixture packets {n_pkt4}, "
                  f"ignored {n_alt4}, errors {n_err}; {summary(pk)}")
