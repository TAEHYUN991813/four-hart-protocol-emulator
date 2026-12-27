# inv_fs 노드 모형: 칩 자리에 서서 spec.md 대로 대답하는 간단한 노드. 빠르기 셋과, 시험의 눈을 재는 고장 스위치
"""A simple model of the node of inv_fs. P0 SEL, P1 CLK, P2 PD, P3 ND.

Node(side, pc) works from the moment it is made. pace: "middle", or "fast" and "slow" for the earliest and the latest
that the text allows at every step. fault: the name of one thing that the node then does wrong on purpose (see FAULTS).
Both can also come from the environment (INV_FS_PACE, INV_FS_FAULT), so that ./run model can use them."""
import os

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

SEL, CLK, PD, ND = 0, 1, 2, 3
NS, US = 1000, 1000000


def now():
    return round(get_sim_time("ps"))


def check_of(flags):
    """The header check as a division of polynomials, bit by bit from the front of the wire."""
    reg = 0
    for i in range(8):
        top = reg >> 7 ^ (flags >> i & 1)
        reg = (reg << 1 & 0xFF) ^ (0x23 if top else 0)
    return int(f"{reg:08b}"[::-1], 2)


class Node:
    def __init__(self, side, pc, pace=None, fault=None):
        self.w, self.pc = side, pc
        self.pace = pace or os.environ.get("INV_FS_PACE") or "middle"
        self.fault = os.environ.get("INV_FS_FAULT", "") if fault is None else fault
        assert self.pace in ("fast", "middle", "slow") and (not self.fault or self.fault in FAULTS), (self.pace, self.fault)
        self.slow = self.pace == "slow"
        self.nd_ns = {"fast": 40, "middle": 80, "slow": 125}[self.pace]
        self.a = 1                                      # S of the last payload taken
        self.good_a, self.good_end, self.told = None, now(), False
        self.own, self.s, self.count, self.sent = None, 0, 0, 0     # payload under way, its S, sendings, end of the last one
        self.free = None                                # since when a new payload is allowed
        self.queue, self.reports = [], []
        self.low = False
        for job in (self.wires, self.times, self.commands, self.reporter):
            cocotb.start_soon(job())

    def bad(self, name):
        return self.fault == name

    # ---- the wires
    async def bit(self, level):
        """A new level on ND 40 to 125 ns after a rising edge; the fast node changes it twice, which is allowed."""
        ns = {"nd_late": 132, "nd_early": 34}.get(self.fault, self.nd_ns)
        if self.pace == "fast" and not self.fault:
            await Timer(40, "ns")
            self.w.drive(ND, 1 - level)
            ns = 80
        await Timer(ns, "ns")
        self.w.drive(ND, None if level and self.bad("ones_released") else level)

    async def wires(self):
        w = self.w
        while True:
            if w.level(SEL):
                await w.line(SEL).value_change
                continue
            fall, self.low = now(), True
            out, got, k, clk, stuck = self.begin(fall), [], 0, 0, False
            await Timer(self.nd_ns, "ns")
            w.drive(ND, 1)
            limit = fall + {"fast": 100, "middle": 105, "slow": 110}[self.pace] * US + (8 * US if self.bad("stuck_late") else 0)
            while not w.level(SEL):
                if not stuck and now() >= limit:
                    stuck = True
                    w.drive(ND, None)
                    self.missing_end(fall, got)
                changes = [w.line(SEL).value_change, w.line(CLK).value_change]
                await First(*changes, *([] if stuck else [Timer(max(limit - now(), 1), "ps")]))
                if w.level(SEL):
                    break
                if w.level(CLK) and not clk:
                    clk = 1
                    if not stuck:
                        await self.bit(out[k] if k < len(out) else 1)
                        k += 1
                elif clk and not w.level(CLK):
                    clk = 0
                    got.append(w.level(PD))
                    if self.bad("reports_at_header") and len(got) == 16 and self.judge(got)[0] == "header":
                        self.report(now(), [0xE1])
            end, self.low = now(), False
            if not stuck:
                if self.slow:
                    w.drive(ND, 0)                      # until its release ND may have any level
                await Timer(133 if self.bad("release_late") else self.nd_ns, "ns")
                w.drive(ND, None)
                self.done(got, end)
            if self.bad("counts_from_the_rise") and stuck and self.count:
                self.sent = end
            if self.bad("exchange_stops_time"):
                self.good_end += min(end - fall, max(0, end - self.good_end))

    # ---- before an exchange
    def begin(self, fall):
        """The bits of the node's frame in the exchange that begins now."""
        again = {"fast": 900, "middle": 950, "slow": 1000}[self.pace] * US
        again = {"early_resend": 850 * US, "late_resend": 1100 * US}.get(self.fault, again)
        self.sending = False
        if self.own:
            self.sending = (self.count < 4 or self.bad("fifth")) and fall >= self.sent + again
        elif self.good_a is not None and self.queue and fall >= self.queue[0][1]:
            self.own = self.queue.pop(0)[0]
            self.s = 1 - self.good_a
            if self.bad("s_toggles"):
                self.s = self.next_s = 1 - getattr(self, "next_s", 1)
            if self.bad("s_after_ack_only"):
                self.s = getattr(self, "acked_s", 0)
            self.count, self.sending = 0, True
        p = [] if not self.sending else list(self.own)
        total = sum(p) % (256 if self.bad("sum_256") else 255)
        if self.bad("sum_ff") and p and sum(p) and not total:
            total = 0xFF
        s = self.s if self.sending or self.bad("s_without_payload") else 0
        flags = 0xB0 | (4 if p else 0) | self.a << 1 | s
        self.count += self.sending
        out = [flags, check_of(flags)] + (p + [total] if p else [])
        if self.bad("zeros_behind"):
            out += [0] * (19 - len(out))
        return [b >> i & 1 for b in out for i in range(8)]

    # ---- after an exchange (section 9)
    def judge(self, bits):
        n = len(bits) % 256 if self.bad("bits_mod_256") else len(bits)
        if self.bad("fifteen_ok") and n == 15:
            n, bits = 16, bits + [1 - check_of(sum(b << i for i, b in enumerate(bits[:8]))) // 128 ^ 1]
        if n < 16:
            return "header", 0, 0, None
        data = [sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits) // 8 * 8, 8)]
        flags = data[0]
        fixed = flags >> 4 == 0b1011 if self.bad("bit_3_ignored") else flags >> 3 == 0b10110
        if (data[1] != check_of(flags) and not self.bad("check_ignored")) or not fixed:
            return "header", 0, 0, None
        a, s = flags >> 1 & 1, flags & 1
        if not flags & 4:
            return "none", a, s, None
        if n > 152 and not self.bad("long_ok") or n % 8 and not self.bad("odd_bits_ok"):
            return "wrong", a, s, None
        rest = data[2:19]
        while rest and rest[-1] == 0xFF:
            rest.pop()
        if len(rest) < (1 if self.bad("empty_ok") else 2) or sum(rest[:-1]) % (256 if self.bad("sum_256") else 255) != rest[-1]:
            return "wrong", a, s, None
        rest.pop()
        while self.bad("ff_lost") and rest and rest[-1] == 0xFF:
            rest.pop()
        return "right", a, s, rest

    def report(self, cause, data):
        self.reports.append((cause, data))

    def missing_end(self, fall, got):
        if self.sending:
            self.sent = fall + (10**6 if self.bad("counts_from_the_rise") else 100) * US
        self.sending = self.sending and self.bad("low_blocks_f1")   # the sending is over, its 900 us run on with SEL low
        self.report(fall + 100 * US, [0xE3])
        if self.bad("stuck_counts"):
            self.done(got, now())

    def done(self, got, end):
        if self.sending:
            self.sent = end
        kind, a, s, data = self.judge(got)
        if self.bad("long_overwrites") and len(got) > 160 and self.own:
            self.own[0] ^= 0x55
        if kind == "header":
            if not (self.bad("short_silent") and len(got) < 8):
                self.report(end, [0xE1])
            if len(got) >= 16 and self.bad("wrong_header_alive"):
                self.good_end = end
            if len(got) >= 16 and self.bad("wrong_header_a") and self.good_a is not None:
                self.good_a = got[1]
            if len(got) < 16 or not self.bad("wrong_header_acks") or not self.own or got[1] != self.s:
                return
            a, kind = got[1], "none"
        if kind == "wrong" and self.bad("wrong_payload_header_lost"):
            return self.report(end, [0xE2])
        self.good_end, self.good_a = end, a
        self.told = self.told and self.bad("missing_once_for_all")
        news = []
        if self.own and a == self.s and not (self.bad("ack_lost_in_resend") and self.sending):
            news.append([0xA1])
            self.acked_s = 1 - self.s
            self.own, self.free = None, end
        elif self.own is None:
            self.free = end if self.free is None else self.free
            if self.bad("ack_twice") and a == self.s and self.count:
                news.append([0xA1])
        if kind == "wrong" and not (self.bad("damaged_repeat_silent") and s == self.a):
            news.append([0xE2])
            if self.bad("wrong_payload_moves_a"):
                self.a = s
        if kind == "right" and (s != self.a or self.bad("repeat_reported")):
            self.a = s if not self.bad("a_stays") else self.a
            news.append([0xD1, len(data)] + data)
        for data in reversed(news) if self.bad("ack_last") else news:
            self.report(end, data)

    # ---- time, commands and reports
    async def times(self):
        f1 = {"f1_early": 860}.get(self.fault, 900) * US
        e4 = {"e4_early": 4960, "e4_late": 5480}.get(self.fault, 5000) * US
        while True:
            await Timer(1, "us")
            t = now()
            if self.low and self.bad("low_blocks_time"):
                continue
            if self.own and self.count >= (5 if self.bad("fifth") else 4) and not (self.low and self.sending) and t >= self.sent + f1:
                self.own = self.free = None
                self.good_a = self.good_a if self.bad("no_wait_after_failure") else None
                self.report(t, [0xF1])
            if not self.told and t >= self.good_end + e4:
                self.told = not self.bad("e4_again")
                self.good_end += 300 * US if self.bad("e4_again") else 0
                self.report(t, [0xE4])
                if self.bad("e4_drops_payload"):
                    self.own, self.free = None, t

    async def commands(self):
        late = {"slow": 590, "middle": 0, "fast": 0}[self.pace] + (700 if self.bad("command_late") else 0)
        while True:
            while self.pace != "fast" and (self.queue or self.slow and (self.own or self.free is None or now() < self.free + late * US)) \
                    or self.bad("command_late") and (self.free is None or now() < self.free + late * US):
                await Timer(1, "us")
            t = now()
            n = await self.pc.take()
            if self.slow and now() > t + US:            # it came just now, and the node lets it wait
                await Timer(560, "us")
            data, ready = [], now()
            if self.bad("partial"):
                self.queue.append((data, ready))
            for _ in range(n):
                t = now()
                data.append(await self.pc.take())
                ready = now() + (590 * US if self.slow and now() > t else 0)
            if not self.bad("partial"):
                self.queue.append((data, ready + (900 * US if self.bad("one_exchange_late") else 0)))

    async def reporter(self):
        while True:
            if not self.reports:
                await Timer(1, "us")
                continue
            cause, data = self.reports.pop(0)
            if self.slow or self.bad("reports_late"):
                n = len(data) + sum(len(d) for c, d in self.reports if c == cause)
                wait = cause + (385 - 7 * n + (130 if self.bad("reports_late") else 0)) * US - now()
                await Timer(max(wait, 1), "ps")
            if self.bad("full_queue_drops"):
                data = data[:4 - len(self.pc._back)]
            await self.pc.give(data)


# What the node can do wrong on purpose, and the statement that it breaks then.
FAULTS = {
    "nd_late": "R2", "nd_early": "R2", "ones_released": "section 2", "release_late": "R1, section 3.5", "zeros_behind": "R4",
    "s_without_payload": "R4", "a_stays": "R5", "repeat_reported": "R7", "ff_lost": "R8", "sum_256": "R9", "sum_ff": "R9",
    "reports_at_header": "section 10", "reports_late": "R6, R10, ...",
    "fifteen_ok": "R10", "short_silent": "R10", "bit_3_ignored": "R10", "check_ignored": "R10", "wrong_header_alive": "R10",
    "wrong_header_a": "R10, R14", "wrong_header_acks": "R10",
    "long_ok": "R11", "odd_bits_ok": "R11", "empty_ok": "R11", "damaged_repeat_silent": "R11", "wrong_payload_moves_a": "R11",
    "wrong_payload_header_lost": "R11", "bits_mod_256": "section 9.3", "long_overwrites": "R17, section 9.3",
    "counts_from_the_rise": "R12, R18", "stuck_late": "R12", "stuck_counts": "R12",
    "low_blocks_time": "R20", "low_blocks_f1": "R18",
    "command_late": "R13", "one_exchange_late": "R13", "partial": "R13",
    "s_toggles": "R14", "s_after_ack_only": "R14", "early_resend": "R15", "late_resend": "R17",
    "ack_twice": "R16", "ack_lost_in_resend": "R16", "f1_early": "R18", "fifth": "R18", "no_wait_after_failure": "R19",
    "e4_early": "R20", "e4_late": "R20", "e4_again": "R20", "missing_once_for_all": "R20", "exchange_stops_time": "R20",
    "e4_drops_payload": "section 8", "ack_last": "R21", "full_queue_drops": "R22"}
