# Tessel-4 노드의 간단한 모형: 컴퓨터의 명령을 프레임으로 보내고, 답을 읽어 다시 보내거나 보고
"""class Node(side, pc) works from the moment it is made. pace chooses the times that the text leaves open: "usual", "fast"
(the shortest and earliest ones), "slow" (the longest and latest ones) or "random" (anything between them, fixed seed).

Three parts work side by side: one reads the commands, one runs the wires, one hands over the reports. At the usual pace the
next command waits in the queue of the chip until the report before it is handed over, as in a simple program. At the other
paces the node reads ahead: only so does it know when a byte was received, and can use the times of sections 5 and 7 up.

fault is a name out of FAULTS: the node then does this one thing wrong on purpose. The environment variables NODE_PACE and
NODE_FAULT change the defaults, so that ./run model can show how the tests of the chip take a slow or a wrong node."""
import os
import random

import cocotb
from cocotb.queue import Queue
from cocotb.triggers import Event, First, SimTimeoutError, Timer, with_timeout
from cocotb.utils import get_sim_time

CK, D = 0, (1, 2, 3, 4)          # P0 = CK, P1 = D0, P2 = D1, P3 = D2, P4 = D3
KEEP = "keep"

TIMES = {                        # ns: the shortest, a usual one, the longest
    "high": (4900, 5000, 5100),
    "low": (4900, 5000, 5100),
    "change": (800, 1000, 1140),            # rising edge to the first data wire
    "spread": (0, 0, 60),                   # first data wire to the last
    "resend": (30_000, 40_000, 100_000),    # last falling edge to the next attempt
    "start": (0, 20_000, 499_900),          # E to the first rising edge; the node sees a byte up to 40 ns late
    "report": (0, 20_000, 499_900),         # cause to report
}


def now():
    return round(get_sim_time("ns"))


def crc(data):
    """The register of the text, turned round: it shifts to the right, and its bits are reversed at the end."""
    r = 0x1F
    for byte in data:
        for i in range(8):
            r = r >> 1 ^ (0x17 if (r ^ byte >> i) & 1 else 0)
    return int(f"{r:05b}"[::-1], 2)


def table(payload):
    """Row by row in, column by column out."""
    rows = [payload[i:i + 8] for i in range(0, len(payload), 8)]
    return [row[c] for c in range(8) for row in rows if c < len(row)]


def ring_sum(payload):
    """Modulo 255: the carry comes back in, and 0xFF is another 0."""
    s = 0
    for b in payload:
        s += b
        s = (s & 0xFF) + (s >> 8)
    return 0 if s == 0xFF else s


def build(payload, seq, attempt=1):
    head = [len(payload), seq]
    return head + [crc(head)] + table(payload) + [ring_sum(payload)]


def cut(frame):
    """The nibbles in the order of the slots."""
    return [x for byte in frame for x in (byte & 15, byte >> 4)]


class Job:
    """One command on its way through the node."""

    def __init__(self, first, n, payload, bad):
        self.first, self.n, self.payload, self.bad, self.came = first, n, payload, bad, now()
        self.over, self.told = Event(), Event()      # the wires are done with it (a bad one: with the next good one), it is reported
        self.ok, self.tries, self.fall, self.waited = False, 0, 0, False


class Node:
    tries, window, closing, max_len, first_seq = 4, 20, 1, 64, 0
    power_wait, byte_wait, after_ok, take_wait, idle, idle_waited, spacing = 1_000_000, 5_000, 30_000, 0, 0, 0, 0
    ck_rest, ck_open, data_rest, release_slot, release_change, open_ones, ones_first = 0, None, None, 0, None, False, None
    bad_flips, bad_clears, bad_takes, stall, patience, drops, patient, tidy = False, False, 0, None, None, False, None, False
    read_at, hasty, last_counts, hears_rest, start_pulse, pause_late, pause_first = None, False, False, False, False, False, None
    rest_high, closing_after_wrong = False, True
    build, cut = staticmethod(build), staticmethod(cut)

    def __init__(self, side, pc, pace=None, fault=None, **other):
        self.side, self.pc = side, pc
        self.pace = pace or os.environ.get("NODE_PACE") or "usual"
        self.ahead = self.pace != "usual"
        self.times, self.dice = dict(TIMES), random.Random(1)
        fault = fault or os.environ.get("NODE_FAULT")
        for name, value in {**(FAULTS[fault][1] if fault else {}), **other}.items():
            if name in TIMES:
                self.times[name] = (value,) * 3
            else:
                setattr(self, name, value)
        self.last_fall, self.ready = now(), now() + self.power_wait
        self.frames, self.reports, self.held, self.wrong = Queue(), Queue(), None, False
        for part in (self._read_commands(), self._run_wires(), self._report()):
            cocotb.start_soon(part)

    # ---- what a wrong node does in another way

    def listens(self, w, attempt):
        return 1 <= w <= 20

    def verdict(self, nibble, seq, w):
        """True: acknowledged, False: failed, None: read on."""
        return None if nibble == 15 else nibble == (9 if seq else 6)

    def fail_pause(self, wrong, waiting):
        """wrong: the last answer was a wrong one, not a lost one. waiting: another command is there already."""
        return 1_000_000

    def next_seq(self, seq, ok):
        return seq ^ 1

    def outcome(self, ok, tries):
        return [0x10, tries] if ok else [0x11, 4]

    def complaint(self, first, n):
        return [0x1F, first if n is None else n]

    def is_bad(self, first, n):
        return first != 1 if n is None else not 1 <= n <= self.max_len

    # ---- time and wires

    def _t(self, name):
        low, usual, high = self.times[name]
        return {"fast": low, "usual": usual, "slow": high}.get(self.pace) if self.pace != "random" else self.dice.randrange(low, high + 1, 20)

    async def _until(self, t):
        if t > now():
            await Timer(t - now(), "ns")

    async def _take(self):
        await self._until(now() + self.take_wait)
        return await self.pc.take()

    async def _give(self, data):
        """Hands over a report. True: it had to wait for the computer."""
        begin = now()
        for i, byte in enumerate(data):
            while self.pc._back and (self.patient == "byte" or self.patient == "report" and i == 0):
                await Timer(1, "us")
            if not (self.drops and len(self.pc._back) >= 4):
                await self.pc.give([byte])
        return now() > begin

    def _read(self):
        return sum((str(self.side.line(p).value) == "1") << i for i, p in enumerate(D))

    def _change(self, rise, data):
        """When each data wire changes in this slot."""
        what = "start" if self.held is None else "end" if data is None else "frame"
        if self.ones_first == what:
            ones = data if what == "start" else self.held
            return sorted((rise + (800 if ones >> i & 1 else 1200), i, pin) for i, pin in enumerate(D))
        t, spread = rise + (data is None and self.release_change or self._t("change")), self._t("spread")
        return [(t + spread * i // 3, i, pin) for i, pin in enumerate(D)]

    async def _slot(self, data=KEEP):
        """One slot from its rising edge to its end; returns the nibble on the wires at the falling edge."""
        rise = now()
        self.side.drive(CK, 1)
        if data != KEEP:
            for t, i, pin in self._change(rise, data):
                await self._until(t)
                self.side.drive(pin, None if data is None or self.open_ones and data >> i & 1 else data >> i & 1)
            self.held = data
        early = None
        if self.hasty and data == KEEP:
            await First(Timer(4, "us"), *[self.side.line(p).value_change for p in D])
            early = self._read()
        elif self.read_at:
            await self._until(rise + self.read_at)
            early = self._read()
        if self.ck_open:
            await self._until(rise + self.ck_open)
            self.side.drive(CK, None)
        await self._until(rise + self._t("high"))
        self.side.drive(CK, 0)
        self.last_fall, nibble = now(), self._read()
        await self._until(self.last_fall + self._t("low"))
        return nibble if early is None else early

    # ---- the three parts of the node

    async def _read_commands(self):
        """Reads the commands, notes when the last byte of each was received, and passes them on."""
        if self.pause_first == "power":
            await self._until(self.ready)
        while True:
            first, n, payload = await self._take(), None, []
            if not self.is_bad(first, None):
                n = await self._take()
            elif self.bad_takes:
                await self._take()
            bad = self.is_bad(first, n)
            try:
                for _ in range(0 if bad else n):
                    payload.append(await (with_timeout(self.pc.take(), self.patience, "us") if self.patience else self._take()))
            except SimTimeoutError:
                continue
            job = Job(first, n, payload, bad)
            self.frames.put_nowait(job)
            self.reports.put_nowait(job)
            if not self.ahead:
                await job.told.wait()
                await self._until(now() + self.idle + job.waited * self.idle_waited)
                if self.pause_first == "fail" and not bad and not job.ok:
                    await self._until(self.ready)

    async def _run_wires(self):
        """Sends the good commands, each between E and E + 500 us."""
        self.side.drive(CK, self.ck_rest)
        for level in (1, 0) if self.start_pulse else ():
            await self._until(now() + 10_000)
            self.side.drive(CK, level)
        seq, passed = self.first_seq, []
        while True:
            job = await self.frames.get()
            passed.append(job)
            if job.bad:
                seq ^= self.bad_flips
                self.ready = now() if self.bad_clears else self.ready
                continue
            if self.pause_late:
                self.ready += job.came - self.last_fall
            await self._until(max(job.came + self.byte_wait, self.ready) + self._t("start"))
            while self.tidy and self.pc._back:
                await Timer(1, "us")
            job.ok, job.tries = await self._command(job.payload, seq)
            job.fall = self.last_fall
            seq = self.next_seq(seq, job.ok)
            self.ready = self.last_fall + (self.after_ok if job.ok else self.fail_pause(self.wrong, not self.frames.empty()))
            for j in passed:
                j.over.set()
            passed = []

    async def _report(self):
        """Hands over the reports in the order of the commands. A bad command waits no longer than until a later frame is over,
        because the report of that one has to be in time too."""
        sent = now() - self.spacing
        while True:
            job = await self.reports.get()
            if job.bad:
                due = max(job.came, sent) + self._t("report")
                if due > now():
                    await First(Timer(due - now(), "ns"), job.over.wait())
                job.waited = await self._give(self.complaint(job.first, job.n))
            else:
                await job.over.wait()
                await self._until(max(job.fall + self._t("report"), sent + self.spacing))
                job.waited = await self._give(self.outcome(job.ok, job.tries))
            sent = now()
            job.told.set()

    async def _command(self, payload, seq):
        for attempt in range(1, self.tries + 1):
            if attempt > 1:
                await self._until(self.last_fall + self._t("resend"))
            good = await self._attempt(self.cut(self.build(payload, seq, attempt)), seq, attempt)
            if self.rest_high:
                for pin in D:
                    self.side.drive(pin, 1)
            if good:
                return True, attempt
        return False, self.tries

    async def _attempt(self, nibbles, seq, attempt):
        for i, nibble in enumerate(nibbles):
            await self._slot(nibble)
            if self.stall and i == self.stall[0]:
                self.stall = await self._until(now() + self.stall[1])       # once, inside the frame
        verdict = None
        for w in range(self.window + 1):                                    # slot 0 is the turn slot
            nibble = await self._slot(self.data_rest if w == self.release_slot else KEEP)
            verdict = self.verdict(nibble, seq, w) if self.listens(w, attempt) else None
            if verdict is not None:
                for _ in range(self.closing if verdict or self.closing_after_wrong else 0):
                    last = self.verdict(await self._slot(), seq, w)
                    verdict = last if self.last_counts and last is not None else verdict
                break
        if verdict is None and self.hears_rest:
            await self._until(self.last_fall + 10_000)
            verdict = self.verdict(self._read(), seq, w)
        self.wrong = verdict is False
        return bool(verdict)


# ---- nodes that keep to the text. patient: it hands over a report, or a byte, only when the computer has fetched the one before.
# after_waiting: after a report that had to wait it starts the next frame as late as section 7 allows

RIGHT = {"usual": {}, "fast": dict(pace="fast"), "slow": dict(pace="slow"), "random": dict(pace="random"), "usual_ahead": dict(ahead=True),
         "fast_in_turn": dict(pace="fast", ahead=False), "patient": dict(patient="report"), "patient_bytes": dict(patient="byte"),
         "patient_random": dict(pace="random", patient="report"), "after_waiting": dict(idle_waited=470_000)}


# ---- one thing wrong: name: (the statement that it breaks, or two if it depends on the test; what is different)

class _Later:
    """A frame that is wrong in one attempt only."""

    def __init__(self, change, attempts=(1, 2, 3, 4)):
        self.change, self.attempts = change, attempts

    def __call__(self, payload, seq, attempt):
        frame = build(payload, seq)
        return self.change(frame, payload, seq) if attempt in self.attempts else frame


def _with(at, value):
    """The frame with another byte at one place."""
    def change(frame, payload, seq):
        frame = list(frame)
        frame[at] = value(frame[at]) if callable(value) else value
        return frame
    return change


def _wrong_crc(start=0x1F, poly=0x1D, order=range(8)):
    def change(frame, payload, seq):
        r = start
        for byte in frame[:2]:
            for i in order:
                f = (byte >> i & 1) ^ (r >> 4 & 1)
                r = (r << 1 & 0x1F) ^ (poly if f else 0)
        return frame[:2] + [r] + frame[3:]
    return change


def _payload(way):
    def change(frame, payload, seq):
        return frame[:3] + way(payload) + frame[-1:]
    return change


def _mirror(x):
    return int(f"{x:04b}"[::-1], 2)


FAULTS = {
    "ck_floats": ("R1", {"ck_rest": None}),
    "ck_open_when_high": ("R1", {"ck_open": 2000}),
    "ck_pulse_at_start": ("R1 R22", {"start_pulse": True}),
    "data_stays_high": ("R8", {"data_rest": 15}),
    "data_high_at_rest": ("R1", {"rest_high": True}),
    "release_in_w1": ("R8", {"release_slot": 1}),
    "release_early": ("R3", {"release_change": 500}),
    "ones_not_driven": ("R8", {"open_ones": True}),
    "high_long": ("R2", {"high": 5120}),
    "high_short": ("R2", {"high": 4880}),
    "low_long": ("R2", {"low": 5120}),
    "low_short": ("R2", {"low": 4880}),
    "pause_in_frame": ("R2", {"stall": (9, 25_000)}),
    "change_early": ("R3", {"change": 780}),
    "change_late": ("R3", {"change": 1220}),
    "change_at_fall": ("R3", {"change": 5000, "high": 5000}),
    "spread_wide": ("R3", {"spread": 90}),
    "ones_taken_first": ("R3", {"ones_first": "start"}),
    "ones_left_first": ("R3", {"ones_first": "end"}),
    "high_nibble_first": ("R4", {"cut": lambda f: [x for b in f for x in (b >> 4, b & 15)]}),
    "d0_is_high_bit": ("R4", {"cut": lambda f: [_mirror(x) for x in cut(f)]}),
    "crc_start_0": ("R5", {"build": _Later(_wrong_crc(start=0))}),
    "crc_poly_15": ("R5", {"build": _Later(_wrong_crc(poly=0x15))}),
    "crc_msb_first": ("R5", {"build": _Later(_wrong_crc(order=range(7, -1, -1)))}),
    "crc_inverted": ("R5", {"build": _Later(_with(2, lambda c: c ^ 0x1F))}),
    "plain_order": ("R6", {"build": _Later(_payload(list))}),
    "table_of_4": ("R6", {"build": _Later(_payload(lambda p: [p[i] for c in range(4) for i in range(c, len(p), 4)]))}),
    "short_row_bug": ("R6", {"build": _Later(_payload(lambda p: table(p) if len(p) % 8 == 0 else table(p[:len(p) // 8 * 8]) + list(p[len(p) // 8 * 8:])))}),
    "sum_mod_256": ("R7", {"build": _Later(lambda f, p, s: f[:-1] + [sum(p) & 0xFF])}),
    "sum_ff_for_0": ("R7", {"build": _Later(lambda f, p, s: f[:-1] + [f[-1] or (0xFF if any(p) else 0)])}),
    "window_from_2": ("R9", {"listens": lambda w, attempt: 2 <= w <= 20}),
    "deaf_in_w20": ("R9", {"listens": lambda w, attempt: 1 <= w <= 19}),
    "deaf_late_in_resend": ("R9", {"listens": lambda w, attempt: 1 <= w <= (20 if attempt == 1 else 3)}),
    "reads_at_1us": ("R9", {"read_at": 1000}),
    "reads_first_change": ("R9", {"hasty": True}),
    "last_value_counts": ("R11", {"last_counts": True}),
    "answers_swapped": ("R10", {"verdict": lambda x, seq, w: None if x == 15 else x == (6 if seq else 9)}),
    "both_answers_right": ("R10", {"verdict": lambda x, seq, w: None if x == 15 else x in (6, 9)}),
    "any_answer_right": ("R11", {"verdict": lambda x, seq, w: None if x == 15 else True}),
    "waits_for_right": ("R11", {"verdict": lambda x, seq, w: True if x == (9 if seq else 6) else None}),
    "late_ones_all_right": ("R11", {"verdict": lambda x, seq, w: None if x == 15 else w > 3 or x == (9 if seq else 6)}),
    "low_bits_only": ("R11", {"verdict": lambda x, seq, w: None if x == 15 else x & 7 == ((9 if seq else 6) & 7)}),
    "no_closing": ("R12", {"closing": 0}),
    "closes_only_if_right": ("R12", {"closing_after_wrong": False}),
    "two_closing": ("R12", {"closing": 2}),
    "window_19": ("R13", {"window": 19}),
    "window_21": ("R13", {"window": 21, "listens": lambda w, attempt: 1 <= w <= 21}),
    "hears_rest": ("R14", {"hears_rest": True}),
    "reads_turn_slot": ("R13", {"listens": lambda w, attempt: w <= 20}),
    "resend_other_seq": ("R14", {"build": lambda p, s, a: build(p, s ^ (a > 1))}),
    "long_resend_wrong": ("R14", {"build": lambda p, s, a: build(p[::-1] if a > 1 and len(p) > 32 else p, s)}),
    "resend_early": ("R14", {"resend": 29_000}),
    "resend_late": ("R14", {"resend": 101_000}),
    "five_attempts": ("R15", {"tries": 5}),
    "three_attempts": ("R14", {"tries": 3}),
    "counts_from_0": ("R16", {"outcome": lambda ok, n: [0x10, n - 1] if ok else [0x11, 4]}),
    "always_first": ("R16", {"outcome": lambda ok, n: [0x10, 1] if ok else [0x11, 4]}),
    "failed_as_10": ("R17", {"outcome": lambda ok, n: [0x10, n]}),
    "seq_starts_1": ("R18", {"first_seq": 1}),
    "seq_stays": ("R18", {"next_seq": lambda seq, ok: seq}),
    "seq_only_after_ok": ("R18", {"next_seq": lambda seq, ok: seq ^ ok}),
    "seq_flips_on_bad": ("R18", {"bad_flips": True}),
    "short_after_fail": ("R19", {"fail_pause": lambda wrong, waiting: 900_000}),
    "short_after_wrong": ("R19", {"fail_pause": lambda wrong, waiting: 30_000 if wrong else 1_000_000}),
    "pause_from_answer": ("R19", {"start": 0, "fail_pause": lambda wrong, waiting: 990_000 if wrong else 1_000_000}),
    "pause_if_waiting": ("R19", {"ahead": True, "fail_pause": lambda wrong, waiting: 1_000_000 if waiting else 30_000}),
    "bad_clears_pause": ("R19 R22", {"bad_clears": True}),
    "takes_65": ("R20", {"max_len": 65}),
    "takes_length_0": ("R20", {"is_bad": lambda first, n: first != 1 if n is None else n > 64}),
    "length_7_bits": ("R20", {"is_bad": lambda first, n: first != 1 if n is None else not 1 <= n & 0x7F <= 64}),
    "says_01_for_length": ("R20", {"complaint": lambda first, n: [0x1F, first]}),
    "takes_81": ("R21", {"is_bad": lambda first, n: first & 0x7F != 1 if n is None else not 1 <= n <= 64}),
    "says_00": ("R21", {"complaint": lambda first, n: [0x1F, 0]}),
    "mute_on_bad": ("R21", {"complaint": lambda first, n: []}),
    "bad_takes_two": ("R21", {"bad_takes": 1}),
    "drops_reports": ("R16 R21", {"drops": True}),
    "impatient": ("R16", {"patience": 1000}),
    "impatient_later": ("R16", {"patience": 2000}),
    "power_up_early": ("R22", {"power_wait": 900_000}),
    "pause_from_command": ("R22", {"pause_late": True}),
    "start_late": ("R22", {"start": 560_000}),
    "idle_after_command": ("R22 R23", {"idle": 2_000_000}),
    "slow_taker": ("R22", {"take_wait": 400_000}),
    "waits_for_fetching": ("R22", {"tidy": True}),
    "late_after_waiting": ("R22", {"idle_waited": 550_000}),
    "long_after_ok": ("R22", {"after_ok": 1_000_000}),
    "no_gap_after_ok": ("R22", {"after_ok": 20_000, "byte_wait": 0, "start": 0, "report": 0}),
    "no_wait_after_byte": ("R22", {"byte_wait": 0, "start": 0}),
    "report_late": ("R23", {"report": 700_000}),
    "report_at_530": ("R23", {"report": 530_000}),
    "reports_in_row": ("R23", {"ahead": True, "spacing": 450_000}),
    "power_up_before_queue": ("R23", {"pause_first": "power"}),
    "pause_before_queue": ("R23", {"pause_first": "fail"}),
}
