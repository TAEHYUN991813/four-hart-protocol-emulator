# inv_fs 노드 모형: 본문(spec.md)만 지키는 단순한 노드. 본문이 허용하는 시간 여유는 모두 매개변수
"""Model of the node of inv_fs. It shares only the pins and the clock helpers with partner_inv_fs.py: the order of the
bits, the two checks and the way to find the payload are written here a second time."""
import os
from functools import partial
from types import SimpleNamespace

import cocotb
from cocotb.triggers import First, Timer

from partner_inv_fs import CLK, ND, PD, SEL, now, until

US = 1_000_000                          # one us in ps
# Section 5. The text shows the checks of the flags B0, B2, B4, B5 and B6. The check is linear: S changes it by
# 1E xor B5 = AB, which gives B1, B3 and B7. All other flags are wrong, whatever their check is.
HEADER_CHECK = {0xB0: 0x29, 0xB1: 0x82, 0xB2: 0xF6, 0xB3: 0x5D, 0xB4: 0x1E, 0xB5: 0xB5, 0xB6: 0xC1, 0xB7: 0x6A}
# The free times at their ends. The slow one: 590 us and not 600, because the node may begin to count only when it takes the
# bytes; 200 us and not 400, because 0xA1 and the longest 0xD1 need 200 us on their way. The late one: 590 us and not 600,
# because a short command is in the chip long before, so the exchange 600 us later has to carry it
KINDS = {"default": {}, "quick": dict(on=40, delay=40, off=40, let_go=100, again=900, load=0, report=0),
         "slow": dict(on=125, delay=125, off=125, let_go=110, again=1000, load=590, report=200),
         "late": dict(on=125, delay=125, off=125, let_go=110, again=1000, take=590, report=200)}
MISTAKES = {    # name: (the statement that such a node breaks, the test of the chip that has to notice it, what it does)
    "drives ND at first": ("section 2", "missing_end", "drives ND for 10 us when its program starts"),
    "low at first": ("R1", "missing_end", "drives ND low until the first bit"),
    "late bits": ("R2", "missing_end", "changes ND 145 ns after the rise of CLK"),
    "wrong check": ("R3", "missing_end", "sends its header check with one bit wrong"),
    "zeros behind": ("R4", "missing_end", "sends zeros behind its last field"),
    "A stays 1": ("R5", "payloads_both_ways", "always sends A=1"),
    "flips its A": ("R5", "slow_computer", "changes its A when a payload comes again"),
    "late report": ("R6", "partner_missing", "reports a payload 500 us after the end"),
    "reports it again": ("R7", "slow_computer", "reports a payload that has come again"),
    "drops every 0xFF": ("R8", "examples_of_the_text", "drops the 0xFF at the end of a payload as well"),
    "sum modulo 256": ("R9", "payloads_both_ways", "sends the sum of the payload modulo 256 as its check"),
    "trusts every header": ("R10", "given_up", "lets a wrong header acknowledge its payload"),
    "knows six headers": ("R10", "payloads_both_ways", "takes a header with P=0 and S=1 for a wrong one"),
    "A of a wrong payload": ("R11", "wrong_payloads", "takes over the S of a wrong payload as its A"),
    "0xE2 only if new": ("R11", "wrong_payloads", "says nothing about a wrong payload with S equal to its A"),
    "needs no end": ("R12", "missing_end", "judges the frame although the end is missing"),
    "keeps odd bits": ("R12", "partner_missing", "begins the next frame with the odd bits from before a missing end"),
    "700 us": ("R13", "missing_end", "needs 700 us after the last byte of a command"),
    "one command only": ("R13", "wrong_payloads", "never takes a second command"),
    "takes commands late": ("R13", "wrong_payloads", "begins to take a command 800 us after it may"),
    "waits after 0xE1": ("R13", "wrong_headers", "lets a new payload wait for a good header after a wrong one"),
    "waits after 0xE3": ("R13", "missing_end", "lets a new payload wait for a good header after a missing end"),
    "S always 0": ("R14", "payloads_both_ways", "gives every payload S=0"),
    "A of a wrong header": ("R14", "wrong_headers", "takes the S of a new payload from the A of a wrong header"),
    "does not wait": ("R15", "wrong_headers", "sends an unacknowledged payload again in the very next exchange"),
    "again from the fall": ("R15", "given_up", "counts the 900 us from the fall of SEL"),
    "stuck from the fall": ("R15", "given_up", "counts them from the fall after a missing end, not 100 us later"),
    "deaf while sending": ("R16", "wrong_headers", "overlooks an acknowledgment while it sends the payload again"),
    "1100 us": ("R17", "missing_end", "sends again only from 1100 us on"),
    "fifth sending": ("R18", "given_up", "gives a payload up only after five sendings"),
    "0xE3 is no sending": ("R18", "given_up", "does not count a sending with a missing end"),
    "gives up early": ("R19", "given_up", "gives up 895 us after the fourth sending, so 0xF1 comes in time"),
    "old A": ("R19", "given_up", "does not wait for a new good header after a failure"),
    "from the fall": ("R20", "given_up", "counts the 5 ms from the fall of SEL"),
    "0xE2 is no life": ("R20", "given_up", "lets the 5 ms run on at the header of a wrong payload"),
    "waits for the rise": ("R20", "partner_missing", "sends no 0xE4 while SEL is low"),
    "0xA1 last": ("R21", "wrong_headers", "sends 0xA1 after the other report of the same exchange"),
    "loses bytes": ("R22", "slow_computer", "drops what the computer has not taken after 300 us"),
}


def folded_sum(payload):
    """Section 5: the sum modulo 255, with the carry of every addition added again."""
    c = 0
    for byte in payload:
        c += byte
        c = (c & 0xFF) + (c >> 8)
    return 0 if c == 0xFF else c


def to_bits(data):
    return [int(digit) for byte in data for digit in reversed(f"{byte:08b}")]


def to_bytes(bits):
    return [int("".join(str(b) for b in reversed(bits[k:k + 8])), 2) for k in range(0, len(bits) // 8 * 8, 8)]


class Node:
    """Works from the moment it is made. The free times, with what the text allows:
    on      ns  fall of SEL to the drive of ND, 40 to 125
    delay   ns  rise of CLK to the change of ND, 40 to 125
    off     ns  rise of SEL to the release of ND, 40 to 125
    let_go  us  fall of SEL to the release of ND if SEL stays low, 100 to 110
    again   us  end of an unacknowledged sending to the first exchange that may carry the payload again, 900 to 1000
    load    us  last byte of a command to the first exchange that may carry it, 0 to 600
    take    us  moment from which section 7 allows a new payload to the first byte that the node takes of its command, up to
                600; 0: it takes every command as early as it can
    report  us  cause of a report to the moment at which its first byte goes to the computer; the last one has to be
                there 400 us after the cause, and the longest report needs about 180 us on its way
    wrong       names of the mistakes that this node makes on purpose, from MISTAKES"""

    def __init__(self, side, pc, on=80, delay=80, off=80, let_go=105, again=900, load=0, take=0, report=0,
                 wrong=()):
        self.side, self.pc, self.wrong = side, pc, set(wrong)
        assert self.wrong <= set(MISTAKES), f"unknown mistakes: {self.wrong - set(MISTAKES)}"
        self.on, self.delay, self.off, self.let_go = on, delay, off, let_go
        self.again, self.load, self.take, self.report = again, load, take, report
        if "late bits" in self.wrong:
            self.delay = 145
        if "700 us" in self.wrong:
            self.load = 700
        if "1100 us" in self.wrong:
            self.again = 1100
        if "takes commands late" in self.wrong:
            self.take = 800
        self.a = 1                      # A: the S of the last payload taken
        self.partner_a = None           # A of the last good header; None: a new payload has to wait for one
        self.own = None                 # the own payload under way
        self.sendings = 5 if "fifth sending" in self.wrong else 4
        self.patience = 895 if "gives up early" in self.wrong else 900
        self.seen, self.missing = now(), False          # end of the exchange with the last good header, or the start
        self.reports, self.kept = [], []
        for job in (self._exchanges(), self._timers(), self._commands(), self._reports()):
            cocotb.start_soon(job)

    # ---- the wires, section 3
    async def _exchanges(self):
        sel, clk = self.side.line(SEL), self.side.line(CLK)
        if "drives ND at first" in self.wrong:
            self.side.drive(ND, 1)
            await Timer(10, "us")
            self.side.drive(ND, None)
        while True:
            await sel.value_change
            if self.side.level(SEL):
                continue
            fell, came = now(), self.kept if "keeps odd bits" in self.wrong else []
            self.fell, self.kept = fell, []
            out, sending = self._frame(fell)
            await Timer(self.on, "ns")
            self.side.drive(ND, 0 if "low at first" in self.wrong else 1)
            limit = fell + round(self.let_go * US)
            while not self.side.level(SEL) and now() < limit:
                await First(sel.value_change, clk.value_change, Timer(limit - now(), "ps"))
                if self.side.level(SEL) or now() >= limit:
                    break
                if self.side.level(CLK):
                    await Timer(self.delay, "ns")
                    self.side.drive(ND, out.pop(0) if out else 0 if "zeros behind" in self.wrong else 1)
                else:
                    came.append(self.side.level(PD))
            if self.side.level(SEL):
                self._end_of_sending(sending, now())
                self._judge(came, now())
                await Timer(self.off, "ns")
                self.side.drive(ND, None)
            else:                                       # section 9, missing end
                self.side.drive(ND, None)
                self.kept = came[len(came) // 8 * 8:]
                self._end_of_sending(sending, fell + (0 if "stuck from the fall" in self.wrong else 100) * US)
                if sending and "0xE3 is no sending" in self.wrong:
                    self.own.sent -= 1
                self._say(fell + 100 * US, 0xE3)
                if "waits after 0xE3" in self.wrong:
                    self.partner_a = None
                if "needs no end" in self.wrong:
                    self._judge(came, fell + 100 * US)
                await sel.value_change

    def _frame(self, fell):
        """Sections 4 and 7: the bits for the exchange that starts now, and whether it carries the own payload."""
        own, p = self.own, False
        if own and own.sent == 0 and self.partner_a is not None and fell >= own.ready:
            own.s, p = 0 if "S always 0" in self.wrong else 1 - self.partner_a, True
        elif own and 0 < own.sent < self.sendings:
            p = fell > own.end + (0 if "does not wait" in self.wrong else self.again * US)
        flags = 0xB0 + 2 * (1 if "A stays 1" in self.wrong else self.a) + (4 + own.s if p else 0)
        header = [flags, HEADER_CHECK[flags] ^ ("wrong check" in self.wrong)]
        if not p:
            return to_bits(header), False
        check = sum(own.payload) % 256 if "sum modulo 256" in self.wrong else folded_sum(own.payload)
        return to_bits([*header, *own.payload, check]), True

    def _end_of_sending(self, sending, end):
        if sending:
            self.own.sent += 1
            self.own.end = self.fell if "again from the fall" in self.wrong else end

    # ---- section 9
    def _judge(self, came, end):
        data = to_bytes(came)
        unknown = "knows six headers" in self.wrong and data and data[0] in (0xB1, 0xB3)
        if len(came) < 16 or HEADER_CHECK.get(data[0]) != data[1] or unknown:
            self._say(end, 0xE1)
            if "waits after 0xE1" in self.wrong:
                self.partner_a = None
            if "A of a wrong header" in self.wrong and self.partner_a is not None and data:
                self.partner_a = data[0] >> 1 & 1
            if "trusts every header" in self.wrong and self.own and self.own.sent and data and self.own.s == data[0] >> 1 & 1:
                self._say(end, 0xA1)
                self.own = None
            return
        p, a, s = (int(digit) for digit in f"{data[0]:08b}"[5:])
        before = self.seen, self.missing
        self.partner_a, self.seen, self.missing = a, self.fell if "from the fall" in self.wrong else end, False
        deaf = "deaf while sending" in self.wrong and self.own and self.own.end == end
        if self.own and self.own.sent and self.own.s == a and not deaf:
            self._say(end, 0xA1)
            self.own = None
        if p:
            rest = data[2:]
            last = max((k for k, byte in enumerate(rest) if byte != 0xFF), default=0)      # the payload check
            if len(came) > 152 or len(came) % 8 or last == 0 or folded_sum(rest[:last]) != rest[last]:
                if s != self.a or "0xE2 only if new" not in self.wrong:
                    self._say(end, 0xE2)
                if "0xE2 is no life" in self.wrong:
                    self.seen, self.missing = before
                self.a = s if "A of a wrong payload" in self.wrong else self.a
            elif s != self.a or "reports it again" in self.wrong:
                self.a = s
                while "drops every 0xFF" in self.wrong and last and rest[last - 1] == 0xFF:
                    last -= 1
                self._say(end + 500 * US * ("late report" in self.wrong), 0xD1, last, *rest[:last])
            elif "flips its A" in self.wrong:
                self.a = 1 - s
        if "0xA1 last" in self.wrong:
            self.reports.reverse()

    # ---- sections 7 and 8: the times that run on by themselves
    async def _timers(self):
        while True:
            await Timer(1, "us")
            if self.own and self.own.sent == self.sendings and now() >= self.own.end + self.patience * US:
                self._say(self.own.end + self.patience * US, 0xF1)
                self.own, self.partner_a = None, self.partner_a if "old A" in self.wrong else None
            blind = "waits for the rise" in self.wrong and not self.side.level(SEL)
            if not self.missing and now() >= self.seen + 5000 * US and not blind:
                self._say(self.seen + 5000 * US, 0xE4)
                self.missing = True

    # ---- the computer, section 10
    async def _commands(self):
        while True:
            if self.take:
                while self.partner_a is None:
                    await Timer(1, "us")
                await Timer(self.take, "us")
            n = await self.pc.take()
            payload = [await self.pc.take() for _ in range(n)]
            self.own = SimpleNamespace(payload=payload, ready=now() + self.load * US, s=None, sent=0, end=None)
            while self.own or "one command only" in self.wrong:
                await Timer(1, "us")

    def _say(self, cause, *report):
        self.reports.append((cause + round(self.report * US), report))

    async def _reports(self):
        while True:
            while not self.reports:
                await Timer(1, "us")
            due, report = self.reports.pop(0)
            await until(due)
            handover = cocotb.start_soon(self.pc.give(list(report)))
            await First(handover, Timer(300 if "loses bytes" in self.wrong else 1_000_000, "us"))
            handover.cancel()


chosen = os.environ.get("NODE")         # ./run model makes Node(side, pc): NODE=slow or NODE="fifth sending" chooses another
if chosen:
    Node = partial(Node, **KINDS[chosen] if chosen in KINDS else {"wrong": {chosen}})
