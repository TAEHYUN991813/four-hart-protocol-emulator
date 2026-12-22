# W25Q128JV 데이터시트로 쓴 SPI host 모델과 flash 동작 모델로 w25q.pe 장치 흉내(ID, 상태, WEL, 읽기, 쓰기, 지우기, BUSY 시간)를 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/w25q.md), COCOTB_TEST_MODULES=test_w25q.

The host model and the flash model are written from the Winbond W25Q128JV datasheet,
Revision F (March 27, 2018), not from the firmware:
- 6.1: SPI mode 0 (CLK low while /CS changes) and mode 3 (CLK high). 4.2: the device
  takes DI on the rising edge of CLK and shifts DO out on the falling edge. 8.1.2 note 1:
  MSB first. The host model changes DI at the falling edge (half a period of setup and
  hold) and reads DO at the rising edge with no extra delay. 9.7 (tCLQV, tCLQX): DO
  changes only after a falling edge, so a DO change while CLK is high and /CS is low is
  an error here.
- 4.1: DO is high impedance while /CS is high. Figures 5 to 16: DO is high impedance
  while the instruction and the address are shifted in.
- 8.1.1, 8.2.27: 9Fh gives EFh, then 40h 18h (W25Q128JV-IQ/JQ).
- 7.1.1: BUSY is S0; while it is 1 every instruction except 05h (and suspend) is
  ignored. 7.1.2: WEL is S1, set by 06h, cleared by 04h and when a page program or an
  erase has finished. 8.2.4: 05h repeats the status register until /CS rises.
- 8.2.6, 8.2.7: 03h and 0Bh (one dummy byte) read from the address on, incrementing.
- 8.2.13: 02h needs WEL, at least one data byte (8.1.2 note 3), wraps inside the
  256-byte page, programs at erased locations (a program only turns 1 bits into 0);
  /CS must rise after the 8th bit of a byte or nothing is programmed. 8.2.15, 8.2.18:
  20h erases the 4 KB sector, C7h/60h the chip; both need WEL and /CS rising after the
  8th bit of the last byte.
Only the host interface of the firmware (pins, the frame buffer as the array window
000000h-00007Fh, the busy time settings P x N ticks at 0xA0) is taken from its document.
Results are printed as 'W25Q ...' lines.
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

FW = os.environ.get("W25Q_FW", os.path.join(HERE, "..", "firmware", "w25q.pe"))
# W25Q_PINS="CLK,DI,DO,CS" runs the same tests on another pin map (w25q_quad.pe: 2,4,5,3)
CLK, DI, DO, CS = (int(x) for x in os.environ.get("W25Q_PINS", "2,3,4,5").split(","))
TICK_PS = 40000
KD240_HALF = 853333  # AXI Quad SPI on the KD240: 75 MHz / 128 = 585.9 kHz
WSIZE = 128  # array window 000000h-00007Fh (firmware document)
TSET = 0xA0  # busy time settings, P (ticks) and N, 16 bit each, for 02h, 20h, C7h/60h

# Controls: each one is a text change of the firmware, picked with W25Q_MUTANT=name.
MUTANTS = {
    "m1_no_wel_check": ("prog:   shr r5                  ; C = WEL: without it nothing happens (8.2.13)\n"
                        "        jnc idle\n", "prog:   shr r5\n"),
    "m2_store_not_and": ("        and r3, r2\n        st r3, [r5]\np7s:", "        st r2, [r5]\np7s:"),
    "m3_wel_kept": ("        st r1, SR               ; BUSY and WEL clear together\n",
                    "        ldi r1, 2\n        st r1, SR\n"),
    "m4_id_while_busy": ("rdid:   shr r5\n        jc idle\n", "rdid:   shr r5\n"),
    "m5_no_byte_boundary": ("tpb0:   call cs                 ; /CS high inside a byte: not executed\n"
                            "        jmp pb0\ntpb1:   call cs\n        jmp pb1\n",
                            "tpb0:   waitp.to CS, 1\n        jnz pend\n        tset TMO\n        jmp pb0\n"
                            "tpb1:   waitp.to CS, 1\n        jnz pend\n        tset TMO\n        jmp pb1\n"),
}


def fw_text():
    with open(FW, encoding="utf8") as f:
        text = f.read()
    m = os.environ.get("W25Q_MUTANT")
    if m:
        old, new = MUTANTS[m]
        assert text.count(old) == 1, m
        text = text.replace(old, new)
    return text


def now():
    return get_sim_time("ps")


async def wait_until(t):
    dt = round(t - now())
    if dt > 0:
        await Timer(dt, unit="ps")


# ---------------------------------------------------------------- flash model
class FlashModel:
    """The datasheet behaviour restricted to the window: bytes outside 000000h-00007Fh
    read FFh and never change. A program or erase cycle runs from the /CS rise for its
    set time; the test cannot know the end better than a slack, so the state at time t
    is 'BUSY', 'READY' or 'either'. ready_seen() ends the cycle when the chip reports it."""

    def __init__(self, window, times):
        self.win = list(window)
        self.wel = False
        self.busy_from = None
        self.busy_until = None
        self.slack = 0
        self.times = times  # {"pp": ps, "se": ps, "ce": ps}

    def busy_state(self, t):
        if self.busy_from is None:
            return "READY"
        if t < self.busy_until:
            return "BUSY"
        if t < self.busy_until + self.slack:
            return "either"
        self.ready_seen()
        return "READY"

    def ready_seen(self):
        if self.busy_from is not None:
            self.busy_from = None
            self.wel = False  # 7.1.2: cleared when the cycle has finished

    def sr_choices(self, t):
        st = self.busy_state(t)
        ready = 0x02 if self.wel and st == "READY" else 0x00
        return {"BUSY": {0x03}, "READY": {ready}, "either": {0x03, 0x00}}[st]

    def byte(self, a):
        return self.win[a] if a < WSIZE else 0xFF

    def start(self, t, kind, slack):
        self.busy_from = t
        self.busy_until = t + self.times[kind]
        self.slack = slack

    def apply(self, t_dec, t, data, bits, slack):
        """One /CS frame other than 05h: data = bytes sent, bits = CLK rises, t_dec = the
        8th rise (the instruction is complete), t = the /CS rise, where a program or
        erase cycle starts. Returns (expected DO bytes, expected DO driven) per byte,
        None = not checked."""
        n = len(data)
        exp, drv = [None] * n, [False] * n
        if bits < 8:
            return exp, drv
        st = self.busy_state(t_dec)
        op = data[0]
        if st != "READY":
            assert st == "BUSY", "the test sequence must avoid the uncertain end of BUSY"
            return exp, drv  # 7.1.1: ignored, DO stays high impedance
        whole = bits // 8
        a = (data[1] << 16) | (data[2] << 8) | data[3] if n >= 4 else None
        if op == 0x9F:
            for i, v in enumerate([0xEF, 0x40, 0x18][: n - 1]):
                exp[1 + i], drv[1 + i] = v, True
            for i in range(4, n):
                drv[i] = None  # after the three ID bytes: not specified
        elif op in (0x03, 0x0B) and whole >= 4:
            first = 4 if op == 0x03 else 5
            if op == 0x0B and n > 4:
                drv[4] = None  # dummy byte: don't care
            for i in range(first, n):
                exp[i], drv[i] = self.byte(a + i - first), True
        elif op == 0x06 and bits == 8:
            self.wel = True
        elif op == 0x04 and bits == 8:
            self.wel = False
        elif op in (0xC7, 0x60) and bits == 8 and self.wel:
            self.win = [0xFF] * WSIZE
            self.start(t, "ce", slack)
        elif op == 0x20 and bits == 32 and self.wel:
            if a >> 12 == 0:
                self.win = [0xFF] * WSIZE
            self.start(t, "se", slack)
        elif op == 0x02 and self.wel and whole >= 5 and bits % 8 == 0:
            page, off = a & ~0xFF, a & 0xFF
            buf = {}
            for v in data[4:whole]:
                buf[off] = v  # past 256 bytes the page buffer is overwritten (8.2.13)
                off = (off + 1) & 0xFF
            if page == 0:
                for o, v in buf.items():
                    if o < WSIZE:
                        self.win[o] &= v
            self.start(t, "pp", slack)
        return exp, drv


# ---------------------------------------------------------------- host model
class FlashHost:
    """SPI master for the flash: mode 0 or 3, half = CLK half period in ps, deselect =
    /CS high time after each frame. Records DO edges, CLK falls and rises, and the
    chip's DO output enable for the timing checks."""

    def __init__(self, b, mode=0, half=KD240_HALF, deselect=2_000_000):
        self.b = b
        self.mode = mode
        self.half = half
        self.deselect = deselect
        self.di_hold = None
        self.do_edges = []  # (time, value, CLK level, /CS level)
        self.falls, self.rises = [], []
        self.oe_off = []  # times where the chip stopped driving DO
        b.drive(CLK, 1 if mode == 3 else 0)
        b.drive(CS, 1)
        b.drive(DI, 1)
        self.tasks = [cocotb.start_soon(self._mon_do()), cocotb.start_soon(self._mon_oe())]

    async def _mon_do(self):
        line = self.b.line(DO)
        while True:
            await Edge(line)
            self.do_edges.append((now(), int(line.value), self.b.level(CLK), self.b.level(CS)))

    async def _mon_oe(self):
        oe = self.b.dut.uio_oe
        last = 0
        while True:
            await Edge(oe)
            v = (int(oe.value) >> DO) & 1
            if last and not v:
                self.oe_off.append(now())
            last = v

    def stop(self):
        for t in self.tasks:
            t.cancel()

    def _clk(self, v):
        if self.b.level(CLK) != v:
            (self.rises if v else self.falls).append(now())
        self.b.drive(CLK, v)

    async def frame(self, data, cut_bits=None):
        """One /CS frame. data = bytes for DI (0 while reading). cut_bits ends the frame
        after that many bits of the last byte. DI changes at the falling edge, or
        di_hold ps after the rising edge of the bit before when di_hold is set. Returns
        (DO bytes, DO driven per byte, times of the CLK rises, time of the /CS rise)."""
        b, h = self.b, self.half
        dut = b.dut
        bits = []
        for i, v in enumerate(data):
            nb = 8 if cut_bits is None or i < len(data) - 1 else cut_bits
            bits += [((v >> k) & 1, i) for k in range(7, 7 - nb, -1)]
        t = now()
        b.drive(CS, 0)
        got, driven, rises = [0] * len(data), [0] * len(data), []
        nbits = [0] * len(data)
        t += h
        for j, (bv, i) in enumerate(bits):
            await wait_until(t)
            self._clk(0)  # mode 3: the falling edge; mode 0: already low at bit 7
            if self.di_hold is None or j == 0:
                b.drive(DI, bv)
            t += h
            await wait_until(t)
            got[i] = (got[i] << 1) | b.level(DO)  # DO read at the rising edge
            nbits[i] += 1
            driven[i] |= (int(dut.uio_oe.value) >> DO) & 1
            rises.append(now())
            self._clk(1)
            if self.di_hold is not None and j + 1 < len(bits):
                await wait_until(now() + self.di_hold)
                b.drive(DI, bits[j + 1][0])
            t += h
        got = [g << (8 - n) for g, n in zip(got, nbits)]
        await wait_until(t)
        if self.mode == 0:
            self._clk(0)
            t += h
            await wait_until(t)
        tcs = now()
        b.drive(CS, 1)
        await wait_until(tcs + self.deselect)
        return got, driven, rises, tcs

    def do_timing(self, t0, t1):
        """DO edges between t0 and t1 while /CS is low: the ones while CLK is high (an
        error, 9.7), the worst delay from the CLK fall before a change, and the smallest
        time from a change to the next CLK rise, in ns."""
        bad, lat, margin = [], 0.0, None
        for t, v, clk, cs in self.do_edges:
            if not t0 <= t < t1 or cs == 1:
                continue
            if clk == 1:
                bad.append(t)
                continue
            i = bisect.bisect_right(self.falls, t)
            f = self.falls[i - 1] if i else None
            j = bisect.bisect_right(self.rises, t)
            r = self.rises[j] if j < len(self.rises) else None
            if f is not None:
                lat = max(lat, (t - f) / 1000)
            if r is not None and r < t1:
                m = (r - t) / 1000
                margin = m if margin is None else min(margin, m)
        return bad, lat, margin


# ---------------------------------------------------------------- chip side
async def boot(b, window, times_ticks, harts=3):
    """Load the firmware, preset the window (FRAME_W) and the busy times (DATA_W), run."""
    words, labels = assemble(fw_text())
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await write_window(b, window)
    cfg = []
    for p, n in times_ticks:
        cfg += [p >> 8, p & 0xFF, n >> 8, n & 0xFF]
    await b.xfer([0x12, TSET] + cfg)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    await ClockCycles(b.dut.clk, 40)
    return len(words), h1


async def write_window(b, window):
    data = [0x40, 0]
    for k in range(0, WSIZE, 2):
        data += [window[k], window[k + 1]]
    await b.xfer(data)


async def read_window(b):
    rx = await b.xfer([0x32, 0] + [0] * WSIZE)
    return rx[2:]


def times_ps(tt):
    return {k: p * n * TICK_PS for k, (p, n) in zip(("pp", "se", "ce"), tt)}


class Session:
    """Runs frames on the chip and on the model side by side and compares them."""

    def __init__(self, dut, b, host, model, slack):
        self.dut, self.b, self.h, self.m = dut, b, host, model
        self.slack = slack
        self.n = 0
        self.log = []
        self.lat, self.margin = 0.0, None
        self.last_ready = None

    async def frame(self, name, data, nread=0, cut_bits=None, quiet=False):
        t0 = now()
        out = list(data) + [0] * nread
        got, driven, rises, tcs = await self.h.frame(out, cut_bits)
        bits = 8 * (len(out) - 1) + (8 if cut_bits is None else cut_bits)
        errs = []
        if out[0] == 0x05 and bits >= 16:
            # 8.2.4: status bytes until /CS rises; each one BUSY|WEL while busy, then ready
            exp = [None] * len(out)
            drv = [False] + [True] * (len(out) - 1)
            ready = False
            for i in range(1, len(out)):
                want = {0x00} if ready else self.m.sr_choices(rises[8 * i + 7])
                if got[i] not in want:
                    errs.append(f"SR byte {i} {got[i]:#04x}, want {sorted(hex(w) for w in want)}")
                if got[i] & 1 == 0 and self.m.busy_from is not None and not ready:
                    ready = True
                    self.last_ready = rises[8 * i + 7]
            if ready:
                self.m.ready_seen()
        else:
            exp, drv = self.m.apply(rises[7] if bits >= 8 else tcs, tcs, out, bits, self.slack)
        if cut_bits is not None:
            exp[-1] = None  # only part of the last byte was clocked
        for i, e in enumerate(exp):
            if e is not None and got[i] != e:
                errs.append(f"byte {i}: {got[i]:#04x}, want {e:#04x}")
        for i, d in enumerate(drv):
            if d is not None and bool(driven[i]) != d:
                errs.append(f"byte {i}: DO {'driven' if driven[i] else 'not driven'}")
        bad, lat, margin = self.h.do_timing(t0, tcs)
        if bad:
            errs.append(f"{len(bad)} DO changes while CLK high")
        self.lat = max(self.lat, lat)
        if margin is not None:
            self.margin = margin if self.margin is None else min(self.margin, margin)
        if not quiet or errs:
            shown = [hex(x) for x in got[len(data):]] if nread else ""
            self.dut._log.info(f"W25Q {name}: {shown} {'errors ' + str(errs) if errs else 'ok'}")
        self.n += 1
        if errs:
            self.log.append((name, errs))
            # a control run stops at the first difference
            assert not os.environ.get("W25Q_MUTANT"), (name, errs)
        return got[len(data):]

    async def sr(self, name="05h"):
        return (await self.frame(name, [0x05], 1))[0]

    async def wait_ready(self, name, limit_us=5000):
        """Read status register 1 in frames of 8 bytes until BUSY is 0 (8.2.4). Returns
        the time from the /CS rise of the instruction to the first ready byte, in us."""
        t_start = self.m.busy_from
        self.last_ready = None
        while self.last_ready is None:
            await self.frame(f"{name} poll", [0x05], 8, quiet=True)
            assert now() - t_start < limit_us * 1e6, f"{name}: BUSY never cleared"
        busy = (self.last_ready - t_start) / 1e6
        self.dut._log.info(f"W25Q {name}: BUSY read 0 {busy:.1f} us after /CS rose")
        return busy

    def check(self):
        assert not self.log, self.log


async def new_session(dut, window, mode=0, half=KD240_HALF, times=None, slack_us=60, deselect=2_000_000):
    times = times or OPS_TIMES
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    host = FlashHost(b, mode, half, deselect)
    n, h1 = await boot(b, window, times)
    dut._log.info(f"W25Q firmware {n} words, hart 1 at {h1}; mode {mode}, CLK {1e9 / (2 * half):.1f} kHz")
    model = FlashModel(window, times_ps(times))
    return b, host, Session(dut, b, host, model, slack_us * 1e6)


async def check_array(s, name):
    got = await read_window(s.b)
    diff = [i for i in range(WSIZE) if got[i] != s.m.win[i]]
    s.dut._log.info(f"W25Q {name}: window (CAP_R) {'matches the model' if not diff else f'differs at {diff[:8]}'}")
    if diff:
        s.log.append((name, f"window differs at {diff[:8]}"))
        assert not os.environ.get("W25Q_MUTANT"), (name, diff[:8])


OPS_TIMES = [(2500, 4), (2500, 10), (2500, 20)]  # tPP 0.4 ms (typical), tSE 1 ms, tCE 2 ms


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_w25q_ops(dut):
    """Mode 0 at the KD240 rate (585.9 kHz). ID, status, WEL rules, reads inside, across
    and outside the window, page program (AND, page wrap, across the window end, another
    page, without WEL, cut, no data), sector erase (sector 0, sector 1, without WEL, cut),
    chip erase (C7h, 60h, without WEL), instructions ignored while BUSY, busy times."""
    rng = random.Random(2511)
    window = [rng.randrange(256) for _ in range(WSIZE)]
    b, host, s = await new_session(dut, window)

    ident = await s.frame("9Fh", [0x9F], 3)
    await s.frame("9Fh 5 bytes", [0x9F], 5)
    await s.sr("05h after start")
    await s.frame("05h twice", [0x05], 2)
    await s.frame("06h", [0x06])
    await s.frame("05h after 06h", [0x05], 2)
    await s.frame("04h", [0x04])
    await s.frame("05h after 04h", [0x05], 1)
    await s.frame("06h cut after 7 bits", [0x06], cut_bits=7)
    await s.frame("05h", [0x05], 1)
    await s.frame("unknown 90h", [0x90, 0, 0, 0], 2)

    await s.frame("03h 000000h 8 bytes", [0x03, 0, 0, 0], 8)
    await s.frame("03h 000079h across the window end", [0x03, 0, 0, 0x79], 12)
    await s.frame("03h 000100h outside", [0x03, 0, 1, 0], 4)
    await s.frame("03h 010000h outside", [0x03, 1, 0, 0], 3)
    await s.frame("0Bh 000040h", [0x0B, 0, 0, 0x40, 0x00], 6)
    await s.frame("0Bh 00007Eh", [0x0B, 0, 0, 0x7E, 0x00], 4)
    await s.frame("0Bh 000200h outside", [0x0B, 0, 2, 0, 0x00], 2)
    await s.frame("03h cut in the address", [0x03, 0, 0], cut_bits=5)
    await s.frame("03h cut in the data", [0x03, 0, 0, 0x08, 0x00], cut_bits=3)

    # page program without WEL: nothing (8.2.13)
    await s.frame("02h without WEL", [0x02, 0, 0, 0x10, 0x00, 0x00])
    await s.sr("05h after 02h without WEL")
    await check_array(s, "after 02h without WEL")
    # page program: AND into the array, BUSY and WEL during tPP, both clear after
    await s.frame("06h", [0x06])
    await s.frame("02h 000010h 6 bytes", [0x02, 0, 0, 0x10, 0xA5, 0x5A, 0x3C, 0xC3, 0x0F, 0xF0])
    await s.frame("05h during tPP", [0x05], 1)
    await s.frame("03h during tPP (ignored)", [0x03, 0, 0, 0x10], 2)
    await s.frame("9Fh during tPP (ignored)", [0x9F], 1)
    await s.frame("04h during tPP (ignored)", [0x04])
    await s.frame("05h during tPP: still BUSY and WEL", [0x05], 1)
    t_pp = await s.wait_ready("02h")
    await s.sr("05h after tPP")
    await s.frame("03h 000010h", [0x03, 0, 0, 0x10], 6)
    await check_array(s, "after 02h")
    await s.frame("06h", [0x06])
    await s.frame("02h 000010h again", [0x02, 0, 0, 0x10, 0x0F, 0x0F, 0xFF, 0x00])
    await s.wait_ready("02h again")
    await s.frame("03h 000010h", [0x03, 0, 0, 0x10], 4)
    # page wrap: 4 bytes from 0000FEh go to FEh, FFh (outside the window), 00h, 01h
    await s.frame("06h", [0x06])
    await s.frame("02h 0000FEh wraps", [0x02, 0, 0, 0xFE, 0x11, 0x22, 0x33, 0x44])
    await s.wait_ready("02h wrap")
    await s.frame("03h 000000h", [0x03, 0, 0, 0], 2)
    await s.frame("06h", [0x06])
    await s.frame("02h 00007Eh across the end", [0x02, 0, 0, 0x7E, 0x00, 0x00, 0x00, 0x00])
    await s.wait_ready("02h across")
    await s.frame("06h", [0x06])
    await s.frame("02h 000110h other page", [0x02, 0, 1, 0x10, 0x00, 0x00])
    await s.wait_ready("02h other page")
    await check_array(s, "after page programs")
    # not executed: /CS in the first data byte, no data byte (8.1.2 note 3)
    await s.frame("06h", [0x06])
    await s.frame("02h cut in the first data byte", [0x02, 0, 0, 0x20, 0x00], cut_bits=4)
    await s.frame("02h without data", [0x02, 0, 0, 0x20])
    await s.frame("05h: WEL kept, not busy", [0x05], 1)
    await check_array(s, "after cut page programs")
    # The firmware's documented simplification (docs/w25q.md): cut inside a later data
    # byte, the program does not start (8.2.13), but the whole bytes before the cut one
    # are already ANDed into the window. The model is told so here.
    await s.frame("02h cut in the third data byte", [0x02, 0, 0, 0x40, 0x0F, 0xF0, 0x00], cut_bits=3)
    s.m.win[0x40] &= 0x0F
    s.m.win[0x41] &= 0xF0
    await s.frame("05h: WEL kept, not busy", [0x05], 1)
    await check_array(s, "after a program cut in its third data byte (documented simplification)")

    # sector erase: without WEL nothing, cut nothing, sector 1 leaves the window, sector 0 erases it
    await s.frame("04h", [0x04])
    await s.frame("20h without WEL", [0x20, 0, 0, 0])
    await s.sr("05h after 20h without WEL")
    await s.frame("06h", [0x06])
    await s.frame("20h cut after 30 bits", [0x20, 0, 0, 0], cut_bits=6)
    await s.frame("20h with an extra bit", [0x20, 0, 0, 0, 0], cut_bits=1)
    await s.frame("05h: WEL kept", [0x05], 1)
    await s.frame("20h 001000h sector 1", [0x20, 0x00, 0x10, 0x00])
    await s.frame("04h during tSE (ignored)", [0x04])
    t_se1 = await s.wait_ready("20h sector 1")
    await check_array(s, "after 20h sector 1")
    await s.frame("06h", [0x06])
    await s.frame("20h 000F00h sector 0", [0x20, 0x00, 0x0F, 0x00])
    t_se0 = await s.wait_ready("20h sector 0")
    await s.frame("03h 000000h after erase", [0x03, 0, 0, 0], 4)
    await check_array(s, "after 20h sector 0")

    # chip erase, both codes
    await write_window(b, window)
    s.m.win = list(window)
    await s.frame("06h", [0x06])
    await s.frame("C7h", [0xC7])
    await s.frame("05h during tCE", [0x05], 1)
    t_ce = await s.wait_ready("C7h")
    await check_array(s, "after C7h")
    await write_window(b, window)
    s.m.win = list(window)
    await s.frame("60h without WEL", [0x60])
    await s.sr("05h after 60h without WEL")
    await check_array(s, "after 60h without WEL")
    await s.frame("06h", [0x06])
    await s.frame("60h", [0x60])
    await s.wait_ready("60h")
    await check_array(s, "after 60h")
    await s.frame("9Fh at the end", [0x9F], 3)
    await s.sr("05h at the end")
    late = (await b.status())[3]
    dut._log.info(f"W25Q ops: busy {t_pp:.1f} us (tPP set 400), {t_se1:.1f} / {t_se0:.1f} us (tSE set 1000, "
                  f"sector 1 / sector 0), {t_ce:.1f} us (tCE set 2000)")
    dut._log.info(f"W25Q ops: {s.n} frames, {len(s.log)} with errors, ID {[hex(x) for x in ident]}, "
                  f"DO change at most {s.lat:.0f} ns after the CLK fall, at least {s.margin:.0f} ns "
                  f"before the rise, late flags {late >> 3 & 1}/{late >> 7 & 1}")
    s.check()
    assert ident == [0xEF, 0x40, 0x18]
    assert late & 0x88 == 0


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_w25q_mode3(dut):
    """Mode 3 (CLK high while /CS changes) at 1 MHz: ID, status, reads, program, erase."""
    rng = random.Random(2512)
    window = [rng.randrange(256) for _ in range(WSIZE)]
    b, host, s = await new_session(dut, window, mode=3, half=500_000, times=[(250, 4), (250, 10), (250, 20)])
    await s.frame("9Fh", [0x9F], 3)
    await s.frame("05h", [0x05], 2)
    await s.frame("03h 00007Ch", [0x03, 0, 0, 0x7C], 6)
    await s.frame("0Bh 000000h", [0x0B, 0, 0, 0, 0], 4)
    await s.frame("06h", [0x06])
    await s.frame("05h", [0x05], 1)
    await s.frame("02h 000000h", [0x02, 0, 0, 0, 0x81, 0x42, 0x24, 0x18])
    await s.wait_ready("02h")
    await s.frame("03h 000000h", [0x03, 0, 0, 0], 4)
    await s.frame("06h", [0x06])
    await s.frame("20h 000000h", [0x20, 0, 0, 0])
    await s.wait_ready("20h")
    await s.frame("03h 000000h", [0x03, 0, 0, 0], 2)
    await check_array(s, "mode 3 end")
    s.check()


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_w25q_linux_order(dut):
    """The access order of Linux spi-nor (drivers/mtd/spi-nor/core.c and winbond.c of
    v5.15, the copies read for review E): 9Fh finds "w25q128" (EF4018h, SECT_4K, so no
    SFDP and 4 KB erase with 20h, core.c 2633-2636); an erase or a write is 06h, the
    instruction, then 05h until bit 0 (WIP) is 0 (spi_nor_sr_ready, 686-715); reads use
    03h, or 0Bh with 8 dummy clocks when the device tree asks for m25p,fast-read
    (2559-2577). tPP at its typical 0.4 ms (P 2500 x N 4); tSE and tCE scaled down."""
    window = [0x00] * WSIZE
    b, host, s = await new_session(dut, window, times=[(2500, 4), (2500, 20), (2500, 40)])
    ident = await s.frame("probe 9Fh", [0x9F], 3)
    await s.frame("06h", [0x06])
    await s.frame("20h 000000h", [0x20, 0, 0, 0])
    await s.wait_ready("erase")
    data = list(range(0x10, 0x10 + 64))
    await s.frame("06h", [0x06])
    await s.frame("02h 000000h 64 bytes", [0x02, 0, 0, 0] + data)
    await s.wait_ready("write")
    got = await s.frame("0Bh 000000h 64 bytes", [0x0B, 0, 0, 0, 0], 64)
    got3 = await s.frame("03h 000000h 64 bytes", [0x03, 0, 0, 0], 64)
    dut._log.info(f"W25Q linux order: ID {[hex(x) for x in ident]}, read back with 0Bh "
                  f"{'ok' if got == data else 'WRONG'}, with 03h {'ok' if got3 == data else 'WRONG'}")
    await check_array(s, "linux order")
    s.check()
    assert got == data and got3 == data


SPEED_TIMES = [(250, 2), (250, 4), (250, 8)]


async def speed_case(dut, b, host, half):
    """One set of instructions at one CLK half period. Returns ({group: ok}, session)."""
    rng = random.Random(half)
    window = [rng.randrange(256) for _ in range(WSIZE)]
    host.half = half
    await boot(b, window, SPEED_TIMES)
    model = FlashModel(window, times_ps(SPEED_TIMES))
    s = Session(dut, b, host, model, 40e6)
    res = {}
    groups = [
        ("9Fh", [("9Fh", [0x9F], 3)]),
        ("05h", [("05h", [0x05], 3)]),
        ("03h", [("03h 000000h", [0x03, 0, 0, 0], 8), ("03h 00007Ch", [0x03, 0, 0, 0x7C], 6)]),
        ("0Bh", [("0Bh 000020h", [0x0B, 0, 0, 0x20, 0], 8)]),
        ("02h", [("06h", [0x06], 0), ("02h", [0x02, 0, 0, 0x30, 0x12, 0x34, 0x56, 0x78], 0)]),
    ]
    for g, frames in groups:
        n0 = len(s.log)
        for name, data, nread in frames:
            await s.frame(name, data, nread, quiet=True)
        if g == "02h":
            await Timer(80, unit="us")
            s.m.busy_state(now())
            await s.frame("03h after 02h", [0x03, 0, 0, 0x30], 4, quiet=True)
            await check_array(s, "after 02h")
        res[g] = len(s.log) == n0
    return res, s


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_w25q_max_sck(dut):
    """CLK sweep in mode 0: which instruction groups still pass at each speed. DO is read
    at the rising edge with no extra delay, DI changes at the falling edge."""
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    host = FlashHost(b, 0, KD240_HALF)
    table = {}
    for half in (KD240_HALF, 600_000, 500_000, 440_000, 400_000, 360_000, 320_000, 300_000,
                 280_000, 260_000, 240_000, 220_000, 200_000):
        res, s = await speed_case(dut, b, host, half)
        table[half] = res
        dut._log.info(f"W25Q speed: CLK {1e9 / (2 * half):.0f} kHz (half {half / 1000:.0f} ns): {res}; "
                      f"DO change at most {s.lat:.0f} ns after the fall, at least "
                      f"{s.margin if s.margin is not None else 0:.0f} ns before the rise; "
                      f"first errors {s.log[:2]}")
    best = {}
    for g in table[KD240_HALF]:
        ok = [h for h in table if table[h][g]]
        best[g] = round(1e9 / (2 * min(ok))) if ok else 0
    dut._log.info(f"W25Q speed: fastest passing CLK per group (kHz) {best}")
    assert all(table[KD240_HALF].values()), "585.9 kHz must pass"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_w25q_cs_timing(dut):
    """How long DO stays driven after /CS rises (datasheet tSHQZ 7 ns max), and the
    shortest /CS high time between frames that still works (tSHSL1 10 ns min), at 1 MHz.
    A frame that fails here leaves the device out of step until /CS stays high long
    enough, so each setting ends with a frame after a long /CS high."""
    window = [0x00] * WSIZE
    b, host, s = await new_session(dut, window, half=500_000)
    rel = []
    for k in range(4):
        await Timer(37 * k + 11, unit="ns")  # vary the phase against the firmware
        host.oe_off.clear()
        got, driven, rises, tcs = await host.frame([0x05, 0x00, 0x00])
        off = [t for t in host.oe_off if t >= tcs]
        rel.append((off[0] - tcs) / 1000 if off else None)
    dut._log.info(f"W25Q DO released {rel} ns after /CS rose (05h frames)")
    ok = {}
    for des_ns in (2000, 1500, 1200, 1000, 900, 800, 700, 600, 500, 400, 300):
        host.deselect = des_ns * 1000
        n0 = len(s.log)
        for _ in range(2):
            await s.frame(f"05h, /CS high {des_ns} ns", [0x05], 2, quiet=True)
            await s.frame(f"9Fh, /CS high {des_ns} ns", [0x9F], 3, quiet=True)
            await s.frame(f"03h, /CS high {des_ns} ns", [0x03, 0, 0, 0x7F], 2, quiet=True)
        ok[des_ns] = len(s.log) == n0
        host.deselect = 5_000_000
        await s.frame("05h after a long /CS high", [0x05], 1, quiet=True)
    dut._log.info(f"W25Q /CS high time after 05h, 9Fh and 03h frames (ns: pass): {ok}")
    assert None not in rel
    assert ok[2000]


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_w25q_di_hold(dut):
    """Mode 0 at 1 MHz, but the host changes DI the given time after the rising edge
    instead of at the falling edge (the datasheet asks the host for tCHDX = 2 ns of
    hold): which hold times still work for an instruction, an address and program data."""
    rng = random.Random(2513)
    window = [rng.randrange(256) for _ in range(WSIZE)]
    times = [(250, 4), (250, 10), (250, 20)]
    b, host, s = await new_session(dut, window, half=500_000, times=times)
    res = {}
    for hold_ns in (200, 150, 120, 100, 80, 60, 40):
        await boot(b, window, times)
        s = Session(dut, b, host, FlashModel(window, times_ps(times)), 60e6)
        host.di_hold = hold_ns * 1000
        await s.frame("9Fh", [0x9F], 3, quiet=True)
        await s.frame("03h 000055h", [0x03, 0, 0, 0x55], 2, quiet=True)
        await s.frame("06h", [0x06], quiet=True)
        await s.frame("02h 000060h", [0x02, 0, 0, 0x60, 0x5A, 0xA5], quiet=True)
        host.di_hold = None
        await Timer(120, unit="us")
        s.m.busy_state(now())
        await check_array(s, f"after 02h with DI hold {hold_ns} ns")
        res[hold_ns] = not s.log
        dut._log.info(f"W25Q DI hold {hold_ns} ns after the rising edge: {'pass' if res[hold_ns] else 'FAIL'} "
                      f"{s.log[:1]}")
    assert res[200]
