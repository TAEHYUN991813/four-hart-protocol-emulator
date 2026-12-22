# MODBUS over Serial Line V1.02 로 쓴 독립 slave 모델(RTU 8E1/8N2 CRC, ASCII 7E1/7N2 LRC)로 modbus_master.pe 와 modbus_ascii.pe 를 clock 단위로 판정하고 modbus.pe 와 한 칩 루프백하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/modbus_master.pe (RTU) and firmware/modbus_ascii.pe (ASCII).
Run from a private run directory (docs/modbus_master.md), COCOTB_TEST_MODULES=
test_modbus_master; MBM_FW and MBA_FW select other firmware files (controls).

The slave model is written from MODBUS over Serial Line, Specification and Implementation
Guide V1.02 (Modbus.org, 2006) and the MODBUS Application Protocol Specification V1.1b3:
- 2.5.1 RTU character: start, 8 data bits LSB first, parity (even by default), stop; no
  parity takes 2 stop bits. 2.5.1.1: t1.5 and t3.5, fixed at 750 us and 1.750 ms above
  19200 bit/s; a character more than t1.5 after the previous one makes the frame not OK.
  2.5.1.2 / 6.2.2 CRC: preset 0xFFFF, polynomial 0xA001, low byte first.
- 2.5.2 ASCII: start, 7 data bits LSB first, parity, stop (no parity: 2 stop bits);
  frame ':' (0x3A), address, function, data as two hex characters per byte ('0'-'9',
  'A'-'F', high nibble first), LRC as two characters, CR LF. 6.2.1 LRC: the 8-bit sum
  of the bytes (not the ':' and CR LF), two's complemented. Up to 1 s between characters.
- 2.4.1 master: no reply to a broadcast (address 0) and a turnaround delay; a response
  time-out for unicast requests; a reply from an unexpected slave keeps the response
  time-out running; a reply with an error is not processed.
- 3.2 data signaling rates: better than 1 % when sending, a receiver accepts 2 %.
Only the host byte layout, the status codes and the data memory addresses come from the
firmware header. Results are printed as 'MBM ...' (RTU) and 'MBA ...' (ASCII) lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
MBM_FW = os.environ.get("MBM_FW", os.path.join(FW_DIR, "modbus_master.pe"))
MBA_FW = os.environ.get("MBA_FW", os.path.join(FW_DIR, "modbus_ascii.pe"))
SLAVE_FW = os.path.join(FW_DIR, "modbus.pe")
MTX, MRX, MDE = 3, 4, 5
MPAR, MTOH, MTOL, MTAH, MTAL, MSAD, MSVH, MSVL, MOTH, MREQ, MICH, MICL, MSKP = range(0x08, 0x15)
MADDR, MBUS, MCRC, MEXC, MSLV, MCHR = range(6)   # modbus.pe
REG = 0xA0
UNIT_US = 100


def text(path):
    with open(path, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- spec model
def crc16(data):
    """6.2.2."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def rtu_adu(pdu):
    c = crc16(pdu)
    return list(pdu) + [c & 0xFF, c >> 8]


def lrc(data):
    """6.2.1: two's complement of the 8-bit sum."""
    return -sum(data) & 0xFF


def ascii_frame(data, lrc_value=None):
    """2.5.2: ':' + two upper case hex characters per byte + LRC + CR LF."""
    lv = lrc(data) if lrc_value is None else lrc_value
    return [0x3A] + [ord(c) for c in "".join(f"{x:02X}" for x in list(data) + [lv])] + [13, 10]


def char_slots(byte, ndata, parity, parity_error=False):
    """Slots of one character: start, ndata data bits LSB first, even parity or a stop,
    stop."""
    d = [(byte >> i) & 1 for i in range(ndata)]
    p = (sum(d) % 2) ^ parity_error if parity else 1
    return [0] + d + [p, 1]


def timers_us(baud):
    """2.5.1.1: (t1.5, t3.5) in us."""
    if baud > 19200:
        return 750.0, 1750.0
    return 1.5 * 11e6 / baud, 3.5 * 11e6 / baud


def rtu_consts(baud, p=""):
    """Assembler constants for a bit rate, in ticks of 40 ns, counted like modbus.pe from
    the middle of the stop bit (t1.5 + half a bit, t3.5 - t1.5, t3.5 + half a bit)."""
    bit = round(25e6 / baud)
    t15, t35 = (round(t * 25) for t in timers_us(baud))
    if baud <= 19200:
        t15, t35 = round(16.5 * bit), round(38.5 * bit)
    half = bit // 2
    a, c, d = t15 + half, t35 - t15, t35 + half
    return {p + "BIT": bit, p + "HBIT": half, p + "T15H": a >> 8, p + "T15L": a & 0xFF,
            p + "TCWH": c >> 8, p + "TCWL": c & 0xFF, p + "T35H": d >> 8, p + "T35L": d & 0xFF}


# ---------------------------------------------------------------- line model
def decode(e, bitclk, nslots, since, until):
    """Characters on a recorded line after `since`: [(start clock, slots)], each slot
    sampled in its middle from the falling edge of the start bit."""
    out, t = [], since
    while True:
        falls = [c for c, v in e.ev if v == 0 and c > t]
        if not falls or falls[0] + nslots * bitclk > until:
            return out
        s = falls[0]
        out.append((s, [e.level_at(round(s + (i + 0.5) * bitclk)) for i in range(nslots)]))
        t = round(s + (nslots - 0.5) * bitclk)


def char_value(slots, ndata, parity):
    """(byte, ok) of the slots of one character."""
    d = slots[1:1 + ndata]
    ok = slots[0] == 0 and slots[-1] == 1
    ok = ok and (sum(d) + slots[1 + ndata]) % 2 == 0 if parity else ok and slots[1 + ndata] == 1
    return sum(v << i for i, v in enumerate(d)), ok


def check_frame(e, de, chars, bitclk, nslots):
    """Every edge of the frame on the bit grid of its first start edge, characters back to
    back, DE high over the whole frame. Returns (DE lead, DE lag) in clocks."""
    s0 = chars[0][0]
    end = s0 + len(chars) * nslots * bitclk
    edges = [c for c, _ in e.ev if s0 <= c <= end]
    off = sorted({(c - s0) % bitclk for c in edges})
    assert off == [0], f"edges off the {bitclk}-clock grid: {off[:6]}"
    starts = [s - s0 for s, _ in chars]
    assert starts == [k * nslots * bitclk for k in range(len(chars))], f"gaps between characters {starts[:6]}"
    rise = [c for c, v in de.ev if v == 1 and c <= s0]
    fall = [c for c, v in de.ev if v == 0 and c >= end]
    assert rise and fall, "DE not high over the frame"
    assert not [c for c, v in de.ev if v == 0 and rise[-1] < c < end], "DE low inside the frame"
    return s0 - rise[-1], fall[0] - end


class Slave:
    """Model slave on MRX: sends characters with any bit time and gaps (ps)."""

    def __init__(self, b, pin, baud, ndata, parity):
        self.b, self.pin, self.ndata, self.parity = b, pin, ndata, parity
        self.bit_ps = round(1e12 / baud)
        b.drive(pin, 1)

    async def send(self, data, gaps_us=None, parity_error_at=None, scale=1.0, stops=None):
        bit = round(self.bit_ps * scale)
        for k, byte in enumerate(data):
            if gaps_us and k in gaps_us:
                await Timer(round(gaps_us[k] * 1e6), unit="ps")
            slots = char_slots(byte, self.ndata, self.parity, parity_error_at == k)
            if stops == 1 and not self.parity:
                slots = slots[:-1]
            for v in slots:
                self.b.drive(self.pin, v)
                await Timer(bit, unit="ps")


class Rig:
    """One master on the chip, recorded TX and DE, a host coroutine."""

    def __init__(self, b, h, baud, ndata, parity, tx=MTX, de=MDE):
        self.b, self.h, self.ndata, self.parity = b, h, ndata, parity
        self.bitclk = 2 * round(25e6 / baud)
        self.nslots = ndata + 3
        self.etx, self.ede = Edges(b, tx), Edges(b, de)

    async def frame(self, timeout_us=20000):
        """Wait for the next whole frame (DE falls), decode and check it. Returns
        (bytes, DE lead, DE lag, fall clock)."""
        n0 = len([1 for _, v in self.ede.ev if v == 0])
        t0 = get_sim_time("us")
        while len([1 for _, v in self.ede.ev if v == 0]) == n0:
            assert get_sim_time("us") - t0 < timeout_us, "no frame from the master"
            await Timer(20, unit="us")
        falls = [c for c, v in self.ede.ev if v == 0]
        rises = [c for c, v in self.ede.ev if v == 1]
        chars = decode(self.etx, self.bitclk, self.nslots, rises[-1], falls[-1] + 1)
        vals = [char_value(s, self.ndata, self.parity) for _, s in chars]
        assert all(ok for _, ok in vals), f"character framing or parity wrong: {vals}"
        lead, lag = check_frame(self.etx, self.ede, chars, self.bitclk, self.nslots)
        return [v for v, _ in vals], lead, lag, falls[-1]

    async def report(self, n0, timeout_us=20000):
        await self.h.wait_got(n0 + 2, timeout_us)
        await self.h.wait_got(n0 + 2 + self.h.got[n0 + 1], timeout_us)
        st, n = self.h.got[n0], self.h.got[n0 + 1]
        return st, self.h.got[n0 + 2:n0 + 2 + n]


async def counters(h, addr, n):
    return tuple(await h.mem(addr, n))


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_mbm_model(dut):
    """The model alone: CRC-16/MODBUS check value, the RTU and ASCII examples of a read of
    3 registers from slave 0x11 (11 03 00 6B 00 03: CRC 76 87, LRC 7E), character slots."""
    assert crc16(b"123456789") == 0x4B37
    assert rtu_adu([0x11, 0x03, 0x00, 0x6B, 0x00, 0x03])[-2:] == [0x76, 0x87]
    assert crc16(rtu_adu([1, 3, 0, 0, 0, 10])) == 0
    assert lrc([0x11, 0x03, 0x00, 0x6B, 0x00, 0x03]) == 0x7E
    assert bytes(ascii_frame([0x11, 0x03, 0x00, 0x6B, 0x00, 0x03])) == b":1103006B00037E\r\n"
    assert char_slots(0x3A, 7, True) == [0, 0, 1, 0, 1, 1, 1, 0, 0, 1]
    assert char_slots(0x01, 8, False) == [0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 1]
    assert rtu_consts(115200)["BIT"] == 217 and rtu_consts(19200)["T35H"] == 0xC6
    dut._log.info("MBM model: CRC check value 4B37, example CRC 76 87 and LRC 7E, character slots")


async def rtu_start(dut, baud, par=0, tmo=30, tad=10, extra=None):
    b = Bench(dut)
    await b.start()
    slv = Slave(b, MRX, baud, 8, par == 0)
    defs = rtu_consts(baud, "M") if baud != 19200 else {}  # 19200: the file's own constants
    defs.update(extra or {})
    words, _ = await load(b, text(MBM_FW), 2, defs, data={MPAR: par, MTOH: tmo >> 8, MTOL: tmo & 0xFF,
                                                         MTAH: tad >> 8, MTAL: tad & 0xFF, MOTH: 0, MREQ: 0})
    h = Host(b)
    return b, h, slv, Rig(b, h, baud, 8, par == 0), len(words)


async def rtu_case(dut, rig, slv, name, req, reply=None, want=None, delay_us=1800, **kw):
    """Host request -> master frame (checked) -> model reply -> host report (checked)."""
    n0 = len(rig.h.got)
    rig.h.out += [len(req)] + list(req)
    sent, lead, lag, _ = await rig.frame()
    assert sent == rtu_adu(req), f"{name}: frame {[hex(x) for x in sent]} want {[hex(x) for x in rtu_adu(req)]}"
    if reply is not None:
        await Timer(delay_us, unit="us")
        await slv.send(reply, **kw)
    st, data = await rig.report(n0)
    assert (st, data) == want, f"{name}: report {st} {[hex(x) for x in data]} want {want}"
    dut._log.info(f"MBM {name}: frame {' '.join(f'{x:02x}' for x in sent)} on the bit grid, DE "
                  f"{lead // 2} ticks before / {lag // 2} after; report {st} {' '.join(f'{x:02x}' for x in data)}")


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_mbm_rtu(dut):
    """modbus_master.pe alone at 115200 bit/s 8E1 against the model slave: replies,
    exception, CRC wrong, parity error, a gap over t1.5 and one under it, a reply from
    another slave, too long, too short, receive at +-2 %, no reply and broadcast with the
    time-out and turnaround measured to the clock."""
    b, h, slv, rig, nw = await rtu_start(dut, 115200)
    req = [0x11, 0x03, 0x00, 0x6B, 0x00, 0x03]
    rep = [0x11, 0x03, 0x06, 0x02, 0x2B, 0x00, 0x00, 0x00, 0x64]
    await rtu_case(dut, rig, slv, "read 3", req, rtu_adu(rep), (0, rep))
    await rtu_case(dut, rig, slv, "exception", [0x11, 0x05, 0, 1, 0xFF, 0], rtu_adu([0x11, 0x85, 0x02]),
                   (0, [0x11, 0x85, 0x02]))
    bad = rtu_adu(rep)
    bad[-1] ^= 0x01
    await rtu_case(dut, rig, slv, "CRC wrong", req, bad, (2, []))
    await rtu_case(dut, rig, slv, "parity error", req, rtu_adu(rep), (3, []), parity_error_at=4)
    t15, t35 = timers_us(115200)
    await rtu_case(dut, rig, slv, "gap 1.2 x t1.5", req, rtu_adu(rep), (3, []), gaps_us={5: 1.2 * t15})
    await rtu_case(dut, rig, slv, "gap 0.8 x t1.5", req, rtu_adu(rep), (0, rep), gaps_us={5: 0.8 * t15})
    await rtu_case(dut, rig, slv, "bit time +2 %", req, rtu_adu(rep), (0, rep), scale=1.02)
    await rtu_case(dut, rig, slv, "bit time -2 %", req, rtu_adu(rep), (0, rep), scale=0.98)
    longrep = [0x11, 0x03, 28] + list(range(28))
    await rtu_case(dut, rig, slv, "33-byte reply", [0x11, 0x03, 0, 0, 0, 14], rtu_adu(longrep), (3, []))
    await rtu_case(dut, rig, slv, "3-byte reply", req, [0x11, 0x03, 0x00], (2, []))
    # another slave first, then the addressed one: the first is ignored
    n0 = len(h.got)
    h.out += [len(req)] + req
    await rig.frame()
    await Timer(1800, unit="us")
    await slv.send(rtu_adu([0x12] + rep[1:]))
    await Timer(1800, unit="us")
    await slv.send(rtu_adu(rep))
    assert await rig.report(n0) == (0, rep)
    assert (await h.mem(MOTH))[0] == 1
    dut._log.info("MBM another slave: its reply ignored (MOTH 1), the addressed slave's reply reported")
    # no reply: the time-out from the end of the request to the next request
    for name, r1, units in (("no reply", [0x11, 0x07], 30), ("broadcast", [0x00, 0x06, 0, 1, 0, 2], 10)):
        n0 = len(h.got)
        h.out += [len(r1)] + r1 + [2, 0x11, 0x07]
        _, _, _, fall = await rig.frame()
        await Timer(100, unit="us")
        while len([1 for _, v in rig.ede.ev if v == 1]) < 1 + len([1 for _, v in rig.ede.ev if v == 0]):
            await Timer(20, unit="us")
        nxt = [c for c, v in rig.ede.ev if v == 1][-1]
        st, data = await rig.report(n0)
        assert (st, data) == ((1, []) if name == "no reply" else (4, [])), f"{name}: {st} {data}"
        t = nxt - fall
        lo = units * UNIT_US * 50
        assert lo <= t <= lo * 1.01 + 2000, f"{name}: {t} clocks, want {lo}"
        await rig.frame()
        await Timer(4000, unit="us")
        dut._log.info(f"MBM {name}: status {st}; end of request to the next request {t} clocks "
                      f"({t / 50:.1f} us; set {units * UNIT_US} us)")
    await Timer(1000, unit="us")
    await h.stop()
    assert (await mem(b, MREQ))[0] == 15
    assert await late(b) == (0, 0)
    dut._log.info(f"MBM rtu: 15 requests, words {nw}, late flags 0")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_mbm_rtu_noparity(dut):
    """MPAR = 1: the master sends 8N2 (11 slots, two stop bits); takes replies with two
    stop bits and with one."""
    b, h, slv, rig, _ = await rtu_start(dut, 115200, par=1)
    req = [0x01, 0x03, 0x00, 0x00, 0x00, 0x01]
    rep = [0x01, 0x03, 0x02, 0xAB, 0xCD]
    await rtu_case(dut, rig, slv, "8N2 reply", req, rtu_adu(rep), (0, rep))
    await rtu_case(dut, rig, slv, "8N1 reply", req, rtu_adu(rep), (0, rep), stops=1)
    await h.stop()
    assert await late(b) == (0, 0)


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_mbm_rtu_19200(dut):
    """Default constants (19200 bit/s): every bit 2604 clocks (52.08 us, within 1 %)."""
    b, h, slv, rig, _ = await rtu_start(dut, 19200)
    req = [0x11, 0x03, 0x00, 0x6B, 0x00, 0x03]
    rep = [0x11, 0x03, 0x06, 0x02, 0x2B, 0x00, 0x00, 0x00, 0x64]
    assert rig.bitclk == 2604
    await rtu_case(dut, rig, slv, "19200 read 3", req, rtu_adu(rep), (0, rep), delay_us=2100)
    await h.stop()
    assert abs(rig.bitclk * 20e-9 * 19200 - 1) < 0.01
    dut._log.info(f"MBM 19200: bit {rig.bitclk} clocks = {rig.bitclk * 0.02:.3f} us "
                  f"({(rig.bitclk * 20e-9 * 19200 - 1) * 100:+.3f} %)")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_mbm_loop(dut):
    """One chip: modbus.pe (slave 0x11, 32 registers) on hart 0 and modbus_master.pe on
    hart 1, master TX on the slave's RX (P1) and master RX on the slave's TX (P0), 115200
    bit/s. Reads, writes, an exception, a request to an absent slave, a broadcast write;
    both directions decoded by the model."""
    b = Bench(dut)
    await b.start()
    defs = rtu_consts(115200, "M")
    defs.update(rtu_consts(115200))
    defs.update({"MTX": 1, "MRX": 0, "NREG": 32})
    regs = [0x1000 + 0x0101 * k for k in range(32)]
    data = {MADDR: 0x11, MPAR: 0, MTOH: 0, MTOL: 40, MTAH: 0, MTAL: 30, MOTH: 0, MREQ: 0}
    for k, v in enumerate(regs):
        data[REG + 2 * k], data[REG + 2 * k + 1] = v >> 8, v & 0xFF
    words, labels = await load(b, text(SLAVE_FW) + "\n" + text(MBM_FW), 3, defs, data)
    # the slave takes a frame only after t3.5 of silence from its start (2.5.1.1, Figure 14)
    await Timer(2000, unit="us")
    h = Host(b)
    mrig = Rig(b, h, 115200, 8, True, tx=1, de=MDE)
    stx, sde = Edges(b, 0), Edges(b, 2)
    bitclk = mrig.bitclk

    async def tr(name, req, want):
        n0 = len(h.got)
        h.out += [len(req)] + req
        sent, lead, lag, fall = await mrig.frame()
        assert sent == rtu_adu(req), f"{name}: master frame {sent}"
        st, got = await mrig.report(n0)
        assert (st, got) == want, f"{name}: report {st} {[hex(x) for x in got]} want {want}"
        msg = f"MBM loop {name}: request {' '.join(f'{x:02x}' for x in req)} -> {st} {' '.join(f'{x:02x}' for x in got)}"
        if st == 0:  # the slave's reply on P0, checked by the model
            chars = decode(stx, bitclk, 11, fall, now_clk())
            vals = [char_value(s, 8, True) for _, s in chars]
            assert all(ok for _, ok in vals) and [v for v, _ in vals] == rtu_adu(got), f"{name}: slave frame {vals}"
            check_frame(stx, sde, chars, bitclk, 11)
            gap = (chars[0][0] - fall) / 50
            assert gap >= timers_us(115200)[1], f"{name}: reply {gap} us after the request"
            msg += f"; slave reply {gap:.0f} us after the request, on the bit grid"
        dut._log.info(msg)
        await Timer(2000, unit="us")

    await tr("read 4 from 2", [0x11, 0x03, 0, 2, 0, 4],
             (0, [0x11, 0x03, 8] + [x for v in regs[2:6] for x in (v >> 8, v & 0xFF)]))
    await tr("write 5", [0x11, 0x06, 0, 5, 0xBE, 0xEF], (0, [0x11, 0x06, 0, 5, 0xBE, 0xEF]))
    await tr("write 3 from 10", [0x11, 0x10, 0, 10, 0, 3, 6, 1, 2, 3, 4, 5, 6], (0, [0x11, 0x10, 0, 10, 0, 3]))
    await tr("read 10..12", [0x11, 0x03, 0, 10, 0, 3], (0, [0x11, 0x03, 6, 1, 2, 3, 4, 5, 6]))
    await tr("illegal function", [0x11, 0x07], (0, [0x11, 0x87, 0x01]))
    await tr("address 40", [0x11, 0x03, 0, 40, 0, 1], (0, [0x11, 0x83, 0x02]))
    await tr("absent slave 0x22", [0x22, 0x03, 0, 0, 0, 1], (1, []))
    await tr("broadcast write 7", [0x00, 0x06, 0, 7, 0x12, 0x34], (4, []))
    await tr("read 7", [0x11, 0x03, 0, 7, 0, 1], (0, [0x11, 0x03, 2, 0x12, 0x34]))
    await h.stop()
    raw = await mem(b, REG, 64)
    got = [raw[2 * k] << 8 | raw[2 * k + 1] for k in range(32)]
    want = list(regs)
    want[5], want[7], want[10:13] = 0xBEEF, 0x1234, [0x0102, 0x0304, 0x0506]
    assert got == want, "slave registers"
    assert await late(b) == (0, 0)
    dut._log.info(f"MBM loop: slave registers as written, {len(words)} words (master from {labels['hart1']}), "
                  f"late flags 0")


# ---------------------------------------------------------------- ASCII
async def ascii_start(dut, baud, par=0, tmo=30, tad=10, ict=10):
    b = Bench(dut)
    await b.start()
    slv = Slave(b, MRX, baud, 7, par == 0)
    defs = {"MBIT": round(25e6 / baud), "MHBIT": round(25e6 / baud) // 2}
    words, _ = await load(b, text(MBA_FW), 2, defs,
                          data={MPAR: par, MTOH: tmo >> 8, MTOL: tmo & 0xFF, MTAH: tad >> 8, MTAL: tad & 0xFF,
                                MICH: ict >> 8, MICL: ict & 0xFF, MOTH: 0, MREQ: 0, MSKP: 0})
    h = Host(b)
    return b, h, slv, Rig(b, h, baud, 7, par == 0), len(words)


async def ascii_case(dut, rig, slv, name, req, reply=None, want=None, delay_us=300, **kw):
    n0 = len(rig.h.got)
    rig.h.out += [len(req)] + list(req)
    sent, lead, lag, _ = await rig.frame()
    assert sent == ascii_frame(req), f"{name}: frame {bytes(sent)} want {bytes(ascii_frame(req))}"
    if reply is not None:
        await Timer(delay_us, unit="us")
        await slv.send(reply, **kw)
    st, data = await rig.report(n0)
    assert (st, data) == want, f"{name}: report {st} {[hex(x) for x in data]} want {want}"
    dut._log.info(f"MBA {name}: frame {bytes(sent)!r} on the bit grid, DE {lead // 2} ticks before / "
                  f"{lag // 2} after; report {st} {' '.join(f'{x:02x}' for x in data)}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_mba_ascii(dut):
    """modbus_ascii.pe alone at 115200 bit/s 7E1 against the model slave: replies, LRC
    wrong, parity error, not hex ('G', lower case 'b'), an odd number of digits, CR
    without LF, a gap over the inter-character time-out, characters before ':', ':' in the
    middle of a frame, another slave, no reply and broadcast with the times measured."""
    b, h, slv, rig, nw = await ascii_start(dut, 115200)
    req = [0x11, 0x03, 0x00, 0x6B, 0x00, 0x03]
    rep = [0x11, 0x03, 0x06, 0xAE, 0x41, 0x56, 0x52, 0x43, 0x40]
    good = ascii_frame(rep)
    await ascii_case(dut, rig, slv, "read 3", req, good, (0, rep))
    await ascii_case(dut, rig, slv, "exception", [0x11, 0x06, 0, 1, 0, 3], ascii_frame([0x11, 0x86, 0x02]),
                     (0, [0x11, 0x86, 0x02]))
    await ascii_case(dut, rig, slv, "LRC wrong", req, ascii_frame(rep, lrc(rep) ^ 1), (2, []))
    await ascii_case(dut, rig, slv, "parity error", req, good, (3, []), parity_error_at=6)
    g = list(good)
    g[5] = ord("G")
    await ascii_case(dut, rig, slv, "digit G", req, g, (3, []))
    await ascii_case(dut, rig, slv, "lower case b", req, good[:8] + [ord("b")] + good[9:], (3, []))
    await ascii_case(dut, rig, slv, "odd digits", req, good[:5] + good[6:], (3, []))
    await ascii_case(dut, rig, slv, "CR without LF", req, good[:-1] + [ord("X")], (3, []))
    await ascii_case(dut, rig, slv, "gap 1.5 x ICT", req, good, (3, []), gaps_us={7: 1500})
    await ascii_case(dut, rig, slv, "gap 0.8 x ICT", req, good, (0, rep), gaps_us={7: 800})
    await ascii_case(dut, rig, slv, "noise before ':'", req, [ord("x"), 13, 10] + good, (0, rep))
    await ascii_case(dut, rig, slv, "':' restarts", req, good[:9] + good, (0, rep))
    await ascii_case(dut, rig, slv, "bit time +2 %", req, good, (0, rep), scale=1.02)
    await ascii_case(dut, rig, slv, "bit time -2 %", req, good, (0, rep), scale=0.98)
    n0 = len(h.got)
    h.out += [len(req)] + req
    await rig.frame()
    await Timer(300, unit="us")
    await slv.send(ascii_frame([0x12] + rep[1:]))
    await Timer(300, unit="us")
    await slv.send(good)
    assert await rig.report(n0) == (0, rep)
    assert tuple(await h.mem(MOTH)) == (1,)
    dut._log.info("MBA another slave: its reply ignored (MOTH 1), the addressed slave's reply reported")
    for name, r1, units in (("no reply", [0x11, 0x07], 30), ("broadcast", [0x00, 0x06, 0, 1, 0, 2], 10)):
        n0 = len(h.got)
        h.out += [len(r1)] + r1 + [2, 0x11, 0x07]
        _, _, _, fall = await rig.frame()
        while len([1 for _, v in rig.ede.ev if v == 1]) < 1 + len([1 for _, v in rig.ede.ev if v == 0]):
            await Timer(20, unit="us")
        nxt = [c for c, v in rig.ede.ev if v == 1][-1]
        st, data = await rig.report(n0)
        assert (st, data) == ((1, []) if name == "no reply" else (4, [])), f"{name}: {st} {data}"
        t = nxt - fall
        lo = units * UNIT_US * 50
        assert lo <= t <= lo * 1.01 + 2000, f"{name}: {t} clocks, want {lo}"
        await rig.frame()
        await Timer(4000, unit="us")
        dut._log.info(f"MBA {name}: status {st}; end of request to the next request {t} clocks "
                      f"({t / 50:.1f} us; set {units * UNIT_US} us)")
    await h.stop()
    skp = (await mem(b, MSKP))[0]
    assert skp == 3, f"MSKP {skp}"
    assert (await mem(b, MREQ))[0] == 19
    assert await late(b) == (0, 0)
    dut._log.info(f"MBA ascii: 19 requests, 3 characters before ':' skipped, words {nw}, late flags 0")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_mba_noparity(dut):
    """MPAR = 1: 7N2 frames out (10 slots, two stop bits); replies with two stop bits and
    with one are taken."""
    b, h, slv, rig, _ = await ascii_start(dut, 115200, par=1)
    req = [0x01, 0x03, 0x00, 0x00, 0x00, 0x01]
    rep = [0x01, 0x03, 0x02, 0x00, 0x2A]
    await ascii_case(dut, rig, slv, "7N2 reply", req, ascii_frame(rep), (0, rep))
    await ascii_case(dut, rig, slv, "7N1 reply", req, ascii_frame(rep), (0, rep), stops=1)
    await h.stop()
    assert await late(b) == (0, 0)
