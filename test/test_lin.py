# LIN 2.2A 로 쓴 독립 버스 모델(master 모델, slave 모델, 프레임 판독기)로 lin.pe 의 master 와 auto-baud slave 를 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/lin.md), COCOTB_TEST_MODULES=test_lin.

The models are written from the LIN Specification Package Revision 2.2A, not from the
firmware:
- 2.3.1 / Figure 2.4: a byte field is a dominant start bit, 8 data bits LSB first and
  a recessive stop bit. 2.3.1.1: the break is at least 13 nominal bits dominant, then a
  delimiter of at least one nominal bit; a slave takes 11 dominant bits as a break.
  2.3.1.2: sync is 0x55. 2.3.1.3: P0 = ID0^ID1^ID2^ID4, P1 = NOT(ID1^ID3^ID4^ID5),
  Table 2.4 lists all 64. 2.3.1.5 / 2.8.3: checksum = inverted 8 bit sum with carry
  over the data (classic) or the PID and the data (enhanced).
- 2.3.2: THeader_Maximum = 1.4 * 34 TBit, TResponse_Maximum = 1.4 * 10 * (N + 1) TBit,
  response space and inter-byte spaces not negative. Tools and tests check these.
- 6.4.2: the bit time is measured between the falling edges of the sync byte (8 bits).
  6.4.3 / Table 6.4: a receiver synchronizes on the falling edge of the start bit and
  samples each bit between 7/16 and 9/16 of it (tEBS, tLBS with tBFS = 1/16); the frame
  reader requires every bit to be stable over that window.
- 6.3: master bit rate within 0.5 % of nominal (FTOL_RES_MASTER), a synchronized slave
  within 2 % of the master (FTOL_SYNC).
- 2.3.1.2: a break that begins inside a data byte should be detected (desired).
- 2.6.2: a wake-up signal is 250 us to 5 ms dominant, valid with the rising edge; a node
  detects a dominant pulse longer than 150 us; 150 to 250 ms of silence between wake-up
  signals, at least 1.5 s after three. 2.6.3: go to sleep is a master request frame
  (0x3C) whose first data byte is 0; bus sleep after 4 to 10 s of inactivity.
- The transceiver model (XcvrBus) is written from the TJA1021 data sheet (NXP, Rev. 9,
  10 February 2023, Tables 7 and 8).
Only the host interface (command and status bytes, data memory addresses of the slave's
frame table and counters, the assembler constants for the pins and the long timeouts) is
taken from the firmware's document. Results are printed as 'LIN ...' lines.
"""
import bisect
import os
import random
import re
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("LIN_FW", os.path.join(HERE, "..", "firmware", "lin.pe"))
LIN = 0
TICK_PS = 40000
TNOM = 1e12 / 19200  # nominal bit time in ps

# Table 2.4: protected identifier of frame identifiers 0 to 63
TABLE_2_4 = [
    0x80, 0xC1, 0x42, 0x03, 0xC4, 0x85, 0x06, 0x47, 0x08, 0x49, 0xCA, 0x8B, 0x4C, 0x0D, 0x8E, 0xCF,
    0x50, 0x11, 0x92, 0xD3, 0x14, 0x55, 0xD6, 0x97, 0xD8, 0x99, 0x1A, 0x5B, 0x9C, 0xDD, 0x5E, 0x1F,
    0x20, 0x61, 0xE2, 0xA3, 0x64, 0x25, 0xA6, 0xE7, 0xA8, 0xE9, 0x6A, 0x2B, 0xEC, 0xAD, 0x2E, 0x6F,
    0xF0, 0xB1, 0x32, 0x73, 0xB4, 0xF5, 0x76, 0x37, 0x78, 0x39, 0xBA, 0xFB, 0x3C, 0x7D, 0xFE, 0xBF,
]

# Host interface of lin.pe (docs/lin.md)
ST_OK, ST_NORESP, ST_SHORT, ST_FRAMING, ST_CHECKSUM, ST_BIT, ST_WAKE = range(7)
STH, SHDR, SOK, SERR, SNUM, TAB, ESZ = 0x0A, 0x0E, 0x0F, 0x10, 0x13, 0xA0, 10
SSLP = 0x14  # then SWK, SWS: bus sleep flag, wake-up signals received, sent
WAKEIN = 0x08  # ui[3]: local reason for the slave to wake the bus
XCVR_DEFINES = {"RXD": 1}  # TXD on P0, RXD on P1
TXD_PIN, RXD_PIN, BUS_PIN = 0, 1, 2
US = 1e6  # ps
TICKS_PER_PERIOD = 65538  # one period of the firmware's long waits, docs/lin.md


# ---------------------------------------------------------------- spec model
def pid_of(fid):
    """2.3.1.3, equations (1) and (2)."""
    b = [(fid >> k) & 1 for k in range(6)]
    p0 = b[0] ^ b[1] ^ b[2] ^ b[4]
    p1 = 1 ^ b[1] ^ b[3] ^ b[4] ^ b[5]
    return fid | p0 << 6 | p1 << 7


def checksum(data, pid=None):
    """2.3.1.5: inverted eight bit sum with carry; enhanced (pid given) includes the PID."""
    s = 0
    for v in ([pid] if pid is not None else []) + list(data):
        s += v
        if s >= 256:
            s -= 255
    return s ^ 0xFF


def byte_segments(v, bit, stop=1):
    """Byte field (Figure 2.4) as (level, duration) segments."""
    return [(0, bit)] + [((v >> i) & 1, bit) for i in range(8)] + [(stop, bit)]


def now():
    return get_sim_time("ps")


async def wait_until(t):
    dt = round(t - now())
    if dt > 0:
        await Timer(dt, unit="ps")


class LinBus:
    """P0 as a wired-AND: the chip pulls it low with uio_oe, a model pulls it low with
    ext_oe (ext_out stays 0), otherwise the pull-up holds it recessive. Every edge is
    recorded for the frame reader."""
    fall_timing = False  # read_byte: sender bit time from any edge

    def __init__(self, b, pin=LIN):
        self.b = b
        self.pin = pin
        self.line = b.line(pin)
        self.times = [now()]
        self.levels = [int(self.line.value)]
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.times.append(now())
            self.levels.append(int(self.line.value))

    def set(self, level):
        self.b.drive(self.pin, 0 if level == 0 else None)

    def level_at(self, t):
        i = bisect.bisect_right(self.times, t) - 1
        return self.levels[i] if i >= 0 else 1

    def edges_in(self, t0, t1):
        i = bisect.bisect_right(self.times, t0)
        j = bisect.bisect_left(self.times, t1)
        return self.times[i:j]

    def falls(self, t0, t1):
        return [t for t, lv in zip(self.times, self.levels) if lv == 0 and t0 <= t < t1]

    def next_edge(self, t):
        i = bisect.bisect_right(self.times, t)
        return self.times[i] if i < len(self.times) else None

    async def drive(self, segments):
        """Drive (level, duration ps) segments back to back, timed absolutely."""
        t = now()
        for lv, d in segments:
            self.set(lv)
            t += d
            await wait_until(t)
        self.set(1)


# ---------------------------------------------------------------- transceiver model
# TJA1021, NXP product data sheet Rev. 9, 10 February 2023.
# Table 8 (dynamic): tf, tr at most 22.5 us; ttx_pd at most 6 us, ttx_sym -2.5 to +2.5 us;
# trx_pd at most 6 us, trx_sym -2 to +2 us; at 20 kbit/s (tbit 50 us) duty cycle
# delta1 >= 0.396 (thresholds Vth(rec)(max) 0.744, Vth(dom)(max) 0.581 VBAT) and delta2 <=
# 0.581 (Vth(rec)(min) 0.422, Vth(dom)(min) 0.284 VBAT). Table 7 (static): receiver
# dominant at most 0.4 VBAT, recessive at least 0.6 VBAT, center 0.475 to 0.525 VBAT,
# hysteresis at most 0.175 VBAT. Section 6.2: RXD is open drain; TXD has a weak pull-down
# (RPD(TXD) 140 kOhm or more, Table 7), so an open-drain TXD needs a pull-up (section 7.8
# mentions one); the bench's pull-up on P0 and P1 plays both resistors.
# Model: the bus voltage moves linearly over the full swing in 'slope' (10 % to 90 % in
# 0.8 slope = 22.5 us: the slowest edge allowed, taking tf and tr as 10 % to 90 %),
# starting ttx after the TXD edge; the transceiver's receiver switches at 0.5 VBAT -/+
# half the largest hysteresis and drives RXD trx later. duty_cycles() checks the result
# against delta1 and delta2.
XCVR_SLOW = {"ttx_f": 5 * US, "ttx_r": 6 * US, "slope": 22.5 / 0.8 * US,
             "th_dom": 0.5 - 0.0875, "th_rec": 0.5 + 0.0875, "trx_f": 6 * US, "trx_r": 4 * US}


def duty_cycles(p, tbit=50 * US):
    """delta1 and delta2 of Table 8 for the model: TXD a square wave of period 2 tbit,
    recessive bus time between the rising and the falling threshold crossings."""
    def cross(t_txd, falling, th):
        return t_txd + (p["ttx_f"] + (1 - th) * p["slope"] if falling else p["ttx_r"] + th * p["slope"])
    rec_min = cross(tbit, True, 0.581) - cross(0, False, 0.744)
    rec_max = cross(tbit, True, 0.284) - cross(0, False, 0.422)
    return rec_min / (2 * tbit), rec_max / (2 * tbit)


class XcvrBus(LinBus):
    """The chip's TXD (P0) and RXD (P1) pins through a transceiver model (XCVR_SLOW) to a
    LIN bus. The bus voltage v (fraction of VBAT) falls while any node drives it dominant
    and rises otherwise, one full swing in p['slope']. P2 shows the bus read at 0.5 VBAT
    without delay: the model nodes drive and read the bus there, and the frame reader
    records it. The chip sees the bus only through the receiver, on RXD."""
    fall_timing = True  # rising edges come later than falling ones through a transceiver

    def __init__(self, b, p=XCVR_SLOW):
        self.p = p
        self.v, self.t0, self.down = 1.0, now(), False
        self.drv = {"chip": 1, "model": 1}
        self.gen = 0
        self.p2 = self.rx = 1
        self.last_tx = self.last_rx = 0
        super().__init__(b, BUS_PIN)
        cocotb.start_soon(self._txd())

    def _v(self, t):
        dv = (t - self.t0) / self.p["slope"]
        return max(0.0, self.v - dv) if self.down else min(1.0, self.v + dv)

    def set(self, level):
        self._drive("model", level)

    def _drive(self, who, level):
        t = now()
        self.v, self.t0 = self._v(t), t
        self.drv[who] = level
        self.down = min(self.drv.values()) == 0
        self.gen += 1
        lv = 0 if self.down else 1
        for th, act in ((0.5, self._p2), (self.p["th_dom"] if self.down else self.p["th_rec"], self._rx)):
            reached = self.v <= th if self.down else self.v >= th
            if reached:
                act(lv)
            else:
                cocotb.start_soon(self._at(t + abs(self.v - th) * self.p["slope"], self.gen, act, lv))

    async def _at(self, t, gen, act, lv):
        await wait_until(t)
        if gen is None or gen == self.gen:
            act(lv)

    def _p2(self, lv):
        if lv != self.p2:
            self.p2 = lv
            self.b.drive(BUS_PIN, 0 if lv == 0 else None)

    def _rx(self, lv):
        """Receiver output changed: RXD follows trx later, in order."""
        if lv != self.rx:
            self.rx = lv
            t = max(now() + (self.p["trx_f"] if lv == 0 else self.p["trx_r"]), self.last_rx)
            self.last_rx = t
            cocotb.start_soon(self._at(t, None, lambda v: self.b.drive(RXD_PIN, 0 if v == 0 else None), lv))

    async def _txd(self):
        """TXD edges reach the bus driver ttx later, in order."""
        line = self.b.line(TXD_PIN)
        while True:
            await Edge(line)
            lv = int(line.value)
            t = max(now() + (self.p["ttx_f"] if lv == 0 else self.p["ttx_r"]), self.last_tx)
            self.last_tx = t
            cocotb.start_soon(self._at(t, None, lambda v: self._drive("chip", v), lv))


# ---------------------------------------------------------------- frame reader
def read_byte(bus, s, T):
    """One byte field from the falling edge s of its start bit at bit time T (6.4.3).
    The value is sampled at 8/16 of each bit; any edge between 7/16 and 9/16 of a bit is
    a window error. ttx is the sender's own bit time, from its last edge in the field
    (its last falling edge on a bus behind a transceiver)."""
    lv = [bus.level_at(s + (k + 0.5) * T) for k in range(10)]
    win = sum(1 for k in range(10) if bus.edges_in(s + (k + 7 / 16) * T, s + (k + 9 / 16) * T))
    inner = bus.edges_in(s, s + 9.75 * T)
    if bus.fall_timing:
        inner = [t for t in inner if bus.level_at(t) == 0]
    ttx = None
    if inner:
        k = round((inner[-1] - s) / T)
        ttx = (inner[-1] - s) / k if k else None
    return {"t": s, "v": sum(b << i for i, b in enumerate(lv[1:9])), "start": lv[0] == 0,
            "stop": lv[9] == 1, "win": win, "ttx": ttx}


def read_frames(bus, t0, t1=None):
    """Frames between t0 and t1 as a LIN receiver sees them. A dominant level of at
    least 11 nominal bits is a break, also when it begins inside a byte field (2.3.1.2);
    the bit time of the frame is measured on its sync byte (6.4.2); each later byte field
    starts at the first falling edge after the stop bit sample of the one before."""
    t1 = now() if t1 is None else t1
    falls = bus.falls(t0, t1)
    frames, cur, k = [], None, 0
    while k < len(falls):
        f = falls[k]
        r = bus.next_edge(f)
        r = t1 if r is None else r
        if r - f >= 11 * TNOM:
            cur = {"t": f, "brk": r - f, "delim": None, "T": None, "bytes": []}
            frames.append(cur)
            k += 1
            continue
        if cur is None:
            k += 1
            continue
        if cur["delim"] is None:
            cur["delim"] = f - (cur["t"] + cur["brk"])
        if cur["T"] is None:
            if k + 4 >= len(falls):
                break
            cur["T"] = (falls[k + 4] - f) / 8
        T = cur["T"]
        if f + 10 * T > t1:
            break
        cur["bytes"].append(read_byte(bus, f, T))
        while k < len(falls) and falls[k] <= f + 9.5 * T:
            r = bus.next_edge(falls[k])
            if (t1 if r is None else r) - falls[k] >= 11 * TNOM:
                break  # a break that begins inside this byte field
            k += 1
    return frames


def check_frame(fr, fid, data=None, classic=False, sender_tol=None):
    """Errors of one frame against 2.3: header fields and timing, response, checksum."""
    errs = []
    T, by = fr["T"], fr["bytes"]
    if len(by) < 2:
        return [f"header incomplete: {len(by)} byte fields"]
    for i, b in enumerate(by):
        if not (b["start"] and b["stop"]):
            errs.append(f"byte {i} start/stop {b['start']}/{b['stop']}")
        if b["win"]:
            errs.append(f"byte {i}: {b['win']} edges inside the 7/16..9/16 sample window")
    if by[0]["v"] != 0x55:
        errs.append(f"sync {by[0]['v']:#04x}")
    if by[1]["v"] != pid_of(fid):
        errs.append(f"PID {by[1]['v']:#04x}, want {pid_of(fid):#04x}")
    hdr_end = by[1]["t"] + 10 * T
    if hdr_end - fr["t"] > 1.4 * 34 * TNOM:
        errs.append(f"header {(hdr_end - fr['t']) / TNOM:.2f} bits > THeader_Maximum")
    # A response byte without a usable edge (only its start bit falls, behind a
    # transceiver) takes the bit time of its sender from the other response bytes.
    rt = sorted(b["ttx"] for b in by[2:] if b["ttx"])
    for i in range(2, len(by)):
        # the byte before ends after 10 bits of its sender's own bit time
        end = by[i - 1]["t"] + 10 * (by[i - 1]["ttx"] or (rt[len(rt) // 2] if i > 2 and rt else T))
        if by[i]["t"] < end - TICK_PS:
            errs.append(f"byte {i}: space before it {(by[i]['t'] - end) / T:.4f} bits")
    if data is not None:
        resp = [b["v"] for b in by[2:]]
        want = list(data) + [checksum(data, None if classic else pid_of(fid))]
        if resp != want:
            errs.append(f"response {[hex(v) for v in resp]}, want {[hex(v) for v in want]}")
        elif by[-1]["t"] + 10 * T - hdr_end > 1.4 * 10 * (len(data) + 1) * TNOM:
            errs.append("response longer than TResponse_Maximum")
        if sender_tol is not None:
            for i, b in enumerate(by[2:], 2):
                if b["ttx"] and abs(b["ttx"] / T - 1) > sender_tol:
                    errs.append(f"byte {i}: sender bit time {b['ttx'] / T:.4f} of the master's")
    return errs


CLK_PS = 20000


def exact_bits(bus, by, bit_clocks):
    """Byte fields sent by the chip, judged to the clock against the chip's own bit time
    (the firmware's grid, not a LIN limit): every edge from the falling edge of the start
    bit up to the stop bit is a whole number of bit_clocks after that edge, so the start
    bit and each data bit are exactly bit_clocks long. Returns the errors. Behind the
    transceiver model the edges carry its delays, so nothing is judged there."""
    errs = []
    if bus.fall_timing:
        return errs
    for b in by:
        s = b["t"]
        offs = [round((t - s) / CLK_PS) for t in bus.edges_in(s - 1, s + 9 * bit_clocks * CLK_PS + 1)]
        if any(o % bit_clocks for o in offs):
            errs.append(f"byte {b['v']:#04x}: edges at {offs} clocks, not multiples of {bit_clocks}")
    return errs


def header_timing(fr):
    """Break, delimiter and bit time of a header, in nominal bits."""
    return fr["brk"] / TNOM, fr["delim"] / TNOM, fr["T"] / TNOM


# ---------------------------------------------------------------- master model
def header_segments(bit, pid, brk_bits=13, delim_bits=1):
    return [(0, brk_bits * bit), (1, delim_bits * bit)] + byte_segments(0x55, bit) + byte_segments(pid, bit)


def response_segments(bit, data, cs, space_bits=1, inter_bits=0, cut=None, bad_stop=None):
    seg = [(1, space_bits * bit)] if space_bits else []
    vals = list(data) + [cs]
    if cut is not None:
        vals = vals[:cut]
    for i, v in enumerate(vals):
        if i and inter_bits:
            seg.append((1, inter_bits * bit))
        seg += byte_segments(v, bit, stop=0 if i == bad_stop else 1)
    return seg


# ---------------------------------------------------------------- slave model
class SlaveModel:
    """A LIN slave written from 2.3 that does not synchronize: its own bit time is fixed
    (pct off the nominal rate). A dominant level of 11 of its bits is a break; it reads
    the sync byte and the PID, each bit sampled in its middle from the falling edge of
    the start bit. A PID with wrong parity is ignored. For a frame in 'publish' it sends
    the response after a response space; options make the response wrong on purpose."""

    def __init__(self, bus, pct=0.0, publish=None):
        self.bus = bus
        self.bit = TNOM / (1 + pct / 100)
        self.publish = publish or {}
        self.pids = []
        self.task = cocotb.start_soon(self._run())

    def stop(self):
        self.task.cancel()

    async def _rx(self):
        line = self.bus.line
        if int(line.value):
            await FallingEdge(line)
        t = now()
        lv = []
        for k in range(10):
            await wait_until(t + (k + 0.5) * self.bit)
            lv.append(int(line.value))
        if lv[0] or not lv[9]:
            return None, t
        return sum(b << i for i, b in enumerate(lv[1:9])), t

    async def _run(self):
        line = self.bus.line
        while True:
            if int(line.value):
                await FallingEdge(line)
            t0 = now()
            await RisingEdge(line)
            if now() - t0 < 11 * self.bit:
                continue
            sync, _ = await self._rx()
            if sync != 0x55:
                continue
            pid, tp = await self._rx()
            if pid is None:
                continue
            self.pids.append(pid)
            fid = pid & 0x3F
            if pid != pid_of(fid) or fid not in self.publish:
                continue
            p = dict(self.publish[fid])
            data = p.pop("data")
            classic = p.pop("classic", False)
            cs = p.pop("cs", checksum(data, None if classic else pid))
            await wait_until(tp + 10 * self.bit)
            await self.bus.drive(response_segments(self.bit, data, cs, **p))


# ---------------------------------------------------------------- chip side
def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def fw_equ(name):
    """Default value of an assembler constant of lin.pe."""
    return int(re.search(rf"^\.equ\s+{name},\s*(\w+)", fw_text(), re.M).group(1), 0)


async def start(b, harts, table=(), defines=None):
    """Load lin.pe (assembler constants overridden by defines), write the slave's frame
    table and clear its counters, run harts."""
    words, labels = assemble(fw_text(), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    entries = []
    for fid, publish, classic, data in table:
        entries += [fid | (0x40 if publish else 0) | (0x80 if classic else 0), len(data)]
        entries += list(data) + [0] * (8 - len(data))
    if entries:
        await b.xfer([0x12, TAB] + entries)
    await b.xfer([0x12, SHDR, 0, 0, 0])
    await b.xfer([0x12, SNUM, len(table), 0, 0, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    await ClockCycles(b.dut.clk, 40)
    return len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def counters(b):
    """(headers, ok, errors) of the chip slave."""
    return tuple(await mem(b, SHDR, 3))


async def entry_data(b, k, n):
    return await mem(b, TAB + ESZ * k + 2, n)


async def late_flags(b):
    st = (await b.status())[3]
    return (st >> 3) & 1, (st >> 7) & 1


async def recv_after(b, n, wait_ps, timeout_ms=5):
    """Wait wait_ps, then read n bytes from the core (polling in steps of 20 us)."""
    await wait_until(now() + wait_ps)
    got = []
    deadline = get_sim_time("us") + timeout_ms * 1000
    while len(got) < n:
        assert get_sim_time("us") < deadline, f"timeout, got {got}"
        count = min((await b.status())[3] & 7, n - len(got))
        if count:
            got += (await b.xfer([0x21] + [0] * count))[1:]
        else:
            await Timer(20, unit="us")
    return got


async def new_bench(dut):
    b = Bench(dut)
    await b.start()
    return b, LinBus(b)


async def bus_idle(bus, bits=12):
    """Wait until the bus has had no edge for the given number of nominal bits."""
    while True:
        quiet = now() - bus.times[-1]
        if quiet >= bits * TNOM:
            return
        await wait_until(now() + bits * TNOM - quiet)


def frame_bits(n):
    """Nominal header + response length in bits plus room for spaces."""
    return 34 + 10 * (n + 1)


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_lin_pid_parity(dut):
    """The firmware's PID routine for all 64 frame identifiers against Table 2.4. Also
    checks the model: equations (1), (2) give Table 2.4, the checksum gives 2.8.3."""
    assert [pid_of(i) for i in range(64)] == TABLE_2_4
    assert checksum([0x4A, 0x55, 0x93, 0xE5]) == 0xE6  # 2.8.3, Table 2.5
    text = fw_text()
    m = re.search(r"^pid:.*?^\s+ret\b.*?$", text, re.S | re.M)
    harness = """
        ldi r2, 0
loop:   mov r0, r2
        call pid
        txb r0
        addi r2, 1
        cmpi r2, 64
        jnz loop
        halt
""" + m.group(0) + "\n"
    b = Bench(dut)
    await b.start()
    await b.run_program(text=harness)
    got = await b.recv(64, timeout_ms=5)
    bad = [(i, hex(g), hex(TABLE_2_4[i])) for i, g in enumerate(got) if g != TABLE_2_4[i]]
    dut._log.info(f"LIN pid: 64 identifiers, {len(bad)} differ from Table 2.4 {bad[:4]}")
    assert not bad


SLAVE_TABLE = [
    # fid, publish, classic, data
    (0x10, True, False, [0x4A, 0x55, 0x93, 0xE5]),  # 2.8.3 data, enhanced
    (0x11, False, False, [0xEE] * 4),
    (0x3D, True, True, [0x12, 0x80, 0x81, 0xFE, 0x7F, 0x00, 0xC3, 0x99]),  # slave response frame
    (0x3C, False, True, [0xEE] * 8),  # master request frame
    (0x05, True, True, [0xFF]),  # sum 0xFF: checksum 0x00
    (0x06, False, True, [0xEE]),
]


async def slave_frame(bus, bit, fid, pid=None, resp=None, wait_bits=4, brk_bits=13, delim_bits=1):
    """Master model: header (and a response if given), then wait wait_bits bit times."""
    t0 = now()
    seg = header_segments(bit, pid_of(fid) if pid is None else pid, brk_bits, delim_bits)
    if resp is not None:
        seg += resp
    await bus.drive(seg)
    await wait_until(now() + wait_bits * bit)
    return t0


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_lin_slave(dut):
    """The chip slave (hart 1 alone) against the master model at 19200 bit/s: publish
    and subscribe with both checksum models, wrong checksums, wrong parity, unknown
    identifiers, a break shorter than 11 bits, a response cut short by a new break, and
    a collision while it sends."""
    b, bus = await new_bench(dut)
    await start(b, 2, SLAVE_TABLE)
    bit = TNOM
    rng = random.Random(1902)
    cnt = [0, 0, 0]

    async def expect(name, hdr, ok, err):
        cnt[0] += hdr
        cnt[1] += ok
        cnt[2] += err
        got = await counters(b)
        dut._log.info(f"LIN slave {name}: counters {got}")
        assert got == tuple(cnt), (name, got, cnt)

    async def publish_ok(name, fid, data, classic):
        t0 = await slave_frame(bus, bit, fid, wait_bits=10 * (len(data) + 1) + 4)
        fr, = read_frames(bus, t0)
        errs = check_frame(fr, fid, data, classic, sender_tol=0.02)
        sth, stl = await mem(b, fw_equ("STH"), 2)  # the bit time the slave measured, ticks
        errs += exact_bits(bus, fr["bytes"][2:], 2 * (sth << 8 | stl))
        rs = (fr["bytes"][2]["t"] - fr["bytes"][1]["t"]) / fr["T"] - 10 if len(fr["bytes"]) > 2 else None
        dut._log.info(f"LIN slave {name}: response {[hex(x['v']) for x in fr['bytes'][2:]]}, "
                      f"response space {rs:.3f} bits, errors {errs}")
        assert not errs, errs
        await expect(name, 1, 1, 0)

    async def silent(name, fid, pid=None, **kw):
        t0 = await slave_frame(bus, bit, fid, pid=pid, wait_bits=20, **kw)
        frs = read_frames(bus, t0)
        extra = sum(len(f["bytes"]) - 2 for f in frs)
        dut._log.info(f"LIN slave {name}: {len(frs)} frame(s), {extra} byte fields after the header")
        assert len(frs) == (1 if kw.get("brk_bits", 13) >= 11 else 0) and extra == 0

    async def subscribe(name, k, fid, data, classic, cs=None, ok=True):
        pid = pid_of(fid)
        cs = checksum(data, None if classic else pid) if cs is None else cs
        before = await entry_data(b, k, len(data))
        await slave_frame(bus, bit, fid, resp=response_segments(bit, data, cs), wait_bits=4)
        after = await entry_data(b, k, len(data))
        dut._log.info(f"LIN slave {name}: sent {[hex(x) for x in data]} cs {cs:#04x}, "
                      f"entry {[hex(x) for x in after]}")
        assert after == (list(data) if ok else before), (name, after)
        await expect(name, 1, int(ok), int(not ok))

    await publish_ok("publish 0x10 enhanced", 0x10, SLAVE_TABLE[0][3], False)
    await publish_ok("publish 0x3D classic", 0x3D, SLAVE_TABLE[2][3], True)
    await publish_ok("publish 0x05 sum 0xFF", 0x05, [0xFF], True)
    d = [rng.randrange(128, 256) for _ in range(4)]  # carries in the sum
    await subscribe("subscribe 0x11 enhanced", 1, 0x11, d, False)
    d2 = [rng.randrange(256) for _ in range(4)]
    await subscribe("subscribe 0x11 checksum + 1", 1, 0x11, d2, False,
                    cs=(checksum(d2, pid_of(0x11)) + 1) & 0xFF, ok=False)
    await subscribe("subscribe 0x11 classic checksum", 1, 0x11, d2, False, cs=checksum(d2), ok=False)
    d3 = [rng.randrange(256) for _ in range(8)]
    await subscribe("subscribe 0x3C classic", 3, 0x3C, d3, True)
    await subscribe("subscribe 0x3C enhanced checksum", 3, 0x3C, d2 * 2, True,
                    cs=checksum(d2 * 2, pid_of(0x3C)), ok=False)
    await subscribe("subscribe 0x06 0xFF cs 0xFF", 5, 0x06, [0xFF], True, cs=0xFF, ok=False)
    await subscribe("subscribe 0x06 0xFF cs 0x00", 5, 0x06, [0xFF], True)

    for name, pid in (("PID 0x10 P0 flipped", pid_of(0x10) ^ 0x40), ("PID 0x10 P1 flipped", pid_of(0x10) ^ 0x80),
                      ("PID 0x10 both flipped", pid_of(0x10) ^ 0xC0), ("PID 0x11 P1 flipped", pid_of(0x11) ^ 0x80)):
        await silent(name, 0x10, pid=pid)
        await expect(name, 1, 0, 0)
    await silent("unknown 0x20", 0x20)
    await expect("unknown 0x20", 1, 0, 0)
    await silent("break 10 bits", 0x10, brk_bits=10)
    await expect("break 10 bits", 0, 0, 0)

    # Response cut short by a new header (2.3.1.2, Figure 2.14): the subscriber must take
    # the new break while it waits for a byte field and count an error in response.
    t0 = now()
    seg = header_segments(bit, pid_of(0x11)) + response_segments(bit, [1, 2, 3, 4], 0, cut=2)
    seg += [(1, 3 * bit)] + header_segments(bit, pid_of(0x10))
    await bus.drive(seg)
    await wait_until(now() + 60 * bit)
    frs = read_frames(bus, t0)
    errs = check_frame(frs[-1], 0x10, SLAVE_TABLE[0][3], False, sender_tol=0.02)
    dut._log.info(f"LIN slave break after 2 response bytes: {len(frs)} frames, next answered, errors {errs}")
    assert len(frs) == 2 and not errs, errs
    assert await entry_data(b, 1, 4) == d, "partial response must not change the data"
    await expect("response too short", 2, 1, 1)

    # Collision (2.5.2.2 readback): while the slave sends 0x3D, the model holds the bus
    # dominant for one bit over the end of bit 1 of data 1 (0x12: bit 1 is recessive).
    t0 = now()
    await bus.drive(header_segments(bit, pid_of(0x3D)))
    line = bus.line
    await FallingEdge(line)
    ts = now()  # start bit of data 1
    await wait_until(ts + 2.25 * bit)  # bit 1 of data 1 spans 2 .. 3 bits
    bus.set(0)
    await wait_until(ts + 3.25 * bit)
    bus.set(1)
    await wait_until(now() + 100 * bit)
    fr, = read_frames(bus, t0)
    n_resp = len(fr["bytes"]) - 2
    dut._log.info(f"LIN slave collision in data 1: {n_resp} byte fields after the header")
    assert n_resp == 1, n_resp
    await expect("collision", 1, 0, 1)

    await publish_ok("publish 0x10 after the errors", 0x10, SLAVE_TABLE[0][3], False)
    assert await late_flags(b) == (0, 0)


async def slave_rate_case(dut, b, bus, pct, rng):
    """One header for 0x10 (published by the chip) and one frame for 0x11 (received by
    the chip) from a master model whose bit rate is pct off 19200 bit/s. Returns
    (response ok, data stored, measured ticks, model ticks, response bit time / master's)."""
    bit = TNOM / (1 + pct / 100)
    t0 = await slave_frame(bus, bit, 0x10, wait_bits=56)
    frs = read_frames(bus, t0)
    errs = check_frame(frs[0], 0x10, SLAVE_TABLE[0][3], False, sender_tol=0.02) if frs else ["no frame"]
    resp = [x["ttx"] / frs[0]["T"] for x in frs[0]["bytes"][2:] if x["ttx"]] if frs else []
    hi, lo = await mem(b, STH, 2)
    d = [rng.randrange(256) for _ in range(4)]
    await slave_frame(bus, bit, 0x11, resp=response_segments(bit, d, checksum(d, pid_of(0x11))), wait_bits=4)
    stored = await entry_data(b, 1, 4) == d
    ratio = sum(resp) / len(resp) if resp else 0
    dut._log.info(f"LIN slave master {pct:+g}%: model {bit / TICK_PS:.1f} ticks, measured "
                  f"{(hi << 8) | lo}, response {'ok' if not errs else errs}, bit time ratio "
                  f"{ratio:.4f}, 0x11 stored {stored}")
    return not errs, stored, (hi << 8) | lo, bit / TICK_PS, ratio


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_lin_slave_autobaud(dut):
    """The chip slave follows a master whose bit rate is off by -15 % to +15 %: it
    measures the bit time on each sync byte (6.4.2), answers at that rate (within 2 % of
    the master, FTOL_SYNC) and receives at it."""
    b, bus = await new_bench(dut)
    await start(b, 2, SLAVE_TABLE)
    rng = random.Random(1904)
    for pct in (-15, -10, -2, 0, 2, 10, 15):
        ok, stored, meas, model, ratio = await slave_rate_case(dut, b, bus, pct, rng)
        assert ok and stored, pct
        assert abs(meas - model) <= 1, (pct, meas, model)
        assert abs(ratio - 1) < 0.02, (pct, ratio)
    assert await late_flags(b) == (0, 0)


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_lin_slave_autobaud_limits(dut):
    """Where the auto-baud stops. Fast side: the master's 13-bit break must still reach
    the 11 nominal bit threshold (13 / 11 = +18.2 %). Slow side: a sync byte longer than
    13311 ticks (8 bits) is not taken as one (-21.7 %)."""
    b, bus = await new_bench(dut)
    await start(b, 2, SLAVE_TABLE)
    rng = random.Random(1905)
    res = {}
    for pct in (16, 18, 19, 20, -18, -21, -22, -25):
        ok, stored, *_ = await slave_rate_case(dut, b, bus, pct, rng)
        res[pct] = ok and stored
    dut._log.info(f"LIN slave auto-baud limits: {res}")
    assert res == {16: True, 18: True, 19: False, 20: False, -18: True, -21: True, -22: False, -25: False}, res


async def master_cmd(b, fid, n, data=None, classic=False):
    c = fid | (0x40 if data is not None else 0) | (0x80 if classic else 0)
    await b.send([c, n] + (list(data) if data is not None else []))


async def master_frame(dut, b, bus, name, fid, n, data=None, classic=False, want=ST_OK,
                       want_data=None, check=True, sender_tol=None, extra_bits=0):
    """Send one command to the chip master, read its answer and the frame on the bus."""
    t0 = now()
    await master_cmd(b, fid, n, data, classic)
    wait = (frame_bits(n) + 4 + extra_bits) * TNOM
    if want in (ST_NORESP, ST_SHORT):
        wait = 34 * TNOM + 65535 * TICK_PS
    st = await recv_after(b, 1, wait)
    got = await recv_after(b, n, 0) if st == [ST_OK] and data is None else []
    await bus_idle(bus)
    frs = read_frames(bus, t0)
    errs, timing = [], ""
    if check:
        if len(frs) != 1:
            errs = [f"{len(frs)} frames"]
        else:
            fr = frs[0]
            resp = data if data is not None else want_data
            errs = check_frame(fr, fid, resp, classic, sender_tol)
            brk, delim, tb = header_timing(fr)
            by = fr["bytes"]
            errs += exact_bits(bus, by if data is not None else by[:2], 2 * fw_equ("BIT"))
            hdr = (by[1]["t"] + 10 * fr["T"] - fr["t"]) / TNOM
            timing = f"break {brk:.4f} delimiter {delim:.4f} bit {tb:.5f} header {hdr:.3f} nominal bits"
            if len(by) > 2:
                rs = (by[2]["t"] - by[1]["t"] - 10 * (by[1]["ttx"] or fr["T"])) / TNOM
                timing += f", response space {rs:.4f}"
            if brk < 13 or delim < 1 or abs(tb - 1) >= 0.005:
                errs.append(timing)
    dut._log.info(f"LIN master {name}: status {st} data {[hex(x) for x in got]} {timing} errors {errs}")
    assert st == [want], (name, st)
    if want_data is not None and want == ST_OK:
        assert got == list(want_data), (name, got)
    assert not errs, (name, errs)
    return frs


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_lin_master(dut):
    """The chip master (hart 0 alone) against the slave model: header timing (break 13
    bits or more, delimiter 1 bit or more, bit rate within 0.5 %, header within
    THeader_Maximum), both checksum models in both directions, a slave 2 % fast or slow,
    long response and inter-byte spaces, and every status code."""
    b, bus = await new_bench(dut)
    await start(b, 1)
    rng = random.Random(1906)
    d10 = [0x4A, 0x55, 0x93, 0xE5]
    d3d = [rng.randrange(256) for _ in range(8)]
    pub = {0x10: {"data": d10}, 0x3D: {"data": d3d, "classic": True, "space_bits": 8, "inter_bits": 3},
           0x05: {"data": [0xFF], "classic": True}}
    for pct in (0, 2, -2):
        sm = SlaveModel(bus, pct, pub)
        await master_frame(dut, b, bus, f"receive 0x10, slave {pct:+d}%", 0x10, 4, want_data=d10)
        sm.stop()
    sm = SlaveModel(bus, 0, pub)
    await master_frame(dut, b, bus, "receive 0x3D classic, spaces 8 + 3 bits", 0x3D, 8, classic=True,
                       want_data=d3d, extra_bits=40)
    await master_frame(dut, b, bus, "receive 0x05 sum 0xFF", 0x05, 1, classic=True, want_data=[0xFF])
    d = [rng.randrange(128, 256) for _ in range(4)]
    await master_frame(dut, b, bus, "publish 0x11 enhanced", 0x11, 4, data=d)
    d = [rng.randrange(256) for _ in range(8)]
    await master_frame(dut, b, bus, "publish 0x3C classic", 0x3C, 8, data=d, classic=True)
    await master_frame(dut, b, bus, "publish 0x2A 1 byte", 0x2A, 1, data=[0x00])
    await master_frame(dut, b, bus, "no response 0x20", 0x20, 2, want=ST_NORESP)
    sm.publish = {0x10: {"data": d10, "cut": 2}}
    await master_frame(dut, b, bus, "response cut after 2 bytes", 0x10, 4, want=ST_SHORT, check=False)
    sm.publish = {0x10: {"data": d10, "bad_stop": 1}}
    await master_frame(dut, b, bus, "stop bit of data 2 dominant", 0x10, 4, want=ST_FRAMING, check=False)
    sm.publish = {0x10: {"data": d10, "cs": checksum(d10, pid_of(0x10)) ^ 0x01}}
    await master_frame(dut, b, bus, "checksum off by one bit", 0x10, 4, want=ST_CHECKSUM, check=False)
    sm.publish = {0x10: {"data": d10, "cs": checksum(d10)}}
    await master_frame(dut, b, bus, "classic checksum on an enhanced frame", 0x10, 4, want=ST_CHECKSUM,
                       check=False)
    sm.publish = {0x05: {"data": [0xFF], "classic": True, "cs": 0xFF}}
    await master_frame(dut, b, bus, "sum 0xFF with checksum 0xFF", 0x05, 1, classic=True,
                       want=ST_CHECKSUM, check=False)
    sm.stop()

    # n = 0 and n = 9 are ignored: no header.
    t0 = now()
    await b.send([0x10, 0])
    await b.send([0x10, 9])
    await wait_until(now() + 40 * TNOM)
    assert not bus.falls(t0, now()), "ignored commands must not touch the bus"

    # Bit error (readback, 2.5.2.2): the model holds the bus dominant for one bit over the
    # end of bit 0 of data 1 (0x55: recessive) while the master publishes.
    t0 = now()
    await master_cmd(b, 0x11, 4, [0x55, 0x33, 0x0F, 0xF0])
    line = bus.line
    await FallingEdge(line)  # break
    await RisingEdge(line)
    await FallingEdge(line)  # sync
    ts = now()
    await wait_until(ts + 9.5 * TNOM)
    await FallingEdge(line)  # PID
    tp = now()
    await wait_until(tp + 9.5 * TNOM)
    await FallingEdge(line)  # data 1
    tr = now()
    await wait_until(tr + 1.25 * TNOM)
    bus.set(0)
    await wait_until(tr + 2.25 * TNOM)
    bus.set(1)
    st = await recv_after(b, 1, 20 * TNOM)
    await wait_until(now() + 20 * TNOM)
    fr, = read_frames(bus, t0)
    dut._log.info(f"LIN master collision in data 1: status {st}, {len(fr['bytes']) - 2} byte fields "
                  "after the header")
    assert st == [ST_BIT] and len(fr["bytes"]) == 3
    assert await late_flags(b) == (0, 0)


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_lin_loopback(dut):
    """Both harts on the one wire P0: the chip master talks to the chip slave and to a
    slave model on the same bus. Every frame is read back from the bus and checked."""
    b, bus = await new_bench(dut)
    await start(b, 3, SLAVE_TABLE)
    rng = random.Random(1907)
    d22 = [0x5A, 0xA5]
    sm = SlaveModel(bus, 1, {0x22: {"data": d22}})
    tol = 0.02
    await master_frame(dut, b, bus, "loopback receive 0x10", 0x10, 4, want_data=SLAVE_TABLE[0][3],
                       sender_tol=tol)
    d11 = [rng.randrange(128, 256) for _ in range(4)]
    await master_frame(dut, b, bus, "loopback publish 0x11", 0x11, 4, data=d11)
    assert await entry_data(b, 1, 4) == d11
    await master_frame(dut, b, bus, "loopback receive 0x3D classic", 0x3D, 8, classic=True,
                       want_data=SLAVE_TABLE[2][3], sender_tol=tol)
    d3c = [rng.randrange(256) for _ in range(8)]
    await master_frame(dut, b, bus, "loopback publish 0x3C classic", 0x3C, 8, data=d3c, classic=True)
    assert await entry_data(b, 3, 8) == d3c
    await master_frame(dut, b, bus, "loopback receive 0x05", 0x05, 1, classic=True, want_data=[0xFF],
                       sender_tol=tol)
    await master_frame(dut, b, bus, "receive 0x22 from the model", 0x22, 2, want_data=d22)
    await master_frame(dut, b, bus, "no response 0x20", 0x20, 1, want=ST_NORESP)
    # The master sends 0x11 with the classic checksum; the chip slave expects enhanced.
    bad = [1, 2, 3, 4]
    await master_frame(dut, b, bus, "loopback publish 0x11 classic", 0x11, 4, data=bad, classic=True)
    assert await entry_data(b, 1, 4) == d11
    sm.stop()
    cnt = await counters(b)
    dut._log.info(f"LIN loopback slave counters (headers, ok, errors) {cnt}")
    assert cnt == (8, 5, 1), cnt
    assert await late_flags(b) == (0, 0)


# ---------------------------------------------------------------- transceiver (TXD/RXD)
async def xcvr_bench(dut):
    b = Bench(dut)
    await b.start()
    return b, XcvrBus(b)


def loop_delays(txd, rxd, t0):
    """TXD to RXD delay of the first falling and the first rising edge after t0."""
    out = []
    for lv in (0, 1):
        tt = next(t for t, v in zip(txd.times, txd.levels) if t >= t0 and v == lv)
        tr = next(t for t, v in zip(rxd.times, rxd.levels) if t >= tt and v == lv)
        out.append((tr - tt) / US)
    return out


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_lin_xcvr_master(dut):
    """The chip master assembled for a transceiver (TXD on P0, RXD on P1) through the
    TJA1021 model to the slave model: header timing on the bus, both directions, no
    response, a checksum error, and a collision found by reading back RXD."""
    d1, d2 = duty_cycles(XCVR_SLOW)
    dut._log.info(f"LIN xcvr model: delta1 {d1:.4f} (at least 0.396), delta2 {d2:.4f} (at most 0.581)")
    assert d1 >= 0.396 and d2 <= 0.581
    b, bus = await xcvr_bench(dut)
    txd, rxd = LinBus(b, TXD_PIN), LinBus(b, RXD_PIN)  # recorders only
    await start(b, 1, defines=XCVR_DEFINES)
    rng = random.Random(1911)
    d10 = [0x4A, 0x55, 0x93, 0xE5]
    d3d = [rng.randrange(256) for _ in range(8)]
    sm = SlaveModel(bus, 0, {0x10: {"data": d10},
                             0x3D: {"data": d3d, "classic": True, "space_bits": 8, "inter_bits": 3}})
    t0 = now()
    await master_frame(dut, b, bus, "xcvr receive 0x10", 0x10, 4, want_data=d10)
    fall, rise = loop_delays(txd, rxd, t0)
    dut._log.info(f"LIN xcvr TXD to RXD: falling {fall:.2f} us, rising {rise:.2f} us")
    await master_frame(dut, b, bus, "xcvr receive 0x3D classic, spaces 8 + 3 bits", 0x3D, 8, classic=True,
                       want_data=d3d, extra_bits=40)
    d = [rng.randrange(128, 256) for _ in range(4)]
    await master_frame(dut, b, bus, "xcvr publish 0x11 enhanced", 0x11, 4, data=d)
    d = [rng.randrange(256) for _ in range(8)]
    await master_frame(dut, b, bus, "xcvr publish 0x3C classic", 0x3C, 8, data=d, classic=True)
    await master_frame(dut, b, bus, "xcvr no response 0x20", 0x20, 2, want=ST_NORESP)
    sm.publish = {0x10: {"data": d10, "cs": checksum(d10, pid_of(0x10)) ^ 0x01}}
    await master_frame(dut, b, bus, "xcvr checksum off by one bit", 0x10, 4, want=ST_CHECKSUM, check=False)
    sm.stop()

    # Bit error (2.5.2.2) seen on RXD: the model holds the bus dominant over all of bit 0
    # of data 1 (0x55: recessive) as the bus shows it, while the master publishes.
    t0 = now()
    await master_cmd(b, 0x11, 4, [0x55, 0x33, 0x0F, 0xF0])
    line = bus.line
    await FallingEdge(line)  # break
    await RisingEdge(line)
    await FallingEdge(line)  # sync
    await wait_until(now() + 9.5 * TNOM)
    await FallingEdge(line)  # PID
    await wait_until(now() + 9.5 * TNOM)
    await FallingEdge(line)  # data 1
    tr = now()
    await wait_until(tr + 1.0 * TNOM)
    bus.set(0)
    await wait_until(tr + 2.0 * TNOM)
    bus.set(1)
    st = await recv_after(b, 1, 20 * TNOM)
    await wait_until(now() + 20 * TNOM)
    fr, = read_frames(bus, t0)
    dut._log.info(f"LIN xcvr master collision in data 1: status {st}, {len(fr['bytes']) - 2} byte fields "
                  "after the header")
    assert st == [ST_BIT] and len(fr["bytes"]) == 3
    assert await late_flags(b) == (0, 0)


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_lin_xcvr_slave(dut):
    """The chip slave assembled for a transceiver (TXD on P0, RXD on P1) through the
    TJA1021 model to the master model: publish and subscribe, a wrong checksum, auto-baud
    at -10 % and +10 %, and a collision found by reading back RXD."""
    b, bus = await xcvr_bench(dut)
    txd, rxd = LinBus(b, TXD_PIN), LinBus(b, RXD_PIN)
    await start(b, 2, SLAVE_TABLE, defines=XCVR_DEFINES)
    bit = TNOM
    rng = random.Random(1912)
    cnt = [0, 0, 0]

    async def expect(name, hdr, ok, err):
        cnt[0] += hdr
        cnt[1] += ok
        cnt[2] += err
        got = await counters(b)
        dut._log.info(f"LIN xcvr slave {name}: counters {got}")
        assert got == tuple(cnt), (name, got, cnt)

    for fid, k, classic in ((0x10, 0, False), (0x3D, 2, True)):
        data = SLAVE_TABLE[k][3]
        t0 = await slave_frame(bus, bit, fid, wait_bits=10 * (len(data) + 1) + 4)
        fr = read_frames(bus, t0)[-1]
        errs = check_frame(fr, fid, data, classic, sender_tol=0.02)
        rs = (fr["bytes"][2]["t"] - fr["bytes"][1]["t"]) / fr["T"] - 10 if len(fr["bytes"]) > 2 else 0
        dut._log.info(f"LIN xcvr slave publish {fid:#04x}: response {[hex(x['v']) for x in fr['bytes'][2:]]}, "
                      f"response space {rs:.3f} bits, errors {errs}")
        assert not errs, errs
        await expect(f"publish {fid:#04x}", 1, 1, 0)
        if fid == 0x10:
            fall, rise = loop_delays(txd, rxd, fr["bytes"][2]["t"] - 30 * US)
            dut._log.info(f"LIN xcvr TXD to RXD: falling {fall:.2f} us, rising {rise:.2f} us")
    d = [rng.randrange(128, 256) for _ in range(4)]
    await slave_frame(bus, bit, 0x11, resp=response_segments(bit, d, checksum(d, pid_of(0x11))))
    assert await entry_data(b, 1, 4) == d
    await expect("subscribe 0x11", 1, 1, 0)
    d2 = [rng.randrange(256) for _ in range(4)]
    await slave_frame(bus, bit, 0x11, resp=response_segments(bit, d2, (checksum(d2, pid_of(0x11)) + 1) & 0xFF))
    assert await entry_data(b, 1, 4) == d
    await expect("subscribe 0x11 checksum + 1", 1, 0, 1)
    for pct in (-10, 10):
        ok, stored, meas, model, ratio = await slave_rate_case(dut, b, bus, pct, rng)
        assert ok and stored and abs(meas - model) <= 1 and abs(ratio - 1) < 0.02, pct
        await expect(f"master {pct:+d} %", 2, 2, 0)

    # Collision seen on RXD: while the slave sends 0x3D, the model holds the bus dominant
    # over all of bit 1 of data 1 (0x12: recessive) as the bus shows it.
    t0 = now()
    await bus.drive(header_segments(bit, pid_of(0x3D)))
    line = bus.line
    await FallingEdge(line)
    ts = now()
    await wait_until(ts + 2.0 * bit)
    bus.set(0)
    await wait_until(ts + 3.0 * bit)
    bus.set(1)
    await wait_until(now() + 100 * bit)
    fr, = read_frames(bus, t0)
    n_resp = len(fr["bytes"]) - 2
    dut._log.info(f"LIN xcvr slave collision in data 1: {n_resp} byte fields after the header")
    assert n_resp == 1, n_resp
    await expect("collision", 1, 0, 1)
    assert await late_flags(b) == (0, 0)


# ---------------------------------------------------------------- break inside a byte
@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_lin_slave_break_in_byte(dut):
    """2.3.1.2 (desired, not required): a break that begins inside a data byte the chip
    slave is receiving ends that response and starts a frame the slave answers; a
    dominant level of 10 bits that begins the same way is not a break."""
    b, bus = await new_bench(dut)
    await start(b, 2, SLAVE_TABLE)
    bit = TNOM
    d10 = SLAVE_TABLE[0][3]
    old = await entry_data(b, 1, 4)
    cnt = [0, 0, 0]
    cases = [
        # name, response of 0x11, byte k, dominant from bit position p (p = 1 + data bits
        # sent, 9 = the stop bit), dominant bits, a break
        ("0xFF dominant after data bit 0", [0x5A, 0xFF, 0x00, 0x00], 1, 2, 13, True),
        ("0xFF dominant after data bit 6", [0x5A, 0xFF, 0x00, 0x00], 1, 8, 13, True),
        ("0x80 dominant from its stop bit", [0x80, 0x11, 0x22, 0x33], 0, 9, 13, True),
        ("0xA5 dominant after data bit 5", [0x01, 0x02, 0xA5, 0x00], 2, 7, 13, True),
        ("0xFF 12 bits after data bit 3", [0x5A, 0xFF, 0x00, 0x00], 1, 5, 12, True),
        ("0xFF 10 bits after data bit 3", [0x5A, 0xFF, 0x00, 0x00], 1, 5, 10, False),
    ]
    for name, data, k, p, dom, brk in cases:
        t0 = now()
        seg = header_segments(bit, pid_of(0x11)) + [(1, bit)]
        for v in data[:k]:
            seg += byte_segments(v, bit)
        seg += byte_segments(data[k], bit)[:p] + [(0, dom * bit), (1, bit)]
        seg += byte_segments(0x55, bit) + byte_segments(pid_of(0x10), bit)
        await bus.drive(seg)
        t_pid = now()
        await wait_until(now() + (10 * (len(d10) + 1) + 4) * bit)
        frs = read_frames(bus, t0)
        if brk:
            errs = check_frame(frs[-1], 0x10, d10, False, sender_tol=0.02) if len(frs) == 2 else [f"{len(frs)} frames"]
            hdr, ok, err = 2, 1, int(k > 0)
        else:
            errs = [f"answered: {len(bus.falls(t_pid, now()))} falling edges"] if bus.falls(t_pid, now()) else []
            await wait_until(now() + 20 * bit)
            t1 = await slave_frame(bus, bit, 0x10, wait_bits=10 * (len(d10) + 1) + 4)
            errs += check_frame(read_frames(bus, t1)[-1], 0x10, d10, False, sender_tol=0.02)
            hdr, ok, err = 2, 1, 1
        cnt = [cnt[0] + hdr, cnt[1] + ok, cnt[2] + err]
        got = await counters(b)
        kept = await entry_data(b, 1, 4) == old
        dut._log.info(f"LIN break in byte, {name}: {'break' if brk else 'no break'} expected, "
                      f"{len(frs)} frame(s), errors {errs}, counters {got}, 0x11 data kept {kept}")
        assert not errs and kept and got == tuple(cnt), (name, errs, got, cnt)
    assert await late_flags(b) == (0, 0)


# ---------------------------------------------------------------- sleep and wake up
SLEEP_DEFINES = {"IDLH": 1, "IDLL": 4, "W2H": 1, "W2L": 2, "W3H": 1, "W3L": 3}
SLEEP_TABLE = [(0x10, True, False, [0x4A, 0x55, 0x93, 0xE5]), (0x11, False, False, [0xEE] * 4)]
GO_TO_SLEEP = [0x00] + [0xFF] * 7  # 2.6.3, Table 2.1


async def sleep_state(b):
    """(bus sleep flag, wake-up signals received, wake-up signals sent) of the chip slave."""
    return tuple(await mem(b, SSLP, 3))


def set_wakein(b, on):
    b.ui = (b.ui | WAKEIN) if on else (b.ui & ~WAKEIN)
    b.dut.ui_in.value = b.ui


async def next_pulse(bus, timeout_ps):
    """(start, end) of the next dominant pulse on the bus, None when none starts within
    timeout_ps."""
    line = bus.line
    if not int(line.value):
        await RisingEdge(line)
    tm = Timer(round(timeout_ps), unit="ps")
    if await First(FallingEdge(line), tm) is tm:
        return None
    s = now()
    await RisingEdge(line)
    return s, now()


def periods_ps(h, l):
    return h * l * TICKS_PER_PERIOD * TICK_PS


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_lin_slave_sleep(dut):
    """2.6.3 and 2.6.2, the chip slave alone, its long waits shortened by assembler
    constants: go to sleep (0x3C, not in its table), no wake-up on a 100 us dominant
    pulse, wake-up on a 300 us one, master request frames that are not go to sleep, the
    bus idle timeout, and a header in bus sleep: its break wakes the slave, its frame is
    lost, the next one is answered."""
    b, bus = await new_bench(dut)
    await start(b, 2, SLEEP_TABLE, defines=SLEEP_DEFINES)
    bit = TNOM
    d10 = SLEEP_TABLE[0][3]
    cnt = [0, 0, 0]

    async def check(name, hdr, ok, err, state):
        cnt[0] += hdr
        cnt[1] += ok
        cnt[2] += err
        got, st = await counters(b), await sleep_state(b)
        dut._log.info(f"LIN sleep {name}: counters {got}, (sleep, woken, sent) {st}")
        assert got == tuple(cnt) and st == state, (name, got, cnt, st, state)

    async def header_0x10(name, answer):
        t0 = await slave_frame(bus, bit, 0x10, wait_bits=10 * (len(d10) + 1) + 4)
        fr = read_frames(bus, t0)[-1]
        errs = check_frame(fr, 0x10, d10 if answer else None)
        extra = len(fr["bytes"]) - 2
        dut._log.info(f"LIN sleep {name}: {extra} byte fields after the header, errors {errs}")
        assert not errs and extra == (5 if answer else 0), (name, errs, extra)

    def mreq(data, cs=None):
        return response_segments(bit, data, checksum(data) if cs is None else cs)

    await header_0x10("0x10 operational", True)
    await check("0x10 operational", 1, 1, 0, (0, 0, 0))
    await slave_frame(bus, bit, 0x3C, resp=mreq(GO_TO_SLEEP))
    await check("go to sleep", 1, 1, 0, (1, 0, 0))
    await bus.drive([(0, 100 * US)])
    await wait_until(now() + 1000 * US)
    await check("100 us dominant", 0, 0, 0, (1, 0, 0))
    await bus.drive([(0, 300 * US)])
    t_end = now()
    while (await sleep_state(b))[0]:
        assert now() - t_end < 100000 * US, "not awake 100 ms after the wake-up signal"
    dut._log.info(f"LIN sleep awake by {(now() - t_end) / US:.1f} us after the end of the wake-up signal")
    await check("300 us wake-up signal", 0, 0, 0, (0, 1, 0))
    await header_0x10("0x10 after the wake-up", True)
    await check("0x10 after the wake-up", 1, 1, 0, (0, 1, 0))
    await slave_frame(bus, bit, 0x3C, resp=mreq(GO_TO_SLEEP, (checksum(GO_TO_SLEEP) + 1) & 0xFF))
    await check("go to sleep, checksum + 1", 1, 0, 1, (0, 1, 0))
    t0 = await slave_frame(bus, bit, 0x3C, resp=mreq([0x01] + [0xFF] * 7))
    await check("master request, data 1 = 0x01", 1, 1, 0, (0, 1, 0))

    # Bus idle timeout: IDLH x IDLL periods from the stop bit sample of the last byte,
    # where the slave starts to wait for a break.
    fr = read_frames(bus, t0)[-1]
    te = fr["bytes"][-1]["t"] + 9.5 * fr["T"]
    while not (await sleep_state(b))[0]:
        assert now() - te < 30000 * US, "no bus sleep after 30 ms"
        await Timer(50, unit="us")
    dt = now() - te
    n = SLEEP_DEFINES["IDLH"] * SLEEP_DEFINES["IDLL"]
    want = periods_ps(1, n)
    default = periods_ps(fw_equ("IDLH"), fw_equ("IDLL")) / 1e12
    dut._log.info(f"LIN sleep bus idle: asleep {dt / 1e9:.4f} ms after the last stop bit sample, {n} "
                  f"periods are {want / 1e9:.4f} ms; the default {fw_equ('IDLH')} x {fw_equ('IDLL')} "
                  f"periods are {default:.4f} s (2.6.3: 4 to 10 s)")
    assert want <= dt <= want + 150 * US and 4 <= default <= 10
    await check("bus idle timeout", 0, 0, 0, (1, 1, 0))

    await header_0x10("header in bus sleep", False)
    await check("header in bus sleep", 0, 0, 0, (0, 2, 0))
    await header_0x10("next header", True)
    await check("next header", 1, 1, 0, (0, 2, 0))
    assert await late_flags(b) == (0, 0)


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_lin_slave_wakeup(dut):
    """2.6.2, the chip slave alone, long waits shortened: with ui[3] high in bus sleep it
    sends wake-up signals of 250 us to 5 ms, three with a silence between them, then a
    longer silence before the next block; a header ends the requests and is answered; a
    break that overlaps its wake-up signal is taken as the break of a header."""
    b, bus = await new_bench(dut)
    await start(b, 2, SLEEP_TABLE, defines=SLEEP_DEFINES)
    bit = TNOM
    d10 = SLEEP_TABLE[0][3]
    gts = response_segments(bit, GO_TO_SLEEP, checksum(GO_TO_SLEEP))
    w2 = periods_ps(SLEEP_DEFINES["W2H"], SLEEP_DEFINES["W2L"])
    w3 = periods_ps(SLEEP_DEFINES["W3H"], SLEEP_DEFINES["W3L"])

    await slave_frame(bus, bit, 0x3C, resp=gts)
    assert await sleep_state(b) == (1, 0, 0)
    set_wakein(b, True)
    ps = []
    for _ in range(4):
        p = await next_pulse(bus, w2 + w3 + 2000 * US)
        assert p, f"wake-up signal {len(ps) + 1} missing"
        ps.append(p)
    await wait_until(ps[-1][1] + 2000 * US)
    t0 = await slave_frame(bus, bit, 0x10, wait_bits=10 * (len(d10) + 1) + 4)
    set_wakein(b, False)
    errs = check_frame(read_frames(bus, t0)[-1], 0x10, d10, False, sender_tol=0.02)
    st = await sleep_state(b)
    # No more wake-up signals; meanwhile the shortened idle timeout (4 periods) puts the
    # slave back into bus sleep.
    more = await next_pulse(bus, 3 * w2)
    st_end = await sleep_state(b)
    widths = [(e - s) / US for s, e in ps]
    gaps = [(ps[i + 1][0] - ps[i][1]) / TICK_PS for i in range(3)]
    dut._log.info(f"LIN wakeup: widths {[f'{w:.1f}' for w in widths]} us, silences {[f'{g:.0f}' for g in gaps]} "
                  f"ticks (2 periods {2 * TICKS_PER_PERIOD}, 5 periods {5 * TICKS_PER_PERIOD}); header after "
                  f"the fourth answered, errors {errs}, (sleep, woken, sent) {st}; another signal {more}, "
                  f"then {st_end}")
    assert all(250 <= w <= 5000 for w in widths), widths
    for g, n in zip(gaps, (2, 2, 5)):
        assert n * TICKS_PER_PERIOD <= g <= n * TICKS_PER_PERIOD + 80, gaps
    assert not errs and st == (0, 0, 4) and more is None and st_end == (1, 0, 4)
    w2d = periods_ps(fw_equ("W2H"), fw_equ("W2L")) / 1e9
    w3d = w2d + periods_ps(fw_equ("W3H"), fw_equ("W3L")) / 1e9
    dut._log.info(f"LIN wakeup defaults: silence {w2d:.2f} ms (2.6.2: 150 to 250 ms), after three "
                  f"{w3d:.1f} ms (at least 1500), signal {widths[0]:.1f} us (250 to 5000)")
    assert 150 <= w2d <= 250 and w3d >= 1500

    # In bus sleep again, the master's break overlaps the slave's wake-up signal: the
    # slave takes it (2.6.2).
    set_wakein(b, True)
    line = bus.line
    await FallingEdge(line)
    ts = now()
    await wait_until(ts + 500 * US)
    await bus.drive(header_segments(bit, pid_of(0x10)))
    set_wakein(b, False)
    await wait_until(now() + (10 * (len(d10) + 1) + 4) * bit)
    frs = read_frames(bus, ts)
    errs = check_frame(frs[-1], 0x10, d10, False, sender_tol=0.02) if len(frs) == 1 else [f"{len(frs)} frames"]
    st, got = await sleep_state(b), await counters(b)
    dut._log.info(f"LIN wakeup overlapped by a break: dominant {frs[0]['brk'] / TNOM:.2f} bits, errors {errs}, "
                  f"(sleep, woken, sent) {st}, counters {got}")
    assert not errs and st == (0, 0, 5) and got == (3, 3, 0)
    assert await late_flags(b) == (0, 0)


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_lin_wake_loopback(dut):
    """Both harts on P0, long waits shortened: the chip master sends go to sleep and a
    wake-up signal, the chip slave sleeps and wakes; while idle the master reports a
    wake-up signal (300 us, not 100 us) of a model node and one from the chip slave
    (ui[3]), after which a header is answered."""
    b, bus = await new_bench(dut)
    await start(b, 3, SLEEP_TABLE, defines=SLEEP_DEFINES)
    d10 = SLEEP_TABLE[0][3]
    await master_frame(dut, b, bus, "loopback receive 0x10", 0x10, 4, want_data=d10)
    await master_frame(dut, b, bus, "go to sleep", 0x3C, 8, data=GO_TO_SLEEP, classic=True)
    assert await sleep_state(b) == (1, 0, 0)

    t0 = now()
    await b.send([0x00, 0x00])
    st = await recv_after(b, 1, 1200 * US)
    p = [(f, bus.next_edge(f)) for f in bus.falls(t0, now())]
    w = (p[0][1] - p[0][0]) / US if len(p) == 1 and p[0][1] else None
    slp = await sleep_state(b)
    dut._log.info(f"LIN wake loopback: master wake-up command status {st}, signal {w} us, "
                  f"slave (sleep, woken, sent) {slp}")
    assert st == [ST_OK] and w and 250 <= w <= 5000 and slp == (0, 1, 0)
    await master_frame(dut, b, bus, "receive 0x10 after the wake-up", 0x10, 4, want_data=d10)

    await bus.drive([(0, 100 * US)])
    await wait_until(now() + 500 * US)
    n100 = (await b.status())[3] & 7
    await bus.drive([(0, 300 * US)])
    st = await recv_after(b, 1, 20 * US)
    dut._log.info(f"LIN wake loopback: master after 100 us dominant {n100} bytes, after 300 us {st}")
    assert n100 == 0 and st == [ST_WAKE]

    await master_frame(dut, b, bus, "go to sleep again", 0x3C, 8, data=GO_TO_SLEEP, classic=True)
    set_wakein(b, True)
    st = await recv_after(b, 1, 0)
    set_wakein(b, False)
    await master_frame(dut, b, bus, "header after the slave's wake-up signal", 0x10, 4, want_data=d10)
    slp = await sleep_state(b)
    dut._log.info(f"LIN wake loopback: master reported {st} for the chip slave's signal, "
                  f"slave (sleep, woken, sent) {slp}")
    assert st == [ST_WAKE] and slp == (0, 1, 1)
    assert await late_flags(b) == (0, 0)


# ---------------------------------------------------------------- two publishers
def hart_wired_and():
    """True when each hart drives the pins through its own output and enable registers
    and a pin is the wired-AND of both (src/pe_core.v of the adv branch: hart 1's enable
    register oe1_q)."""
    with open(os.path.join(HERE, "..", "src", "pe_core.v"), encoding="utf8") as f:
        return re.search(r"\boe1_q\b", f.read()) is not None


# Skipped on an RTL where pin_out and pin_oe are one register pair shared by the harts
# (branch mem512), where two harts sending at once is not a wired-AND: the later write
# wins. cocotb 2.0 runs a skipped test when COCOTB_TESTCASE or COCOTB_TEST_FILTER picks
# it, which shows it failing there (docs/lin.md, Limits). Runs on the integrated RTL.
@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not hart_wired_and())
@no_late_at_end
async def test_lin_two_publishers(dut):
    """Two harts publish the response of one frame at once: the master hart publishes it
    (c bit 6) and the slave hart, whose table publishes it too, starts half a bit later.
    LIN allows one publisher (2.3.3.1); the readback (2.5.2.2) must then find the
    collision. On a wired-AND bus the dominant bits win: the node that sent a recessive
    bit and reads a dominant one stops, the other finishes. 0x21: the master's first byte
    0x00 against the slave's 0xFF, the master finishes and the frame on the bus is its
    own. 0x22: 0xFF against 0x55, the slave finishes and the master reports a bit error."""
    table = [(0x21, True, False, [0xFF, 0x11, 0x22, 0x33]), (0x22, True, False, [0x55] * 4)]
    b, bus = await new_bench(dut)
    await start(b, 3, table)
    await master_frame(dut, b, bus, "two publishers 0x21", 0x21, 4, data=[0x00, 0xA1, 0xB2, 0xC3])
    got = await counters(b)
    dut._log.info(f"LIN two publishers 0x21: slave counters {got}")
    assert got == (1, 0, 1), got
    await master_frame(dut, b, bus, "two publishers 0x22", 0x22, 4, data=[0xFF] * 4, want=ST_BIT, check=False)
    got = await counters(b)
    dut._log.info(f"LIN two publishers 0x22: slave counters {got}")
    assert got == (2, 1, 1), got
    assert await late_flags(b) == (0, 0)
