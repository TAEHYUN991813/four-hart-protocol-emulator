# M-Bus 링크 계층의 상대 장치 모형: level converter 뒤 논리 신호로 말하는 master, 칩 없이 맞춰 볼 때 쓰는 slave, 두 선을 잇는 converter
# SPDX-License-Identifier: Apache-2.0
"""Model of an M-Bus master and of an M-Bus slave, on the two logic lines between a level
converter and the slave's processor. Written from one source, not from a firmware:

  "The M-Bus: A Documentation", Rev. 4.8, M-Bus Usergroup, 88 pages, file MBDOC48.PDF of
  m-bus.com (docs/sources.tsv, pick mbus). "p." below is its page number, "5.4" a section.

What the model takes from it:
- p.14, 4.1: mark is 1, space is 0; the quiescent state of the bus is mark (p.15). p.15: only
  one direction at a time (half duplex).
- p.19, 4.4 (transceiver TSS721): a space on the bus gives 0 on its TX pin, a processor sends a
  space with 0 on its RX pin (the pins RXI and TXI are the inverted ones, not used here), and
  "the signal on the RX(I) pins is echoed on the TX(I) pins": the slave hears itself.
- p.21, 5.1 and Fig. 12: a character is a start bit (space), 8 data bits LSB first, an even
  parity bit and a stop bit (mark), 11 bits; "there must be no pauses within a telegram, not
  even after a stop bit". p.21: 300 to 9600 Baud.
- p.22, 5.2, Fig. 13: single character E5h; short frame 10h C A CS 16h; long frame 68h L L 68h
  C A CI data CS 16h; control frame = long frame without data, L = 3. p.23: L = data + 3.
- p.25, Check Sum: the arithmetical sum without the carry digits, over C and A (short frame,
  p.22) or over what L counts (long and control frame, p.23).
- p.24, Table 1: SND_NKE 40h, REQ_UD2 5Bh or 7Bh, SND_UD 53h or 73h, RSP_UD 08h (ACD = DFC = 0).
- p.24, A field: 254 is answered by every slave with its own address, 255 by none.
- p.25, 5.4: the slave answers between 11 bit times and 330 bit times + 50 ms after a valid
  telegram. p.26: the master waits (330 bit periods + 50 ms) for an answer, then repeats the
  same telegram; the idle time is at least 33 bit periods.
- p.26, faults: start, parity and stop bit of each character, start character, check sum and
  stop character of each telegram; a telegram with a fault gets no answer.

What the source leaves open, and the choice made here (also in the head of test_mbus.py):
- No figure for the accuracy of a bit: chapter 5 (p.21) points to WG4N86R2.DOC, which was not
  among the files of m-bus.com/downloads on 2026-12-23. GRID_TOL below is this model's own
  figure.
- The 11 bit times are counted from the end of the last stop bit to the start edge of the
  answer: before that end the telegram has not been received.
- No figure for the shortest time between an answer and the next telegram of the master. The
  model waits IDLE_BITS, the only idle time the source names.
"""
from collections import namedtuple

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

TX, RX = 0, 1  # chip pins: P0 is the slave's output (RX pin of a TSS721), P1 its input (TX pin)

CHAR_BITS = 11            # p.21, 5.1, Fig. 12: start, 8 data, parity, stop
REPLY_MIN_BITS = 11       # p.25, 5.4: "between 11 bit times and
REPLY_MAX_BITS = 330      #             (330 bit times + 50ms)"
REPLY_MAX_PS = 50 * 10**9
IDLE_BITS = 33            # p.26, 5.4: "idle time" of at least 33 bit periods
FAST, MIDDLE, SLOW = 9600, 2400, 300  # Baud: p.21, 5 ("between 300 and 9600"); p.45, 6.4.1, Fig. 24
TICK_PS = 40000           # the chip's timer step: it cannot place a bit time closer than this
GRID_TOL = 1 / 16         # of a bit, own figure (see above): an edge of the answer against its bit grid

E5 = 0xE5                 # p.22, Fig. 13: single character, the acknowledgement
SHORT, LONG, STOP = 0x10, 0x68, 0x16          # p.22, Fig. 13: start and stop characters
SND_NKE, SND_UD, RSP_UD = 0x40, 0x53, 0x08    # p.24, Table 1
REQ_UD2 = {0: 0x5B, 1: 0x7B}                  # p.24, Table 1: C field by FCB, with FCV = 1
TEST_ADDR, BROADCAST = 0xFE, 0xFF             # p.24, A field: all answer / none answers

# A character on the line. start: the part of the start bit that is a space (1 = all of it);
# flip_parity: the parity bit inverted; stop: level of the stop bit. The defaults are fault free.
Char = namedtuple("Char", "byte start flip_parity stop", defaults=(1, False, 1))


def now():
    return get_sim_time("ps")


def hexs(chars):
    return " ".join("--" if c is None else f"{c:02X}" for c in chars)


def checksum(fields):
    """p.25: arithmetical sum "without taking carry digits into account"."""
    return sum(fields) & 0xFF


def short_frame(c, a):
    """p.22, Fig. 13."""
    return [SHORT, c, a, checksum([c, a]), STOP]


def long_frame(c, a, ci, data=()):
    """p.22, Fig. 13 and p.23; without data it is the control frame (L = 3)."""
    fields = [c, a, ci, *data]
    assert len(fields) <= 255
    return [LONG, len(fields), len(fields), LONG, *fields, checksum(fields), STOP]


def parse(chars):
    """The telegram checks of p.26: start characters, equal L fields, L + 6 characters, check
    sum, stop character. Returns (C, A, CI or None, data), or None for a faulty telegram."""
    n = len(chars)
    if n == 5 and chars[0] == SHORT:
        fields = chars[1:3]
    elif n >= 9 and chars[0] == LONG == chars[3] and chars[1] == chars[2] == n - 6:
        fields = chars[4:-2]
    else:
        return None
    if chars[-2] != checksum(fields) or chars[-1] != STOP:
        return None
    return fields[0], fields[1], (fields[2] if n > 5 else None), fields[3:]


def levels(char):
    """(level, length in bits) of a character, p.21 and Fig. 12."""
    data = [(char.byte >> i) & 1 for i in range(8)]  # LSB first
    parity = sum(data) % 2 ^ char.flip_parity        # even parity over data and parity bit
    return [(0, char.start), (1, 1 - char.start), *[(v, 1) for v in data], (parity, 1), (char.stop, 1)]


async def until(t):
    dt = round(t - now())
    if dt > 0:
        await Timer(dt, unit="ps")


class Converter:
    """The TSS721 seen from the slave's processor (p.19): the slave's input P1 shows what the
    master sends and the slave's own spaces."""

    def __init__(self, b):
        self.b, self.level = b, 1
        self._drive()
        self.task = cocotb.start_soon(self._echo())

    def _drive(self):
        self.b.drive(RX, self.level & self.b.level(TX))

    def master(self, level):
        self.level = level
        self._drive()

    async def _echo(self):
        while True:
            await self.b.line(TX).value_change
            self._drive()


class Master:
    """The master: sends telegrams on P1, records every edge of P0 and judges the answers."""

    def __init__(self, b, baud, log):
        self.b, self.log, self.baud = b, log, baud
        self.bit = 1e12 / baud
        self.limit = REPLY_MAX_BITS * self.bit + REPLY_MAX_PS
        self.conv = Converter(b)
        self.edges = []  # time in ps of every edge of P0
        self.seen = 0    # edges that belong to an accepted answer
        self.end = now()  # end of the last telegram on the bus, in either direction
        self.task = cocotb.start_soon(self._record())

    async def _record(self):
        while True:
            await self.b.line(TX).value_change
            self.edges.append(now())

    def close(self):
        self.task.cancel()
        self.conv.task.cancel()

    def _quiet(self, what):
        assert len(self.edges) == self.seen and self.b.level(TX) == 1, (
            f"{what}: the slave sends where no answer is due")

    async def idle(self, bits=IDLE_BITS, ps=0, what="idle"):
        """Mark from the end of the last telegram; the slave must keep its line at mark."""
        await until(self.end + bits * self.bit + ps)
        self._quiet(what)

    async def send(self, telegram, what):
        """A telegram without pauses. An item is a byte or a Char with a fault."""
        self._quiet(what)
        t0, n = now(), 0
        for item in telegram:
            for level, length in levels(item if isinstance(item, Char) else Char(item)):
                if length:
                    self.conv.master(level)
                    n += length
                    await until(t0 + n * self.bit)
        self.conv.master(1)
        self.end = t0 + n * self.bit
        self._quiet(what + ", while the master is sending")

    async def receive(self, what):
        """The answer: its characters, sampled in the middle of each bit. Checked on the way:
        the answer time (p.25), start, parity and stop bit (p.26), no pause between two
        characters (p.21), and every edge on the bit grid of its character."""
        line, bit, asked = self.b.line(TX), self.bit, self.end
        while self.b.level(TX):
            left = round(asked + self.limit - now())
            assert left > 0, f"{what}: no answer within 330 bit times + 50 ms"
            await First(line.value_change, Timer(left, unit="ps"))
        starts, chars = [now()], []
        while len(starts) > len(chars):
            s, v = starts[-1], []
            for i in range(CHAR_BITS):
                await until(s + (i + 0.5) * bit)
                v.append(self.b.level(TX))
            byte = sum(x << i for i, x in enumerate(v[1:9]))
            name = f"{what}: character {len(chars)} of the answer ({byte:02X}h)"
            assert v[0] == 0, f"{name}: start bit"
            assert sum(v[1:10]) % 2 == 0, f"{name}: parity"
            assert v[10] == 1, f"{name}: stop bit"
            chars.append(byte)
            while self.b.level(TX) and now() < s + (CHAR_BITS + 2) * bit - 1:
                await First(line.value_change, Timer(round(s + (CHAR_BITS + 2) * bit - now()), unit="ps"))
            if not self.b.level(TX):
                starts.append(now())
        self.end = starts[-1] + CHAR_BITS * bit
        delay = starts[0] - asked
        # one timer step for each of the 11 bits: the chip's bit time is the nearest step
        assert delay >= REPLY_MIN_BITS * (bit - TICK_PS), (
            f"{what}: the answer starts {delay / bit:.3f} bit times after the telegram, under 11")
        worst = 0.0
        for k, (s, nxt) in enumerate(zip(starts, starts[1:]), 1):
            off = (nxt - s) / bit - CHAR_BITS
            assert abs(off) <= GRID_TOL, f"{what}: {off:+.3f} bit times between characters {k - 1} and {k}"
            worst = max(worst, abs(off))
        for t in self.edges[self.seen:]:
            x = (t - max(s for s in starts if s <= t)) / bit
            worst = max(worst, abs(x - round(x)))
            assert abs(x - round(x)) <= GRID_TOL, f"{what}: an edge {x:.3f} bit times after its start edge"
        self.seen = len(self.edges)
        self.log.info(f"MBUS {self.baud} Bd {what}: {hexs(chars)}, {delay / bit:.2f} bit times "
                      f"({delay / 1e9:.3f} ms) after the telegram, edges within {worst:.4f} bit")
        return chars

    async def ask(self, telegram, answer, what, last=False):
        """Telegram, answer (every character), then the idle time. last: nothing follows, so
        the mark of two bit times that ends receive() is enough (the long 300 Baud run)."""
        await self.send(telegram, what)
        got = await self.receive(what)
        assert got == [E5] or parse(got), f"{what}: {hexs(got)} is no valid telegram (p.26)"
        assert got == list(answer), f"{what}: answer {hexs(got)}, expected {hexs(answer)}"
        self._quiet(what + ", after the answer")
        if not last:
            await self.idle(what=what + ", after the answer")

    async def ignored(self, telegram, what, bits=IDLE_BITS, ps=0):
        """Telegram that must get no answer. The master goes on after the idle time; an answer
        that comes later still is seen by the next step, which finds edges it does not expect."""
        await self.send(telegram, what)
        await self.idle(bits, ps, what)
        self.log.info(f"MBUS {self.baud} Bd {what}: no answer")


class Slave:
    """The slave of the source, in place of the chip on the same two pins. delay_bits and
    delay_ps set its answer time; bug names one planted error (BUGS)."""

    def __init__(self, b, baud, addr, ci, data, delay_bits=12, delay_ps=0, bug=None):
        assert bug is None or bug in BUGS, bug
        self.b, self.bit, self.addr, self.ci, self.data, self.bug = b, 1e12 / baud, addr, ci, list(data), bug
        self.delay = delay_bits * self.bit + delay_ps
        self.fcb = None
        if bug == "answers_after_10_bits":
            self.delay = 10 * self.bit
        if bug == "answers_too_late":
            self.delay = REPLY_MAX_BITS * self.bit + REPLY_MAX_PS + self.bit
        b.drive(TX, 1)
        self.task = cocotb.start_soon(self._run())

    def close(self):
        self.task.cancel()
        self.b.drive(TX, None)

    async def _char(self, first):
        """(byte or None for a fault, end of the character), or (None, None) when the line stays
        at mark for a character time inside a telegram: no pauses are allowed there (p.21)."""
        line, bit = self.b.line(RX), self.bit
        while self.b.level(RX):
            if first or self.bug == "waits_for_the_rest":
                await line.value_change
            else:
                t = Timer(round(CHAR_BITS * bit), unit="ps")
                if await First(line.value_change, t) is t:
                    return None, None
        s, v = now(), []
        for i in range(CHAR_BITS):
            await until(s + (i + 0.5) * bit)
            v.append(self.b.level(RX))
        good = ((v[0] == 0 or self.bug == "no_start_bit_check")
                and (sum(v[1:10]) % 2 == 0 or self.bug == "no_parity_check")
                and (v[10] == 1 or self.bug == "no_stop_bit_check"))
        byte = sum(x << i for i, x in enumerate(v[1:9]))
        return (byte if good else None), s + CHAR_BITS * bit

    async def _resync(self):
        """After a fault: the next telegram starts after a character time of mark."""
        while True:
            t = Timer(round(CHAR_BITS * self.bit), unit="ps")
            if await First(self.b.line(RX).value_change, t) is t and self.b.level(RX):
                return

    async def _telegram(self):
        """(characters, end) of a telegram without character faults, else None."""
        chars, need = [], 1
        while len(chars) < need:
            byte, end = await self._char(first=not chars)
            if byte is None:
                if self.bug != "waits_for_the_rest" or end is None:
                    await self._resync()
                return None
            if not chars and self.bug == "no_start_character_check":
                byte = SHORT
            chars.append(byte)
            if len(chars) == 1:
                need = {SHORT: 5, LONG: 4}.get(byte, 0)
                if not need:
                    if self.bug not in ("waits_for_the_rest", "looks_for_10h_anywhere"):
                        await self._resync()
                    return None
                if byte == LONG and self.bug == "looks_for_10h_anywhere":
                    return None
            elif len(chars) == 4 and chars[0] == LONG:
                if chars[1] != chars[2] or chars[3] != LONG or chars[1] < 3:
                    await self._resync()
                    return None
                need = chars[1] + 6
        return chars, end

    def _answer(self, chars):
        """The telegram the slave answers with, or None."""
        if len(chars) == 5 and self.bug == "no_checksum_check":
            chars[3] = checksum(chars[1:3])
        if len(chars) == 5 and self.bug == "no_stop_character_check":
            chars[4] = STOP
        t = parse(chars)
        if t is None or t[2] is not None:  # long and control frames to a slave are optional (p.26)
            return None
        c, a = t[:2]
        mine = {self.addr, TEST_ADDR}
        if self.bug == "answers_255":
            mine.add(BROADCAST)
        if self.bug == "answers_0":
            mine.add(0)
        if a not in mine and self.bug != "no_address_check":
            return None
        if c == SND_NKE:
            self.fcb = None
            return [E5]
        if c not in REQ_UD2.values():
            return None
        if self.bug == "silent_on_a_repeated_fcb" and c == self.fcb:
            return None
        if self.bug == "knows_7Bh_only" and c != REQ_UD2[1]:
            return None
        self.fcb = c
        out = long_frame(RSP_UD, a if self.bug == "answers_with_address_254" else self.addr, self.ci, self.data)
        if self.bug == "checksum_with_l_field":
            out[-2] = checksum(out[1:2] + out[4:-2])
        return out

    async def _run(self):
        while True:
            got = await self._telegram()
            out = got and self._answer(got[0])
            if not out:
                continue
            t0, n = got[1] + self.delay, 0
            bit = self.bit * (1.02 if self.bug == "bits_2_percent_long" else 1)
            for byte in out:
                if self.bug == "msb_first":
                    byte = int(f"{byte:08b}"[::-1], 2)
                for level, length in levels(Char(byte, flip_parity=self.bug == "odd_parity")):
                    if length:
                        await until(t0 + n * bit)
                        self.b.drive(TX, level)
                        n += length
                if self.bug == "pause_after_stop_bit":
                    n += 0.5
            await until(t0 + n * bit)
            self.b.drive(TX, 1)


# Planted errors of the slave model and the case of test_mbus.py that must catch each one
# (test_mbus_model_bugs runs them).
BUGS = {
    "answers_after_10_bits": "snd_nke",
    "answers_too_late": "snd_nke",
    "odd_parity": "snd_nke",
    "msb_first": "snd_nke",
    "bits_2_percent_long": "snd_nke",
    "pause_after_stop_bit": "rsp_fixed",
    "checksum_with_l_field": "rsp_variable",
    "silent_on_a_repeated_fcb": "fcb",
    "knows_7Bh_only": "fcb",
    "no_address_check": "addresses",
    "answers_0": "addresses",
    "answers_255": "addresses",
    "answers_with_address_254": "addresses",
    "no_start_bit_check": "faults",
    "no_parity_check": "faults",
    "no_stop_bit_check": "faults",
    "no_start_character_check": "faults",
    "no_checksum_check": "faults",
    "no_stop_character_check": "faults",
    "looks_for_10h_anywhere": "foreign_telegram",
    "waits_for_the_rest": "repeat_after_time_limit",
}
