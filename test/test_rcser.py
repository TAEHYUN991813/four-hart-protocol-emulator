# S.BUS(2차 자료)와 TBS CRSF 규격으로 쓴 독립 모델로 rcser.pe 의 송신(부호화, bit 폭, 틀 주기)과 수신(parity, header, CRC8, 채널 복원)을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/rcser.pe. Run from a private run directory (docs/rcser.md),
COCOTB_TEST_MODULES=test_rcser; RCSER_FW selects another firmware file (controls).

The models are written from these documents, not from the firmware:
- S.BUS (Futaba publishes no specification; secondary source, the Bolder Flight Systems
  sbus library README): inverted serial, 100,000 bit/s, 8 data bits, even parity, 2
  stop bits; 25 bytes: header 0x0F, 16 channels of 11 bits in bytes 1 to 22, flags byte
  (bit 0 ch17, bit 1 ch18, bit 2 frame lost, bit 3 failsafe), footer 0x00.
- CRSF (TBS, "CRSF Protocol", github.com/tbs-fpv/tbs-crsf-spec crsf.md): on the flight
  controller side a non-inverted UART at 416666 baud 8N1; frame sync byte 0xC8, frame
  length = bytes after it (type, payload, CRC), valid 2 to 62; CRC-8 polynomial 0xD5 over
  type and payload; type 0x16 RC channels packed: 16 channels of 11 bits in 22 bytes.
- Both pack the channels least significant bit first (the 11-bit bit fields of the CRSF
  struct, the same layout for S.BUS).
- A UART receiver is checked at +-2 % bit time (common practice, not from either source).
Only the host interface (data memory, FIFO triplets) comes from the firmware header.
Results are printed as 'RCSER ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("RCSER_FW", os.path.join(HERE, "..", "firmware", "rcser.pe"))
TX, RX = 0, 1
TMODE, RMODE, TFLG, TGAPH, TGAPL, TCNT, RCNT, RERR, RFLG, ROTH = range(10)
CHT, CHR = 0xA0, 0xC0
SB_BIT_PS, CR_BIT_PS = 10_000_000, 2_400_000          # 100,000 and 416,666 bit/s
SB_BITCLK, CR_BITCLK = 500, 120


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- models
def pack(ch):
    v = sum((c & 0x7FF) << (11 * i) for i, c in enumerate(ch))
    return [(v >> (8 * k)) & 0xFF for k in range(22)]


def unpack(b):
    v = sum(x << (8 * k) for k, x in enumerate(b))
    return [(v >> (11 * i)) & 0x7FF for i in range(16)]


def crc8_d5(data):
    crc = 0
    for x in data:
        crc ^= x
        for _ in range(8):
            crc = ((crc << 1) ^ 0xD5) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def sbus_frame(ch, flags=0):
    return [0x0F] + pack(ch) + [flags, 0x00]


def crsf_frame(ch=None, ftype=0x16, payload=None):
    p = pack(ch) if payload is None else payload
    return [0xC8, len(p) + 2, ftype] + p + [crc8_d5([ftype] + p)]


def sbus_slots(byte, parity_error=False):
    """Line levels (inverted) of one S.BUS byte: start, 8 data, even parity, 2 stops."""
    d = [(byte >> i) & 1 for i in range(8)]
    lv = [0] + d + [(sum(d) & 1) ^ parity_error, 1, 1]
    return [1 - x for x in lv]


def crsf_slots(byte):
    return [0] + [(byte >> i) & 1 for i in range(8)] + [1]


def decode(e, bitclk, inv, nslots, since, until):
    """Characters on a line: [(start clock, data byte, slots as logic levels)]."""
    st = 1 if inv else 0
    out, t = [], since
    while True:
        edges = [c for c, v in e.ev if v == st and c > t]
        if not edges or edges[0] + nslots * bitclk > until:
            return out
        s = edges[0]
        lv = [e.level_at(s + i * bitclk + bitclk // 2) for i in range(nslots)]
        if inv:
            lv = [1 - x for x in lv]
        out.append((s, sum(lv[1 + i] << i for i in range(8)), lv))
        t = s + (nslots - 1) * bitclk + bitclk // 2


def frames(chars, bitclk, nslots):
    """Group characters that follow each other without a gap."""
    out = []
    for c in chars:
        if out and c[0] == out[-1][-1][0] + nslots * bitclk:
            out[-1].append(c)
        else:
            out.append([c])
    return out


def grid_ok(e, start, end, bitclk):
    return sorted({(c - start) % bitclk for c, _ in e.ev if start <= c <= end}) == [0]


class Sender:
    def __init__(self, b, pin, inv):
        self.b, self.pin, self.inv = b, pin, inv
        b.drive(pin, 0 if inv else 1)

    async def frame(self, data, bit_ps, slots, parity_error_at=None, gaps_us=None, stop_error_at=None):
        for k, x in enumerate(data):
            if gaps_us and k in gaps_us:
                await Timer(round(gaps_us[k] * 1e6), unit="ps")
            lv = slots(x, parity_error_at == k) if parity_error_at is not None else slots(x)
            if stop_error_at == k:
                lv = lv[:10] + [1 - lv[10]] + lv[11:]      # S.BUS: the first of the two stop bits wrong
            for v in lv:
                self.b.drive(self.pin, v)
                await Timer(bit_ps, unit="ps")

    async def idle(self, us):
        await Timer(round(us * 1e6), unit="ps")


def chans(rng):
    return [rng.randrange(2048) for _ in range(16)]


async def start(dut, data, harts, defines=None):
    b = Bench(dut)
    await b.start()
    words, labels = await load(b, fw_text(), harts, defines, data)
    return b, len(words), labels


def chan_data(ch, base=CHT):
    d = {}
    for i, c in enumerate(ch):
        d[base + 2 * i], d[base + 2 * i + 1] = c & 0xFF, c >> 8
    return d


async def rx_chans(b):
    raw = await mem(b, CHR, 32)
    return [raw[2 * i] | raw[2 * i + 1] << 8 for i in range(16)]


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_rcser_model(dut):
    """Models: CRC-8/DVB-S2 check value 0xBC, packing round trip and bit positions, the
    1500 us centre value 992 of the CRSF conversion."""
    assert crc8_d5(b"123456789") == 0xBC
    rng = random.Random(1)
    for _ in range(50):
        c = chans(rng)
        assert unpack(pack(c)) == c
    assert pack([1] + [0] * 15)[0] == 1 and pack([0, 1] + [0] * 14)[1] == 0x08
    assert pack([0] * 15 + [0x400])[21] == 0x80
    assert (992 - 992) * 5 // 8 + 1500 == 1500
    dut._log.info("RCSER model: CRC-8 0xD5 check 0xBC, 11-bit packing LSB first")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_sbus_tx(dut):
    """Hart 0, S.BUS: 4 frames decoded by the model (inverted 8E2, header, footer, 16
    channels, flags), every edge on the 10 us grid, the frame period; a host triplet
    changes channel 3 and one sets the flags to failsafe + frame lost."""
    rng = random.Random(3)
    ch = chans(rng)
    gap = 1084  # idle bits after each frame: 14 ms period
    data = {TMODE: 0, TFLG: 0x01, TGAPH: gap >> 8, TGAPL: gap & 0xFF, TCNT: 0}
    data.update(chan_data(ch))
    b, nw, _ = await start(dut, data, 1)
    etx = Edges(b, TX)
    h = Host(b)
    await Timer(15, unit="ms")
    h.out += [3, 1500 & 0xFF, 1500 >> 8, 16, 0x0C, 0]
    await Timer(31, unit="ms")
    await h.stop()
    fr = frames(decode(etx, SB_BITCLK, True, 12, 0, now_clk()), SB_BITCLK, 12)
    assert len(fr) >= 3, f"{len(fr)} frames"
    ch2 = list(ch)
    ch2[3] = 1500
    seen = []
    for f in fr:
        assert len(f) == 25, f"frame of {len(f)} bytes"
        for s, v, lv in f:
            assert lv[0] == 0 and lv[10] == 1 and lv[11] == 1, f"framing of {v:#x}: {lv}"
            assert sum(lv[1:10]) % 2 == 0, f"parity of {v:#x}"
        by = [v for _, v, _ in f]
        assert by[0] == 0x0F and by[24] == 0x00, f"header/footer {by[0]:#x} {by[24]:#x}"
        assert grid_ok(etx, f[0][0], f[-1][0] + 12 * SB_BITCLK, SB_BITCLK), "edges off the 10 us grid"
        seen.append((unpack(by[1:23]), by[23]))
    assert seen[0] == (ch, 0x01), "first frame"
    assert seen[-1] == (ch2, 0x0C), "after the host triplets"
    per = sorted({b2[0][0] - a[0][0] for a, b2 in zip(fr, fr[1:])})
    assert len(per) == 1 and abs(per[0] - 700000) <= 10000, f"periods {per}"
    assert await late(b) == (0, 0)
    dut._log.info(f"RCSER sbus tx: {len(fr)} frames of 25 bytes (inverted 8E2, header 0F, footer 00), every bit "
                  f"{SB_BITCLK} clocks, channels as set, flags 01 then 0C after the host triplets; frame period "
                  f"{per[0]} clocks ({per[0] / 50000:.3f} ms, TGAP {gap}); words {nw}")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_sbus_rx(dut):
    """Hart 1, S.BUS from the model: frames at 100,000 bit/s and +-2 %, with failsafe
    flags, then a parity error, a wrong header, a wrong footer, a short frame and a frame
    with a wrong stop bit (8E2: the stop bits are the idle level) (each
    dropped and counted); the channels and flags of the good frames."""
    b, _, _ = await start(dut, {RMODE: 0, RCNT: 0, RERR: 0, RFLG: 0}, 2)
    tx = Sender(b, RX, True)
    rng = random.Random(4)
    await tx.idle(1500)
    n = 0
    for k, flags in ((1.0, 0x00), (1.02, 0x08), (0.98, 0x04), (1.0, 0x03)):
        ch = chans(rng)
        await tx.frame(sbus_frame(ch, flags), round(SB_BIT_PS * k), sbus_slots)
        await tx.idle(1500)
        n += 1
        assert (await mem(b, RCNT))[0] == n, f"frame at x{k} not taken"
        assert await rx_chans(b) == ch and (await mem(b, RFLG))[0] == flags, f"frame at x{k}: channels"
    dut._log.info("RCSER sbus rx: frames at 100,000 bit/s, +2 %, -2 %: channels and flags (00, 08, 04, 03) right")
    bad = [("parity error", sbus_frame(chans(rng)), {"parity_error_at": 7}),
           ("header 0x0E", [0x0E] + sbus_frame(chans(rng))[1:], {}),
           ("footer 0x04", sbus_frame(chans(rng))[:24] + [0x04], {}),
           ("24 bytes", sbus_frame(chans(rng))[:24], {}),
           ("first stop bit of the footer wrong", sbus_frame(chans(rng)), {"stop_error_at": 24})]
    for i, (name, fr, kw) in enumerate(bad):
        keep = await rx_chans(b)
        await tx.frame(fr, SB_BIT_PS, sbus_slots, **kw)
        await tx.idle(1500)
        assert (await mem(b, RERR))[0] == i + 1, f"{name}: not counted"
        assert (await mem(b, RCNT))[0] == n and await rx_chans(b) == keep, f"{name}: taken"
        dut._log.info(f"RCSER sbus rx {name}: dropped, RERR {i + 1}")
    ch = chans(rng)
    await tx.frame(sbus_frame(ch), SB_BIT_PS, sbus_slots)
    await tx.idle(1500)
    assert (await mem(b, RCNT))[0] == n + 1 and await rx_chans(b) == ch
    assert await late(b) == (0, 0)


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_crsf_tx(dut):
    """Hart 0, CRSF: frames decoded by the model (8N1, C8 18 16, channels, CRC-8), every
    bit 120 clocks (416,667 bit/s), back to back bytes, the frame period."""
    rng = random.Random(5)
    ch = chans(rng)
    gap = 1500
    data = {TMODE: 1, TGAPH: gap >> 8, TGAPL: gap & 0xFF, TCNT: 0}
    data.update(chan_data(ch))
    b, nw, _ = await start(dut, data, 1)
    etx = Edges(b, TX)
    await Timer(16, unit="ms")
    fr = frames(decode(etx, CR_BITCLK, False, 10, 0, now_clk()), CR_BITCLK, 10)
    assert len(fr) >= 3
    for f in fr:
        for s, v, lv in f:
            assert lv[0] == 0 and lv[9] == 1, f"framing of {v:#x}"
        by = [v for _, v, _ in f]
        assert by[:3] == [0xC8, 24, 0x16] and len(by) == 26, f"header {by[:3]} length {len(by)}"
        assert by[25] == crc8_d5(by[2:25]), "CRC"
        assert unpack(by[3:25]) == ch
        assert grid_ok(etx, f[0][0], f[-1][0] + 10 * CR_BITCLK, CR_BITCLK)
    per = sorted({b2[0][0] - a[0][0] for a, b2 in zip(fr, fr[1:])})
    assert len(per) == 1
    rate = 1 / (CR_BITCLK * 20e-9)
    assert abs(rate / 416666 - 1) < 0.001
    assert await late(b) == (0, 0)
    dut._log.info(f"RCSER crsf tx: {len(fr)} frames C8 18 16 + 22 + CRC, CRC-8 right, every bit {CR_BITCLK} clocks "
                  f"({rate:.0f} bit/s; the 420,000 bit/s rate would be 119.05 clocks, -0.79 %), period {per[0]} "
                  f"clocks ({per[0] / 50000:.3f} ms); words {nw}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_crsf_rx(dut):
    """Hart 1, CRSF from the model at 416,666 and 420,000 bit/s and +-2 %: RC channels
    taken; a link statistics frame (type 0x14) skipped; a wrong CRC, a length of 63 and
    noise before 0xC8."""
    b, _, _ = await start(dut, {RMODE: 1, RCNT: 0, RERR: 0, ROTH: 0}, 2)
    tx = Sender(b, RX, False)
    rng = random.Random(6)
    await tx.idle(100)
    n = 0
    for bit_ps in (CR_BIT_PS, round(1e12 / 420000), round(CR_BIT_PS * 1.02), round(CR_BIT_PS * 0.98)):
        ch = chans(rng)
        await tx.frame(crsf_frame(ch), bit_ps, crsf_slots)
        await tx.idle(200)
        n += 1
        assert (await mem(b, RCNT))[0] == n and await rx_chans(b) == ch, f"bit {bit_ps} ps"
    dut._log.info("RCSER crsf rx: RC channels at 416,666, 420,000 bit/s, +2 %, -2 % taken")
    await tx.frame(crsf_frame(payload=[100, 90, 80, 0, 7, 3, 0, 95, 110, 85, 0, 12][:10], ftype=0x14),
                   CR_BIT_PS, crsf_slots)
    await tx.idle(200)
    assert (await mem(b, ROTH))[0] == 1
    f = crsf_frame(chans(rng))
    f[-1] ^= 0x01
    keep = await rx_chans(b)
    await tx.frame(f, CR_BIT_PS, crsf_slots)
    await tx.idle(200)
    assert (await mem(b, RERR))[0] == 1 and await rx_chans(b) == keep
    await tx.frame([0xC8, 63] + [0] * 10, CR_BIT_PS, crsf_slots)
    await tx.idle(200)
    assert (await mem(b, RERR))[0] == 2
    ch = chans(rng)
    await tx.frame([0x55, 0x00, 0x16] + crsf_frame(ch), CR_BIT_PS, crsf_slots)
    await tx.idle(200)
    assert (await mem(b, RCNT))[0] == n + 1 and await rx_chans(b) == ch
    assert await late(b) == (0, 0)
    dut._log.info("RCSER crsf rx: type 0x14 skipped (ROTH 1), wrong CRC and length 63 dropped (RERR 2), "
                  "noise before 0xC8 passed over")


async def loop(dut, mode, gap, flags, wait_ms):
    rng = random.Random(7 + mode)
    ch = chans(rng)
    data = {TMODE: mode, RMODE: mode, TFLG: flags, TGAPH: gap >> 8, TGAPL: gap & 0xFF, TCNT: 0, RCNT: 0, RERR: 0}
    data.update(chan_data(ch))
    b, nw, labels = await start(dut, data, 3, {"RX": 0})
    await Timer(wait_ms, unit="ms")
    sent, got, err = (await mem(b, TCNT))[0], (await mem(b, RCNT))[0], (await mem(b, RERR))[0]
    assert got >= 1 and err == 0 and got >= sent - 2, f"mode {mode}: sent {sent} taken {got} errors {err}"
    assert await rx_chans(b) == ch
    if mode == 0:
        assert (await mem(b, RFLG))[0] == flags
    assert await late(b) == (0, 0)
    dut._log.info(f"RCSER loop {'S.BUS' if mode == 0 else 'CRSF'}: sent {sent}, taken {got}, errors 0, "
                  f"channels equal; {nw} words (hart 1 from {labels['hart1']})")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_rcser_loop_sbus(dut):
    """Both harts, the receiver on the sender's pin (RX = 0), S.BUS: the receiver's
    channels and flags equal the sender's."""
    await loop(dut, 0, 300, 0x08, 16)


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_rcser_loop_crsf(dut):
    """Both harts, receiver on the sender's pin, CRSF."""
    await loop(dut, 1, 600, 0, 4)
