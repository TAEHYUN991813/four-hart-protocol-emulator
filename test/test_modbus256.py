# MODBUS over Serial Line V1.02 의 문장으로 쓴 slave, master, frame 경계 모형으로 modbus256.pe 와 modbus_master256.pe 를 9600 bit/s 이하와 256 바이트 frame 에서 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/modbus256.md), COCOTB_TEST_MODULES=
test_modbus256; MB256_FW and MBM256_FW select other firmware files.

Two ways to run a line, judged by the same functions:
- the RTL (names with _rtl): what the simulator can hold, about 15 ms of line each. The
  9600 bit/s cases send the shortest frames, the 256-byte cases run at 500 kbit/s;
- the reference model of the core (iss_fast.py), which steps over the silences: whole
  256-byte frames at every rate down to the lowest. test_m256_iss_equals_steps compares it with
  the model stepped clock by clock, every _rtl test compares its edges with the RTL's.

Written from the two Modbus specifications, not from the firmware:
- MODBUS over Serial Line V1.02: 2.5.1 (character: start, 8 data bits LSB first, even
  parity, stop; "The maximum size of a MODBUS RTU frame is 256 bytes"), 2.5.1.1 ("message
  frames are separated by a silent interval of at least 3.5 character times", "If a silent
  interval of more than 1.5 character times occurs between two characters, the message frame
  is declared incomplete and should be discarded by the receiver", fixed 750 us and 1.750 ms
  above 19200 bit/s; Figure 14: t3.5 of silence before the first frame), 2.4.1 (master
  states), 3.2 (sending better than 1 %, receiving with an error of 2 %).
- Application Protocol V1.1b3: 6.3, 6.6, 6.12 and the order of the checks in Figures 13, 16
  and 22, section 7 (exceptions).
crc16, adu, char_bits and timers_us are those of test_modbus.py, written from the same texts.
Only the host interface (addresses, FIFO, assembler constants, pins) is taken from
docs/modbus256.md. Results are printed as 'M256 ...' lines.
"""
import os
import random
import re
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from iss_fast import FastCore  # noqa: E402
from peasm import assemble  # noqa: E402
from test import Bench, CLK_PS  # noqa: E402
from test_modbus import adu, char_bits, crc16, timers_us  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
S_FW = os.environ.get("MB256_FW", os.path.join(FW_DIR, "modbus256.pe"))
M_FW = os.environ.get("MBM256_FW", os.path.join(FW_DIR, "modbus_master256.pe"))
OLD_S, OLD_M = os.path.join(FW_DIR, "modbus.pe"), os.path.join(FW_DIR, "modbus_master.pe")
TX, RX, DE = 0, 1, 2      # slave pins
MTX, MRX, MDE = 3, 4, 5   # master pins
MADDR, MBUS, MCRC, MEXC, MSLV, MCHR = range(6)
MPAR, MTOH, MTOL, MTAH, MTAL, MOTH, MREQ = 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x10, 0x11
NREG = 125
CLK = 50e6
RATES = (19200, 14700, 14400, 9600, 4800, 2400, 1200, 600, 300, 150)
OLD_RATES = (115200, 57600, 38400, 19200, 14881)  # what modbus.pe holds: 14881 is its lowest
A = 0x11


def text(path):
    with open(path, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- settings of the firmware
def constants(baud, p="", tpre=None):
    """The assembler constants for a bit rate (docs/modbus256.md): the smallest prescale with
    which t3.5 + half a bit fits 16 bits; times from the middle of the stop bit, in units of
    2^n ticks of 40 ns. A given tpre is used as it is and the times are cut to 16 bits, as
    the assembler constants would be."""
    for n in range(8) if tpre is None else (tpre,):
        unit = 25e6 / 2**n
        bit = round(unit / baud)
        if baud <= 19200:
            t15, t35 = round(16.5 * bit), round(38.5 * bit)
        else:
            t15, t35 = (round(t * unit / 1e6) for t in timers_us(baud))
        half = bit // 2
        v = (t15 + half, t35 - t15, t35 + half, t35 - half)
        if tpre is not None or (max(v) <= 0xFFFF and bit <= 0xFFF):
            break
    else:
        return None
    c = {p + "TPRE": n, p + "BIT": bit, p + "HBIT": half}
    for name, x in zip(("T15", "TCW", "T35", "TRS"), v):
        if name != "TRS" or not p:  # the master has no TRS
            c[p + name + "H"], c[p + name + "L"] = (x >> 8) & 0xFF, x & 0xFF
    return c


def bit_clocks(c, p=""):
    """The firmware's bit in clocks."""
    return 2 * c[p + "BIT"] << c.get(p + "TPRE", 0)


def reg_addr(k):
    """docs/modbus256.md: register k in the ld/st address space."""
    return 0xA0 + 2 * k if k < 48 else 0x06 + 2 * (k - 48)


def reg_bytes(regs):
    return {reg_addr(k) + i: (v >> 8, v & 0xFF)[i] for k, v in enumerate(regs) for i in (0, 1)}


# ---------------------------------------------------------------- spec model: the slave
def words(vals):
    return [x for v in vals for x in (v >> 8, v & 0xFF)]


def spec_slave(addr, regs, pdu_adu):
    """What a slave with these holding registers answers to one frame that arrived without
    a character error (None: nothing), and the registers after it. Functions 03, 06, 16."""
    f, regs = list(pdu_adu), list(regs)
    if len(f) < 4 or crc16(f) != 0 or f[0] not in (addr, 0):
        return None, regs
    d, fn, code = f[1:-2], f[1], None
    if fn not in (3, 6, 16):
        code, rsp = 1, None
    elif fn == 3:                                   # Figure 13
        q = d[3] << 8 | d[4] if len(d) == 5 else 0
        s = d[1] << 8 | d[2] if len(d) == 5 else 0
        code = 3 if not 1 <= q <= 125 else 2 if s + q > len(regs) else None
        rsp = [3, 2 * q] + words(regs[s:s + q])
    elif fn == 6:                                   # Figure 16
        s = d[1] << 8 | d[2] if len(d) == 5 else 0
        code = 3 if len(d) != 5 else 2 if s >= len(regs) else None
        if code is None:
            regs[s] = d[3] << 8 | d[4]
        rsp = d
    else:                                           # Figure 22
        ok = len(d) >= 6 and len(d) == 6 + d[5]
        q = d[3] << 8 | d[4] if ok else 0
        s = d[1] << 8 | d[2] if ok else 0
        code = 3 if not 1 <= q <= 123 or d[5] != 2 * q else 2 if s + q > len(regs) else None
        if code is None:
            for i in range(q):
                regs[s + i] = d[6 + 2 * i] << 8 | d[7 + 2 * i]
        rsp = d[:5]
    if f[0] == 0:
        return None, regs
    return adu([addr] + ([fn | 0x80, code] if code else rsp)), regs


# ---------------------------------------------------------------- line model
def frame_events(frame, t, bit, gaps=None, parity_error_at=None):
    """[(clock, level)] of a frame whose first start bit begins at t, and its end. bit in
    clocks (not rounded); gaps: {character index: silence before it, clocks}."""
    ev = []
    for k, byte in enumerate(frame):
        t += (gaps or {}).get(k, 0)
        for v in char_bits(byte, parity_error_at == k):
            ev.append((round(t), v))
            t += bit
    return ev, t


def level(edges, clock, first=1):
    lv = first
    for c, v in edges:
        if c > clock:
            break
        lv = v
    return lv


def decode(edges, since, until, bit):
    """Characters that began after `since` and ended before `until`: [(byte, start)].
    Parity and stop bit checked, each bit in its middle."""
    out, t, i = [], since, 0
    while True:
        while i < len(edges) and not (edges[i][1] == 0 and edges[i][0] > t):
            i += 1
        if i == len(edges) or edges[i][0] + 10.5 * bit > until:
            return out
        s = edges[i][0]
        near = [e for e in edges[i:i + 12]]
        b = [level(near, s + (n + 0.5) * bit) for n in range(11)]
        data = sum(b[1 + n] << n for n in range(8))
        assert b[0] == 0 and sum(b[1:10]) % 2 == 0 and b[10] == 1, f"character 0x{data:02x}: parity or stop bit"
        out.append((data, s))
        t = s + 10.5 * bit


def judge_frame(name, tx, de, since, until, fwbit, baud, expect):
    """A frame of the chip: the bytes, every edge a whole number of the firmware's bits after
    the first, characters back to back, the bit time within 1 % (3.2), DE high over it."""
    chars = decode(tx, since, until, CLK / baud)
    got = [c for c, _ in chars]
    if expect is None:
        assert not got, f"{name}: {len(got)} characters {got[:8]} where the line must stay silent"
        return None
    assert got == expect, (f"{name}: {len(got)} bytes {' '.join(f'{x:02x}' for x in got[:12])}, want "
                           f"{len(expect)} {' '.join(f'{x:02x}' for x in expect[:12])}")
    s = chars[0][1]
    end = s + 11 * fwbit * len(chars)
    off = {(c - s) % fwbit for c, _ in tx if s <= c <= end}
    assert off == {0}, f"{name}: edges off the bit grid {sorted(off)[:6]}"
    assert [c - s for _, c in chars] == [11 * fwbit * k for k in range(len(chars))], f"{name}: gaps"
    assert abs(fwbit * baud / CLK - 1) < 0.01, f"{name}: bit time"
    up = [c for c, v in de if v == 1 and c <= s]
    down = [c for c, v in de if v == 0 and c >= s]
    assert up and down and down[0] >= end, f"{name}: DE not high over the frame"
    return s, end


# ---------------------------------------------------------------- slave on the reference model
class IssSlave:
    """The firmware on the model of the core, a master of the test on its RX."""

    def __init__(self, src, baud, regs, consts=None, skip=True, first_silence=None):
        c = constants(baud) if consts is None else consts
        self.baud, self.regs, self.fwbit = baud, list(regs), bit_clocks(c)
        self.w, _ = assemble(src, c)
        self.c = FastCore(self.w, 1, data={MADDR: A, **reg_bytes(regs)}, drive={RX: 1}, skip=skip)
        self.bit = CLK / baud
        self.t15, self.t35 = (t * 50 for t in timers_us(baud))
        self.t = self.t35 * 1.02 + 200 if first_silence is None else first_silence
        self.end = 0

    def send(self, frame, scale=1.0, **kw):
        ev, self.t = frame_events(frame, self.t, self.bit * scale, **kw)
        for c, v in ev:
            self.c.drive(c, RX, v)
        self.end = self.t

    def silence(self, clocks):
        self.t += clocks

    def response(self, name, expect):
        """Run until a response of this length and the t3.5 after it are over; judge it."""
        t0 = self.end
        n = len(expect) if expect else 0
        self.t += 1.05 * self.t35 + 2000 + 60 * n + n * 11 * self.fwbit + 1.05 * self.t35
        self.c.run_to(round(self.t))
        r = judge_frame(name, self.c.edges[TX], self.c.edges[DE], t0, self.t, self.fwbit, self.baud, expect)
        if r is None:
            return None
        assert r[0] - t0 >= self.t35 * 0.9999, f"{name}: response after {(r[0] - t0) / self.t35 * 3.5:.3f} characters"
        return r[0] - t0

    def ask(self, name, frame, **kw):
        """One request without line errors, the answer the specification gives."""
        want, self.regs = spec_slave(A, self.regs, frame)
        self.send(frame, **kw)
        return self.response(name, want)

    def registers(self):
        return [self.c.mem(reg_addr(k))[0] << 8 | self.c.mem(reg_addr(k) + 1)[0] for k in range(len(self.regs))]

    def counters(self):
        return tuple(self.c.mem(MBUS, 5))


def some_regs(seed=1, n=NREG):
    rng = random.Random(seed)
    return [rng.randrange(1 << 16) for _ in range(n)]


def full_frames(src, baud, consts=None):
    """The longest frames there are: function 03 with 125 registers (255-byte response),
    function 16 with 123 (255-byte request), a frame of 256 bytes (an unsupported function:
    exception 01 shows that its CRC was right over all 256), one of 257 (dropped, 2.5.1),
    then a read back. Returns what was counted on the line."""
    s = IssSlave(src, baud, some_regs(), consts)
    s.ask("read 125", adu([A, 3, 0, 0, 0, 125]))
    n = [len(decode(s.c.edges[TX], 0, s.t, s.bit))]
    vals = some_regs(2, 123)
    f = adu([A, 16, 0, 2, 0, 123, 246] + words(vals))
    n.append(len(f))
    s.ask("write 123", f)
    assert s.registers() == s.regs and s.regs[2:] == vals, "registers after the 255-byte write"
    f = adu([A, 0x2B] + [random.Random(3).randrange(256) for _ in range(252)])
    n.append(len(f))
    s.ask("256-byte frame", f)
    f = adu([A, 0x2B] + [random.Random(4).randrange(256) for _ in range(253)])
    n.append(len(f))
    s.send(f)
    s.response("257-byte frame", None)
    s.ask("read back 120..124", adu([A, 3, 0, 120, 0, 5]))
    assert s.counters() == (4, 0, 1, 4, 1), f"counters (bus, crc, exceptions, slave, dropped) {s.counters()}"
    assert not any(s.c.late()), "late flag"
    return n


def long_frame(src, baud, n, consts=None):
    """A frame of n bytes with an unsupported function: exception 01 when all of it was taken."""
    s = IssSlave(src, baud, some_regs(), consts)
    s.ask(f"{n}-byte frame", adu([A, 0x2B] + [random.Random(n).randrange(256) for _ in range(n - 4)]))


def boundary(src, baud, kind, x, consts=None):
    """True if the slave answers. kind 'inside': a request with a silence of x characters
    before its third character. 'between': a frame for another slave, x characters of
    silence, a request. 'broken': a request cut by 2 characters of silence, one more
    character, x characters of silence, a whole request: up to 3.5 it is all one incomplete
    frame. 'first': a request x characters after a lone character that ends just after the
    start (Figure 14: t3.5 of silence before the first frame). 'after': a second request x
    characters after the slave's response."""
    s = IssSlave(src, baud, some_regs(), consts, first_silence=20 * CLK / baud if kind == "first" else None)
    ch = 11 * s.bit
    good = adu([A, 7])
    if kind == "inside":
        s.send(good, gaps={2: x * ch})
    elif kind == "between":
        s.send(adu([0x22, 7]))
        s.silence(x * ch)
        s.send(good)
    elif kind == "broken":
        s.send(good[:3], gaps={2: 2 * ch})
        s.silence(x * ch)
        s.send(good)
    elif kind == "first":
        s.send([0x7F])
        s.silence(x * ch)
        s.send(good)
    else:
        s.send(good)
        s.c.run_to(round(s.t + s.t35 + 6.5 * ch + 3000))  # the 5 characters of the response are over
        s.t = judge_frame("response before", s.c.edges[TX], s.c.edges[DE], s.end, s.c.now(), s.fwbit, baud,
                          adu([A, 0x87, 1]))[1] + x * ch
        s.send(good)
    try:
        s.response(kind, spec_slave(A, s.regs, good)[0])
        return True
    except AssertionError as e:
        if ": 0 bytes" not in str(e):
            raise
        return False


def threshold(src, baud, kind, lo, hi, consts=None):
    """The silence, in characters, where the slave's answer changes (to 0.001)."""
    a = boundary(src, baud, kind, lo, consts)
    assert a != boundary(src, baud, kind, hi, consts), f"{kind}: the same at {lo} and {hi} characters"
    while hi - lo > 0.001:
        mid = (lo + hi) / 2
        if boundary(src, baud, kind, mid, consts) == a:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def check_boundaries(src, baud, consts=None):
    """2.5.1.1: silences up to 1.5 characters belong to the frame, longer ones break it, and
    frames are told apart from 3.5 characters on. 0.03 characters are left for the slave."""
    for kind, x, want in (("inside", 1.47, True), ("inside", 1.53, False), ("between", 3.47, False),
                          ("between", 3.53, True), ("broken", 1.6, False), ("broken", 2.5, False),
                          ("broken", 3.47, False), ("broken", 3.53, True), ("first", 2.0, False),
                          ("first", 3.47, False), ("first", 3.53, True), ("after", 3.5, True)):
        got = boundary(src, baud, kind, x, consts)
        assert got == want, (f"{baud} bit/s, {kind}: a silence of {x} characters, the slave "
                             f"{'answers' if got else 'does not answer'}")


def sampling(src, baud, consts=None, master=False):
    """Where the firmware samples the bits: the worst distance from the middle of a bit, as a
    part of the bit time, over the 11 samples of characters whose start edges fall anywhere
    in a tick. The hart sees the level a pin had two to three clocks before (docs/iss.md);
    2.5 clocks are taken off. The line runs at exactly `baud`. Returns (earliest, latest) in
    % of a bit and the size of one timer unit in % of a bit."""
    lo, hi = 0.0, 0.0
    f = adu([A, 3, 6] + [0x55, 0, 0xFF, 0x0F, 0xA5, 0x80])
    if master:
        s = IssMaster(src, baud, consts)
        end = s.request("sampling", [A, 3, 0, 0, 0, 3])
        n0, first = len(s.c.shins), end + 1.02 * s.t35 + 0.3
        s.reply(f, first)
    else:
        s = IssSlave(src, baud, some_regs(), consts)
        s.t += 0.3
        n0, first = 0, s.t
        s.send(f)
        s.c.run_to(round(s.t))
    t = s.c.shins[n0:]
    assert len(t) == 11 * len(f), f"sampling: {len(t)} samples for {len(f)} characters"
    for i, c in enumerate(t):
        e = (c - 2.5 - first) / s.bit - i - 0.5
        lo, hi = min(lo, e), max(hi, e)
    unit = 2 << (constants(baud) if consts is None else consts).get("MTPRE" if master and consts else "TPRE", 0)
    return 100 * lo, 100 * hi, 100 * unit / s.bit


def function_cases(src, baud, consts=None):
    """Every function, exception and communication error, registers across the two address
    ranges, bit rates off by 2 % (3.2), then random requests; the answers of spec_slave."""
    s = IssSlave(src, baud, some_regs(5), consts)
    rng = random.Random(6)
    good, bad = 0, 0
    for name, p in (("03 read 0..2", [3, 0, 0, 0, 3]), ("03 read 46..50", [3, 0, 46, 0, 5]),
                    ("03 read 122..124", [3, 0, 122, 0, 3]), ("06 47", [6, 0, 47, 0xBE, 0xEF]),
                    ("06 48", [6, 0, 48, 0xCA, 0xFE]), ("06 124", [6, 0, 124, 1, 2]),
                    ("16 1..2 (6.12 example)", [16, 0, 1, 0, 2, 4, 0, 0x0A, 1, 2]),
                    ("16 47..49", [16, 0, 47, 0, 3, 6, 1, 2, 3, 4, 5, 6]), ("03 read 45..50", [3, 0, 45, 0, 6]),
                    ("04: 01", [4, 0, 0, 0, 1]), ("03 123..125: 02", [3, 0, 123, 0, 3]), ("03 at 0x0100: 02", [3, 1, 0, 0, 1]),
                    ("03 quantity 0: 03", [3, 0, 0, 0, 0]), ("03 quantity 126: 03", [3, 0, 0, 0, 126]),
                    ("03 quantity 0x0101: 03", [3, 0, 0, 1, 1]), ("03 too long: 03", [3, 0, 0, 0, 1, 0]),
                    ("06 at 125: 02", [6, 0, 125, 0, 1]), ("06 too short: 03", [6, 0, 1, 0]),
                    ("16 byte count 3: 03", [16, 0, 0, 0, 2, 3, 1, 2, 3]), ("16 quantity 0: 03", [16, 0, 0, 0, 0, 0]),
                    ("16 124..125: 02", [16, 0, 124, 0, 2, 4, 1, 2, 3, 4]), ("16 without byte count: 03", [16, 0, 0]),
                    ("16 quantity 126: 03", [16, 0, 0, 0, 126, 252] + [0] * 240)):
        s.ask(name, adu([A] + p))
        good += 1
    s.ask("+2 %", adu([A, 3, 0, 9, 0, 2]), scale=1.02)
    s.ask("-2 %", adu([A, 3, 0, 9, 0, 2]), scale=0.98)
    s.ask("broadcast 06", adu([0, 6, 0, 5, 0xBE, 0xEF]))
    s.ask("broadcast 16", adu([0, 16, 0, 60, 0, 1, 2, 7, 8]))
    s.ask("broadcast 03", adu([0, 3, 0, 0, 0, 1]))
    s.ask("slave 0x12", adu([0x12, 6, 0, 9, 0, 9]))
    f = adu([A, 6, 0, 9, 0, 9])
    for name, frame, kw in (("CRC one bit off", f[:-1] + [f[-1] ^ 0x40], {}), ("3 bytes", f[:3], {}),
                            ("parity error", f, {"parity_error_at": 3})):
        s.send(frame, **kw)
        s.response(name, None)
        bad += 1
    assert s.registers() == s.regs
    for k in range(12):
        q = rng.randrange(1, 9)
        st = rng.choice((rng.randrange(125), 48 - rng.randrange(q + 1)))
        p = rng.choice(([3, 0, st, 0, q], [6, 0, st, rng.randrange(256), rng.randrange(256)],
                        [16, 0, st, 0, q, 2 * q] + [rng.randrange(256) for _ in range(2 * q)]))
        s.ask(f"random {k} {p[:5]}", adu([A] + p))
        good += 1
    assert s.registers() == s.regs and not any(s.c.late())
    c = s.counters()
    assert (c[1], c[4]) == (2, 1) and c[0] == good + 6, c
    return good, bad, c


# ---------------------------------------------------------------- master on the reference model
class IssMaster:
    """modbus_master256.pe on hart 1 of the model, a slave of the test on its MRX."""

    def __init__(self, src, baud, consts=None, par=0, tad=100):
        c = constants(baud, "M") if consts is None else consts
        self.tmo = tmo = max(300, round(6 * 11e4 / baud))  # 30 ms, or 6 characters if longer
        self.baud, self.fwbit = baud, bit_clocks({k[1:]: v for k, v in c.items()})
        self.w, _ = assemble(src, c)
        self.c = FastCore(self.w, 2, data={MPAR: par, MTOH: tmo >> 8, MTOL: tmo & 0xFF, MTAH: tad >> 8,
                                           MTAL: tad & 0xFF, MOTH: 0, MREQ: 0}, drive={MRX: 1})
        self.bit, self.par = CLK / baud, par
        self.t15, self.t35 = (t * 50 for t in timers_us(baud))
        self.c.run_to(1000)

    def request(self, name, req):
        """Hand a request to the chip and judge the frame it sends. Returns its end."""
        n0, t0 = len(self.c.edges[MDE]), self.c.now()
        self.c.host_out.extend([len(req)] + list(req))
        n = len(req) + 2
        while len(self.c.edges[MDE]) < n0 + 2:
            assert self.c.now() - t0 < 100 * (n + 9) + (n + 2) * 11 * self.fwbit + 0.2 * CLK, f"{name}: no frame"
            self.c.run_to(self.c.now() + round(11 * self.bit))
        t1 = self.c.edges[MDE][-1][0]
        return judge_frame(name, self.c.edges[MTX], self.c.edges[MDE], self.c.edges[MDE][-2][0] - 1, t1 + 2 * self.bit,
                           self.fwbit, self.baud, adu(req))[1]

    def reply(self, frame, after, **kw):
        ev, end = frame_events(frame, after, self.bit * kw.pop("scale", 1.0), **kw)
        for c, v in ev:
            self.c.drive(c, MRX, v)
        self.c.run_to(round(end))
        return end

    def report(self, n0, until):
        self.c.run_to(round(until))
        g = [b for _, b in self.c.got[n0:]]
        assert len(g) >= 2 and len(g) == 2 + g[1], f"report {g[:6]} ({len(g)} bytes)"
        return g[0], g[2:]


def master_case(m, name, req, rep, want, **kw):
    n0 = len(m.c.got)
    end = m.request(name, req)
    end = m.reply(rep, end + 1.02 * m.t35, **kw)
    got = m.report(n0, end + 1.1 * m.t35 + 100 * (len(rep) + 5) + 2000)
    assert got == want, f"{name}: status {got[0]}, {len(got[1])} bytes {got[1][:8]}; want {want[0]}, {len(want[1])}"


def master_full(src, baud, consts=None):
    """The longest request (254 bytes and the CRC) and replies of 256 and 257 bytes."""
    m = IssMaster(src, baud, consts)
    rng = random.Random(7)
    req = [A, 16] + [rng.randrange(256) for _ in range(252)]
    rep = [A, 3] + [rng.randrange(256) for _ in range(252)]
    master_case(m, "256-byte reply", req, adu(rep), (0, rep))
    n = [len(decode(m.c.edges[MTX], 0, m.c.now(), m.bit)), len(adu(rep))]
    long = adu(rep + [1])
    master_case(m, "257-byte reply", [A, 3, 0, 0, 0, 1], long, (3, []))
    master_case(m, "after it", [A, 3, 0, 0, 0, 1], adu([A, 3, 2, 1, 2]), (0, [A, 3, 2, 1, 2]))
    assert not any(m.c.late())
    return n + [len(long)]


def master_cases(src, baud, consts=None):
    """2.4.1: a good reply, an exception, CRC, parity, silences of 1.47 and 1.53 characters in
    the reply (2.5.1.1), +-2 % (3.2), 3 bytes, a reply of another slave first, no reply and a
    broadcast with the two time-outs in units of 100 us at any rate."""
    m = IssMaster(src, baud, consts)
    req, rep = [A, 3, 0, 0x6B, 0, 3], [A, 3, 6, 2, 0x2B, 0, 0, 0, 0x64]
    ch, f = 11 * m.bit, adu(rep)
    x = [0.98, 1.02]
    for name, frame, want, kw in (
            ("reply", f, (0, rep), {}), ("exception", adu([A, 0x83, 2]), (0, [A, 0x83, 2]), {}),
            ("CRC wrong", f[:-1] + [f[-1] ^ 1], (2, []), {}), ("parity", f, (3, []), {"parity_error_at": 4}),
            (f"silence {x[0]} x t1.5", f, (0, rep), {"gaps": {5: x[0] * m.t15}}),
            (f"silence {x[1]} x t1.5", f, (3, []), {"gaps": {5: x[1] * m.t15}}),
            ("silence 0.97 x t3.5", f, (3, []), {"gaps": {5: 0.97 * m.t35}}),
            ("+2 %", f, (0, rep), {"scale": 1.02}), ("-2 %", f, (0, rep), {"scale": 0.98}), ("3 bytes", f[:3], (2, []), {})):
        master_case(m, name, req, frame, want, **kw)
    n0 = len(m.c.got)
    end = m.request("other slave", req)
    end = m.reply(adu([0x12] + rep[1:]), end + 1.02 * m.t35)
    end = m.reply(f, end + 1.05 * m.t35)
    assert m.report(n0, end + 1.1 * m.t35 + 4000) == (0, rep) and m.c.mem(MOTH) == [1], "another slave first"
    out = []
    for name, r, units, st in (("no reply", [A, 7], m.tmo, 1), ("broadcast", [0, 6, 0, 1, 0, 2], 100, 4)):
        n0 = len(m.c.got)
        end = m.request(name, r)
        assert m.report(n0, end + units * 5000 * 1.01 + 2000) == (st, []), name
        t = m.c.got[n0][0] - end
        assert units * 5000 <= t <= units * 5000 * 1.01 + 2000, f"{name}: {t} clocks for {units} x 100 us"
        out.append(f"{t / 50:.0f} us for {units / 10:g} ms")
    assert m.c.mem(MREQ) == [13] and not any(m.c.late())
    return out


# ---------------------------------------------------------------- tests on the model
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_m256_model(dut):
    """The models alone: spec_slave on the examples of the specification, the defaults of the
    two files against constants(9600), the bytes of a 256-byte frame on the line."""
    regs = [0] * 0x6C + [0x022B, 0, 0x64]
    regs[0x6B:0x6E] = [0x022B, 0x0000, 0x0064]
    assert spec_slave(A, regs, adu([A, 3, 0, 0x6B, 0, 3]))[0] == adu([A, 3, 6, 2, 0x2B, 0, 0, 0, 0x64])  # 6.3
    r, g = spec_slave(A, [0] * 5, adu([A, 16, 0, 1, 0, 2, 4, 0, 0x0A, 1, 2]))  # 6.12
    assert r == adu([A, 16, 0, 1, 0, 2]) and g == [0, 0x000A, 0x0102, 0, 0]
    for path, p in ((S_FW, ""), (M_FW, "M")):
        for k, v in constants(9600, p).items():
            got = int(re.search(rf"^\.equ\s+{k},\s*(\w+)", text(path), re.M).group(1), 0)
            assert got == v, f"{os.path.basename(path)}: default {k} = {got}, 9600 bit/s wants {v}"
    ev, end = frame_events([0x5A] * 256, 0, 10)
    assert len(ev) == 256 * 11 and end == 28160 and len(decode(ev, -1, end, 10)) == 256
    dut._log.info("M256 model: examples of 6.3 and 6.12, defaults of both files = 9600 bit/s")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_m256_iss_equals_steps(dut):
    """The model with the silences stepped over against the model stepped clock by clock: the
    same edges of TX and DE, at 9600 bit/s and at 115200 bit/s."""
    for baud in (9600, 115200):
        out = []
        for skip in (True, False):
            s = IssSlave(text(S_FW), baud, some_regs(), skip=skip)
            s.ask("read 47..48", adu([A, 3, 0, 47, 0, 2]))
            out.append((s.c.edges, s.c.mem(0, 6), s.c.steps, s.c.now()))
        assert out[0][:2] == out[1][:2] and len(out[0][0][TX]) >= 40
        dut._log.info(f"M256 model {baud}: {len(out[0][0][TX])} TX edges equal, {out[0][2]} of {out[1][2]} clocks stepped")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_m256_slave_rates(dut):
    """The slave at every standard rate from 19200 down to 150 bit/s: frames of 255, 256 and
    257 bytes, the silences around 1.5 and 3.5 characters, and the measured limits."""
    src = text(S_FW)
    for baud in RATES:
        c = constants(baud)
        n = full_frames(src, baud)
        check_boundaries(src, baud)
        t15 = threshold(src, baud, "inside", 1.3, 1.7)
        t35 = [threshold(src, baud, k, 3.3, 3.7) for k in ("between", "broken", "first", "after")]
        dut._log.info(f"M256 slave {baud} bit/s (TPRE {c['TPRE']}, bit {25e6 / 2**c['TPRE'] / c['BIT']:.2f} bit/s): bytes on the "
                      f"line {n}, silence taken up to {t15:.3f} characters, frames apart from "
                      f"{t35[0]:.3f} / after a broken one {t35[1]:.3f} / first {t35[2]:.3f} / after a response {t35[3]:.3f}")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_m256_sampling(dut):
    """tpre changes the unit of every timer of the hart, the bit samples included. The wait for
    a start edge looks at the pin in every tick whatever the unit, and tset starts the unit
    there, so only the rounding of the bit time to units is left: the sample times at every
    rate, and against the older files at the rates those hold."""
    for baud in RATES + (117,):
        a, b, u = sampling(text(S_FW), baud)
        c, d, _ = sampling(text(M_FW), baud, master=True)
        dut._log.info(f"M256 sampling {baud} bit/s: TPRE {constants(baud)['TPRE']}, unit {u:.3f} % of a bit, slave {a:+.2f} to "
                      f"{b:+.2f} %, master {c:+.2f} to {d:+.2f} % of a bit from the middle")
        assert max(-a, b, -c, d) < 3, f"{baud} bit/s: samples off the middle"
    for baud in OLD_RATES:
        assert constants(baud)["TPRE"] == 0, "an older rate at a coarser unit"
        new, old = sampling(text(S_FW), baud), sampling(text(OLD_S), baud)
        mnew, mold = sampling(text(M_FW), baud, master=True), sampling(text(OLD_M), baud, constants(baud, "M"), True)
        tick = 100 * 2 / (CLK / baud)
        dut._log.info(f"M256 sampling {baud}: slave {new[0]:+.2f} to {new[1]:+.2f} % (modbus.pe {old[0]:+.2f} to {old[1]:+.2f}), "
                      f"master {mnew[0]:+.2f} to {mnew[1]:+.2f} % (modbus_master.pe {mold[0]:+.2f} to {mold[1]:+.2f}); a tick is {tick:.2f} %")
        assert new[1] <= old[1] + 0.01 and new[0] >= old[0] - 0.01, "the slave samples worse than modbus.pe"
        assert mnew[1] <= mold[1] + 0.01 and mnew[0] >= mold[0] - 0.01, "the master samples worse than modbus_master.pe"


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_m256_old_rates(dut):
    """At the rates modbus.pe holds, the new slave is not worse: the same silences around
    t1.5 and t3.5, and the response no later than 0.1 ms after that of modbus.pe."""
    for baud in OLD_RATES:
        ch = 11 * CLK / baud
        k15, k35 = (t * 50 / ch for t in timers_us(baud))
        row = []
        for src in (text(S_FW), text(OLD_S)):
            t = [threshold(src, baud, "inside", 0.9 * k15, 1.1 * k15) / k15, threshold(src, baud, "between", 0.95 * k35, 1.05 * k35) / k35]
            s = IssSlave(src, baud, some_regs(1, 48))
            t.append(s.ask("read 2", adu([A, 3, 0, 4, 0, 2])) / 50)
            t.append(threshold(src, baud, "after", 0.95 * k35, 1.05 * k35))
            row.append(t)
        new, old = row
        dut._log.info(f"M256 {baud} bit/s, new and modbus.pe: silence taken up to {new[0]:.4f} / {old[0]:.4f} x t1.5, frames apart from "
                      f"{new[1]:.4f} / {old[1]:.4f} x t3.5, response after {new[2]:.1f} / {old[2]:.1f} us, the next request from "
                      f"{new[3]:.3f} / {old[3]:.3f} characters ({k35:.3f} is t3.5)")
        assert abs(new[0] - 1) <= abs(old[0] - 1) + 0.002 and abs(new[1] - 1) <= abs(old[1] - 1) + 0.002
        assert new[2] <= old[2] + 100 and new[3] <= k35


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_m256_slave_functions(dut):
    """Functions, exceptions, errors and random requests at 9600, 1200 and 115200 bit/s."""
    for baud in (9600, 1200, 115200):
        good, bad, c = function_cases(text(S_FW), baud)
        dut._log.info(f"M256 slave {baud}: {good} requests as the specification answers, +-2 %, broadcasts, "
                      f"{bad} broken frames silent; counters {c}")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_m256_lowest_rate(dut):
    """The lowest rate the constants can hold (t3.5 + half a bit in 65535 units of 2^7
    ticks), run for both files; one bit/s less has no constants."""
    assert constants(14881)["TPRE"] == 0 and constants(14876)["TPRE"] == 1  # where one tick per unit ends
    low = next(b for b in range(100, 300) if constants(b) is not None)
    assert constants(low - 1) is None and constants(110) is None
    n = full_frames(text(S_FW), low)
    check_boundaries(text(S_FW), low)
    m = master_full(text(M_FW), low)
    master_cases(text(M_FW), low)
    dut._log.info(f"M256 lowest rate: {low} bit/s ({constants(low)}): slave bytes {n}, master bytes {m}")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_m256_master_rates(dut):
    """The master at every standard rate: 256-byte request and reply, a reply of 257, and the
    cases of 2.4.1 with silences just inside and just over t1.5; no parity at 9600."""
    src = text(M_FW)
    for baud in RATES + (115200,):
        n = master_full(src, baud)
        t = master_cases(src, baud)
        dut._log.info(f"M256 master {baud}: request {n[0]} bytes, replies {n[1]} (taken) and {n[2]} (status 3); "
                      f"response time-out {t[0]}, turnaround {t[1]}")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_m256_one_core(dut):
    """Both files on one core (docs/modbus256.md): the master on hart 1 asks the slave on hart 0
    with 48 registers over P1 and P0, at 9600 bit/s: write 48, read them back, a bad address."""
    regs = some_regs(8, 48)
    w, lab = assemble(text(S_FW) + "\n" + text(M_FW), {"MTX": RX, "MRX": TX, "NREG": 48})
    c = FastCore(w, 3, start1=lab["hart1"], data={MADDR: A, MPAR: 0, MTOH: 1, MTOL: 0, MTAH: 0, MTAL: 100})
    c.run_to(round(0.005 * CLK))
    want = []
    for p in ([16, 0, 0, 0, 48, 96] + words(regs), [3, 0, 0, 0, 48], [3, 0, 40, 0, 9]):
        rsp, _ = spec_slave(A, regs, adu([A] + p))
        want += [0, len(rsp) - 2] + rsp[:-2]
        c.host_out.extend([len(p) + 1, A] + p)
        c.run_to(c.now() + round((len(p) + len(rsp) + 30) * 11 * CLK / 9600))
    assert [b for _, b in c.got] == want, [b for _, b in c.got][:20]
    assert not any(c.late())
    dut._log.info(f"M256 one core: {len(w)} words, master from word {lab['hart1']}; write 48, read 48, exception 02 "
                  f"({len(want)} bytes to the host)")


# ---------------------------------------------------------------- the RTL
FAST = 500000  # bit/s of the 256-byte cases on the RTL: 5.6 ms a frame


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


async def replay(b, pin, events, t0):
    for c, v in events:
        await until(t0 + c)
        b.drive(pin, v)


async def rtl_start(dut, src, consts, harts, data, idle, pins):
    """Load and run; data {ld/st address: byte} goes in with DATA_W and, for 0x20 to 0x9F, with
    FRAME_W. Returns the bench, the recorded edges of `pins` and the clock of the start."""
    b = Bench(dut)
    await b.start()
    for p in idle:
        b.drive(p, 1)
    w, lab = assemble(src, consts)
    await b.xfer([0x01, 0])
    await b.load(w)
    await b.xfer([0x02, lab.get("hart1", 0)])
    mem = [data.get(a, 0) for a in range(256)]
    await b.xfer([0x12, 0x00] + mem[:0x20])
    await b.xfer([0x12, 0xA0] + mem[0xA0:])
    if any(0x20 <= a < 0xA0 for a in data):
        await b.xfer([0x40, 0] + mem[0x20:0xA0])
    edges = {p: [] for p in pins}
    await b.xfer([0x01, 4])
    for p in pins:
        cocotb.start_soon(record(b.line(p), edges[p]))
    await b.xfer([0x01, harts])
    return b, edges, clock()


async def rtl_slave(dut, name, s, cut=None):
    """Replay on the RTL what the model `s` was sent and judged on; the edges of TX and DE must
    be the model's to two clocks (the phase of the tick), then the counters and registers.
    cut: characters of the response to wait for (None: all)."""
    b, e, t0 = await rtl_start(dut, text(S_FW), constants(s.baud), 1,
                               {MADDR: A, **reg_bytes(some_regs())}, (RX,), (TX, DE))
    task = cocotb.start_soon(replay(b, RX, [(c, v) for c, p, v in s.c.log], t0))
    first = s.c.log[0][0]  # the edges before it are the pins' first levels, set as the program starts
    want = {p: [x for x in s.c.edges[p] if x[0] > first] for p in (TX, DE)}
    if want[TX]:
        end = want[DE][-1][0] + 1.5 * s.bit if cut is None else want[TX][0][0] + (11 * cut + 0.5) * s.bit
    else:
        end = s.end + 1.02 * s.t35 + 2000
    await until(t0 + end)
    await task
    for p in (TX, DE):
        got = [(c - t0, v) for c, v in e[p] if c - t0 > first]
        exp = [x for x in want[p] if x[0] <= end - 4]
        d = [a - c for (a, _), (c, _) in zip(got, exp)]
        assert [v for _, v in got[:len(exp)]] == [v for _, v in exp] and len(got) <= len(exp) + 1, f"{name}: levels of P{p}"
        assert all(abs(x) <= 2 for x in d), f"{name}: P{p} {min(d)} to {max(d)} clocks from the model"
        if p == TX:
            dut._log.info(f"M256 RTL {name}: {len(exp)} TX edges within {min(d + [0])} to {max(d + [0])} clocks of the model's")
    c = tuple((await b.xfer([0x13, MBUS] + [0] * 5))[2:])
    if cut is None:
        assert c == s.counters(), f"{name}: counters {c}, the model {s.counters()}"
    return b, c


async def rtl_registers(b):
    """All 125 registers the way a host reads them: DATA_R and CAP_R (docs/modbus256.md)."""
    lo = (await b.xfer([0x13, 0x06] + [0] * 0x1A))[2:]
    fb = (await b.xfer([0x32, 0] + [0] * 0x80))[2:]
    hi = (await b.xfer([0x13, 0xA0] + [0] * 0x60))[2:]
    x = hi + lo + fb
    return [x[2 * k] << 8 | x[2 * k + 1] for k in range(NREG)]


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_9600_silence_taken(dut):
    """9600 bit/s on the RTL: t3.5 before the first frame, a request with a silence of 1.47
    characters inside, t3.5, DE and the start bit of the exception response."""
    s = IssSlave(text(S_FW), 9600, some_regs(), first_silence=3.6 * 11 * CLK / 9600)
    f = adu([A, 7])
    s.send(f, gaps={2: 1.47 * 11 * s.bit})
    t = s.response("silence 1.47", spec_slave(A, s.regs, f)[0])
    await rtl_slave(dut, "9600, a silence of 1.47 characters", s, cut=0)
    dut._log.info(f"M256 RTL 9600: answered {t / 50:.1f} us after the request ({t / 11 / s.bit:.3f} characters)")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_9600_silence_breaks(dut):
    """9600 bit/s on the RTL: a silence of 1.53 characters between two characters; dropped
    (MCHR), not taken as a frame too short (MCRC)."""
    s = IssSlave(text(S_FW), 9600, some_regs(), first_silence=3.6 * 11 * CLK / 9600)
    s.send([A, 7], gaps={1: 1.53 * 11 * s.bit})
    s.response("silence 1.53", None)
    _, c = await rtl_slave(dut, "9600, a silence of 1.53 characters", s)
    assert c == (0, 0, 0, 0, 1), c


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_14700(dut):
    """14700 bit/s, under the lowest rate of modbus.pe, on the RTL: a whole request and response."""
    s = IssSlave(text(S_FW), 14700, some_regs(), first_silence=3.6 * 11 * CLK / 14700)
    s.ask("function 07", adu([A, 7]))
    await rtl_slave(dut, "14700, request and response", s)


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_read_125(dut):
    """A response of 255 bytes on the RTL, the registers preset by the host in both ranges."""
    s = IssSlave(text(S_FW), FAST, some_regs())
    s.ask("read 125", adu([A, 3, 0, 0, 0, 125]))
    n = len(decode(s.c.edges[TX], 0, s.t, s.bit))
    await rtl_slave(dut, f"read 125, {n} bytes on TX", s)
    assert n == 255


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_write_123(dut):
    """A request of 255 bytes on the RTL; the host reads all 125 registers back."""
    s = IssSlave(text(S_FW), FAST, some_regs())
    f = adu([A, 16, 0, 2, 0, 123, 246] + words(some_regs(2, 123)))
    s.ask("write 123", f)
    b, _ = await rtl_slave(dut, f"write 123, {len(f)} bytes on RX", s)
    assert await rtl_registers(b) == s.regs
    dut._log.info("M256 RTL write 123: the 125 registers read with DATA_R and CAP_R are right")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_256_bytes(dut):
    """A frame of 256 bytes on the RTL, taken (exception 01)."""
    s = IssSlave(text(S_FW), FAST, some_regs())
    f = adu([A, 0x2B] + [random.Random(3).randrange(256) for _ in range(252)])
    s.ask("256 bytes", f)
    _, c = await rtl_slave(dut, f"{len(f)} bytes on RX", s)
    assert len(f) == 256 and c == (1, 0, 1, 1, 0), c


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_257_bytes(dut):
    """A frame of 257 bytes on the RTL, dropped."""
    s = IssSlave(text(S_FW), FAST, some_regs())
    f = adu([A, 0x2B] + [random.Random(4).randrange(256) for _ in range(253)])
    s.send(f)
    s.response("257 bytes", None)
    _, c = await rtl_slave(dut, f"{len(f)} bytes on RX", s)
    assert len(f) == 257 and c == (0, 0, 0, 0, 1), c


async def rtl_master(dut, name, baud, req, rep, want, tmo=300):
    """One request of the host on the RTL, the frame judged at the pins, the reply sent, the
    report read. rep None: no reply, the time-out measured."""
    c = constants(baud, "M")
    b, e, t0 = await rtl_start(dut, text(M_FW), c, 2, {MTOH: tmo >> 8, MTOL: tmo & 0xFF, MTAL: 100}, (MRX,), (MTX, MDE))
    fwbit, bit = bit_clocks({k[1:]: v for k, v in c.items()}), CLK / baud
    await b.xfer([0x20, len(req)] + req)
    while [v for _, v in e[MDE]][-2:] != [1, 0] or len(e[MDE]) < 2:
        assert clock() - t0 < 0.02 * CLK, f"{name}: no frame"
        await Timer(20, unit="us")
    await Timer(round(1.5 * bit * CLK_PS), unit="ps")
    up, down = e[MDE][-2][0], e[MDE][-1][0]
    _, end = judge_frame(name, e[MTX], e[MDE], up - 1, down + 1.4 * bit, fwbit, baud, adu(req))
    if rep is not None:
        ev, end = frame_events(rep, end + 1.02 * timers_us(baud)[1] * 50, bit)
        await replay(b, MRX, ev, 0)
    while (await b.status())[3] & 7 == 0:
        assert clock() - end < 0.02 * CLK, f"{name}: no report"
    t = clock() - end
    await ClockCycles(dut.clk, 200)
    n = 2 + len(want[1])
    g = (await b.xfer([0x21] + [0] * n))[1:]
    assert (g[0], g[2:]) == want and g[1] == len(want[1]), f"{name}: report {g[:8]}"
    assert (await b.status())[3] & 7 == 0, f"{name}: more bytes than the report's count"
    dut._log.info(f"M256 RTL master {name}: {len(adu(req))} bytes sent on the {fwbit}-clock grid, reply "
                  f"{0 if rep is None else len(rep)} bytes, report {g[0]} with {g[1]} bytes, {t / 50:.0f} us after the line's last bit")
    return t / 50


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_master_9600(dut):
    """9600 bit/s on the RTL: the request's bits and the response time-out of 3 ms (30 units of
    100 us whatever the timer unit)."""
    t = await rtl_master(dut, "9600, no reply", 9600, [A, 7], None, (1, []), tmo=30)
    assert 3000 <= t <= 3080, t


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_master_14700(dut):
    """14700 bit/s on the RTL: request, reply, report t3.5 after it."""
    t = await rtl_master(dut, "14700", 14700, [A, 7], adu([A, 7, 0x5A]), (0, [A, 7, 0x5A]))
    assert 3.5 * 11e6 / 14700 <= t <= 3.6 * 11e6 / 14700, t


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_master_request_256(dut):
    """A request of 254 bytes and the CRC on the RTL."""
    req = [A, 16] + [random.Random(7).randrange(256) for _ in range(252)]
    await rtl_master(dut, "longest request", FAST, req, None, (1, []), tmo=10)


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_master_reply_256(dut):
    """A reply of 256 bytes on the RTL."""
    rep = [A, 3] + [random.Random(9).randrange(256) for _ in range(252)]
    await rtl_master(dut, "longest reply", FAST, [A, 3, 0, 0, 0, 1], adu(rep), (0, rep))


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_m256_rtl_one_core(dut):
    """Master and slave files on one core of the RTL at 500 kbit/s: write two registers, read
    them back with their neighbours."""
    regs = some_regs(8, 48)
    b, e, t0 = await rtl_start(dut, text(S_FW) + "\n" + text(M_FW), {**constants(FAST), **constants(FAST, "M"), "MTX": RX,
                               "MRX": TX, "NREG": 48}, 3, {MADDR: A, MTOH: 1, MTAL: 100, **reg_bytes(regs)}, (), (RX, TX))
    await until(t0 + 1.8e-3 * CLK)
    for p in ([16, 0, 7, 0, 2, 4, 1, 2, 3, 4], [3, 0, 6, 0, 4]):
        rsp, regs = spec_slave(A, regs, adu([A] + p))
        await b.xfer([0x20, len(p) + 1, A] + p)
        while (await b.status())[3] & 7 == 0:
            assert clock() - t0 < 0.015 * CLK, "no report"
        await ClockCycles(dut.clk, 200)
        g = (await b.xfer([0x21] + [0] * len(rsp)))[1:]
        assert g == [0, len(rsp) - 2] + rsp[:-2], g
        dut._log.info(f"M256 RTL one core: reply {' '.join(f'{x:02x}' for x in rsp)}")


# ---------------------------------------------------------------- controls
def swap(src, old, new, count=1):
    assert src.count(old) == count, (old, src.count(old))
    return src.replace(old, new)


def must_fail(dut, name, fn, *args, match):
    try:
        fn(*args)
    except AssertionError as e:
        assert re.search(match, str(e)), f"control {name}: failed elsewhere: {e}"
        dut._log.info(f"M256 control {name}: caught, {str(e)[:170]}")
        return
    raise AssertionError(f"control {name}: not caught by {fn.__name__}")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_m256_controls(dut):
    """Each entry must fail the check named with it: the older files, this firmware at tpre 0
    with the 9600 bit/s times cut to 16 bits, and planted errors."""
    s, m, olds, oldm = text(S_FW), text(M_FW), text(OLD_S), text(OLD_M)
    t0, mt0 = constants(9600, tpre=0), constants(9600, "M", tpre=0)
    dut._log.info(f"M256 control constants at tpre 0, 9600 bit/s: {t0} (t3.5 + half a bit is {39 * t0['BIT']} ticks)")
    must_fail(dut, "modbus.pe, 9600", check_boundaries, olds, 9600, t0, match="broken: a silence of 1.6")
    must_fail(dut, "modbus.pe as it stands, 9600", check_boundaries, olds, 9600, constants(19200), match="inside")
    long_frame(olds, 19200, 128)
    for n in (129, 256):
        must_fail(dut, f"modbus.pe, {n} bytes", long_frame, olds, 19200, n, match="0 bytes")
    must_fail(dut, "slave tpre 0", check_boundaries, s, 9600, t0, match="broken: a silence of 1.6")
    short = dict(constants(9600), T15H=12 * 1302 >> 8, T15L=12 * 1302 & 0xFF)  # 11.5 bits: 1.05 characters
    must_fail(dut, "slave t1.5 as 1.05 characters", check_boundaries, s, 9600, short, match="inside: a silence of 1.47")
    must_fail(dut, "slave takes a character after t1.5", check_boundaries,
              swap(s, "        jz rend\n        ldi r3, 1  ", "        jz rend\n        jmp rch\n        ldi r3, 1  "), 9600,
              match="inside: a silence of 1.53")
    must_fail(dut, "slave 257th byte wraps", full_frames,
              swap(s, "        cmpi r5, 0\n        jnz rst\n        ldi r3, 1 ", "        jmp rst\n        ldi r3, 1 "), 9600,
              match="counters|257")
    must_fail(dut, "slave register 48 one byte off", full_frames, swap(s, ".equ REGW, 0x06", ".equ REGW, 0x07"), 9600,
              match="read 125")
    must_fail(dut, "modbus_master.pe, 9600", master_broken, oldm, 9600, mt0, match="broken reply")
    must_fail(dut, "modbus_master.pe as it stands, 9600", master_cases, oldm, 9600, constants(19200, "M"), match="parity or stop")
    must_fail(dut, "modbus_master.pe, 256 bytes", master_full, oldm, 19200, constants(19200, "M"), match="256-byte reply")
    bad15 = dict(constants(9600, "M"), MT15H=12 * 1302 >> 8, MT15L=12 * 1302 & 0xFF)
    must_fail(dut, "master t1.5 as 1.05 characters", master_cases, m, 9600, bad15, match="silence 0.98")
    must_fail(dut, "master late character not marked", master_cases,
              swap(m, "ldi r3, 1               ; a character after t1.5", "nop ; a character after t1.5"), 9600,
              match="silence 1.02")
    must_fail(dut, "master time-out in timer units", master_cases, swap(m, "mwait:  tpre 0", "mwait:  nop"), 9600,
              match="no reply|other|report")
    must_fail(dut, "master tpre 0", master_broken, m, 9600, mt0, match="broken reply")


def master_broken(src, baud, consts=None):
    """A reply broken twice: 3 characters, 2 characters of silence, one character, 2 characters
    of silence, one more. It ends t3.5 after the last one: one report (status 3), and the next
    request may not start before."""
    m = IssMaster(src, baud, consts)
    ch, rep = 11 * m.bit, adu([A, 3, 2, 1, 2])
    n0 = len(m.c.got)
    end = m.request("broken reply", [A, 3, 0, 0, 0, 1])
    end = m.reply(rep[:5], end + 1.02 * m.t35, gaps={3: 2 * ch, 4: 2 * ch})
    m.c.run_to(round(end + 1.1 * m.t35 + 2000))
    g = m.c.got[n0:]
    assert [b for _, b in g] == [3, 0], f"broken reply: report {[b for _, b in g]}"
    t = (g[0][0] - end) / ch
    assert 3.47 <= t <= 3.6, f"broken reply: reported {t:.3f} characters after its last character"
    return t
