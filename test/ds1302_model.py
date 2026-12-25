# DS1302 데이터시트로 쓴 3선 버스의 host 모형, 기준 device 모형, 파형 판정기 (test_ds1302.py 가 부름)
# SPDX-License-Identifier: Apache-2.0
"""The other side of the wires for test_ds1302.py: a DS1302 host, a reference DS1302 and the
judge of the I/O line, all written from one document only:

  Maxim Integrated (now Analog Devices), "DS1302 Trickle-Charge Timekeeping Chip",
  REV: 3/15, 13 pages (docs/sources.tsv, pick ds1302). "p." below is a page of it.

Three parts, each usable without the others:
  Link     the three wires on the test bench, and a log of every change of the device's I/O
           driver (time, enabled, level). The device is the chip or the class Ds1302 below.
  Host     the microcontroller: turns a transfer into a list of timed pin events with every
           time at the limit of the data sheet, plays it, and hands it to the judge.
  Ds1302   the reference device: used in the chip's place to check host and judge
           (DS1302_SIDE=model), with planted faults (DS1302_FAULT=<name of FAULTS>).

What the data sheet says and where (the tests cite these by letter):
 (a) Command byte, p. 5 and Figure 3: bit 7 is 1, "If it is 0, writes to the DS1302 will be
     disabled"; bit 6 = 0 clock, 1 RAM; bits 1 to 5 the register, A0 in bit 1; bit 0 = 0
     write, 1 read; "always input starting with the LSB (bit 0)".
 (b) CE and clock control, p. 6: "data must be valid during the rising edge of the clock and
     data bits are output on the falling edge of clock. If the CE input is low, all data
     transfer terminates and the I/O pin goes to a high-impedance state." "SCLK must be at a
     logic 0 when CE is driven to a logic 1 state."
 (c) Data input, p. 6: the data byte on the rising edges of the next eight SCLK cycles,
     bit 0 first; "Additional SCLK cycles are ignored".
 (d) Data output, p. 6: "the first data bit to be transmitted occurs on the first falling
     edge after the last bit of the command byte is written. Additional SCLK cycles
     retransmit the data bytes [...] so long as CE remains high"; "the I/O pin is tri-stated
     upon each rising edge of SCLK"; bit 0 first.
 (e) Burst mode, p. 6 and 8: address 31 (BEh/BFh clock, FEh/FFh RAM), from bit 0 of address
     0; clock burst = the first eight registers (seconds to control), all eight "must be
     written in order for the data to be transferred"; RAM burst: "Each byte that is written
     to will be transferred to RAM regardless of whether all 31 bytes are written or not".
 (f) Clock, p. 6 and 8: BCD (Table 3, p. 9); the user buffers are loaded from the running
     registers at the rising edge of CE; "The countdown chain is reset whenever the seconds
     register is written. Write transfers occur on the falling edge of CE."; day of week
     increments at midnight; bit 7 of hours 1 = 12-hour mode with bit 5 = PM.
 (g) CH, p. 7: seconds bit 7 = 1 stops the oscillator, 0 starts the clock.
 (h) WP, p. 7 and 8: control bit 7; bits 0 to 6 "are forced to 0 and always read 0";
     "When high, the write-protect bit prevents a write operation to any other register";
     a clock burst write under WP transfers nothing, "this includes the control register".
 (i) Trickle register, p. 7, Table 2: "Initial power-on state" 0101 1100 = 5Ch.
 (j) p. 7: the power-on states of CH and WP are "not defined"; those of the time and of the
     RAM are not given. The tests write before they compare; the reference device powers
     up with random contents.
"""
import os
import random
from bisect import bisect_right
from datetime import date, timedelta

import cocotb
from cocotb.triggers import Edge, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

NS = 1000             # ps
US = 1000 * NS
MS = 1000 * US

# AC Electrical Characteristics, p. 11 (all measured points: Figures 6 and 7, p. 12), in ns.
# The host keeps the minima, the device must keep the maxima tCDD, tCDZ, tCCZ.
AC = {
    "2.0V": dict(tDC=200,    # data to CLK setup, min: I/O valid before the SCLK rise
                 tCDH=280,   # CLK to data hold, min: I/O kept after the SCLK rise
                 tCDD=800,   # CLK to data delay, max: SCLK fall to I/O valid (Figure 6)
                 tCL=1000,   # CLK low time, min
                 tCH=1000,   # CLK high time, min
                 period=2000,  # CLK frequency tCLK, max 0.5 MHz
                 tCC=4000,   # CE to CLK setup, min: CE rise to the first SCLK rise
                 tCCH=240,   # CLK to CE hold, min: last SCLK rise to the CE fall (Figure 7)
                 tCWH=4000,  # CE inactive time, min
                 tCDZ=280,   # CE to I/O high impedance, max: from the CE fall (Figure 6)
                 tCCZ=280),  # SCLK to I/O high impedance, max: from the SCLK rise (Figure 6)
    "5V": dict(tDC=50, tCDH=70, tCDD=200, tCL=250, tCH=250, period=500, tCC=1000, tCCH=60,
               tCWH=1000, tCDZ=70, tCCZ=70),
}

# Table 3, p. 9: write commands; the read command is the write command + 1.
SEC, MIN, HOUR, DATE, MONTH, DAY, YEAR, CTRL, TRICKLE = 0x80, 0x82, 0x84, 0x86, 0x88, 0x8A, 0x8C, 0x8E, 0x90
CLOCK_BURST, RAM0, RAM_BURST = 0xBE, 0xC0, 0xFE
RAM_BYTES = 31


def now():
    return get_sim_time("ps")


def bits_lsb(data):
    """Bytes to line bits, bit 0 of each byte first (a, c, d)."""
    return [b >> i & 1 for b in data for i in range(8)]


def bytes_lsb(bits):
    return [sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits) - 7, 8)]


class Link:
    """CE, SCLK and I/O on tb.v. The host drives CE and SCLK all the time and I/O or not;
    log holds (time, enabled, level) for every change of the device's I/O driver, read at
    the chip's uio_oe/uio_out, or given by the reference device through dev_drive()."""

    def __init__(self, bench, ce, sclk, io, model):
        self.b, self.ce, self.sclk, self.io, self.model = bench, ce, sclk, io, model
        self.host_io = self.dev_io = None
        self.t, self.log = [0], [(0, 0, None)]
        self.foreign = None      # the device drove CE or SCLK, which are its inputs (p. 4)
        for pin in (ce, sclk):
            bench.drive(pin, 0)
        bench.drive(io, None)

    def start(self):
        if not self.model:
            cocotb.start_soon(self._watch())

    def set(self, what, level):
        if what == "IO":
            self.host_io = level
            self._resolve()
        else:
            self.b.drive(self.ce if what == "CE" else self.sclk, level)

    def _resolve(self):
        self.b.drive(self.io, self.host_io if self.dev_io is None else self.dev_io)

    def dev_drive(self, level):
        """The reference device's push-pull output; None = high impedance."""
        self.dev_io = level
        self._resolve()
        self._note(level is not None, level)

    def _note(self, oe, level):
        entry = (int(oe), level if oe else None)
        if entry != self.log[-1][1:]:
            self.t.append(now())
            self.log.append((now(),) + entry)

    def _note_chip(self):
        d = self.b.dut
        oe, out = int(d.uio_oe.value), int(d.uio_out.value)
        if oe & (1 << self.ce | 1 << self.sclk) and self.foreign is None:
            self.foreign = now()
        self._note(oe >> self.io & 1, out >> self.io & 1)

    async def _watch(self):
        d = self.b.dut
        while True:
            await ReadOnly()
            self._note_chip()
            await First(Edge(d.uio_oe), Edge(d.uio_out))

    def states(self, a, b):
        """The device's driver over [a, b): [(time, enabled, level)], the first at a."""
        k = bisect_right(self.t, a) - 1
        out = [(a,) + self.log[k][1:]]
        while k + 1 < len(self.log) and self.t[k + 1] < b:
            k += 1
            out.append(self.log[k])
        return out


class Transfer:
    """One CE high time as played: times in ps."""

    def __init__(self, name, expect):
        self.name, self.expect = name, expect    # expect: line bits the device must give
        self.ce_rise = self.ce_fall = None
        self.rises, self.falls = [], []


class Host:
    """The microcontroller. Every method ends with the judge; a violation fails the test."""

    def __init__(self, link, column="2.0V", seed=1302):
        self.link, self.ac, self.column = link, AC[column], column
        self.rnd = random.Random(seed)
        self.last_fall = None            # the CE fall before (tCWH, tCDZ)
        self.done = []                   # every Transfer played
        self.worst = dict(tCDD=(0, ""), tCCZ=(0, ""), tCDZ=(0, ""))

    # -------------------------------------------------- transfers as timed pin events
    def timeline(self, out_bits, read_bits=0, high=None, low=None, end="low", stall=None, extra=0):
        """[(ps from the CE rise, wire, level)] with the times of the AC table at their
        limits. out_bits: the bits the host puts on I/O; read_bits: how many bits the device
        gives after them, the first on the falling edge of the last out bit (d); extra: more
        SCLK cycles after the last bit. high, low: SCLK half periods in ns (default: tCH, and
        tCL or what the period needs). stall: {clock number: ns more of SCLK low before it}.
        end: "low" CE falls with SCLK low, one low time after the last falling edge;
             "tCCH" CE falls tCCH after the last rising edge, SCLK still high (Figure 7).
        I/O carries each out bit from tDC before its rising edge to tCDH after it, and the
        opposite level outside (the hatched part of Figures 6 and 7)."""
        a = self.ac
        high = a["tCH"] if high is None else high
        low = max(a["tCL"], a["period"] - high) if low is None else low
        n = len(out_bits)
        clocks = n + max(read_bits - 1, 0) + extra      # d: the last out clock gives bit 0
        ev, t = [(0, "CE", 1)], a["tCC"]
        if n:
            ev.append((0, "IO", 1 - out_bits[0]))
        for k in range(clocks):
            t += (stall or {}).get(k, 0)
            if k < n:
                ev.append((t - a["tDC"], "IO", out_bits[k]))
            ev.append((t, "SCLK", 1))
            fall = t + high
            if k < n:
                last = k == n - 1
                ev.append((t + a["tCDH"], "IO", None if last and read_bits else 1 - out_bits[k]))
                if not last:
                    ev.append((fall, "IO", 1 - out_bits[k + 1]))
            if k == clocks - 1 and end == "tCCH":
                ev.append((t + a["tCCH"], "CE", 0))
            ev.append((fall, "SCLK", 0))
            t = fall + low
        if end == "low" or not clocks:
            ev.append((t, "CE", 0))
        ev.append((max(e[0] for e in ev) + a["tCDH"], "IO", None))
        return sorted(ev, key=lambda e: e[0])

    def check_own_times(self, ev):
        """The host's side of the AC table, taken again from the events (p. 11, 12): a host
        that breaks a minimum would judge nothing."""
        a = self.ac
        at = lambda w, v: [t for t, x, y in ev if x == w and y == v]  # noqa: E731
        rises, falls = at("SCLK", 1), at("SCLK", 0)
        up, down = at("CE", 1)[0], at("CE", 0)[0]
        assert not rises or rises[0] - up >= a["tCC"], "host tCC"
        for r, f in zip(rises, falls):
            assert f - r >= a["tCH"], "host tCH"
        for f, r in zip(falls, rises[1:]):
            assert r - f >= a["tCL"], "host tCL"
        for r, s in zip(rises, rises[1:]):
            assert s - r >= a["period"], "host tCLK"
        inside = [r for r in rises if up < r < down]
        assert not inside or down - inside[-1] >= a["tCCH"], "host tCCH"
        io = [t for t, x, _ in ev if x == "IO"]
        level = None
        for t, x, y in ev:
            if x == "IO":
                level = y
            if x == "SCLK" and y == 1 and level is not None:
                assert not [u for u in io if t - a["tDC"] < u < t + a["tCDH"]], "host tDC or tCDH"

    async def play(self, name, ev, expect=None, at=None):
        """Play the events from a CE rise at least tCWH after the last CE fall and at a random
        phase (or at the time `at`, ps), wait for the line to settle, judge. expect: bits the
        device must give, or None for a transfer in which it must not drive I/O. Returns the
        Transfer."""
        ev = [(t * NS, w, v) for t, w, v in ev]
        self.check_own_times([(t // NS, w, v) for t, w, v in ev])
        gap = self.ac["tCWH"] * NS + self.rnd.randrange(0, 40 * NS)
        since = now() - (self.last_fall or 0)
        if at is not None:
            assert at >= now() + self.ac["tCWH"] * NS - since, "host tCWH"
            await Timer(at - now(), unit="ps")
        elif gap > since:
            await Timer(gap - since, unit="ps")
        tr, t0 = Transfer(name, expect), now()
        for t, w, v in ev:
            if t0 + t > now():
                await Timer(t0 + t - now(), unit="ps")
            self.link.set(w, v)
            if w == "CE":
                if v:
                    tr.ce_rise = now()
                else:
                    tr.ce_fall = now()
            elif w == "SCLK":
                (tr.rises if v else tr.falls).append(now())
        settle = tr.ce_fall + (self.ac["tCDZ"] + 100) * NS
        if settle > now():
            await Timer(settle - now(), unit="ps")
        self.judge(tr)
        self.last_fall = tr.ce_fall
        self.done.append(tr)
        return tr

    # -------------------------------------------------- the judge of the I/O line
    def judge(self, tr):
        """The device's driver over the whole transfer against (b), (d) and tCDD, tCCZ, tCDZ:
        off from tCDZ after the last CE fall up to the falling edge that gives the first bit
        (all the way in a write); on with the right level from tCDD after each falling edge
        until the next rising edge or the CE fall; off from tCCZ after each rising edge to
        the next falling edge; off from tCDZ after the CE fall. The time between is free."""
        a, link = self.ac, self.link
        bad = []

        def off(t0, t1, why):
            on = [t for t, oe, _ in link.states(t0, t1) if oe] if t1 > t0 else []
            if on:
                bad.append(f"I/O driven {(on[0] - t0) / NS:.0f} ns into '{why}'")

        def worst(key, ns, what):
            if ns > self.worst[key][0]:
                self.worst[key] = (ns, what)

        start = tr.ce_rise if self.last_fall is None else self.last_fall + a["tCDZ"] * NS
        falls = [f for f in tr.falls if f <= tr.ce_fall]
        rises = [r for r in tr.rises if r < tr.ce_fall]
        first = 7                                            # index of the 8th falling edge
        gives = tr.expect is not None and len(falls) > first
        off(start, falls[first] if gives else now(), "high impedance outside read data")
        got = []
        if gives:
            for k, f in enumerate(falls[first:]):
                later = [r for r in rises if r > f]
                until = later[0] if later else tr.ce_fall
                if k < len(tr.expect) and until > f + a["tCDD"] * NS:
                    st = link.states(f + a["tCDD"] * NS, until)
                    got.append(st[0][2] if st[0][1] else None)
                    if any((oe, lv) != (1, tr.expect[k]) for _, oe, lv in st):
                        bad.append(f"bit {k}: driver {[(round((t - f) / NS), oe, lv) for t, oe, lv in st]} (ns after "
                                   f"the falling edge, on, level), expected on at {tr.expect[k]} from {a['tCDD']} ns on")
                    else:
                        t_ok = [t for t, _, _ in link.states(f, until)][-1]
                        worst("tCDD", (t_ok - f) / NS, f"{tr.name} bit {k}")
                if later:
                    nxt = [g for g in falls if g > until]
                    end = nxt[0] if nxt else tr.ce_fall
                    off(until + a["tCCZ"] * NS, end, f"high impedance after the rising edge behind bit {k} (tCCZ)")
                    rel = [t for t, oe, _ in link.states(until, end) if not oe]
                    if rel:
                        worst("tCCZ", (rel[0] - until) / NS, tr.name)
        off(tr.ce_fall + a["tCDZ"] * NS, now(), "high impedance after the CE fall (tCDZ)")
        rel = [t for t, oe, _ in link.states(tr.ce_fall, now()) if not oe]
        if rel:
            worst("tCDZ", (rel[0] - tr.ce_fall) / NS, tr.name)
        if link.foreign is not None:
            bad.append(f"the device drove CE or SCLK at {link.foreign} ps")
        tr.got = got
        if bad:
            exp = "" if tr.expect is None else f"; bits read {got}, expected {tr.expect[:len(got)]}"
            raise AssertionError(f"{tr.name} (CE rise at {tr.ce_rise / US:.3f} us): {'; '.join(bad[:4])}"
                                 f"{f' and {len(bad) - 4} more' if len(bad) > 4 else ''}{exp}")

    # -------------------------------------------------- the commands
    async def write(self, cmd, data, more=(), at=None, **kw):
        """Command and data bytes (one, or a burst), LSB first, then the bits `more` on
        additional SCLK cycles. Returns the time of the CE fall."""
        data = [data] if isinstance(data, int) else list(data)
        ev = self.timeline(bits_lsb([cmd] + data) + list(more), **kw)
        return (await self.play(f"write {cmd:02X}h {bytes(data).hex(' ')}", ev, at=at)).ce_fall

    async def read(self, cmd, expect, bits=None, whole=False, at=None, **kw):
        """Read command, then the expected bytes. bits: fewer bits than that, then CE low.
        whole: one SCLK cycle more, so that a host which samples on rising edges gets every
        bit; its falling edge starts the retransmission of (d), which is not judged.
        Figure 4 draws the 15 cycles of a single-byte read without it."""
        expect = [expect] if isinstance(expect, int) else list(expect)
        want = bits_lsb(expect)[:bits]
        ev = self.timeline(bits_lsb([cmd]), read_bits=len(want), extra=int(whole), **kw)
        await self.play(f"read {cmd:02X}h, expected {bytes(expect).hex(' ')}", ev, want, at=at)

    async def cut_command(self, cmd, nbits):
        """CE falls after nbits (1 to 7) bits of a command byte."""
        await self.play(f"command {cmd:02X}h cut after {nbits} bits", self.timeline(bits_lsb([cmd])[:nbits]))

    async def idle_clocks(self, n):
        """SCLK cycles and I/O changes while CE is low (Figure 7 draws one after the CE fall);
        the I/O line is judged with the next transfer."""
        await Timer(self.ac["tCL"], unit="ns")
        for k in range(n):
            self.link.set("IO", k & 1)
            await Timer(self.ac["tCL"], unit="ns")
            self.link.set("SCLK", 1)
            await Timer(self.ac["tCH"], unit="ns")
            self.link.set("SCLK", 0)
        self.link.set("IO", None)


# ------------------------------------------------------------------ the reference device
def bcd(n):
    return n // 10 << 4 | n % 10


def unbcd(b):
    return (b >> 4) * 10 + (b & 15)


def next_second(regs):
    """Seconds to year (Table 3 formats) one second later: BCD, 12- or 24-hour mode, day of
    week 1 to 7, months of 28 to 31 days, every fourth year a leap year (p. 1, 2, 6)."""
    sec, mi, hr, dt, mo, dy, yr = regs
    ch = sec & 0x80
    s = unbcd(sec & 0x7F) + 1
    if s < 60:
        return [ch | bcd(s), mi, hr, dt, mo, dy, yr]
    m = unbcd(mi) + 1
    if m < 60:
        return [ch, bcd(m), hr, dt, mo, dy, yr]
    if hr & 0x80:                                     # 12-hour mode: 12, 1, .., 11
        h, pm = unbcd(hr & 0x1F), hr >> 5 & 1
        midnight = h == 11 and pm
        pm ^= h == 11
        hr = 0x80 | pm << 5 | bcd(h % 12 + 1)
    else:
        h = (unbcd(hr) + 1) % 24
        midnight = h == 0
        hr = bcd(h)
    if not midnight:
        return [ch, 0, hr, dt, mo, dy, yr]
    d = date(2000 + unbcd(yr), unbcd(mo), unbcd(dt))  # 2000 to 2099: leap = every 4th year
    n = d + timedelta(days=1)
    return [ch, 0, hr, bcd(n.day), bcd(n.month), dy % 7 + 1, bcd(n.year % 100)]


# Planted faults of the reference device and the test that must fail for each one:
#   DS1302_SIDE=model DS1302_FAULT=<name> make -B COCOTB_TEST_MODULES=test_ds1302 COCOTB_TESTCASE=<test>
FAULTS = {
    "msb_first": "test_ds1302_registers",          # data bytes MSB first, both ways (c, d)
    "sample_on_fall": "test_ds1302_figure4",       # input taken on the falling edge (b)
    "late_data": "test_ds1302_figure4",            # tCDD 900 ns
    "no_release_on_rise": "test_ds1302_figure4",   # no tri-state on the SCLK rise (d)
    "late_release_ce": "test_ds1302_ce",           # tCDZ 400 ns
    "open_drain": "test_ds1302_figure4",           # a 1 is released, not driven (p. 4)
    "data_on_rise": "test_ds1302_figure4",         # first bit at the 8th rising edge (d)
    "ce_not_reset": "test_ds1302_ce",              # bits counted on across CE low (b)
    "commit_needs_low": "test_ds1302_ce",          # needs the last SCLK fall before the CE fall
    "trickle_zero": "test_ds1302_registers",       # power-on 00h (i)
    "ctrl_bits": "test_ds1302_registers",          # control bits 0 to 6 stored (h)
    "wp_ignored": "test_ds1302_write_protect",     # (h)
    "wp_not_trickle": "test_ds1302_write_protect",  # WP does not stop 90h (h)
    "wp_burst_ctrl": "test_ds1302_write_protect",  # burst under WP writes the control byte (h)
    "short_clock_burst": "test_ds1302_clock_burst",  # seven bytes are transferred (e)
    "burst_trickle": "test_ds1302_clock_burst",    # a 9th register in the burst (e)
    "ram_needs_31": "test_ds1302_ram_burst",       # a short RAM burst is dropped (e)
    "ram_a4": "test_ds1302_ram",                   # A4 not decoded (a)
    "msb_ignored": "test_ds1302_extra_clocks",     # command bit 7 not looked at (a)
    "extra_write": "test_ds1302_extra_clocks",     # a second byte overwrites the first (c)
    "no_retransmit": "test_ds1302_extra_clocks",   # nothing after the byte (d)
    "timeout": "test_ds1302_slow_clock",           # gives up after 100 us without a clock
    "no_buffer": "test_ds1302_second",             # burst read from the running registers (f)
    "ch_ignored": "test_ds1302_second",            # runs with CH = 1 (g)
    "chain_not_reset": "test_ds1302_second",       # free running 1 Hz (f)
    "no_midnight_day": "test_ds1302_second",       # day of week stays (f)
    "no_leap": "test_ds1302_calendar",             # 28 February is always the last (p. 2)
    "pm_stuck": "test_ds1302_calendar",            # AM/PM does not change at 12 (f)
}


class Ds1302:
    """The device, seen from its pins. It answers close to the slow end of the AC table
    (95 % of tCDD, tCCZ, tCDZ), so a host that reads too early fails with it."""

    def __init__(self, link, column="2.0V", second_ms=1000, fault="", seed=7):
        assert fault == "" or fault in FAULTS, f"unknown fault {fault}"
        self.link, self.fault, self.second = link, fault, second_ms * MS
        a = AC[column]
        self.cdd, self.ccz, self.cdz = (round(a[k] * 0.95 * NS) for k in ("tCDD", "tCCZ", "tCDZ"))
        if fault == "late_data":
            self.cdd = round(a["tCDD"] * 1.125 * NS)
        if fault == "late_release_ce":
            self.cdz = round(a["tCDZ"] * 1.43 * NS)
        rnd = random.Random(seed)
        self.ram = [rnd.randrange(256) for _ in range(RAM_BYTES)]          # (j)
        self.time = [0x80 | 0x27, 0x13, 0x05, 0x09, 0x07, 0x03, 0x61]      # (j), any valid time
        self.ctrl = 0x80
        self.trickle = 0x00 if fault == "trickle_zero" else 0x5C           # (i)
        self.chain = 0                                                     # start of the second
        self.gen = 0                                                       # output changes asked for

    # ---- the clock, brought up to now when somebody looks
    def running(self):
        return not self.time[0] & 0x80 or self.fault == "ch_ignored"

    def advance(self):
        t = now()
        if not self.running():
            self.chain = t
            return
        while t - self.chain >= self.second:
            self.chain += self.second
            old = self.time
            self.time = next_second(old)
            if self.fault == "no_midnight_day":
                self.time[5] = old[5]
            if self.fault == "no_leap" and self.time[3:5] == [0x29, 0x02]:
                self.time[3:5] = [0x01, 0x03]
            if self.fault == "pm_stuck" and old[2] & 0x80:
                self.time[2] = self.time[2] & ~0x20 | old[2] & 0x20

    # ---- registers
    def load(self, addr, value):
        """One clock register written, at the CE fall (f)."""
        if addr == 0:
            self.advance()
            self.time[0] = value
            if self.fault != "chain_not_reset":
                self.chain = now()
        elif addr < 7:
            self.time[addr] = value
        elif addr == 7:
            self.ctrl = value if self.fault == "ctrl_bits" else value & 0x80
        elif addr == 8:
            self.trickle = value

    def clock_byte(self, addr):
        if self.fault == "no_buffer" and addr < 7:
            self.advance()
            return self.time[addr]
        return (self.buffer + [self.ctrl, self.trickle])[addr] if addr < 9 else 0

    # ---- output
    def later(self, delay, level):
        self.gen += 1
        cocotb.start_soon(self._later(delay, level, self.gen))

    async def _later(self, delay, level, gen):
        await Timer(delay, unit="ps")
        if gen == self.gen:
            self.link.dev_drive(None if level and self.fault == "open_drain" else level)

    def out_bit(self, cmd, k):
        """Bit k of the data of a read command."""
        ram, addr = cmd >> 6 & 1, cmd >> 1 & 31
        byte, bit = k // 8, k % 8
        if self.fault == "msb_first":
            bit = 7 - bit
        if addr == 31:                                   # (e)
            n = RAM_BYTES if ram else 8
            value = self.ram[byte % n] if ram else self.clock_byte(byte % n)
        elif self.fault == "no_retransmit" and byte:
            return 0
        else:                                            # (d) the same byte again
            value = self.ram[addr] if ram else self.clock_byte(addr)
        return value >> bit & 1

    # ---- the wires
    async def run(self):
        b, ln = self.link.b, self.link
        ce, sclk = b.line(ln.ce), b.line(ln.sclk)
        bits = []
        while True:
            await RisingEdge(ce)
            self.advance()
            self.buffer = list(self.time)                # (f) user buffers
            if self.fault != "ce_not_reset" or len(bits) >= 16:
                bits = []
            gave, dead = 0, False
            clk = 0
            while True:
                trig = [Edge(ce), Edge(sclk)] + ([Timer(100, unit="us")] if self.fault == "timeout" else [])
                hit = await First(*trig)
                if b.level(ln.ce) == 0:
                    break
                if hit is trig[-1] and self.fault == "timeout":
                    dead = True
                clk, was = b.level(ln.sclk), clk
                if dead or clk == was:
                    continue
                cmd = bytes_lsb(bits[:8])[0] if len(bits) >= 8 else None
                reading = cmd is not None and cmd & 0x81 == 0x81
                take = clk == (0 if self.fault == "sample_on_fall" else 1)
                if clk and reading and self.fault != "no_release_on_rise":
                    self.later(self.ccz, None)           # (d) tri-state on each rising edge
                if take and not reading:
                    bits.append(b.level(ln.io))          # (b) input on the rising edge
                    if len(bits) == 8 and self.fault == "data_on_rise" and bits[0] and bits[7]:
                        self.later(100 * NS, self.out_bit(bytes_lsb(bits)[0], 0))
                if not clk and len(bits) == 8 and bits[0] and bits[7]:
                    self.later(self.cdd, self.out_bit(bytes_lsb(bits)[0], gave))
                    gave += 1
            # CE low: everything ends (b), a write is transferred (f)
            self.later(self.cdz, None)
            if self.fault == "commit_needs_low" and clk:
                continue
            self.commit(bits)

    def commit(self, bits):
        data = bytes_lsb(bits)
        if len(data) < 2:
            return
        cmd, data = data[0], data[1:]
        if self.fault == "msb_first":
            data = [int(f"{v:08b}"[::-1], 2) for v in data]
        if cmd & 1 or not cmd & 0x80 and self.fault != "msb_ignored":        # (a)
            return
        ram, addr = cmd >> 6 & 1, cmd >> 1 & 31
        wp = self.ctrl & 0x80 and self.fault != "wp_ignored"                  # (h)
        if self.fault == "wp_not_trickle" and not ram and addr == 8:
            wp = 0
        if not ram and addr == 31:                                            # (e) clock burst
            if wp:
                if self.fault == "wp_burst_ctrl" and len(data) >= 8:
                    self.load(7, data[7])
                return
            if len(data) >= 8 or self.fault == "short_clock_burst":
                for k, v in enumerate(data[:9 if self.fault == "burst_trickle" else 8]):
                    self.load(k, v)
        elif not ram:
            if not wp or addr == 7:
                self.load(addr, data[-1] if self.fault == "extra_write" else data[0])   # (c)
        elif wp:
            return
        elif addr == 31:                                                      # (e) RAM burst
            if self.fault != "ram_needs_31" or len(data) >= RAM_BYTES:
                for k, v in enumerate(data[:RAM_BYTES]):
                    self.ram[k] = v
        else:
            if self.fault == "ram_a4":
                addr &= 15
            self.ram[addr] = data[-1] if self.fault == "extra_write" else data[0]


# ------------------------------------------------------------------ the external decoder
# Transfers of test_ds1302_judge: the bytes on I/O in line order, first the command. Reads
# there use whole bytes (Host.read whole=True), so a decoder that takes I/O on the rising
# edge of SCLK gets every bit, those of the device too. Judge (heldout/judge_rules_blind3.md):
# the sigrok decoder `spi`, LSB first, for the byte values. Signals of the waveform, with the
# default PINS of test_ds1302.py: tb.p0 = CE, tb.p1 = SCLK, tb.p2 = I/O (both directions on
# the one line, so it is given as MOSI). From tb.fst of a run with the dump on
# (tools/sigrok_judge.py vcd_from_fst keeps tb.p0 to tb.p7):
#   sigrok-cli -i judge.vcd -I vcd -A spi=mosi-data -P \
#     spi:clk=p1:mosi=p2:cs=p0:cs_polarity=active-high:cpol=0:cpha=0:bitorder=lsb-first:wordsize=8
# Expected: exactly the 48 bytes of JUDGE_BYTES in this order.
JUDGE_TRANSFERS = [
    [0x8E, 0x00],                                                  # WP = 0
    [0xBE, 0x80, 0x34, 0x12, 0x28, 0x02, 0x04, 0x24, 0x00],        # clock burst write, CH = 1
    [0xBF, 0x80, 0x34, 0x12, 0x28, 0x02, 0x04, 0x24, 0x00],        # clock burst read
    [0x90, 0xA5], [0x91, 0xA5],                                    # trickle register
    [0xC0, 0x3C], [0xFC, 0xD2], [0xC1, 0x3C], [0xFD, 0xD2],        # first and last RAM byte
    [0xFE, 0x01, 0x80, 0x55, 0xAA, 0x0F],                          # RAM burst write, five bytes
    [0xFF, 0x01, 0x80, 0x55, 0xAA, 0x0F],                          # RAM burst read, five bytes
    [0x8E, 0x80], [0x8F, 0x80],                                    # WP = 1
]
JUDGE_BYTES = [b for t in JUDGE_TRANSFERS for b in t]


def side():
    """DS1302_SIDE: chip (default) or model; DS1302_FAULT plants one fault in the model."""
    s = os.environ.get("DS1302_SIDE", "chip")
    assert s in ("chip", "model"), f"DS1302_SIDE={s}"
    return s
