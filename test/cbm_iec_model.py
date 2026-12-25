# Commodore serial bus 의 C64 쪽(controller) 모형, 기준 장치 모형, 세 선의 wired-AND bus 와 시간 판정
# SPDX-License-Identifier: Apache-2.0
"""Models for test_cbm_iec.py, written from the sources below and from nothing else.

G  Commodore 64 Programmer's Reference Guide, Commodore, 1982. Page numbers are the printed
   ones. Serial bus: text pp. 362 to 366, Figure 6-4 (four diagrams, pp. 364 and 365), table
   SERIAL BUS TIMING with notes 1 to 5 (p. 365), KERNAL calls pp. 273 to 304, status word
   p. 292, port bits $DD00 p. 331, schematic (fold-out at the end).
K  Commodore 64 KERNAL source, KERNAL_C64_03, files serial4.0, open and save. Used only for
   what G leaves out: the numbers of the LISTEN, TALK, UNLISTEN and UNTALK commands, those of
   the open and close secondary addresses, and which line level is a 1.

Lines (G p. 363: ATN pin 3, CLK pin 4, DATA pin 5): open collector with a pull-up, a low from
any side wins (G schematic: 7406N outputs with 1 kohm to +5 V on ATN, CLK and DATA). SRQ and
RESET are not used here.

One byte (G Figure 6-4, p. 365): the talker holds CLK low and the listener holds DATA low.
  The talker releases CLK (ready to send), the listener releases DATA after TH (ready for
  data), the talker pulls CLK low within TNE and sends 8 bits, LSB first: CLK low for TS, the
  bit is on DATA when CLK rises and stays until CLK falls, TV later. A 1 is DATA high (K
  serial4.0 ISR01, ISRHI "DATAHI"). The listener pulls DATA low within TF of the last fall
  (data accepted). The next ready to send comes TBB after that.
Last byte, EOI (Figure 6-4, p. 364, middle): the talker leaves CLK high; TYE after ready for
  data the listener pulls DATA low for TEI and releases it; the talker starts within TRY. The
  listener holds its data accepted for TFR, then the lines may be released.
Attention (Figure 6-4, p. 364, top; text p. 365): the controller pulls ATN low; every device
  pulls DATA low within TAT and listens. The command bytes have the frame above. ATN is
  released TR after the last one was accepted.
Turnaround (Figure 6-4, p. 364, bottom): after a TALK the controller holds DATA low, releases
  ATN and TTK later CLK; the device answers TDC later with CLK low, holds it for TDA, and is
  the talker from then on.
Commands: LISTEN is $20 + device, TALK $40 + device, UNLISTEN $3F, UNTALK $5F (K serial4.0
  LISTN, TALK, UNLSN, UNTLK); a secondary address is sent ORed with $60 (G p. 296); the open
  and close forms are $F0 and $E0 + channel (K open OPENI, K save CLSEI). Devices are 4 to 31
  (G p. 362); 31 is left out here because its LISTEN would be $3F, the UNLISTEN command.

The controller and the device are separate programs: the controller goes through a transfer in
the order of the KERNAL routines and measures the other side against the table, the device only
reacts to the lines. Times are in microseconds.
"""
import os
from dataclasses import dataclass, replace

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

US = 1_000_000  # ps
INF = float("inf")
VCD_DIR = os.environ.get("CBM_IEC_VCD", "")  # a folder: every case leaves its lines there as a VCD

# G p. 365, SERIAL BUS TIMING: symbol -> (min, typ, max); None = "-" in the table
TABLE = {
    "TAT": (None, None, 1000),  # ATN RESPONSE (REQUIRED), note 1: exceeded = device not present
    "TH": (0, None, INF),       # LISTENER HOLD-OFF
    "TNE": (None, 40, 200),     # NON-EOI RESPONSE TO RFD, note 2: exceeded = EOI response required
    "TS": (20, 70, None),       # BIT SET-UP TALKER, marked 4 in the table, see EXTERNAL_MIN
    "TV": (20, 20, None),       # DATA VALID, not marked, but named in the text of note 4
    "TF": (0, 20, 1000),        # FRAME HANDSHAKE, note 3: exceeded = frame error
    "TR": (20, None, None),     # FRAME TO RELEASE OF ATN
    "TBB": (100, None, None),   # BETWEEN BYTES TIME
    "TYE": (200, 250, None),    # EOI RESPONSE TIME
    "TEI": (60, None, None),    # EOI RESPONSE HOLD TIME, note 5
    "TRY": (0, 30, 60),         # TALKER RESPONSE LIMIT
    "TPR": (20, 30, None),      # BYTE-ACKNOWLEDGE, marked 4; no diagram shows it, so it is not measured
    "TTK": (20, 30, 100),       # TALK-ATTENTION RELEASE
    "TDC": (0, None, None),     # TALK-ATTENTION ACKNOWLEDGE
    "TDA": (80, None, None),    # TALK-ATTENTION ACK. HOLD
    "TFR": (60, None, None),    # EOI ACKNOWLEDGE
}
# Notes 4 and 5: "TV and TPR minimum must be 60 us for external device to be a talker",
# "TEI minimum must be 80 us for external device to be a listener".
# G contradicts itself on note 4: its mark stands on the rows of TS and TPR, its text names TV and
# TPR. The tests follow the text: from an external talker TV >= 60 and TS >= 20, the plain minimum.
# By the mark it would be TS >= 60 (and TV >= 20), so a chip with TS between 20 and 60 us passes
# these tests although that reading forbids it.
EXTERNAL_MIN = {"TV": 60, "TPR": 60, "TEI": 80}

HANG = 8_000    # limit of the tests, not of G, where the table has no maximum
OFF_BUS = 1000  # limit of the tests: a device that is not addressed has let go of CLK and DATA
                # by then after ATN rises (G gives no number; TAT is its one limit for a device)

ATN_HIGH = 100  # choice of the tests: ATN stays released this long before the next attention (G gives
                # no number; the KERNAL runs a few routines in between)

AFTER_ANSWER = 50  # choice of the tests: from the answer to ATN to the first ready to send

LISTEN, UNLISTEN, TALK, UNTALK = 0x20, 0x3F, 0x40, 0x5F       # K serial4.0
SECONDARY, SA_CLOSE, SA_OPEN = 0x60, 0xE0, 0xF0               # G p. 296; K save CLSEI; K open OPENI

# Reports to the host (the interface of test_cbm_iec.py, not of G)
R_DATA, R_EOI, R_LISTEN_SA, R_TALK_SA, R_FRAME_ERROR = 0x00, 0x01, 0x02, 0x03, 0x80


def now():
    return get_sim_time("ps")


class BusError(AssertionError):
    """The exchange cannot go on."""


def limits(sym, external):
    lo, _, hi = TABLE[sym]
    lo = EXTERNAL_MIN.get(sym, lo) if external else lo
    return (0 if lo is None else lo), (INF if hi is None else hi)


@dataclass
class Profile:
    """The times one side uses, all inside the table (see c64() and external())."""
    TAT: float = 100
    CLK_AFTER_ATN: float = 20  # Figure 6-4 draws CLK falling after ATN, inside TAT; no number
    ATN_WAIT: float = 200      # ATN low to the first ready to send, or longer if the answer comes
                               # later; no number in G, 1000 in the KERNAL (K W1MS)
    TH: float = 20
    TNE: float = 40
    TS: float = 70
    TV: float = 60
    TF: float = 20
    TR: float = 20
    TBB: float = 100
    TYE: float = 250
    TEI: float = 80
    TRY: float = 30
    TTK: float = 30
    TDC: float = 10
    TDA: float = 80
    TFR: float = 60


def _in_table(p, ext):
    for sym in TABLE:
        if sym != "TPR":
            lo, hi = limits(sym, ext)
            assert lo <= getattr(p, sym) <= hi, f"{sym} = {getattr(p, sym)} is outside {lo} to {hi} us"
    return p


def c64(**kw):
    """Times of the Commodore 64: typical values of the table, the minimum where there is none."""
    return _in_table(replace(Profile(TV=20, TEI=60), **kw), False)


def external(**kw):
    """Times of an external device: as c64(), with the minima of notes 4 and 5."""
    return _in_table(replace(Profile(), **kw), True)


class Line:
    """One open-collector line with a pull-up: low while anyone pulls it."""

    def __init__(self, bus, name):
        self.bus, self.name = bus, name
        self.since = {}   # who pulls it now -> since when (ps)
        self.log = []     # (ps, level) of the line
        self.who = []     # (ps, who, low) of every side

    @property
    def level(self):
        return 0 if self.since else 1

    def pulled(self, who):
        return who in self.since

    def pull(self, who, low):
        low = bool(low)
        if low == (who in self.since):
            return
        before = self.level
        if low:
            self.since[who] = now()
        else:
            del self.since[who]
        self.who.append((now(), who, low))
        if self.level != before:
            self.log.append((now(), self.level))
        self.bus.changed()

    def moves(self, who, t0, t1=INF):
        """Changes of one side's own drive with t0 < t < t1."""
        return [(t, low) for t, w, low in self.who if w == who and t0 < t < t1]

    def edges(self, t0, t1):
        """Level changes of the line with t0 < t < t1."""
        return [(t, v) for t, v in self.log if t0 < t < t1]


class Bus:
    """ATN, CLK and DATA. on_change (the chip bench) puts the models' drive on the pins; align
    (the chip bench) moves the models' actions to the falling edge of the chip's clock."""

    def __init__(self):
        self.ATN, self.CLK, self.DATA = (Line(self, n) for n in ("ATN", "CLK", "DATA"))
        self.lines = (self.ATN, self.CLK, self.DATA)
        self._event = Event()
        self.on_change = None
        self.align = None

    def changed(self):
        old, self._event = self._event, Event()
        old.set()
        if self.on_change:
            self.on_change()

    async def wait(self, us):
        if us > 0:
            await Timer(round(us * US), unit="ps")
        if self.align:
            await self.align()

    async def wait_since(self, t0, us):
        """Until `us` after the time t0 (ps)."""
        await self.wait(max(0, t0 + round(us * US) - now()) / US)

    async def until(self, cond, us=None):
        """Until cond() holds, at most `us`; False if it did not. On True the time is that of
        the change; a side acts on it only after a wait()."""
        end = None if us is None else now() + round(us * US)
        while not cond():
            if end is None:
                await self._event.wait()
            elif now() >= end:
                await self.wait(0)
                return False
            else:
                await First(self._event.wait(), Timer(end - now(), unit="ps"))
        return True

    def write_vcd(self, path):
        """The three lines as p0 = ATN, p1 = CLK, p2 = DATA in 10 ns steps, for sigrok-cli."""
        ev = sorted(((t, i, v) for i, ln in enumerate(self.lines) for t, v in ln.log), key=lambda e: e[:2])
        with open(path, "w", encoding="ascii") as f:
            f.write("$timescale 10 ns $end\n$scope module tb $end\n")
            f.write("".join(f"$var wire 1 {'abc'[i]} p{i} $end\n" for i in range(3)))
            f.write("$upscope $end\n$enddefinitions $end\n#0\n1a\n1b\n1c\n")
            for t, i, v in ev:
                f.write(f"#{t // 10_000}\n{v}{'abc'[i]}\n")
            f.write(f"#{now() // 10_000 + 1000}\n")


class Controller:
    """The Commodore 64: controller, talker and listener. `dut` names the side whose times and
    behaviour are judged. A broken exchange raises BusError; a time outside the table is added
    to `errors`. `wire` lists the bytes that went over the bus as (byte, attention, EOI)."""

    def __init__(self, bus, dut, tm=None, me="c64"):
        self.bus, self.dut, self.me = bus, dut, me
        self.tm = tm or c64()
        self.errors, self.stats, self.wire = [], {}, []
        self.t_acc = 0         # last data accepted
        self.t_clk_low = None  # turnaround: the device took CLK
        self.t_quiet = None    # the device has to be off the bus since then
        self.devices = []      # the other devices on the bus: they accept every command byte
        self.co = []           # those of them that listen together with the device under test

    # -- judging

    def bad(self, text):
        self.errors.append(f"{now() / US:.2f} us: {text}")

    def fail(self, text):
        raise BusError(f"{now() / US:.2f} us: {text}" + (f"; before that {self.errors}" if self.errors else ""))

    def check(self, sym, ps, what=""):
        us = ps / US
        self.stats.setdefault(sym, []).append(us)
        lo, hi = limits(sym, True)
        if not lo - 1e-3 <= us <= hi + 1e-3:
            self.bad(f"{sym} = {us:.2f} us, G p. 365 allows {lo} to {hi} us {what}")

    def summary(self):
        return " ".join(f"{s} {min(v):.2f}..{max(v):.2f}" for s, v in self.stats.items())

    def check_quiet(self):
        """No move of the device on CLK and DATA since it had to be off the bus."""
        if self.t_quiet is not None:
            for ln in (self.bus.CLK, self.bus.DATA):
                if ln.pulled(self.dut) or ln.moves(self.dut, self.t_quiet):
                    self.bad(f"the device drives {ln.name} although it is not addressed (G p. 303: off the bus)")
        self.t_quiet = None

    # -- one byte, the Commodore 64 is the talker (K ISOUR; G Figure 6-4)

    async def put(self, byte, eoi=False, atn=False, judge=True, cut=None):
        """Send one byte. judge=False: the device under test need not take part in this byte.
        cut=n: stop after n bits, with CLK low."""
        bus, tm, me, dut = self.bus, self.tm, self.me, self.dut
        CLK, DATA = bus.CLK, bus.DATA
        what = f"byte ${byte:02X}{' under attention' if atn else ''}{' with EOI' if eoi else ''}"
        await bus.wait_since(self.t_acc, tm.TBB)
        DATA.pull(me, False)
        if DATA.level or (judge and not DATA.pulled(dut)):
            self.fail(f"{what}: the listener does not hold DATA low before the talker is ready "
                      "(G Figure 6-4; K ISOUR: device not present)")
        CLK.pull(me, False)  # ready to send
        t_rts = now()
        if not CLK.level:
            self.fail(f"{what}: CLK is held low by {list(CLK.since)}")
        if not await bus.until(lambda: DATA.level, HANG):
            self.fail(f"{what}: no ready for data, DATA held low by {list(DATA.since)}")
        t_rfd = now()
        self.stats.setdefault("TH", []).append((t_rfd - t_rts) / US)
        if eoi:
            if not await bus.until(lambda: not DATA.level, HANG):
                self.fail(f"{what}: no EOI response")
            if not await bus.until(lambda: DATA.level, HANG):
                self.fail(f"{what}: DATA stays low after the EOI response")
            moves = DATA.moves(dut, t_rfd)
            if judge and [low for _, low in moves] != [True, False]:
                self.fail(f"{what}: the device moved DATA {len(moves)} times, not once low and high, for the EOI")
            if judge:
                # From the device's own release: with a second listener DATA rises later, and G does
                # not say from which of the two TYE counts. With one listener they are the same.
                own = max(t for t, low in DATA.moves(dut, t_rts - 1, moves[0][0]) if not low)
                self.check("TYE", moves[0][0] - own, what)
                self.check("TEI", moves[1][0] - moves[0][0], what)
            await bus.wait(tm.TRY)
        elif await bus.until(lambda: not DATA.level, tm.TNE):
            self.fail(f"{what}: DATA pulled low {(now() - t_rfd) / US:.1f} us after ready for data, but the "
                      f"talker starts within TNE (max. {TABLE['TNE'][2]} us)")
        t_send = now()
        CLK.pull(me, True)  # talker sending
        for i in range(8):
            if i == cut:
                return
            bit = (byte >> i) & 1  # LSB first
            await bus.wait(tm.TS / 2)
            DATA.pull(me, not bit)
            await bus.wait(tm.TS / 2)
            CLK.pull(me, False)  # data valid
            await bus.wait(tm.TV)
            if DATA.level != bit:
                self.fail(f"{what}: DATA is low during bit {i}, a 1 (K ISR01: data must be high)")
            CLK.pull(me, True)
            DATA.pull(me, False)
        t_end = now()
        if judge and DATA.moves(dut, t_send, t_end):
            self.bad(f"{what}: the listener drives DATA during the bits")
        if not await bus.until(lambda: DATA.pulled(dut) if judge else not DATA.level, TABLE["TF"][2]):
            self.fail(f"{what}: no data accepted within {TABLE['TF'][2]} us (G p. 365 note 3: frame error)")
        t_own = now()
        self.wire.append((byte, atn, eoi))
        if judge:
            self.check("TF", t_own - t_end, what)
        if not await bus.until(lambda: all(DATA.pulled(w) or DATA.moves(w, t_end)
                                           for w in (self.devices if atn else self.co)), TABLE["TF"][2]):
            self.fail(f"{what}: not accepted by the other listener")
        if atn and not judge:  # the device under test may take part as well, and nothing on the
            await bus.wait_since(t_end, TABLE["TF"][2])  # bus shows when it has accepted
        self.t_acc = now()
        if eoi and judge:
            await bus.wait_since(self.t_acc, TABLE["TFR"][0])
            rel = DATA.moves(dut, t_own)
            if rel and rel[0][0] - t_own < TABLE["TFR"][0] * US:
                self.check("TFR", rel[0][0] - t_own, what)

    async def write(self, data, eoi=True, judge=True):
        """A message to the listeners, the last byte with EOI (G p. 279, CIOUT and UNLSN)."""
        for k, byte in enumerate(data):
            await self.put(byte, eoi=eoi and k == len(data) - 1, judge=judge)

    # -- one byte, the Commodore 64 is a listener (K ACPTR; G Figure 6-4)

    async def get(self, accept=True, talker=None, co=None, cut=None):
        """Receive one byte: (byte, EOI). accept=False: never pull DATA low after it. talker: the
        side that sends (default the device under test). co: a second listener on the bus.
        cut=n: return None after n bits; cut="ready": as soon as the talker is ready to send."""
        bus, tm, me = self.bus, self.tm, self.me
        CLK, DATA = bus.CLK, bus.DATA
        talker = talker or self.dut
        what = f"byte {len(self.wire)} on the bus"
        if not await bus.until(lambda: CLK.level, HANG):
            self.fail(f"{what}: the talker never releases CLK (ready to send)")
        t_rts = CLK.log[-1][0]
        if self.t_clk_low is not None:
            self.check("TDA", t_rts - self.t_clk_low)
            self.t_clk_low = None
        else:
            self.check("TBB", t_rts - self.t_acc, what)
        if cut == "ready":
            await bus.wait(0)
            return None
        await bus.wait(tm.TH)
        if DATA.pulled(talker):
            self.fail(f"{what}: the talker itself holds DATA low when it is ready to send")
        DATA.pull(me, False)  # ready for data
        if not await bus.until(lambda: DATA.level, HANG):
            self.fail(f"{what}: DATA held low by {list(DATA.since)}")
        t_rfd = now()
        await bus.until(lambda: not CLK.level or (co and DATA.pulled(co)), tm.TYE)
        eoi = bool(CLK.level)
        if eoi:
            await bus.wait(0)
            DATA.pull(me, True)
            if await bus.until(lambda: not CLK.level, tm.TEI):
                self.fail(f"{what}: the talker starts during the EOI response")
            if co and not await bus.until(lambda: len(DATA.moves(co, t_rfd)) == 2, HANG):
                self.fail(f"{what}: no EOI response of the second listener")
            await bus.wait(0)
            DATA.pull(me, False)
            t_rfd = now()
            if not await bus.until(lambda: not CLK.level, HANG):
                self.fail(f"{what}: the talker does not start after the EOI response")
            self.check("TRY", now() - t_rfd, what)
        else:
            self.check("TNE", now() - t_rfd, what)
        value, t_fall = 0, now()
        for i in range(8):
            if i == cut:
                await bus.wait(0)
                return None
            if not await bus.until(lambda: CLK.level, HANG):
                self.fail(f"{what}: CLK stays low in bit {i}")
            t_rise = now()
            self.check("TS", t_rise - t_fall, f"{what}, bit {i}")
            if DATA.log and DATA.log[-1][0] == t_rise:
                self.bad(f"{what}: DATA changes together with the rise of CLK in bit {i}, not before it")
            value |= DATA.level << i  # LSB first
            if not await bus.until(lambda: not CLK.level, HANG):
                self.fail(f"{what}: CLK stays high in bit {i}")
            t_fall = now()
            self.check("TV", t_fall - t_rise, f"{what}, bit {i}")
            if DATA.edges(t_rise, t_fall):
                self.bad(f"{what}: DATA changes while CLK is high in bit {i}")
        self.wire.append((value, False, eoi))
        if not accept:
            return value, eoi
        await bus.wait(tm.TF)
        if tm.TF >= TABLE["TF"][1] and DATA.pulled(talker):
            self.bad(f"{what}: the talker still holds DATA low {tm.TF} us after the last bit")
        if CLK.level:
            self.fail(f"{what}: CLK is released before the byte is accepted")
        DATA.pull(me, True)  # data accepted
        self.t_acc = DATA.log[-1][0]  # the fall of the line, which a second listener can make first
        if co and not await bus.until(lambda: DATA.pulled(co) or DATA.moves(co, t_fall), TABLE["TF"][2]):
            self.fail(f"{what}: not accepted by the second listener within {TABLE['TF'][2]} us")
        if eoi:
            if await bus.until(lambda: CLK.level, max(0, TABLE["TFR"][0] - (now() - self.t_acc) / US)):
                self.check("TFR", CLK.log[-1][0] - self.t_acc, what)
            await bus.wait_since(self.t_acc, tm.TFR)
        return value, eoi

    async def read(self, limit=64, **kw):
        """Bytes up to the one with EOI, at most `limit`."""
        got = []
        while len(got) < limit and not (got and got[-1][1]):
            got.append(await self.get(**kw))
        return got

    # -- attention (G Figure 6-4 top and p. 365; K LIST1, SECND, TKSA, TKATN, UNLSN, UNTLK)

    async def attention(self, cmds, judge=None):
        """ATN low, then the command bytes. judge: per byte, whether the device under test has
        to take part (every device takes part in the first one, G p. 365)."""
        bus, tm, me, dut = self.bus, self.tm, self.me, self.dut
        self.check_quiet()
        self.t_clk_low = None
        await bus.wait_since(bus.ATN.log[-1][0] if bus.ATN.log else 0, ATN_HIGH)
        bus.ATN.pull(me, True)
        t0 = now()
        # a device that holds DATA low already gives no sign of its answer: it gets the whole TAT
        wait = TABLE["TAT"][2] if bus.DATA.pulled(dut) else tm.ATN_WAIT
        await bus.wait(tm.CLK_AFTER_ATN)
        bus.CLK.pull(me, True)
        bus.DATA.pull(me, False)
        if not await bus.until(lambda: bus.DATA.pulled(dut), TABLE["TAT"][2] - (now() - t0) / US):
            self.fail(f"DATA not pulled low within {TABLE['TAT'][2]} us of ATN low (G p. 365 note 1: "
                      "device not present)")
        self.check("TAT", max(0, bus.DATA.since[dut] - t0))
        if not await bus.until(lambda: not bus.CLK.pulled(dut), TABLE["TAT"][2] - (now() - t0) / US):
            self.fail(f"the device still holds CLK low {TABLE['TAT'][2]} us after ATN low")
        if not await bus.until(lambda: all(bus.DATA.pulled(w) for w in self.devices), TABLE["TAT"][2]):
            self.fail("no answer to ATN from the other device")
        await bus.wait_since(now(), AFTER_ANSWER)
        await bus.wait_since(t0, wait)
        for k, cmd in enumerate(cmds):
            await self.put(cmd, atn=True, judge=judge[k] if judge else True)
        await bus.wait_since(self.t_acc, tm.TR)

    async def listen(self, device, sa=None, judge=None):
        """LISTEN and secondary address; then the Commodore 64 is the talker, CLK low."""
        await self.attention([LISTEN | device] + ([] if sa is None else [sa]), judge)
        self.bus.ATN.pull(self.me, False)

    async def talk(self, device, sa=None, judge=None):
        """TALK and secondary address, then the turnaround (Figure 6-4 bottom; K TKATN)."""
        bus, me = self.bus, self.me
        await self.attention([TALK | device] + ([] if sa is None else [sa]), judge)
        bus.DATA.pull(me, True)
        bus.ATN.pull(me, False)
        await bus.wait(self.tm.TTK)
        early = [w for w in bus.CLK.since if w != me]
        bus.CLK.pull(me, False)
        t0 = now()
        if early:
            self.bad(f"{early} pulls CLK low before the controller has released it (TDC below 0)")
        if not await bus.until(lambda: not bus.CLK.level, HANG):
            self.fail("the device does not acknowledge that it is now the talker (CLK low)")
        self.check("TDC", now() - t0)
        self.t_clk_low = now()

    async def gone(self, t0):
        """The device is not addressed any more: it lets go of CLK and DATA within OFF_BUS of t0
        and leaves them alone from then on (G p. 303: UNLISTEN tells the listening devices "to get
        off the serial bus so it can be used for other purposes")."""
        lines = (self.bus.CLK, self.bus.DATA)
        if not await self.bus.until(lambda: not any(ln.pulled(self.dut) for ln in lines), OFF_BUS - (now() - t0) / US):
            self.bad(f"the device still pulls {[ln.name for ln in lines if ln.pulled(self.dut)]} {OFF_BUS} us "
                     "after ATN rose, although it is not addressed (G p. 303: off the bus)")
        self.t_quiet = now()

    async def off(self, cmd, watch=False):
        """One command after which the device under test is not addressed. CLK and DATA are
        released 60 us after ATN (K DLADLH: "DELAY APPROX 60 US"). watch: CLK stays low until the
        device has let go of DATA, so that a device that still listens is seen: it holds DATA low
        as long as the talker is not ready to send."""
        await self.attention([cmd])
        self.bus.ATN.pull(self.me, False)
        t0 = now()
        if watch:
            await self.gone(t0)
        await self.bus.wait_since(t0, 60)
        self.release()
        if not watch:
            await self.gone(t0)

    async def unlisten(self, watch=False):
        await self.off(UNLISTEN, watch)

    async def untalk(self, watch=False):
        await self.off(UNTALK, watch)

    def release(self):
        for ln in self.bus.lines:
            ln.pull(self.me, False)


class HostLink:
    """The host of a model device: the reports, two of which wait in the device while the host
    does not read (as in the chip's FIFO of four bytes), and the bytes to send."""

    def __init__(self, bus, addr):
        self.bus, self.addr = bus, addr
        self.rx, self.waiting, self.tx = [], [], []
        self.paused = False
        self.lossy = False

    def pause(self, on):
        self.paused = on
        if not on:
            self.rx += self.waiting
            del self.waiting[:]
            self.bus.changed()

    async def report(self, tag, byte):
        if self.paused:
            if self.lossy and len(self.waiting) >= 2:
                return
            await self.bus.until(lambda: len(self.waiting) < 2)
        (self.waiting if self.paused else self.rx).append((tag, byte))

    def queue(self, data, eoi=True):
        self.tx += [(int(eoi and k == len(data) - 1), b) for k, b in enumerate(data)]
        self.bus.changed()


class Device:
    """Reference device: talker and listener with one device address. It only reacts to the
    lines. `fault` plants one error, for the controls of the tests. follow: give the EOI response
    together with this other listener, from its fall of DATA at the latest to its release."""

    def __init__(self, bus, who, link, tm=None, fault=None, follow=None):
        self.bus, self.who, self.link = bus, who, link
        self.tm = tm or external()
        self.fault, self.follow = fault, follow
        self.listening = self.talking = False
        self.phase = None
        self.task = cocotb.start_soon(self._run())

    def stop(self):
        for t in (self.task, self.phase):
            if t:
                t.cancel()
        self.bus.CLK.pull(self.who, False)
        self.bus.DATA.pull(self.who, False)

    async def _run(self):
        bus, me = self.bus, self.who
        while True:
            await bus.until(lambda: not bus.ATN.level)
            if self.phase and not (self.fault == "deaf_talker" and self.talking):
                self.phase.cancel()
                bus.CLK.pull(me, False)
            await bus.wait(self.tm.TAT)
            bus.DATA.pull(me, True)
            await self._commands()
            self.phase = cocotb.start_soon(self._data())

    async def _commands(self):
        bus = self.bus
        mine = None
        while True:
            # CLK is still high when ATN falls: ready to send is the rise after that
            await bus.until(lambda: not bus.CLK.level or bus.ATN.level)
            await bus.until(lambda: bus.CLK.level or bus.ATN.level)
            if bus.ATN.level:
                return
            byte, _ = await self._receive()
            addr = self.link.addr
            if byte == UNLISTEN:
                self.listening = self.listening and self.fault == "no_unlisten"
                mine = None
            elif byte == UNTALK:
                self.talking, mine = False, None
            elif byte & 0xE0 == LISTEN:
                mine = R_LISTEN_SA if byte & 0x1F == addr or self.fault == "any_address" else None
                self.listening = self.listening or mine is not None
            elif byte & 0xE0 == TALK:
                mine = R_TALK_SA if byte & 0x1F == addr else None
                self.talking = mine is not None  # G p. 362: only one device can TALK at a time
            elif mine is not None:
                await self.link.report(mine, byte)

    async def _receive(self):
        """One byte; CLK is high (the talker is ready to send) and this device holds DATA."""
        bus, tm, me = self.bus, self.tm, self.who
        CLK, DATA = bus.CLK, bus.DATA
        await bus.wait(tm.TH)
        DATA.pull(me, False)
        t_rfd = now()
        if self.fault != "own_release":
            await bus.until(lambda: DATA.level)
        # own_eoi is no error: TYE from the own release for this ready to send (see Controller.put)
        t_rfd = max(t_rfd, CLK.log[-1][0]) if self.fault == "own_eoi" else now()
        eoi = False
        if self.fault == "no_eoi_response":
            await bus.until(lambda: not CLK.level)
        else:
            await bus.until(lambda: not CLK.level or (self.follow and DATA.pulled(self.follow)),
                            tm.TYE - (now() - t_rfd) / US)
            eoi = bool(CLK.level)
        if eoi:
            await bus.wait(0)
            DATA.pull(me, True)
            await bus.wait(tm.TEI)
            if self.follow:
                await bus.until(lambda: len(DATA.moves(self.follow, t_rfd)) >= 2, HANG)
                await bus.wait(0)
            DATA.pull(me, False)
            await bus.until(lambda: not CLK.level)
        byte = 0
        for i in range(8):
            await bus.until(lambda: CLK.level)
            bit = DATA.level
            await bus.until(lambda: not CLK.level)
            if self.fault == "late_sample":
                await Timer(1, unit="us")
                bit = DATA.level
            byte |= bit << (7 - i if self.fault == "msb_first" else i)
        await bus.wait(tm.TF)
        DATA.pull(me, True)
        return byte, eoi

    async def _data(self):
        bus, me = self.bus, self.who
        if self.talking:
            bus.DATA.pull(me, False)
            await self._talk()
        elif self.listening:
            await self._listen()
        else:
            bus.DATA.pull(me, False)

    async def _listen(self):
        bus, me = self.bus, self.who
        eoi = False
        while not eoi:
            await bus.until(lambda: bus.CLK.level)
            byte, eoi = await self._receive()
            t_acc = now()
            await self.link.report(R_EOI if eoi and self.fault != "eoi_not_reported" else R_DATA, byte)
            if eoi:
                await bus.wait_since(t_acc, self.tm.TFR)
                bus.DATA.pull(me, False)  # system line release

    async def _talk(self):
        bus, tm, me, link = self.bus, self.tm, self.who, self.link
        CLK, DATA = bus.CLK, bus.DATA
        if self.fault == "no_turnaround":
            return
        await bus.until(lambda: CLK.level)
        await bus.wait(tm.TDC)
        CLK.pull(me, True)
        await bus.wait(tm.TDA)
        while True:
            await bus.until(lambda: link.tx)
            await bus.wait(0)
            last, byte = link.tx[0]
            CLK.pull(me, False)  # ready to send
            await bus.until(lambda: DATA.level)
            if last and self.fault != "no_eoi_sent":
                await bus.until(lambda: not DATA.level)
                await bus.until(lambda: DATA.level)
                await bus.wait(tm.TRY)
            else:
                await bus.wait(tm.TNE)
            CLK.pull(me, True)
            for i in range(8):
                bit = (byte >> (7 - i if self.fault == "msb_first_sent" else i)) & 1
                await bus.wait(tm.TS if self.fault == "data_with_clock" else tm.TS / 2)
                DATA.pull(me, not bit)
                if self.fault != "data_with_clock":
                    await bus.wait(tm.TS / 2)
                CLK.pull(me, False)
                await bus.wait(tm.TV)
                CLK.pull(me, True)
                DATA.pull(me, False)
            if not await bus.until(lambda: not DATA.level, TABLE["TF"][2]) and self.fault != "no_frame_error":
                self.talking = False
                await link.report(R_FRAME_ERROR, byte)
                CLK.pull(me, False)
                return
            t_acc = now()
            link.tx.pop(0)
            if last:
                await bus.wait(tm.TFR)
                CLK.pull(me, False)
                self.talking = False  # the message is over
                return
            await bus.wait_since(t_acc, tm.TBB)
