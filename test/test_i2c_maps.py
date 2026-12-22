# I2C target 메모리 map 세 가지(DDC/EDID, QSFP SFF-8636, IPMB)를 VESA, SNIA SFF, IPMB 원문으로 쓴 모델로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/edid.pe, firmware/qsfp.pe and firmware/ipmb.pe (docs/i2c_maps.md).
Run from a private run directory with COCOTB_TEST_MODULES=test_i2c_maps; EDID_FW, QSFP_FW
and IPMB_FW select other firmware files (controls).

The models are written from the documents, not from the firmware:
- EDID: VESA E-EDID Release A Rev. 2 (EDID 1.4): 3.3 header, 3.4 vendor and product ID,
  3.5 version 1.4, 3.6 to 3.9, 3.10.2 detailed timing descriptor, 3.10.3 display
  descriptors (FDh range limits, FCh name, 10h dummy), 3.11 / Table 3.40 extension count
  and checksum, Table 2.7 extension tag FFh. VESA E-DDC 1.2: 2.2.6.1 two 128-byte
  sequential reads, 6.1 to 6.3 current, random and sequential reads, 9.1.2 a display
  without a segment pointer does not acknowledge 60h and the host goes on with the read.
- QSFP: SFF-8636 Rev 2.12 (sections in qsfp.pe) and SFF-8679 Rev 1.9 6.3.1 (ModSelL),
  6.3.5 (IntL), Table A-1 (Deselect_Abort 2 ms).
- IPMB: IPMB v1.0 rev 1.0 Table 1-2 (checksum), 2.5, 2.5.1, 2.9, 2.11 / Figure 2-2,
  Table 4-1; the checksum function is checked against the bytes of its Figure 5-1 and the
  header of Figure 5-2. IPMI v2.0 command and completion code values (secondary sources).
The controller, target and bus monitor are the UM10204 models of test_i2c.py.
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
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_eeprom24 import chip_array, preload  # noqa: E402
from fw_host import Edges  # noqa: E402
from test_i2c import Bus, Controller, Monitor, Target, fmt_mins, gpi  # noqa: E402

FW = {k: os.environ.get(f"{k.upper()}_FW", os.path.join(HERE, "..", "firmware", f"{k}.pe"))
      for k in ("edid", "qsfp", "ipmb")}
SCL, SDA = 6, 7
CLK_NS = 20


def now_ns():
    return get_sim_time("ns")


async def boot(dut, name, data=None, settings=None):
    """Load a firmware; data: the 256-byte map (DATA_W + FRAME_W); settings: {addr: bytes}."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCL, SDA)
    mon = Monitor(bus, chip_pins=True)
    with open(FW[name], encoding="utf8") as f:
        words, _ = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    if data is not None:
        await preload(b, list(data))
    for addr, val in (settings or {}).items():
        await b.xfer([0x12, addr] + list(val))
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    t_run = now_ns()
    await b.xfer([0x01, 1])
    return b, bus, mon, len(words), t_run


async def reload(b, name, settings):
    """Stop, load again, DATA_W the settings, soft reset, run (same Bench, same clock)."""
    with open(FW[name], encoding="utf8") as f:
        words, _ = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    for addr, val in settings.items():
        await b.xfer([0x12, addr] + list(val))
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])


class OeLog:
    """(ns, 1 if the chip drives the pin) at every change of uio_oe for one pin."""

    def __init__(self, dut, pin):
        self.dut, self.pin, self.ev = dut, pin, []
        cocotb.start_soon(self._run())

    async def _run(self):
        from cocotb.triggers import Edge
        while True:
            await Edge(self.dut.uio_oe)
            v = int(self.dut.uio_oe.value) >> self.pin & 1
            if not self.ev or self.ev[-1][1] != v:
                self.ev.append((now_ns(), v))


def addr_tokens(tokens):
    """The address byte (value, A/N) after every START or repeated START."""
    return [tokens[i + 1] for i, t in enumerate(tokens[:-1]) if t in ("S", "Sr")]


def last_stop(ev, before):
    """Time of the last STOP (SDA rising while SCL high) before `before`."""
    return max(t for (_, s0, d0), (t, s, d) in zip(ev, ev[1:]) if s0 == s == 1 and d0 == 0
               and d == 1 and t <= before)


def tvd_max(ev):
    """Longest time from an SCL fall to the next SDA change in the same LOW (UM10204
    tVD;DAT, Table 10: at most 0.9 us in Fm, 3.45 us in Sm)."""
    best, t_fall = 0, None
    for (_, s0, d0), (t, s, d) in zip(ev, ev[1:]):
        if s0 == 1 and s == 0:
            t_fall = t
        elif s0 == 0 and s == 1:
            t_fall = None
        elif s == 0 and d != d0 and t_fall is not None:
            best, t_fall = max(best, t - t_fall), None
    return best


def fm_controller(bus, **kw):
    return Controller(bus, low_ns=1300, high_ns=1200, hold_ns=300, **kw)


# ============================================================== EDID (VESA E-EDID A2)

def edid_base():
    """Block 0 of an EDID 1.4 for a 640x480 at 60 Hz display, field by field; the checksum
    (7Fh) is left 0 for the firmware to fill."""
    e = bytearray(128)
    e[0:8] = bytes([0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00])        # 3.3
    name = "PEM"                                                              # 3.4.1
    v = 0
    for ch in name:
        v = (v << 5) | (ord(ch) - ord("A") + 1)
    e[8:10] = v.to_bytes(2, "big")
    e[10:12] = (0x0640).to_bytes(2, "little")                                 # 3.4.2
    e[12:16] = (0x20261112).to_bytes(4, "little")                             # 3.4.3
    e[16], e[17] = 45, 2026 - 1990                                            # 3.4.4
    e[18], e[19] = 1, 4                                                       # 3.5
    e[20] = 0x80                     # 3.6.1 digital input, depth and interface undefined
    e[21], e[22] = 52, 29            # 3.6.2 screen size in cm
    e[23] = 120                      # 3.6.3 gamma 2.2: (2.2 x 100) - 100
    e[24] = 0x06                     # 3.6.4 sRGB default, preferred timing is native
    e[25:35] = bytes([0xEE, 0x91, 0xA3, 0x54, 0x4C, 0x99, 0x26, 0x0F, 0x50, 0x54])  # 3.7
    e[35:38] = bytes([0x20, 0x00, 0x00])  # 3.8 established timing I bit 5: 640x480 at 60
    e[38:54] = bytes([0x01, 0x01] * 8)    # 3.9 standard timings unused
    # 3.10.2 detailed timing (Table 3.21): 25.175 MHz, H 640 + 160 (16, 96), V 480 + 45
    # (10, 2), 520 x 290 mm, digital separate sync, both polarities negative.
    pclk, ha, hb, va, vb, hfp, hsw, vfp, vsw, hmm, vmm = 2517, 640, 160, 480, 45, 16, 96, 10, 2, 520, 290
    e[54:72] = bytes([pclk & 0xFF, pclk >> 8, ha & 0xFF, hb & 0xFF, ((ha >> 8) << 4) | (hb >> 8),
                      va & 0xFF, vb & 0xFF, ((va >> 8) << 4) | (vb >> 8), hfp & 0xFF, hsw & 0xFF,
                      ((vfp & 0xF) << 4) | (vsw & 0xF),
                      ((hfp >> 8) << 6) | ((hsw >> 8) << 4) | ((vfp >> 4) << 2) | (vsw >> 4),
                      hmm & 0xFF, vmm & 0xFF, ((hmm >> 8) << 4) | (vmm >> 8), 0, 0, 0x18])
    # 3.10.3.3 range limits (FDh): 59-61 Hz, 31-32 kHz, 30 MHz, default GTF
    e[72:90] = bytes([0, 0, 0, 0xFD, 0, 59, 61, 31, 32, 3, 0x00, 0x0A] + [0x20] * 6)
    e[90:108] = bytes([0, 0, 0, 0xFC, 0]) + b"PE VGA 640\n".ljust(13, b" ")   # 3.10.3.4
    e[108:126] = bytes([0, 0, 0, 0x10, 0] + [0] * 13)                          # dummy (10h)
    e[126] = 1                                                                # 3.11
    return e


def edid_ext(seed=7):
    """Block 1: an extension with tag FFh (defined by the manufacturer, Table 2.7)."""
    rng = random.Random(seed)
    x = bytearray(rng.randrange(256) for _ in range(128))
    x[0], x[127] = 0xFF, 0
    return x


def edid_check(block):
    """3.11: the 128 bytes sum to 00h."""
    return sum(block) & 0xFF == 0


def parse_dtd(d):
    """Table 3.21: pixel clock, H/V active, blanking, sync offset and width."""
    return dict(pclk_khz=(d[0] | d[1] << 8) * 10, ha=d[2] | (d[4] >> 4) << 8,
                hb=d[3] | (d[4] & 15) << 8, va=d[5] | (d[7] >> 4) << 8, vb=d[6] | (d[7] & 15) << 8,
                hfp=d[8] | (d[11] >> 6) << 8, hsw=d[9] | ((d[11] >> 4) & 3) << 8,
                vfp=(d[10] >> 4) | ((d[11] >> 2) & 3) << 4, vsw=(d[10] & 15) | (d[11] & 3) << 4)


class Display:
    """DDC side of a display (E-DDC 6.1 to 6.3): an 8-bit word offset that increments after
    each byte read (past 128, 2.2.6) and wraps at 256; no data writes; no segment pointer."""

    def __init__(self, mem):
        self.mem, self.ptr = list(mem), 0

    def read(self, n, word=None):
        if word is not None:
            self.ptr = word
        out = []
        for _ in range(n):
            out.append(self.mem[self.ptr])
            self.ptr = (self.ptr + 1) & 0xFF
        return out


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_edid_ddc(dut):
    """EDID 1.4 base block and one extension: the firmware fills both checksums and raises
    HPD; DDC sequential reads of 128 bytes at offsets 00h and 80h (E-DDC 2.2.6.1); the
    whole 256 in one read; an E-DDC host that writes the segment pointer first (60h not
    acknowledged, 9.1.2); current address read, wrap 0xFF -> 0x00; a data write not
    acknowledged and not stored; other addresses ignored; 400 kHz bus checks."""
    base, ext = edid_base(), edid_ext()
    b, bus, mon, words, t_run = await boot(dut, "edid", base + ext)
    hpd_rise = None
    for _ in range(2000):
        await ClockCycles(dut.clk, 5)
        if b.level(5) == 1 and int(dut.uio_oe.value) >> 5 & 1:
            hpd_rise = now_ns() - t_run
            break
    assert hpd_rise is not None, "HPD not driven high"
    want = bytes(base + ext)
    want = want[:127] + bytes([-sum(base[:127]) & 0xFF]) + want[128:255] + bytes([-sum(ext[:127]) & 0xFF])
    disp = Display(want)
    c = fm_controller(bus)
    mon.clear()

    async def rd(n, word=None, addr=0x50):
        acks, out = await c.read(addr, n, ptr=word)
        assert all(acks), acks
        assert out == disp.read(n, word), f"read at {word}"
        return out

    blk0 = await rd(128, 0x00)
    blk1 = await rd(128, 0x80)
    assert blk0[:8] == [0, 255, 255, 255, 255, 255, 255, 0] and blk0[18:20] == [1, 4]
    assert edid_check(blk0) and edid_check(blk1) and blk0[126] == 1 and blk1[0] == 0xFF
    t = parse_dtd(blk0[54:72])
    assert (t["pclk_khz"], t["ha"], t["hb"], t["va"], t["vb"], t["hfp"], t["hsw"], t["vfp"],
            t["vsw"]) == (25170, 640, 160, 480, 45, 16, 96, 10, 2), t
    assert await rd(256, 0x00) == list(want)                       # 2.2.6: past 128
    # E-DDC host: S 60h (NACK) 00h (NACK) Sr A0h 80h Sr A1h data P (6.5, 9.1.2)
    await c.start()
    assert await c.write_byte(0x60) is False
    assert await c.write_byte(0x00) is False
    await c.restart()
    assert await c.write_byte(0xA0) and await c.write_byte(0x80)
    await c.restart()
    assert await c.write_byte(0xA1)
    got = [await c.read_byte(i < 15) for i in range(16)]
    await c.stop()
    assert got == disp.read(16, 0x80)
    await rd(3)                                                    # current address
    await rd(4, 0xFE)                                              # FE FF 00 01
    acks = await c.write(0x50, [0x10, 0x55])                       # data write: no ACK
    assert acks == [True, True, False], acks
    disp.ptr = 0x10
    assert (await rd(1, 0x10)) == [want[0x10]]
    assert (await c.write(0x51, [0]))[0] is False                  # 0x51 is not the display
    assert (await c.read(0x37, 1))[0] == [False]                   # nor DDC/CI's 0x37
    assert list(want) == await chip_array(b), "map changed"
    tokens, mins, errs = mon.check("Fm")
    assert not errs, errs
    tvd = tvd_max(mon.ev)
    assert tvd <= 900, tvd
    dut._log.info(f"EDID: {words} words, HPD high {hpd_rise:.0f} ns after the run command, "
                  f"checksums {want[127]:02x} {want[255]:02x}; tVD;DAT max {tvd:.0f} ns "
                  f"({tvd / CLK_NS:.0f} clocks); bus {fmt_mins(mins)}")


# ============================================================== QSFP (SFF-8636)

MODSEL, INTL = 4, 5
WRITABLE = set(range(86, 107)) | {111, 112, 118}           # Table 5-3, page 00h lower


def qsfp_map():
    """Lower page 00h and upper page 00h before the run: identifier 11h (QSFP28) at bytes 0
    and 128 (6.2.1), revision 0Ah (Rev 2.12, Table 6-4), flags set in bytes 4, 6 and 9,
    monitors, junk in the writable bytes (they must read 0 after power on, 5.5), vendor
    name and part number."""
    rng = random.Random(8636)
    m = bytearray(rng.randrange(256) for _ in range(256))
    m[0], m[1], m[2] = 0x11, 0x0A, 0xFF
    m[3:22] = bytes(19)
    m[4], m[6], m[9] = 0x01, 0x80, 0x10        # Tx1 fault, temp high alarm, a channel flag
    m[22:24] = (26 * 256).to_bytes(2, "big")   # 26 C
    m[26:28] = (33000).to_bytes(2, "big")      # 3.3 V in 100 uV
    m[128] = 0x11
    m[148:164] = b"PROTO EMULATOR  "
    m[168:184] = b"PE-QSFP28-SIM   "
    return m


class Qsfp:
    """SFF-8636 module model: map, address counter rolling over inside the 128-byte page
    (5.3.1), writes applied at the STOP to the writable bytes (Table 5-3), page select to
    an unsupported page reverts to 00h (6.2.11), flags 3-21 cleared after being read
    (6.2.3), IntL from the flags and masks (6.2.8) and the power-up interrupt (6.2.2)."""

    def __init__(self, m):
        self.m = list(m)
        self.m[191] = sum(self.m[128:191]) & 0xFF                 # 6.3.22 CC_BASE
        self.m[223] = sum(self.m[192:223]) & 0xFF                 # CC_EXT
        for a in WRITABLE | set(range(119, 128)):
            self.m[a] = 0                                         # 5.5
        self.m[2] = 0x04                                          # Flat_mem, IntL asserted
        self.ptr, self.pu = 0, True

    def nxt(self, a):
        return (a & 0x80) | ((a + 1) & 0x7F)

    def read(self, n, word=None):
        if word is not None:
            self.ptr = word
        out = []
        for _ in range(n):
            a = self.ptr
            out.append(self.m[a])
            if a == 2:
                self.pu = False
            if 3 <= a <= 21:
                self.m[a] = 0
            self.ptr = self.nxt(a)
        self.update()
        return out

    def write(self, word, data):
        a = word
        for v in data:
            if a in WRITABLE:
                self.m[a] = v
            elif a == 127:
                self.m[a] = 0
            a = self.nxt(a)
        self.ptr = a
        self.update()

    def intl(self):
        if self.pu:
            return True
        for k in range(3, 22):
            f = self.m[k] & (~self.m[k + 97] & 0xFF if k <= 7 else 0xFF)
            if f:
                return True
        return False

    def update(self):
        self.m[2] = (self.m[2] & ~2) | (0 if self.intl() else 2)

    def latch(self, byte, bits):
        self.m[byte] |= bits
        self.update()


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_qsfp_map(dut):
    """SFF-8636 lower and upper page 00h at 400 kHz with tBUF 20 us (Table 5-1): power-up
    IntL until byte 2 is read; flags cleared when read and IntL released; CC_BASE/CC_EXT;
    page select reverts to 00h; roll-over inside both pages; writes of 1 to 4 bytes applied
    at the STOP (Tx disable pins, masks), a fifth byte not acknowledged, read-only bytes
    kept, a write ended by a repeated START discarded; Rx LOS inputs latched into byte 3
    with and without the mask; ModSelL high: no ACK, and a read let go of mid-transfer."""
    raw = qsfp_map()
    b, bus, mon, words, _ = await boot(dut, "qsfp", raw)
    oe7 = OeLog(dut, SDA)
    e_int, e_tx = Edges(b, INTL), Edges(b, 0)
    b.drive(MODSEL, 0)
    gpi(b, 0)
    q = Qsfp(raw)
    c = fm_controller(bus, buf=20000)
    await Timer(30, unit="us")
    assert b.level(INTL) == 0, "IntL not asserted after power up"
    mon.clear()
    log = []

    async def rd(n, word=None):
        acks, out = await c.read(0x50, n, ptr=word)
        assert all(acks), acks
        want = q.read(n, word)
        assert out == want, f"read {n}@{word}: {bytes(out).hex()} model {bytes(want).hex()}"
        return out

    async def wr(word, data, ok=True):
        acks = await c.write(0x50, [word] + list(data))
        assert all(acks) == ok, acks
        if ok:
            q.write(word, data)
        return acks

    async def intl_ok(what, from_stop=True):
        t0 = now_ns()
        want = 0 if q.intl() else 1
        while b.level(INTL) != want:
            assert now_ns() - t0 < 19000, f"{what}: IntL not {want} within tBUF"
            await ClockCycles(dut.clk, 10)
        if from_stop and e_int.ev and e_int.ev[-1][1] == want:
            t_edge = e_int.ev[-1][0] * CLK_NS
            log.append((what, round(t_edge - last_stop(mon.ev, t_edge))))

    assert await rd(3, 0) == [0x11, 0x0A, 0x04]         # Flat_mem, IntL asserted, ready
    await intl_ok("power-up acknowledged, flags still set", False)
    assert b.level(INTL) == 0
    await rd(19, 3)                                       # the flags as preset
    await intl_ok("flags read")
    assert b.level(INTL) == 1 and await rd(19, 3) == [0] * 19
    assert (await rd(1, 2))[0] == 0x06                    # IntL bit not asserted
    await rd(128, 128)                                    # upper page 00h with CC_BASE/EXT
    await wr(127, [0x03])                                 # page 03h: not supported
    assert await rd(1, 127) == [0]
    await rd(2, 191)
    await rd(4, 126)                                      # 126 127 0 1: lower page roll
    await rd(3, 254)                                      # 254 255 128: upper page roll
    await wr(86, [0x05])                                  # Tx1, Tx3 disable
    t0 = now_ns()
    while [b.level(p) for p in range(4)] != [1, 0, 1, 0]:
        assert now_ns() - t0 < 20000, "Tx disable pins"
        await ClockCycles(dut.clk, 5)
    t_edge = e_tx.ev[-1][0] * CLK_NS
    tx_ns = t_edge - last_stop(mon.ev, t_edge)
    await wr(100, [0x0F, 0x00, 0x00, 0x80])               # 4 bytes: masks
    acks = await c.write(0x50, [86, 1, 2, 3, 4, 5])       # a fifth data word
    assert acks == [True] * 6 + [False], acks
    await wr(22, [0x55, 0x66])                            # read-only temperature: kept
    await wr(120, [1, 2, 3])                              # password entry: not kept
    await c.start()                                       # repeated START: discarded
    for v in (0xA0, 86, 0x0A):
        assert await c.write_byte(v)
    await c.restart()
    assert await c.write_byte(0xA1)
    v = await c.read_byte(False)
    await c.stop()
    q.ptr = 86
    assert v == q.read(1)[0] == 0x05, hex(v)
    await rd(42, 86)                                      # 86..127 after all the writes
    # Rx LOS conditions on ui[3] (Rx1): latched; masked by byte 100 bit 0 (set above)
    gpi(b, 0b0001)
    await Timer(5, unit="us")
    q.latch(3, 0x01)
    await intl_ok("Rx1 LOS latched, masked", False)
    assert b.level(INTL) == 1
    await wr(100, [0x00])                                 # unmask: IntL at the STOP
    await intl_ok("mask cleared")
    assert b.level(INTL) == 0
    assert await rd(1, 3) == [0x01]
    await Timer(5, unit="us")                             # still LOS: set again (6.2.3)
    q.latch(3, 0x01)
    await intl_ok("latched again", False)
    gpi(b, 0)
    assert await rd(1, 3) == [0x01]
    await intl_ok("cleared")
    assert b.level(INTL) == 1 and await rd(1, 3) == [0x00]
    # ModSelL high: no ACK (SFF-8679 6.3.1); deselect during a sequential read
    b.drive(MODSEL, 1)
    assert (await c.read(0x50, 1, ptr=0))[0][0] is False
    b.drive(MODSEL, 0)
    await Timer(20, unit="us")
    q.ptr = 128
    t_sel = {}

    async def deselect():
        await Timer(120, unit="us")
        b.drive(MODSEL, 1)
        t_sel["t"] = now_ns()

    cocotb.start_soon(deselect())
    acks, out = await c.read(0x50, 16, ptr=128)
    last_drive = max(t for t, v in oe7.ev if v == 1)
    release = last_drive - t_sel["t"]
    assert out[-1] == 0xFF and release < 25000, f"chip drove SDA {release} ns after ModSelL: {out}"
    assert release < 2e6                                  # SFF-8679 Table A-1 Deselect_Abort
    n_ok = next(i for i, v in enumerate(out) if v != q.m[128 + i])
    b.drive(MODSEL, 0)
    q.ptr = 0
    assert list(await chip_array(b))[:252] == q.m[:252], "map differs"
    tokens, mins, errs = mon.check("Fm")
    assert not errs, errs
    tvd = tvd_max(mon.ev)
    assert tvd <= 900, tvd
    dut._log.info(f"QSFP: {words} words; IntL edge after the STOP (ns): {log}; Tx disable "
                  f"pin {tx_ns:.0f} ns after the STOP; deselected read: {n_ok} bytes sent, last "
                  f"SDA drive {release:.0f} ns after ModSelL rose; tVD;DAT max {tvd:.0f} ns ({tvd / CLK_NS:.0f} clocks); "
                  f"bus {fmt_mins(mins)}")


# ============================================================== IPMB

def chk(bs):
    """IPMB Table 1-2: 2's complement checksum of the bytes."""
    return -sum(bs) & 0xFF


def ipmb_request(rs_sa, netfn, rs_lun, rq_sa, seq, rq_lun, cmd, data=(), bad1=0, bad2=0):
    """The bytes after the address byte (rsSA): Figure 2-2 request."""
    h = [(netfn << 2) | rs_lun]
    h.append((chk([rs_sa] + h) + bad1) & 0xFF)
    body = [rq_sa, (seq << 2) | rq_lun, cmd] + list(data)
    return h + body + [(chk(body) + bad2) & 0xFF]


def ipmb_response(rq_sa, netfn, rq_lun, rs_sa, seq, rs_lun, cmd, cc, data=()):
    """Figure 2-2 response, from rqSA on (the address byte the responder sends)."""
    h = [rq_sa, ((netfn | 1) << 2) | rq_lun]
    h.append(chk(h))
    body = [rs_sa, (seq << 2) | rs_lun, cmd, cc] + list(data)
    return h + body + [chk(body)]


def got(t, addr8):
    """The write a Target model took: address byte, then every byte after it (the model
    keeps the first one as its pointer and increments it per byte stored)."""
    return [addr8, (t.ptr - len(t.written)) & 0xFF] + t.written


DEF_DEVID = [0x01, 0x01, 0x01, 0x00, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]
RS_SA, RQ_SA = 0x72, 0x20


class Requester:
    """A BMC at rqSA 20h: sends requests as an Sm controller and takes responses as a
    target (UM10204 models of test_i2c.py)."""

    def __init__(self, bus, mon, target=True, name="bmc", **kw):
        self.c = Controller(bus, low_ns=4700, high_ns=5300, hold_ns=300, su_sta=4700,
                            hd_sta=4000, su_sto=4000, buf=4700, name=name)
        self.mon = mon
        self.lows, self.highs = [], []
        self.t = Target(bus, addr=RQ_SA >> 1, regs=[0] * 64, name=name + "_t", **kw) if target else None

    async def ask(self, req, timeout_us=3000):
        """Send; return (response bytes or None, ns from the request STOP to the response
        START and to its STOP)."""
        if self.t:
            self.t.written, self.t.ptr = [], 0
        acks = await self.c.write(RS_SA >> 1, req)
        t_stop = now_ns()
        n0 = len(self.mon.ev)
        t0 = now_ns()
        while now_ns() - t0 < timeout_us * 1000:
            await Timer(20, unit="us")
            if self.t and self.t.written and self.t.st == 0 and now_ns() - self.mon.ev[-1][0] > 15000:
                break
        if not self.t or not self.t.written:
            return acks, None, None
        ev = self.mon.ev[n0:]
        t_start = next(t for (t, s, d), (_, s0, d0) in zip(ev, [self.mon.ev[n0 - 1]] + ev)
                       if s == 1 and s0 == 1 and d0 == 1 and d == 0)
        t_end = ev[-1][0]
        lo, hi = master_times(self.mon.ev, t_start)
        self.lows += lo
        self.highs += hi
        return acks, got(self.t, RQ_SA), (t_start - t_stop, t_end - t_stop)


def master_times(ev, t_from):
    """SCL LOW and HIGH times (ns) of the transfer after t_from, from the monitor."""
    lows, highs, t_fall, t_rise = [], [], None, None
    for (_, s0, _), (t, s, _) in zip(ev, ev[1:]):
        if t < t_from:
            continue
        if s0 == 1 and s == 0:
            if t_rise is not None:
                highs.append(t - t_rise)
            t_fall = t
        elif s0 == 0 and s == 1:
            if t_fall is not None:
                lows.append(t - t_fall)
            t_rise = t
    return lows, highs


async def ipmb_counts(b):
    r = (await b.xfer([0x13, 0x02] + [0] * 4))[2:]
    return r                      # COK, CBAD, CFAIL, LAST


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_ipmb_requests(dut):
    """IPMB at 100 kHz: the checksum function against the IPMB example bytes; Get Device ID
    (default data, then 15 bytes set by DATA_W), Get Self Test Results, rqSeq and both LUNs
    carried over, completion codes C1h (unknown cmd, unknown netFn), C2h (rsLUN 1), C7h
    (request data on a command without any); no response to a bad header or message
    checksum (2.5.1), a response message (2.9), a short message; the 33rd byte not
    acknowledged; a read of the node's address not acknowledged. Master timing of every
    response checked against UM10204 Sm and IPMB Table 4-1."""
    assert chk([0x56, 0x18]) == 0x92 and chk([0x44, 0x04, 0x01]) == 0xB7      # Figure 5-1
    assert chk([0x44, 0x1C]) == 0xA0                                          # Figure 5-2
    assert chk([0x56, 0x04, 0x01, 0x00, 0x03, 0x02, 0x01, 0x05, 0x10]) == 0x8A
    b, bus, mon, words, _ = await boot(dut, "ipmb")
    r = Requester(bus, mon)
    await Timer(20, unit="us")
    mon.clear()
    times = []
    cases = [
        ("Get Device ID", (0x06, 0, 1, 0, 0x01, ()), (0x00, DEF_DEVID)),
        ("Get Self Test", (0x06, 0, 2, 0, 0x04, ()), (0x00, [0x55, 0x00])),
        ("seq 3Fh, rqLUN 2", (0x06, 0, 0x3F, 2, 0x01, ()), (0x00, DEF_DEVID)),
        ("unknown cmd", (0x06, 0, 4, 0, 0x22, ()), (0xC1, [])),
        ("storage netFn", (0x0A, 0, 5, 0, 0x10, ()), (0xC1, [])),
        ("rsLUN 1", (0x06, 1, 6, 0, 0x01, ()), (0xC2, [])),
        ("data on Get Device ID", (0x06, 0, 7, 0, 0x01, (0x00,)), (0xC7, [])),
    ]
    for name, (nf, rs_lun, seq, rq_lun, cmd, data), (cc, rdata) in cases:
        req = ipmb_request(RS_SA, nf, rs_lun, RQ_SA, seq, rq_lun, cmd, data)
        acks, resp, t = await r.ask(req)
        assert all(acks), f"{name}: {acks}"
        want = ipmb_response(RQ_SA, nf, rq_lun, RS_SA, seq, rs_lun, cmd, cc, rdata)
        assert resp == want, f"{name}: {resp} model {want}"
        assert sum(resp[:3]) & 0xFF == 0 and sum(resp[3:]) & 0xFF == 0
        times.append(t)
        dut._log.info(f"IPMB {name}: response START {t[0] / 1e3:.1f} us, STOP {t[1] / 1e3:.1f} us "
                      f"after the request STOP")
    assert await ipmb_counts(b) == [len(cases), 0, 0, 0x01]
    good = ipmb_request(RS_SA, 0x06, 0, RQ_SA, 9, 0, 0x01)
    silent = [
        ("bad header checksum", ipmb_request(RS_SA, 0x06, 0, RQ_SA, 9, 0, 0x01, bad1=1), 0x82),
        ("bad message checksum", ipmb_request(RS_SA, 0x06, 0, RQ_SA, 9, 0, 0x01, bad2=0x10), 0x83),
        ("a response (netFn 07h)", ipmb_request(RS_SA, 0x07, 0, RQ_SA, 9, 0, 0x01), 0x84),
        ("5 bytes", good[:4] + [chk(good[2:4])], 0x81),
    ]
    for name, req, code in silent:
        acks, resp, _ = await r.ask(req, timeout_us=1500)
        assert all(acks) and resp is None, f"{name}: answered {resp}"
        st = await ipmb_counts(b)
        assert st[3] == code, f"{name}: code {st[3]:#x}"
    acks = await r.c.write(RS_SA >> 1, good + [0] * 27)          # 33 bytes after rsSA
    assert acks == [True] * 33 + [False], acks
    await Timer(1500, unit="us")
    assert r.t.written == [] and (await ipmb_counts(b))[3] == 0x85
    acks, _ = await r.c.read(RS_SA >> 1, 1)
    assert acks == [False]
    assert await ipmb_counts(b) == [len(cases), 5, 0, 0x85]
    lows, highs = r.lows, r.highs
    assert min(lows) >= 4700 and min(highs) >= 4000, (min(lows), min(highs))
    tokens, mins, errs = mon.check("Sm")
    assert not errs, errs
    # 15 bytes of Get Device ID data set by DATA_W (IPMI 2.0 with the auxiliary revision)
    devid = [0x20, 0x81, 0x02, 0x10, 0x02, 0xBF, 0x57, 0x01, 0x00, 0x34, 0x12, 1, 2, 3, 4]
    await reload(b, "ipmb", {0x00: [RS_SA, 15], 0xA0: devid})
    await Timer(20, unit="us")
    acks, resp, t = await r.ask(ipmb_request(RS_SA, 0x06, 0, RQ_SA, 0x11, 1, 0x01))
    assert resp == ipmb_response(RQ_SA, 0x06, 1, RS_SA, 0x11, 0, 0x01, 0x00, devid), resp
    t5 = max(x[1] for x in times + [t])
    assert t5 < 227e6                       # Table 4-1 T5: T6max - T1max - 3 ms
    dut._log.info(f"IPMB: {words} words; request STOP to response START "
                  f"{min(x[0] for x in times) / 1e3:.1f} to {max(x[0] for x in times) / 1e3:.1f} us, "
                  f"to response STOP at most {t5 / 1e3:.1f} us; chip SCL LOW {min(lows):.0f} to "
                  f"{max(lows):.0f} ns, HIGH {min(highs):.0f} to {max(highs):.0f} ns "
                  f"({min(lows) / CLK_NS:.0f}/{min(highs) / CLK_NS:.0f} clocks); bus {fmt_mins(mins)}")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_ipmb_bus(dut):
    """The response as a master on a shared bus: the requester's target stretches SCL
    (50 us after each byte, 2 us on every bit); a requester that is not listening at the
    first try (address NACK, retried 100 us later); one that never listens (given up after
    3 tries); another master that starts at the same moment and wins arbitration (the
    node retries after the bus is idle); another transfer right after the request (the
    node waits for 55 us of idle bus)."""
    b, bus, mon, _, _ = await boot(dut, "ipmb")
    r = Requester(bus, mon, stretch_ns=50000, bit_stretch_ns=2000)
    await Timer(20, unit="us")
    req = ipmb_request(RS_SA, 0x06, 0, RQ_SA, 1, 0, 0x01)
    want = ipmb_response(RQ_SA, 0x06, 0, RS_SA, 1, 0, 0x01, 0x00, DEF_DEVID)
    mon.clear()
    acks, resp, t = await r.ask(req, timeout_us=6000)
    assert resp == want, resp
    tokens, mins, errs = mon.check("Sm")
    assert not errs, errs
    dut._log.info(f"stretched: response STOP {t[1] / 1e3:.0f} us after the request")

    # not listening at the first try
    r2 = Requester(bus, mon, target=False, name="bmc2")
    acks = await r2.c.write(RS_SA >> 1, ipmb_request(RS_SA, 0x06, 0, 0x30, 2, 0, 0x01))
    assert all(acks)
    t0 = now_ns()
    while (0x30, "N") not in addr_tokens(mon.analyze()[0]):
        assert now_ns() - t0 < 1e6
        await Timer(10, unit="us")
    late_t = Target(bus, addr=0x18, regs=[0] * 64, name="late")
    await Timer(2000, unit="us")
    assert late_t.written and got(late_t, 0x30) == ipmb_response(
        0x30, 0x06, 0, RS_SA, 2, 0, 0x01, 0x00, DEF_DEVID)
    tok = [x for x in addr_tokens(mon.analyze()[0]) if x[0] == 0x30]
    assert tok[0] == (0x30, "N") and tok[-1] == (0x30, "A"), tok
    # never listening: 3 tries, then CFAIL
    acks = await r2.c.write(RS_SA >> 1, ipmb_request(RS_SA, 0x06, 0, 0x40, 3, 0, 0x01))
    await Timer(3000, unit="us")
    st = await ipmb_counts(b)
    assert st[2] == 1 and st[3] == 0xC0, st
    n40 = sum(1 for x in addr_tokens(mon.analyze()[0]) if x == (0x40, "N"))
    assert n40 == 3, n40

    # arbitration: another controller joins the node's START with a lower address
    other_t = Target(bus, addr=0x0A, regs=[0] * 16, name="other_t")
    rival = Controller(bus, low_ns=4700, high_ns=5300, hold_ns=300, su_sta=4700, hd_sta=4000,
                       su_sto=4000, buf=4700, name="rival")
    res = {}

    async def contest():
        res["acks"] = await rival.write(0x0A, [0x05, 0xAA, 0x55], contest=True)

    r.t.written, r.t.ptr = [], 0
    acks = await r.c.write(RS_SA >> 1, ipmb_request(RS_SA, 0x06, 0, RQ_SA, 4, 0, 0x04))
    task = cocotb.start_soon(contest())
    await Timer(6000, unit="us")
    assert res.get("acks") == [True] * 4, res
    assert other_t.regs[5:7] == [0xAA, 0x55]
    assert got(r.t, RQ_SA) == ipmb_response(RQ_SA, 0x06, 0, RS_SA, 4, 0, 0x04,
                                                           0x00, [0x55, 0x00])
    task.kill()
    st = await ipmb_counts(b)
    assert st[2] == 1, st

    # another transfer right after the request: the node waits for the idle bus
    r.t.written, r.t.ptr = [], 0
    await r.c.write(RS_SA >> 1, ipmb_request(RS_SA, 0x06, 0, RQ_SA, 5, 0, 0x01))
    await r.c.write(0x0A, [0x00] + list(range(10)))
    n0 = len(mon.ev)
    await Timer(6000, unit="us")          # the stretching target makes it about 2.7 ms
    assert got(r.t, RQ_SA) == ipmb_response(RQ_SA, 0x06, 0, RS_SA, 5, 0, 0x01,
                                                           0x00, DEF_DEVID)
    evs = mon.ev
    i0 = next(i for i in range(n0, len(evs)) if evs[i - 1][1] == evs[i][1] == 1
              and evs[i - 1][2] == 1 and evs[i][2] == 0)
    t_start = evs[i0][0]
    t_scl = max(evs[i][0] for i in range(1, i0) if evs[i][1] != evs[i - 1][1])
    gap = t_start - t_scl                 # from the other transfer's last SCL rise
    assert gap >= 55000 - 40, gap
    tokens, mins, errs = mon.check("Sm")
    assert not errs, errs
    dut._log.info(f"IPMB bus: first try NACKed then delivered; 3 tries then given up; "
                  f"arbitration lost and retried; START {gap / 1e3:.2f} us after the other "
                  f"transfer's last SCL rise; bus {fmt_mins(mins)}")
