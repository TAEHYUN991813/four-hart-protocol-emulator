# ATtiny25/45/85 데이터시트 20.5절(직렬 프로그래밍)로 쓴 독립 programmer 모델과 target 모델로 avrisp.pe 의 target(hart 0)과 programmer(hart 1)를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/avrisp.md), COCOTB_TEST_MODULES=test_avrisp;
AVR_FW selects another firmware file (controls).

Both models are written from the Atmel ATtiny25/45/85 data sheet (2586Q-AVR-08/2013), not
from the firmware:
- 20.5: serial programming while RESET is low; data clocked in at the SCK rise and out at
  the SCK fall; SCK low and high longer than 2 CPU clocks (fck below 12 MHz).
- 20.5.1: power up with RESET and SCK low, or give RESET a positive pulse of at least tRST
  plus two CPU clocks after SCK is low; wait at least 20 ms, then Programming Enable; in
  sync the second byte (53h) comes back while the third goes out; if not, a RESET pulse
  and a new Programming Enable. Flash is loaded a page at a time, the low byte of a word
  before its high byte, and stored by Write Program Memory Page with the page address;
  wait tWD_FLASH or poll RDY/BSY before the next page. Chip Erase sets flash and EEPROM to
  FFh. At the end RESET goes high.
- Tables 20-11 and 20-12: tWD_FLASH 4.5 ms, tWD_ERASE 9.0 ms, tWD_FUSE 4.5 ms; the
  instruction set (ACh 53h, ACh 80h, F0h, 40h/48h/4Ch, 20h/28h, 30h, 50h, 58h, 38h, ACh
  A0h/A8h/A4h/E0h); RDY/BSY bit 0 = 1 while busy.
- 20.3.1 Table 20-7: ATtiny85 signature 1Eh 93h 0Bh. 20.2 Tables 20-3 to 20-5: fuse
  extended FFh, high DFh (SPIEN programmed, not accessible in SPI programming), low 62h;
  Table 20-1 lock bits unprogrammed. 20.4 Table 20-8: 32-word pages, word address bits
  11..5 the page.
- 19.2: the temporary page buffer auto-erases after a page write; flash programming
  only turns bits to 0 (a page is erased first).
- 21.5 Table 21-4: tRST 2.5 us. 21.8 Table 21-11: tSHSL, tSLSH 2 tCLCL; tOVSH tCLCL; tSHOX
  2 tCLCL; tSLIV 100 ns. The default fuses run the CPU at 1 MHz (8 MHz RC, CKDIV8), so
  tCLCL = 1 us.
The host commands, the calibration byte value, the stored pages (0 and 1) and the data
memory addresses are taken from the firmware header. Results are printed as 'AVR ...'.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("AVR_FW", os.path.join(HERE, "..", "firmware", "avrisp.pe"))
SCK, MOSI, MISO, RST = 2, 3, 4, 5
C_PE, C_EARLY, C_WR = 0x0B, 0x0C, 0x0D
HP, PW, PI = 0x10, 0x11, 0x12
SIGNATURE = [0x1E, 0x93, 0x0B]
FUSES = {"low": 0x62, "high": 0xDF, "ext": 0xFF, "lock": 0xFF}
TCLCL_CLK = 50          # 1 us at 1 MHz


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def us(c):
    return c / 50


# ---------------------------------------------------------------- programmer model
class Programmer:
    """20.5.1 with SCK at `khz`; data set while SCK is low, MISO taken at the rise."""

    def __init__(self, b, khz=200):
        self.b, self.half = b, round(1e9 / khz / 2)
        b.drive(SCK, 0)
        b.drive(MOSI, 0)
        b.drive(RST, 0)
        self.miso, self.sck = Edges(b, MISO), Edges(b, SCK)

    async def byte(self, v):
        got = 0
        for i in range(7, -1, -1):
            self.b.drive(MOSI, v >> i & 1)
            await Timer(self.half, unit="ps")
            got = got << 1 | self.b.level(MISO)
            self.b.drive(SCK, 1)
            await Timer(self.half, unit="ps")
            self.b.drive(SCK, 0)
        return got

    async def ins(self, *v):
        return [await self.byte(x) for x in v]

    async def pulse(self, width_us=20):
        self.b.drive(RST, 1)
        await Timer(width_us, unit="us")
        self.b.drive(RST, 0)

    async def enable(self, wait_ms):
        await self.pulse()
        await Timer(wait_ms, unit="ms")
        r = await self.ins(0xAC, 0x53, 0, 0)
        return r[2]

    async def busy_time(self, step_us=50):
        """Poll RDY/BSY, waiting step_us before each poll; returns (last busy, first ready)
        in us from the call, each taken when bit 0 of the fourth byte came in."""
        t0, last = get_sim_time("us"), 0
        while True:
            await Timer(step_us, unit="us")
            r = await self.ins(0xF0, 0, 0, 0)
            t = get_sim_time("us") - t0
            if not r[3] & 1:
                return last, t
            last = t

    def miso_checks(self):
        """MISO changes only while SCK is low; returns the longest delay after an SCK fall."""
        falls = [c for c, v in self.sck.ev if v == 0]
        worst, j = 0, 0
        for c, _ in self.miso.ev:
            assert self.sck.level_at(c) == 0, f"MISO changed while SCK high at {c}"
            while j + 1 < len(falls) and falls[j + 1] <= c:
                j += 1
            if falls and falls[j] <= c and c - falls[j] < 100:
                worst = max(worst, c - falls[j])
        return worst


async def boot(dut, harts, data=None):
    b = Bench(dut)
    await b.start()
    b.drive(RST, 1)
    words, _ = await load(b, text(), harts, data=data)
    await ClockCycles(dut.clk, 200)
    return b, len(words)


async def read_page(p, page):
    out = []
    for w in range(32):
        a = page * 32 + w
        lo = (await p.ins(0x20, a >> 8, a & 0xFF, 0))[3]
        hi = (await p.ins(0x28, a >> 8, a & 0xFF, 0))[3]
        out += [lo, hi]
    return out


async def load_page(p, page, data, high_first=()):
    for w in range(32):
        a = page * 32 + w
        if w in high_first:
            await p.ins(0x48, 0, a & 0x1F, data[2 * w + 1])
            await p.ins(0x40, 0, a & 0x1F, data[2 * w])
        else:
            await p.ins(0x40, 0, a & 0x1F, data[2 * w])
            await p.ins(0x48, 0, a & 0x1F, data[2 * w + 1])
    a = page * 32
    await p.ins(0x4C, a >> 8, a & 0xFF, 0)


# ---------------------------------------------------------------- tests: target
@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_avr_target_session(dut):
    """Power-up with RESET low, 20 ms, Programming Enable with the 53h echo, signature,
    fuses, lock, calibration; Chip Erase timed by RDY/BSY; two pages loaded and written,
    each timed; read back; MISO timing."""
    b, words = await boot(dut, 1)
    p = Programmer(b)
    before = await p.ins(0x30, 0, 0, 0)
    assert before[3] != 0x1E, "signature answered before Programming Enable"
    echo = await p.enable(20)
    assert echo == 0x53, f"echo {echo:#x}"
    sig = [(await p.ins(0x30, 0, i, 0))[3] for i in range(3)]
    assert sig == SIGNATURE, f"signature {sig}"
    fl, fh = (await p.ins(0x50, 0, 0, 0))[3], (await p.ins(0x58, 8, 0, 0))[3]
    fe, lk = (await p.ins(0x50, 8, 0, 0))[3], (await p.ins(0x58, 0, 0, 0))[3]
    cal = (await p.ins(0x38, 0, 0, 0))[3]
    assert (fl, fh, fe, lk) == (0x62, 0xDF, 0xFF, 0xFF), f"fuses {fl:#x} {fh:#x} {fe:#x} lock {lk:#x}"
    r = await p.ins(0xAC, 0x80, 0, 0)
    e_busy, e_ready = await p.busy_time()
    assert 8750 <= e_busy and 9000 <= e_ready <= 9250, f"Chip Erase busy until {e_busy}, ready at {e_ready} us"
    assert await read_page(p, 0) == [0xFF] * 64
    rng = random.Random(7)
    d0 = [rng.randrange(256) for _ in range(64)]
    d1 = [rng.randrange(256) for _ in range(64)]
    await load_page(p, 0, d0)
    w_busy, w_ready = await p.busy_time()
    assert 4250 <= w_busy and 4500 <= w_ready <= 4750, f"page write busy until {w_busy}, ready at {w_ready} us"
    await load_page(p, 1, d1)
    await p.busy_time()
    got0, got1 = await read_page(p, 0), await read_page(p, 1)
    assert got0 == d0 and got1 == d1, "pages read back"
    assert await read_page(p, 2) == [0xFF] * 64
    cnt = await mem(b, C_PE, 3)
    assert cnt == [1, 0, 2], f"counters {cnt}"
    tsliv = p.miso_checks()
    assert await late(b) == (0, 0)
    dut._log.info(f"AVR target session: echo 53h, signature {' '.join(f'{x:02X}' for x in sig)}, fuses low {fl:02X} high "
                  f"{fh:02X} ext {fe:02X}, lock {lk:02X}, calibration {cal:02X}; Chip Erase busy at {e_busy:.0f} us, ready "
                  f"at {e_ready:.0f} us (tWD_ERASE 9.0 ms), page write busy at {w_busy:.0f}, ready at {w_ready:.0f} us "
                  f"(tWD_FLASH 4.5 ms), polled at 200 kHz with 50 us between polls; pages 0 "
                  f"and 1 read back, page 2 FFh; MISO changed only while SCK low, at most {tsliv} clocks "
                  f"({us(tsliv):.2f} us) after the fall; counters {cnt}; words {words}")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_avr_target_rules(dut):
    """One bit out of sync: no echo, RESET pulse, new Programming Enable; the low byte latched
    until the high byte (high loaded first takes the old latch); a page written twice
    without erase ANDs; instructions while busy ignored and counted; fuse writes with
    SPIEN kept, lock bits only programmed, 4.5 ms; RESET high leaves programming mode."""
    b, _ = await boot(dut, 1)
    p = Programmer(b)
    await Timer(1, unit="ms")
    b.drive(SCK, 1)                             # a stray SCK pulse: one bit out of sync
    await Timer(5, unit="us")
    b.drive(SCK, 0)
    await Timer(5, unit="us")
    r = await p.ins(0xAC, 0x53, 0, 0)
    slip = r[2]
    assert slip != 0x53, f"echo {slip:#x} out of sync"
    sig = await p.ins(0x30, 0, 0, 0)
    assert sig[3] != 0x1E, "enabled out of sync"
    echo = await p.enable(1)
    assert echo == 0x53, "no echo after the RESET pulse"
    await p.ins(0xAC, 0x80, 0, 0)
    await p.busy_time()
    d = [0xF0 | i & 15 for i in range(64)]
    await load_page(p, 0, d, high_first=(3,))
    await Timer(100, unit="us")
    await p.ins(0x40, 0, 5, 0x11)              # a load while busy: ignored
    await p.busy_time()
    got = await read_page(p, 0)
    exp = list(d)
    exp[6] = d[4]                               # word 3 got the latch of word 2
    assert got == exp, f"latch order: word 3 {got[6:8]} expected {exp[6:8]}"
    d2 = [0x0F] * 64
    await load_page(p, 0, d2)
    await p.busy_time()
    got2 = await read_page(p, 0)
    assert got2 == [a & c for a, c in zip(exp, d2)], "second write without erase is not an AND"
    await p.ins(0xAC, 0xA0, 0, 0x6A)
    f_busy, t_f = await p.busy_time()
    await p.ins(0xAC, 0xA8, 0, 0xFF)            # tries to unprogram SPIEN
    await p.busy_time()
    await p.ins(0xAC, 0xE0, 0, 0xFE)
    await p.busy_time()
    await p.ins(0xAC, 0xE0, 0, 0xFD)            # LB1 cannot come back
    await p.busy_time()
    fl, fh, lk = (await p.ins(0x50, 0, 0, 0))[3], (await p.ins(0x58, 8, 0, 0))[3], (await p.ins(0x58, 0, 0, 0))[3]
    assert (fl, fh, lk) == (0x6A, 0xDF, 0xFC), f"fuse low {fl:#x} high {fh:#x} lock {lk:#x}"
    assert 4250 <= f_busy and 4500 <= t_f <= 4750, f"fuse write busy until {f_busy}, ready at {t_f} us"
    cnt = await mem(b, C_PE, 3)
    assert cnt[1] == 1, f"early instructions {cnt}"
    b.drive(RST, 1)
    await Timer(20, unit="us")
    assert int(dut.uio_oe.value) >> MISO & 1 == 0, "MISO driven with RESET high"
    b.drive(RST, 0)
    await Timer(20, unit="us")
    r = await p.ins(0x30, 0, 0, 0)
    assert r[3] != 0x1E, "still enabled after RESET high"
    dut._log.info(f"AVR target rules: one SCK pulse out of sync -> echo {slip:#04x}, then 53h after a RESET pulse; word 3 loaded "
                  f"high first took the previous low byte; rewrite without erase ANDed; load while busy ignored "
                  f"(counted {cnt[1]}); fuse low 6Ah after {t_f:.0f} us, high stays DFh (SPIEN), lock FEh then FDh -> "
                  f"FCh; MISO released and programming mode left with RESET high")


# ---------------------------------------------------------------- target model (programmer tests)
class AvrModel:
    """ATtiny85 serial programming interface seen from the programmer (20.5, Table 20-12)."""

    def __init__(self, b, fail_first=0):
        self.b, self.dut = b, b.dut
        self.flash = {}
        self.buf, self.latch = {}, 0xFF
        self.pe, self.busy_until, self.fail = False, 0, fail_first
        self.log = []              # (clock, instruction bytes, busy)
        self.rst_ev, self.sck_hi, self.sck_lo, self.setup, self.hold = [], [], [], [], []
        self.mosi_t = 0
        self.rises = []
        b.drive(MISO, None)
        cocotb.start_soon(self._spi())
        cocotb.start_soon(self._rst())
        cocotb.start_soon(self._mosi())

    async def _rst(self):
        line = self.b.line(RST)
        while True:
            await line.value_change
            self.rst_ev.append((now_clk(), int(line.value)))

    async def _mosi(self):
        line = self.b.line(MOSI)
        sck = self.b.line(SCK)
        while True:
            await line.value_change
            self.mosi_t = now_clk()
            if self.last_rise is not None and int(sck.value) == 0 and not self.b.level(RST):
                self.hold.append(self.mosi_t - self.last_rise)

    last_rise = None

    def busy(self):
        return now_clk() < self.busy_until

    def word(self, a):
        return self.flash.get(a, 0xFFFF)

    def read(self, b1, b2, b3):
        if not self.pe:
            return None
        a = (b2 << 8 | b3) & 0xFFF
        if b1 == 0xF0:
            return 1 if self.busy() else 0
        if b1 == 0x30:
            return SIGNATURE[b3 & 3] if b3 & 3 < 3 else 0xFF
        if b1 == 0x20:
            return self.word(a) & 0xFF
        if b1 == 0x28:
            return self.word(a) >> 8
        if b1 == 0x50:
            return FUSES["ext"] if b2 == 8 else FUSES["low"]
        if b1 == 0x58:
            return FUSES["high"] if b2 == 8 else FUSES["lock"]
        return None

    def execute(self, ins):
        b1, b2, b3, b4 = ins
        self.log.append((now_clk(), list(ins), self.busy()))
        if not self.pe:
            if b1 == 0xAC and b2 == 0x53:
                self.pe = True
            return
        if b1 == 0xF0:
            return
        if b1 == 0x40:
            self.latch = b4
        elif b1 == 0x48:
            self.buf[b3 & 0x1F] = b4 << 8 | self.latch
        elif b1 == 0x4C:
            page = (b2 << 8 | b3) >> 5
            for w in range(32):
                a = page * 32 + w
                self.flash[a] = self.word(a) & self.buf.get(w, 0xFFFF)
            self.buf.clear()
            self.busy_until = now_clk() + 4500 * 50
        elif b1 == 0xAC and b2 == 0x80:
            self.flash.clear()
            self.busy_until = now_clk() + 9000 * 50

    async def _spi(self):
        b = self.b
        sck, rst = b.line(SCK), b.line(RST)
        while True:
            if int(rst.value):
                b.drive(MISO, None)
                self.pe = False
                await FallingEdge(rst)
            ins, prev, out, nbits, cur = [], 0, 0, 0, 0
            garble = self.fail > 0            # out of sync: MISO stays high, nothing taken
            b.drive(MISO, 1 if garble else 0)
            while not int(rst.value):
                await First(RisingEdge(sck), RisingEdge(rst))
                if int(rst.value):
                    break
                t = now_clk()
                self.rises.append(t)
                if self.last_fall is not None:
                    self.sck_lo.append(t - self.last_fall)
                self.last_rise = t
                self.setup.append(t - self.mosi_t)
                cur = cur << 1 | b.level(MOSI)
                nbits += 1
                if nbits % 8 == 0:
                    ins.append(cur & 0xFF)
                    prev, cur = cur & 0xFF, 0
                    out = prev
                    if len(ins) == 3:
                        v = self.read(*ins)
                        if v is not None:
                            out = v
                    if garble:
                        out = 0xFF
                    if len(ins) == 4:
                        if garble:
                            self.log.append((now_clk(), list(ins), False))
                            self.fail -= 1
                        else:
                            self.execute(ins)
                        ins = []
                await First(FallingEdge(sck), RisingEdge(rst))
                if int(rst.value):
                    break
                self.last_fall = now_clk()
                self.sck_hi.append(self.last_fall - self.last_rise)
                b.drive(MISO, out >> (7 - nbits % 8) & 1)

    last_fall = None


async def run_cmd(h, cmd, nreply, timeout_us):
    h.out += cmd
    await h.wait_got(nreply, timeout_us)
    r = h.got[:nreply]
    del h.got[:nreply]
    return r


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_avr_programmer(dut):
    """The programmer against the target model: power-up RESET sequence, 20 ms, the echo
    check with one retry (the model misses the first Programming Enable), signature, Chip
    Erase and a page, each followed by polls only; low byte before high byte; the page
    address; RESET high at the end; SCK and MOSI timing for a 1 MHz CPU."""
    b = Bench(dut)
    await b.start()
    model = AvrModel(b, fail_first=1)
    words = len((await load(b, text(), 2))[0])
    h = Host(b)
    r = await run_cmd(h, [1], 2, 200000)
    assert r == [0, 0x53], f"enter {r}"
    pulses = [(s, e) for (s, v1), (e, v2) in zip(model.rst_ev, model.rst_ev[1:]) if v1 == 1 and v2 == 0]
    widths = [e - s for s, e in pulses]
    assert len(widths) == 2 and all(w >= 225 for w in widths), f"RESET pulses {widths} clocks (tRST + 2 tCLCL 4.5 us)"
    pe = [(t, i) for t, i, _ in model.log if i[:2] == [0xAC, 0x53]]
    waits = [[r for r in model.rises if r > e][0] - e for s, e in pulses]
    assert len(pe) == 2 and all(w >= 20 * 50000 for w in waits), f"RESET to the first SCK rise {waits}"
    sig = [(await run_cmd(h, [2, 0x30, 0, i, 0], 1, 5000))[0] for i in range(3)]
    assert sig == SIGNATURE
    r = await run_cmd(h, [3], 2, 20000)
    assert r[0] == 0, f"erase {r}"
    page = 37
    rng = random.Random(3)
    data = [rng.randrange(256) for _ in range(64)]
    r = await run_cmd(h, [4, page] + data, 2, 40000)
    assert r[0] == 0, f"page write {r}"
    back = await run_cmd(h, [5, page], 64, 40000)
    assert back == data, "page read through the programmer"
    assert [model.word(page * 32 + w) for w in range(32)] == [data[2 * w] | data[2 * w + 1] << 8 for w in range(32)]
    r = await run_cmd(h, [6], 1, 1000)
    assert b.level(RST) == 1, "RESET not high after leave"
    ins = [i for _, i, _ in model.log]
    busy = [i for _, i, bz in model.log if bz and i[0] != 0xF0]
    assert not busy, f"instructions while busy: {busy[:3]}"
    loads = [i for i in ins if i[0] in (0x40, 0x48)]
    order_ok = all(loads[k][0] == 0x40 and loads[k + 1][0] == 0x48 and loads[k][2] == loads[k + 1][2]
                   for k in range(0, len(loads), 2))
    assert order_ok and len(loads) == 64, "low byte before high byte for every word"
    wp = [i for i in ins if i[0] == 0x4C]
    assert wp == [[0x4C, page * 32 >> 8, page * 32 & 0xFF, 0]], f"Write Page {wp}"
    polls = sum(1 for i in ins if i[0] == 0xF0)
    hi, lo = min(model.sck_hi), min(model.sck_lo[1:])
    setup = min(model.setup)
    hold = min(model.hold)
    assert hi >= 2 * TCLCL_CLK and lo >= 2 * TCLCL_CLK, f"SCK high {hi}, low {lo} clocks"
    assert setup >= TCLCL_CLK and hold >= 2 * TCLCL_CLK, f"tOVSH {setup}, tSHOX {hold}"
    await h.stop()
    assert await late(b) == (0, 0)
    dut._log.info(f"AVR programmer: RESET pulses {[round(us(w), 1) for w in widths]} us (tRST + 2 tCLCL 4.5 us), "
                  f"RESET to Programming Enable {[round(us(w) / 1000, 2) for w in waits]} ms (20 ms), retried once "
                  f"after no echo; signature read; page {page} loaded low before high, Write Page address "
                  f"{wp[0][1]:02X} {wp[0][2]:02X}; {polls} RDY/BSY polls and no other instruction while busy; SCK high "
                  f"{hi} and low {lo} clocks, MOSI setup {setup} and hold {hold} clocks (2, 2, 1, 2 tCLCL = 100, 100, 50, "
                  f"100 at 1 MHz); RESET high at the end; words {words}")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_avr_loopback(dut):
    """Both harts: the programmer on hart 1 writes pages 0 and 1 of the target on hart 0 and
    reads them back; the frame buffer holds the pages; fuses read through raw commands."""
    b = Bench(dut)
    await b.start()
    words = len((await load(b, text(), 3, data={PW: 2}))[0])
    h = Host(b)
    r = await run_cmd(h, [1], 2, 50000)
    assert r == [0, 0x53], f"enter {r}"
    r = await run_cmd(h, [3], 2, 20000)
    erase_polls = r[1]
    rng = random.Random(11)
    d = [[rng.randrange(256) for _ in range(64)] for _ in range(2)]
    polls = []
    for pg in (0, 1):
        r = await run_cmd(h, [4, pg] + d[pg], 2, 40000)
        assert r[0] == 0, f"page {pg}: {r}"
        polls.append(r[1])
    for pg in (0, 1):
        back = await run_cmd(h, [5, pg] + [], 64, 40000)
        assert back == d[pg], f"page {pg} read back"
    fuses = [(await run_cmd(h, [2] + ins, 1, 5000))[0] for ins in ([0x50, 0, 0, 0], [0x58, 8, 0, 0], [0x50, 8, 0, 0])]
    assert fuses == [0x62, 0xDF, 0xFF]
    await run_cmd(h, [6], 1, 1000)
    cnt = await h.mem(C_PE, 3)
    assert cnt == [1, 0, 2], f"target counters {cnt}"
    await h.stop()
    dut._log.info(f"AVR loopback: hart 1 wrote pages 0 and 1 of hart 0 and read them back; erase {erase_polls} polls, "
                  f"page writes {polls} polls at 100 us (4.5 ms); fuses {' '.join(f'{x:02X}' for x in fuses)}; "
                  f"target counters {cnt}; words {words}")
