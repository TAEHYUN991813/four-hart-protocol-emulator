# NXP MMA51xxL·ams AS5173 PSI5 장(Manchester, frame, parity, CRC3 시험값, sync 뒤 slot 시간)으로 쓴 독립 센서·수신 모델로 psi5.pe 를 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/psi5.pe. Run from a private run directory (docs/psi5.md),
COCOTB_TEST_MODULES=test_psi5; PSI5_FW selects another firmware file (controls).

The PSI5 specification (psi5.org) was not read: the downloads sit behind a web form. The
models are written from two data sheets of PSI5 sensors:
- NXP MMA51xxL data sheet Rev 5.0 (01/2017), PSI5 V1.3: 4.3.1 a logic 0 is an increase of
  current in the middle of the bit, a logic 1 a decrease (here: logic high = the
  modulation current); 4.3.2 two start bits 0, 0, then the data word LSB first; 4.3.3.1
  even parity over the message (Figure 31: data 1E7h has P = 1); 4.3.3.2 CRC x^3 + x + 1,
  seed 111, data LSB first augmented with three 0s, start bits not used; Table 8 CRC
  values; #122/#123 bit time 7.6..8.4 us and 4.9875..5.5125 us (190.5 kbaud);
- ams AS5173 DS001146 (2025), 11.6: the same frame, sent C2 C1 C0, a gap of at least one
  bit between frames; Table 36 (P10P-500/3L at 125 kbit/s): slots at 44..59 us,
  181.3..210 us and 328.9..372.8 us after the sync pulse, 13-bit frames 100.4..107.6 us;
  Table 24 data codes (1E7h Sensor Ready, 1E8h Busy, 1F4h Defect, +-480 sensor data).
Only pins, host bytes and data memory addresses come from the firmware header. Results
are printed as 'PSI5 ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, First, ReadOnly, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("PSI5_FW", os.path.join(HERE, "..", "firmware", "psi5.pe"))
DAT, SYN = 0, 1
M_MODE, S_GH, S_GL, S_N, S_T, S_D = 0, 1, 2, 3, 4, 0x0A
C_TX, C_RX, C_ERR, C_CUT = 0x10, 0x11, 0x12, 0x13
SYNC, CRC, FAST = 1, 2, 4
US = 50


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- PSI5 model
def crc3(d):
    """MMA51xxL 4.3.3.2: seed 111, D0..D9 then three 0s."""
    r = 7
    for b in [(d >> i) & 1 for i in range(10)] + [0, 0, 0]:
        msb = (r >> 2) & 1
        r = ((r << 1) | b) & 7
        if msb:
            r ^= 3
    return r


def frame_bits(d, crc=False):
    bits = [0, 0] + [(d >> i) & 1 for i in range(10)]
    if crc:
        c = crc3(d)
        return bits + [(c >> 2) & 1, (c >> 1) & 1, c & 1]
    return bits + [sum(bits) & 1]                      # even parity


def halves(bits):
    """Manchester halves: a 0 rises in the middle (low, high), a 1 falls (high, low)."""
    out = []
    for b in bits:
        out += [1, 0] if b else [0, 1]
    return out


def decode(ev, half_clk, crc=False, since=0, until=None):
    """Frames from recorded DATA edges: each starts with the rise in the middle of the
    first start bit. Frames not over by `until` (cut by stopping the chip) are left out.
    Returns [(clock of that rise, data, check good)]."""
    n = 15 if crc else 13
    frames, t = [], 0
    rises = [c for c, v in ev if v == 1 and c >= since
             and (until is None or c + (2 * n - 1) * half_clk <= until)]

    def lv(c):
        x = 0
        for tt, v in ev:
            if tt > c:
                break
            x = v
        return x
    for r in rises:
        if r < t:
            continue
        bits = [0]
        for k in range(1, n):
            a = lv(r + (2 * k - 1) * half_clk + half_clk // 2)
            b = lv(r + 2 * k * half_clk + half_clk // 2)
            assert a != b, f"no middle edge in bit {k} of the frame at {r}"
            bits.append(a)
        d = sum(bits[2 + i] << i for i in range(10))
        frames.append((r, d, bits == frame_bits(d, crc)))
        t = r + (2 * n - 1) * half_clk
    return frames


class Sensor:
    """Model sensor on DATA: frames with any half-bit time."""

    def __init__(self, b):
        self.b = b
        b.drive(DAT, 0)

    async def frame(self, d, half_ps, crc=False, bits=None):
        for v in halves(bits or frame_bits(d, crc)):
            self.b.drive(DAT, v)
            await Timer(half_ps, unit="ps")
        self.b.drive(DAT, 0)


async def sync_pulse(b, width_us=16):
    b.drive(SYN, 1)
    await Timer(width_us, unit="us")
    b.drive(SYN, 0)


async def start(dut, harts, mode, data=None):
    b = Bench(dut)
    await b.start()
    b.drive(SYN, 0)
    b.drive(DAT, 0)
    e = Edges(b, DAT)
    d = {M_MODE: mode, S_GH: 0, S_GL: 0, S_N: 0, C_TX: 0, C_RX: 0, C_ERR: 0, C_CUT: 0}
    d.update({S_T + i: 0 for i in range(6)})
    d.update(data or {})
    words, _ = await load(b, text(), harts, data=d)
    return b, e, words


def slot_data(vals):
    d = {}
    for k, v in enumerate(vals):
        d[S_D + 2 * k] = v & 0xFF
        d[S_D + 2 * k + 1] = v >> 8
    return d


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_psi5_model(dut):
    """The model alone: MMA51xxL Table 8, the parity of Figure 31, the halves."""
    tab = {0x000: 0b110, 0x0CC: 0b011, 0x151: 0b000, 0x1E0: 0b011, 0x1F4: 0b010, 0x220: 0b100,
           0x275: 0b111, 0x333: 0b001, 0x3FF: 0b100}
    assert all(crc3(d) == c for d, c in tab.items())
    assert frame_bits(0x1E7)[-1] == 1
    assert halves([0, 1]) == [0, 1, 1, 0]
    dut._log.info("PSI5 model: the 9 CRC values of MMA51xxL Table 8, parity of 1E7h = 1 (Figure 31)")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_psi5_sensor_async(dut):
    """Hart 0 alone, asynchronous, 125 kbit/s, parity: frames decode to the slot 1 data with
    every half exactly 4 us; one frame per 250 us; a host byte changes the data; then
    189 kbit/s with CRC."""
    res = []
    for mode, half_clk, crc in ((0, 200, False), (CRC | FAST, 132, True)):
        b, e, words = await start(dut, 1, mode, slot_data([0x1E7]))
        h = Host(b)
        await Timer(1200, unit="us")
        h.out += [1, 0x34, 0x01]
        await h.wait_sent(200)
        await Timer(800, unit="us")
        t_end = now_clk()
        await h.stop()
        fr = decode(e.ev, half_clk, crc, until=t_end)
        ds = [d for _, d, ok in fr]
        assert all(ok for _, _, ok in fr) and ds[0] == 0x1E7 and ds[-1] == 0x134, fr
        runs = {b2[0] - a[0] for a, b2 in zip(e.ev, e.ev[1:]) if b2[0] - a[0] < 4 * half_clk}
        assert runs <= {half_clk, 2 * half_clk}, sorted(runs)
        per = sorted({b2[0] - a[0] for a, b2 in zip(fr, fr[1:])})
        res.append((mode, sorted(runs), per[:2], len(fr)))
        assert await late(b) == (0, 0)
    dut._log.info(f"PSI5 sensor async: (mode, runs in clocks, frame periods, frames) {res}; words {len(words)}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_psi5_sensor_sync(dut):
    """Hart 0 alone, synchronous, 3 slots, 125 kbit/s, parity, SYNC pulses every 500 us:
    the frames start in the slot windows of AS5173 Table 36 (44..59, 181.3..210,
    328.9..372.8 us after the sync)."""
    b, e, words = await start(dut, 1, SYNC, {**slot_data([0x1E7, 0x220, 0x1E0]), S_N: 3})
    await Timer(30, unit="us")                      # the sensor's set-up
    syn = []
    for _ in range(4):
        syn.append(now_clk())
        await sync_pulse(b)
        await Timer(484, unit="us")
    fr = decode(e.ev, 200)
    rel = []
    for r, d, ok in fr:
        s = max(x for x in syn if x <= r)
        rel.append((round((r - s - 200) / US, 2), d, ok))  # frame start = the rise - one half
    slots = [x[0] for x in rel]
    assert [x[1] for x in rel[:3]] == [0x1E7, 0x220, 0x1E0] and all(x[2] for x in rel), rel
    for k, t in enumerate(slots):
        lo, hi = ((44, 59), (181.3, 210), (328.9, 372.8))[k % 3]
        assert lo <= t <= hi, (k, t)
    assert await late(b) == (0, 0)
    dut._log.info(f"PSI5 sensor sync: frame starts after the sync {sorted(set(slots))} us (windows 44..59, "
                  f"181.3..210, 328.9..372.8), data and parity right; words {len(words)}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_psi5_receiver(dut):
    """Hart 1 alone: frames at 125 kbit/s with parity at the bit time limits (7.6, 8.0,
    8.4 us), a wrong parity, the second start bit 1, then 189 kbit/s with CRC (5.0, 5.25,
    5.5 us) and a wrong CRC; synchronous slot numbering after a SYNC pulse."""
    b, e, words = await start(dut, 2, 0)
    h = Host(b)
    s = Sensor(b)
    await Timer(30, unit="us")
    for half in (3_800_000, 4_000_000, 4_200_000):
        await s.frame(0x1E7, half)
        await Timer(20, unit="us")
    bad = frame_bits(0x0C3)
    bad[-1] ^= 1
    await s.frame(0, 4_000_000, bits=bad)
    await Timer(20, unit="us")
    bad2 = frame_bits(0x0C3)
    bad2[1] = 1
    await s.frame(0, 4_000_000, bits=bad2)
    await Timer(40, unit="us")
    g = list(h.got)
    assert g[:9] == [0, 0xE7, 0x01] * 3, g
    assert g[9:12] == [0, 0xC3, 0x80] and g[12:15] == [0, 0xC3, 0x40], g
    await h.xfer([0x01, 0])
    await h.xfer([0x12, M_MODE, CRC | FAST | SYNC])
    await h.xfer([0x01, 4])
    await h.xfer([0x01, 2])
    await Timer(20, unit="us")
    n0 = len(h.got)
    await sync_pulse(b)
    for half, d in ((2_500_000, 0x220), (2_625_000, 0x275), (2_750_000, 0x3FF)):
        await Timer(30, unit="us")
        await s.frame(d, half, crc=True)
    bad = frame_bits(0x151, crc=True)
    bad[-2] ^= 1
    await Timer(30, unit="us")
    await s.frame(0, 2_625_000, bits=bad)
    await Timer(40, unit="us")
    g2 = h.got[n0:]
    cnt = await h.mem(C_RX, 3)
    await h.stop()
    assert g2[:9] == [1, 0x20, 0x02, 2, 0x75, 0x02, 3, 0xFF, 0x03], g2
    assert g2[9:12] == [3, 0x51, 0x81], g2
    assert cnt == [9, 3, 0], cnt
    dut._log.info(f"PSI5 receiver: 125 kbit/s parity at 7.6/8.0/8.4 us read right, wrong parity and start bit "
                  f"flagged; 189 kbit/s CRC at 5.0/5.25/5.5 us in slots 1..3 after a sync, wrong CRC flagged; "
                  f"counters {cnt}; words {len(words)}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_psi5_loopback(dut):
    """Both harts, synchronous, 3 slots, CRC at 125 kbit/s; the bench gives the SYNC
    pulses; the receiver reports each slot's data."""
    # CRC frames are 15 bits (120 us): slot 1 at 51 us, then gaps of 24 and 35 us for 195 and 350 us
    b, e, words = await start(dut, 3, SYNC | CRC, {**slot_data([0x1E7, 0x123, 0x2AA]), S_N: 3,
                                                   S_T: 0x04, S_T + 1: 0xFB, S_T + 2: 0x02, S_T + 3: 0x58,
                                                   S_T + 4: 0x03, S_T + 5: 0x6B})
    h = Host(b)
    await Timer(30, unit="us")
    for _ in range(2):
        await sync_pulse(b)
        await Timer(484, unit="us")
    await h.stop()
    g = h.got
    assert g == [1, 0xE7, 0x01, 2, 0x23, 0x01, 3, 0xAA, 0x02] * 2, g
    assert await late(b) == (0, 0)
    dut._log.info(f"PSI5 loopback: {g}; words {len(words)}")
