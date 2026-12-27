# Stretto 의 노드 모형: ./run model 에서 칩 자리에 서고, MISTAKE 가 이름 붙인 잘못을 일부러 함
"""A simple node for Stretto. It shows that the tests can be passed, and with MISTAKE that they notice mistakes.

The environment variable STYLE makes it another right node, to see that the tests do not ask for more than the text:
"first" does everything as early as the text allows, "last" as late, and "any" somewhere between, by chance. "crossed" calls as
early and reports as late as it may, so that several reports wait. "plain" does one thing after the other: it takes a command
when it has handed over the last report."""
import os
import random

import cocotb
from cocotb.triggers import ReadOnly, Timer
from cocotb.utils import get_sim_time

S, A = (0, 1, 2, 3), (4, 5, 6, 7)           # S0 to S3 are on P0 to P3, A0 to A3 on P4 to P7
STEP, BEHIND = 1500, 11250                  # ns
SILENCE = 3100                              # so long after the place of the last change the end of the subject is known
LOOK = 1000                                 # ns between two looks at something that has time
MISTAKES = {                                # what the node does wrong: the test that must notice it
    "low_at_power_up": "test_commands",                 # R1: A3 is low for 2 us, before start_node returns
    "drives_s1": "test_examples",                       # R1: always, to the level that the wire has anyway
    "drives_s2_in_the_answer": "test_rhythm",           # R1: for 1 us with each note of the answer
    "calls_after_one_byte": "test_commands",            # R1, R2
    "calls_one_byte_early": "test_commands",            # R2
    "calls_too_soon": "test_wrong_check",               # R2: 15 us after the end of the frame before
    "calls_too_late": "test_examples",                  # R2: 1.4 ms after the command
    "calls_again": "test_examples",                     # R2: a second time for the same command
    "answers_by_the_note": "test_rhythm",               # R3, R4: 11.25 us after the note, not after its place
    "answers_late": "test_examples",                    # R3: 100 ns
    "drifts": "test_lengths",                           # R3: 0.5 ns with each place, which only the longest subject shows
    "close_notes_are_a_chord": "test_rhythm",           # R4: those less than 1.4 us apart
    "ends_by_the_note": "test_rhythm",                  # R4: 3.1 us after the last note, not after its place
    "ends_too_soon": "test_rhythm",                     # R4: 3.05 us after the last place
    "check_starts_again": "test_examples",              # R5: the check byte of the answer covers d1 to dL only
    "check_byte_above_fa": "test_wrong_check",          # R5: FB for 00, FC for 01 and so on
    "check_without_missing_bytes": "test_lengths",      # R6
    "missing_bytes_are_ff": "test_lengths",             # R6
    "missing_bytes_are_old": "test_lengths",            # R6: those of the command before
    "counts_the_check_byte": "test_examples",           # R7: 4F, L + 1
    "reports_31_bytes": "test_lengths",                 # R7
    "compares_the_remainder": "test_wrong_check",       # R8: FB is taken for 00, FC for 01 and so on
    "ignores_the_first_digit": "test_wrong_check",      # R8: of the check byte
    "no_check_for_a_wrong_one": "test_wrong_check",     # R8: the answer ends without its last four notes
    "four_notes_are_right": "test_wrong_length",        # R9: 4F 00
    "forgets_odd_notes": "test_wrong_length",           # R9: 9 to 11 notes are taken for 8
    "silent_if_too_short": "test_wrong_length",         # R9: no answer to fewer than 8 notes
    "answers_the_chord": "test_chords",                 # R10: as a note of its first wire
    "chord_within_100_ns": "test_chords",               # R10: two changes further apart are two notes
    "stops_at_the_chord": "test_chords",                # R10: the notes that still wait for their answer are dropped
    "check_before_the_chord": "test_chords",            # R10: as if the subject had ended there
    "reports_at_the_chord": "test_chords",              # R10: 58 before the last change
    "ends_after_the_chord": "test_chords",              # R10: at the first pause of one place
    "gives_up_after_195_us": "test_no_subject",         # R12
    "gives_up_after_230_us": "test_no_subject",         # R11
    "not_ready_after_5_us": "test_no_subject",          # R12
    "timer_runs_on": "test_no_subject",                 # R12: it gives up 250 us after the call although the subject has begun
    "expects_high_levels": "test_no_subject",           # R11, R13: a low wire is taken for a subject
    "levels_go_back": "test_examples",                  # R13: A0 to A3 are high after each frame
    "counts_from_the_last_wire": "test_wrong_check",    # R13: also the first note of an answer
    "subject_from_the_last_wire": "test_wrong_check",   # R13: the same for the subject
    "reports_late": "test_examples",                    # R14: 300 us after the end of the frame
    "keeps_one_report": "test_slow_computer",           # R15: the next one replaces it
    "subject_over_the_report": "test_slow_computer",    # R15: the next subject comes into the bytes of a report that still waits
    "reports_in_the_frame": "test_slow_computer",       # R15: the node hands over the last report while the subject comes
    "loses_early_commands": "test_slow_computer",       # R15: those that come while a frame runs
    "chord_stays": "test_chords",                       # R16: the next report is 58, too
    "own_bytes_stay": "test_no_subject",                # R16: those of a command without a subject come next
    "odd_notes_stay": "test_wrong_length",              # R16: they count for the next subject
}


def now():
    return round(get_sim_time("ns"))


async def until(time):
    if time > now():
        await Timer(time - now(), "ns")


def remainder(data, k=1):
    for byte in data:
        k = (k * 256 + byte) % 251
    return k


def to_bytes(notes):
    return [sum(d << 6 - 2 * i for i, d in enumerate(notes[j:j + 4])) for j in range(0, len(notes) // 4 * 4, 4)]


class Node:
    def __init__(self, side, pc):
        self.side, self.pc, self.mistake, self.style = side, pc, os.environ.get("MISTAKE"), os.environ.get("STYLE")
        assert self.mistake is None or self.mistake in MISTAKES, self.mistake
        self.chance = random.Random(3)
        self.levels = [1] * 4               # of A0 to A3
        self.heard = []                     # (time, wire): the changes of S0 to S3 since the call
        self.commands, self.reports = [], []
        self.taken = 0                      # when the computer had taken the last report
        self.busy = False                   # a frame runs
        self.old, self.last_wire, self.last_s, self.odd, self.fault = [], 0, 0, [], False       # only a wrong node carries this over
        for i in range(4):
            cocotb.start_soon(self._listen(i))
        for work in (self._read(), self._write(), self._run()):
            cocotb.start_soon(work)
        if self.mistake == "low_at_power_up":
            cocotb.start_soon(self._pulse(A[3], 0, 2000))
        if self.mistake == "drives_s1":
            side.drive(S[1], 1)

    async def _pulse(self, pin, level, length):
        self.side.drive(pin, level)
        await Timer(length, "ns")
        self.side.drive(pin, None)

    # ---- the computer
    async def _read(self):
        while True:
            while self.style in ("last", "any", "plain") and (self.commands or self.busy or self.reports):
                await Timer(LOOK, "ns")     # these leave the next command to the computer until they need it
            n = await self.pc.take()
            if self.mistake == "calls_after_one_byte":
                self.commands.append(([], now()))
            own = [await self.pc.take() for _ in range(n - (self.mistake == "calls_one_byte_early"))]
            if self.mistake == "calls_one_byte_early":
                self.commands.append((own + [0], now()))
                await self.pc.take()
            elif self.mistake != "calls_after_one_byte" and not (self.mistake == "loses_early_commands" and self.busy):
                self.commands.append((own, now()))

    async def _write(self):
        """Hands over the reports, so that a late computer does not disturb the frames."""
        while self.mistake != "reports_in_the_frame":
            while not self.reports:
                await Timer(LOOK, "ns")
            report, end = self.reports[0]
            limit = end + 200_000 + 10_000 * len(report)
            if self.mistake == "reports_late":
                await until(end + 300_000)
            if self.style in ("last", "any", "crossed"):
                await self.pc.give(report[:-1])
                await until(self.chance.randrange(end, limit) if self.style == "any" else limit)
                await self.pc.give(report[-1:])
            else:
                await self.pc.give(report)
            while self.style in ("last", "any") and self.pc._back:              # until the computer has taken all of it
                await Timer(LOOK, "ns")
            self.taken = now()
            self.reports.pop(0)

    # ---- the wires
    async def _listen(self, i):
        level = 1
        while True:
            await self.side.line(S[i]).value_change
            time = now()
            await ReadOnly()
            if self.side.level(S[i]) != level:
                level = 1 - level
                self.heard.append((time, i))

    def _change(self, wire):
        self.levels[wire] = 1 - self.levels[wire]
        self.side.drive(A[wire], None if self.levels[wire] and self.style != "last" else self.levels[wire])

    async def _run(self):
        end = -10**9
        while True:
            while not self.commands:
                await Timer(LOOK, "ns")
            own, came = self.commands.pop(0)
            while self.style in ("last", "any", "plain") and self.reports:
                await Timer(LOOK, "ns")
            if self.style in ("last", "any"):
                event = max(came, end, self.taken)
                await until(event + 1_200_000 if self.style == "last" else self.chance.randrange(max(event, end + 20_000), event + 300_000))
            await until(end + (20_000 if self.style in ("first", "crossed") else 15_000 if self.mistake == "calls_too_soon" else 21_000))
            if self.mistake == "calls_too_late":
                await Timer(1400, "us")
            self.heard, self.busy = [], True
            self._change(0)
            if self.mistake == "reports_in_the_frame" and self.reports:
                await self.pc.give(self.reports.pop()[0])
            report, end = await self._frame(own, now())
            if self.mistake == "keeps_one_report":
                self.reports[1:] = []
            if report:
                self.reports.append((report, end))
            await until(end)
            self.busy = False
            if self.mistake == "calls_again":
                await Timer(30, "us")
                self._change(0)
            if self.mistake == "levels_go_back":
                for wire in range(4):
                    if not self.levels[wire]:
                        self._change(wire)

    def _places(self, t0):
        """The changes of S0 to S3 so far: [(place, wires, time of the first)]. A chord has more than one wire."""
        places, last = [], t0
        for time, wire in self.heard:
            place, pause = round((time - t0) / STEP), time - last
            chord = any(len(wires) > 1 for _, wires, _ in places)
            if (self.mistake == "ends_by_the_note" and pause > SILENCE or
                    self.mistake == "ends_too_soon" and places and time - t0 - places[-1][0] * STEP > SILENCE - 50 or
                    self.mistake == "ends_after_the_chord" and chord and place > places[-1][0] + 1):
                break
            if self.mistake == "close_notes_are_a_chord" and places and pause < 1400:
                place = places[-1][0]
            if places and places[-1][0] == place and not (self.mistake == "chord_within_100_ns" and pause > 100):
                places[-1][1].append(wire)
            else:
                places.append((place, [wire], time))
            last = time
        return places

    async def _frame(self, own, call):
        """The answer note by note. Returns the report and the end of the frame."""
        if self.mistake == "missing_bytes_are_old":
            self.old = own = own + self.old[len(own):]
        if self.mistake == "own_bytes_stay":
            own, self.old = self.old + own, []
        if self.mistake == "missing_bytes_are_ff":
            own = own + [0xFF] * 32
        if self.mistake == "not_ready_after_5_us":
            await Timer(5500, "ns")
            self.heard = []
        limit = {"gives_up_after_195_us": 195_000, "gives_up_after_230_us": 230_000}.get(self.mistake, 250_000)
        while not self.heard:
            if now() >= call + limit:
                self.old = own
                return [0x54], now()
            low = [i for i in range(4) if not self.side.level(S[i])]
            if self.mistake == "expects_high_levels" and low:
                self.heard = [(now(), low[0])]
            await Timer(LOOK, "ns")
        t0, k, notes = self.heard[0][0], 0, []                  # notes: the digits of the notes that are answered
        wire = self.last_wire if self.mistake == "counts_from_the_last_wire" else 0
        while True:
            places = self._places(t0)
            if k == len(places):
                break
            due = t0 + places[k][0] * STEP + BEHIND + {"answers_late": 100, "drifts": places[k][0] // 2}.get(self.mistake, 0)
            if self.mistake == "answers_by_the_note":
                due = places[k][2] + BEHIND
            if self.mistake == "timer_runs_on" and due > call + limit:
                return [0x54], call + limit
            await until(due + {"first": -80, "last": 80, "crossed": 80, "any": self.chance.randrange(-80, 81)}.get(self.style, 0))
            places = self._places(t0)       # now it is known whether this is a chord, and whether the subject has ended
            chord = next((i for i, place in enumerate(places) if len(place[1]) > 1), None)
            if k == chord and self.mistake != "answers_the_chord" or self.mistake == "stops_at_the_chord" and chord is not None:
                break
            if self.mistake == "silent_if_too_short" and len(places) < 8 and chord is None:
                break
            first = self.last_s if self.mistake == "subject_from_the_last_wire" else 0
            notes.append((places[k][1][0] - (places[k - 1][1][0] if k else first)) % 4)
            ended = chord is None and now() > t0 + places[-1][0] * STEP + SILENCE
            digit = self._own(own, k, places, len(places) if ended else chord if self.mistake == "check_before_the_chord" else None)
            if digit is None:
                break
            wire = (wire + (notes[k] ^ digit)) % 4
            self._change(wire)
            if self.mistake == "drives_s2_in_the_answer":
                cocotb.start_soon(self._pulse(S[2], self.side.level(S[2]), 1000))
            k += 1
            if k - 1 == chord:
                break
        self.last_wire = wire
        if self.mistake == "reports_at_the_chord" and k < len(places):
            self.reports.append(([0x58], now()))
        while now() <= t0 + self._places(t0)[-1][0] * STEP + SILENCE:
            await Timer(100, "ns")
        places = self._places(t0)
        self.last_s = places[-1][1][-1]
        whole = all(len(wires) == 1 for _, wires, _ in places)
        return self._report(notes, whole), t0 + places[-1][0] * STEP + BEHIND

    def _own(self, own, k, places, n):
        """Own digit number k. If the subject has ended it has n notes, and the last four carry the check byte."""
        byte = own[k // 4] if k // 4 < len(own) else 0
        if self.style == "any" and n and k >= n - 4 and (n % 4 or n < 8):
            return self.chance.randrange(4)                     # a wrong length: these four may be anything
        if n and k >= n - 4 and n % 4 == 0 and n >= 8:
            wires = [0] + [wires[0] for _, wires, _ in places[:n]]
            *data, last = to_bytes([(b - a) % 4 for a, b in zip(wires, wires[1:])])
            if self.mistake == "no_check_for_a_wrong_one" and last != remainder(data):
                return None
            missing = [] if self.mistake == "check_without_missing_bytes" else [0] * n
            byte = remainder((own + missing)[:len(data)], 1 if self.mistake == "check_starts_again" else remainder(data))
            if self.mistake == "check_byte_above_fa" and byte < 5:
                byte += 251
        return byte >> 6 - 2 * (k % 4) & 3

    def _report(self, notes, whole):
        if self.mistake == "reports_at_the_chord" and not whole:
            return None
        if self.mistake == "odd_notes_stay":
            notes = self.odd + notes
            self.odd = notes[len(notes) // 4 * 4:]
        *data, last = to_bytes(notes) or [0]
        if self.mistake == "subject_over_the_report":
            for waiting, _ in self.reports:
                waiting[2:2 + len(data)] = data[:max(len(waiting) - 2, 0)]
        k = remainder(data)
        same = {"compares_the_remainder": last % 251 == k, "ignores_the_first_digit": (last ^ k) % 64 == 0}.get(self.mistake, last == k)
        right = whole and same and len(notes) >= (4 if self.mistake == "four_notes_are_right" else 8)
        right = right and (len(notes) % 4 == 0 or self.mistake == "forgets_odd_notes")
        if self.mistake == "chord_stays":
            right, self.fault = right and not self.fault, not whole
        if not right:
            return [0x58]
        return [0x4F, len(data) + (self.mistake == "counts_the_check_byte")] + data[:31 if self.mistake == "reports_31_bytes" else 32]
