# 지어낸 프로토콜 inv_ra 의 노드 모형: 칩 자리에서 밀린 프레임에 ACK 하고 답을 내주며 컴퓨터에 보고
"""A simple model of the node of protocol inv_ra (spec.md), on drive, line, level and other of its side of the wires.

It works from the moment it is made. pace: "mid", "fast" (every time at its lower limit) or "slow" (every time at its
upper limit, reports and commands too; a 53 that waits for 4B or 58 goes on only when that report has gone). bug: one
thing that the node does wrong on purpose, by its name (see the lines with self.bug), or a wrong time or order of the six
tests, like push=9 or order=132456. INV_RA_PACE and INV_RA_BUG set the two for ./run model."""
import os

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

REQ, ACK, D = 0, 1, (2, 3, 4, 5)                # P0, P1, P2 to P5
DATA, POLL, ACKN, IDLE, NAK = 1, 2, 3, 4, 5

# us: up = until the wires are at rest after power-up, push = REQ to ACK of a pushed symbol, data = REQ to the last data
# change, spread = first to last data change, gap = first data change to ACK, same = REQ to ACK if the data stay, late = the
# ACK of fault 3, release = end mark to release, lost, shut = end mark to the end of ANSWER, of CLOSE, report = cause to
# report, command = last byte to effect
PACES = {
    "mid": dict(up=0, push=4.6, data=4.2, spread=0.04, gap=1.4, same=5.6, late=30, release=120, lost=2000, shut=2000,
                report=20, command=5),
    "fast": dict(up=0, push=3, data=3, spread=0, gap=1, same=4, late=28, release=100, lost=1900, shut=1900,
                 report=0, command=0),
    "slow": dict(up=940, push=8, data=6, spread=0.06, gap=2, same=8, late=32, release=150, lost=2100, shut=2100,
                 report=1900, command=1900),
}


def now():
    return get_sim_time("ps") / 1e6


async def until(t):
    if t - now() > 1e-6:
        await Timer(round((t - now()) * 1e6), "ps")


def crc(*data):
    reg = 0xFFF
    for bit in "".join(f"{b:08b}"[::-1] for b in data):
        top = reg >> 11
        reg = (reg << 1) & 0xFFF
        if top != int(bit):
            reg ^= 0x807
    return reg


class Node:
    def __init__(self, side, pc, pace=None, bug=None):
        self.side, self.pc = side, pc
        self.pace = pace or os.environ.get("INV_RA_PACE", "mid")
        self.bug = bug or os.environ.get("INV_RA_BUG", "")
        self.t = dict(PACES[self.pace])
        if "=" in self.bug:                     # a wrong time: name=us
            name, value = self.bug.split("=")
            self.t[name] = float(value)
        self.ack, self.busy = 1, False
        self.x, self.fault = 0, 0
        self.held, self.sent_s, self.sends = None, None, 0
        self.inbox, self.outbox = [], []        # (byte, time) from the computer; (bytes, time of the cause) for it
        self.given = 0                          # time at which the last report has gone to the computer
        for work in (self._reader, self._commands, self._reporter, self._bus):
            cocotb.start_soon(work())

    # ---- the computer
    async def _reader(self):
        while True:
            if self.pace != "slow" and self.inbox:      # a small node takes a byte when it needs one
                await Timer(1, "us")
                continue
            b = await self.pc.take()
            self.inbox.append((b, now()))

    async def _byte(self):
        while not self.inbox:
            await Timer(1, "us")
        b, self.came = self.inbox.pop(0)
        return b

    async def _commands(self):
        while True:
            c = await self._byte()
            if c == 0x53:
                early = await self._byte() if self.bug == "bad_53_at_once" else None
                waited = self.held is not None
                while self.held is not None and early not in (0, *range(65, 256)) and self.bug not in ("overwrite", "overtake"):
                    await Timer(1, "us")
                while self.pace == "slow" and any(data[0] in (0x4B, 0x58) for data, _ in self.outbox):
                    await Timer(1, "us")                        # until 4B or 58 has gone to the computer
                free = now()
                n = await self._byte() if early is None else early
                if n == 0 or n > (65 if self.bug == "n65" else 64):
                    self._report([0x45, 2], self.came, behind=waited and early is None)
                    continue
                self.busy = self.bug == "bytes_first"           # no ACK until the last byte has come
                payload = [await self._byte() for _ in range(n)]
                self.busy = False
                if self.bug == "overtake" and self.held is not None:        # a second buffer: the next command is not blocked
                    cocotb.start_soon(self._refill(payload))
                    continue
                await until(max(free, self.came) + self.t["command"])
                self.held, self.sent_s = payload, self.sent_s if self.bug == "last_s" else None
            elif c == 0x46:
                k = await self._byte()
                if not 1 <= k <= (4 if self.bug == "k4" else 3):
                    self._report([0x45, 3], self.came)
                    continue
                await until(self.came + self.t["command"])
                if not (self.bug == "old_fault" and self.fault):
                    self.fault = k
            else:
                self._report([0x45, 1], self.came)
                if self.bug == "swallow":
                    await self._byte()

    async def _refill(self, payload):
        while self.held is not None:
            await Timer(1, "us")
        self.held, self.sent_s = payload, None

    def _report(self, data, cause=None, behind=False):
        """behind: the time of the report counts from the one before it (a 45 behind the 4B or 58 that freed its command)."""
        if self.bug == "one_report" and self.outbox:    # no room for a second report
            return
        self.outbox.append((data, None if behind else now() if cause is None else cause))

    async def _reporter(self):
        while True:
            while not self.outbox:
                await Timer(1, "us")
            data, cause = self.outbox[0]
            await until((self.given if cause is None else cause) + max(0, self.t["report"] - 9 * len(data)))
            await self.pc.give(data)
            self.given = now()
            self.outbox.pop(0)

    async def _wrong_report(self, data, wait):
        """A report that nobody wants, some time after now."""
        await Timer(wait, "us")
        self._report(data)

    # ---- the wires
    async def _req(self, limit=None):
        """Waits for a REQ change; False if none has come by the limit."""
        change = self.side.line(REQ).value_change
        if limit is None:
            await change
            return True
        if limit - now() < 1e-6:
            return False
        timer = Timer(round((limit - now()) * 1e6), "ps")
        return await First(change, timer) is not timer

    def _toggle(self):
        self.ack ^= 1
        self.side.drive(ACK, None if self.ack and self.bug == "ack_off" else self.ack)

    async def _listen(self, limit=None):
        """Takes a pushed frame and acknowledges every symbol. Returns the symbols and the end mark, None if none begins."""
        if not await self._req(limit):
            return None
        sym = []
        while True:
            t = now()
            if self.bug != "read_late":
                await until(t + 1)
                sym.append(sum(self.side.level(pin) << k for k, pin in enumerate(D)))
            if self.bug == "computer_first":            # an ACK waits for the computer
                while self.outbox or (self.inbox and self.held is None):
                    await Timer(1, "us")
            while self.busy:
                await Timer(1, "us")
            await until(t + self.t["push"])
            if self.bug != "deaf" or len(sym) <= 139:
                self._toggle()
            mark = now()
            if self.bug == "read_late":
                await until(mark + 1.5)
                sym.append(sum(self.side.level(pin) << k for k, pin in enumerate(D)))
            if not await self._req(mark + self.t.get("idle", 100)):
                return sym, mark

    async def _send(self, kind, s, payload=(), fault=0):
        """Gives a frame, whose first REQ change has just come."""
        e = self.x ^ (self.bug == "e")
        head = [kind | s << 4 | e << 5, len(payload)]
        c, total = crc(*head), sum(payload) % (256 if self.bug == "sum256" else 255)
        if self.bug == "sum_ff" and total == 0 and any(payload):
            total = 255
        sym = [n for b in head for n in (b & 15, b >> 4)] + [c >> 4 * i & 15 for i in range(3)]
        sym += [n for b in (*payload, total) for n in (b & 15, b >> 4)]
        if fault == 1:
            sym[-1 if self.bug == "f1_high" else 7 if self.bug == "f1_eighth" else -2] ^= 1
        limit = len(sym) - (1 if self.bug == "f2_one" else 2) * (fault == 2)
        if self.bug == "f2_seven" and fault == 2:
            limit = 7
        i, last = 0, None
        while True:
            t = now()
            if i < limit:
                if sym[i] == last:
                    await until(t + self.t["same"])
                else:
                    first = t + self.t["data"] - self.t["spread"]
                    for k, pin in enumerate(D):
                        await until(first + k * self.t["spread"] / 3)
                        self.side.drive(pin, sym[i] >> k & 1)
                    await until(first + self.t["gap"])
                if fault == 3 and i == (5 if self.bug == "f3_sixth" else 4):
                    await until(t + self.t["late"])
                self._toggle()
                last, i = sym[i], i + 1
                if kind == DATA and i == (len(sym) if self.bug == "whole_sends" else self.t.get("send_at", 1)):
                    self.sends, self.sent_s = self.sends + 1, s
            elif self.bug == "extra_ack" and fault != 2:
                await until(t + 5)
                self._toggle()
            mark = now()
            if self.bug == "release_from_last" and t == mark:       # the REQ change without ACK is forgotten
                mark = acked
            acked = mark
            if not await self._req(mark + min(100, self.t["release"])):
                break
        used = i >= (limit if self.bug == "fault_late" else self.t.get("fault_at", 1))
        if not used or self.bug == "fault_stays":
            self.fault = self.fault or fault
        if fault and used and self.bug != "no_46":
            self._report([0x46, fault])
        await until(mark + self.t["release"])
        for pin in D:
            self.side.drive(pin, None)
        return mark

    # ---- the frames
    def _code(self, sym, closing):
        """0 if the pushed frame is correct, else the code of the first of the six tests that fails."""
        count = len(sym) % 256 if self.bug == "wrap" else len(sym)
        sym = sym + [0] * 9                                             # a symbol that has not come counts as 0
        h0, n = sym[0] + 16 * sym[1], sym[2] + 16 * sym[3]
        crc_ok = crc(h0, n) == sym[4] + 16 * sym[5] + 256 * sym[6] or self.bug == "no_crc"
        if self.bug == "low3" and h0 % 16 > 8:
            h0 -= 8
        if self.bug == "len_45":
            n &= 0xCF
        kind, s = h0 % 16, h0 >> 4 & 1
        load = sym[7:7 + 2 * n] + [0] * (7 + 2 * n - len(sym))
        got = (sym + [0] * 2 * n)[7 + 2 * n:9 + 2 * n]
        total, got = (sum(load[::2]) + 16 * sum(load[1::2])) % 255, got[0] + 16 * got[1]
        if self.bug == "ff" or self.bug == "ff_data" and n:
            got %= 255
        bad_n = (kind == DATA) != (n > 0) or n > 64
        if self.bug == "n_first" and count >= 7 and (kind == DATA) != (n > 0):
            return 2
        tests = {
            "1": (count < 7, 1 if self.bug == "short" else 2),
            "2": (not crc_ok, 1),
            "3": (kind in (0, *range(6, 16)) or h0 > (0x3F if self.bug == "e_bit" else 0x1F) or bad_n, 2),
            "4": (count > 9 + 2 * n and self.bug != "long" or count < 9 + 2 * n, 2),
            "5": (total != got and not (self.bug == "data_sum" and n), 3),
            "6": (kind != ACKN or s != self.sent_s and self.bug != "any_s" if closing else kind not in (DATA, POLL) and self.bug != "any_type", 4)}
        for k in str(int(self.t.get("order", 123456))):
            if tests[k][0]:
                return tests[k][1]
        return 0

    def _drop(self):
        self.held, self.sends = None, self.sends if self.bug == "no_reset" else 0
        if self.bug != "last_s":
            self.sent_s = None

    def _answer(self, sym):
        """The answer to a pushed frame in WAIT, and the reports that it causes."""
        code, s = self._code(sym, False), sym[1] & 1 if len(sym) > 1 else 0
        if code:
            self._report([0x42, code])
            if self.bug == "wrong_x" and sym[0] == DATA:
                self.x ^= 1
            if self.bug == "wrong_drops":
                self._drop()
            return NAK, s if self.bug == "nak_s" else 0
        if sym[0] == DATA:
            n = sym[2] + 16 * sym[3]
            report = [0x52, n] + [sym[7 + 2 * i] + 16 * sym[8 + 2 * i] for i in range(n)]
            if self.bug == "shared" and self.held:              # one buffer for both directions
                self.held = (report[2:] + self.held[n:])[:len(self.held)]
            if self.bug == "data_resets":
                self.sends = 0
            if s == self.x or self.bug == "repeat_new":
                self._report(report * (2 if self.bug == "twice" else 1))
                self.x = s ^ 1
            elif self.bug == "repeat_nak":
                return NAK, 0
            elif self.bug == "repeat_late":
                cocotb.start_soon(self._wrong_report(report, 1800))
            return ACKN, s
        if self.held is not None and self.sent_s in (None, s) or self.held is not None and self.bug == "no_proof":
            return DATA, 0 if self.bug == "data_s0" else s, self.held
        if self.held is not None:
            self._report([0x4B])
            self._drop()
        return IDLE, 0 if self.bug == "idle_s0" else s

    def _closed(self, got):
        """What a closing frame does, or its absence (None)."""
        code = self._code(got[0], True) if got else None
        if self.bug == "data_in_close" and code == 4 and got[0][0] == DATA:
            self._answer(got[0])
        if code == 0:
            if self.bug != "no_4b":
                self._report([0x4B])
            self._drop()
            if self.bug == "stale_58":                          # the closing time runs on
                cocotb.start_soon(self._wrong_report([0x58], self.t["shut"] - 360))
            return
        if code and self.bug != "58_first":
            self._report([0x42, code])
        if self.bug == "one_send":
            self._drop()
        elif self.sends >= (3 if self.bug == "three" else 5 if self.bug == "five" else 4):
            self._report([0x58])
            if self.bug != "keeps":
                self._drop()
        if code and self.bug == "58_first":
            self._report([0x42, code])

    async def _bus(self):
        if self.t["up"]:                                        # before the first 1 ms is over, the wires may do anything
            for pin in (ACK, *D):
                self.side.drive(pin, 0)
            await Timer(self.t["up"], "us")
        self.side.drive(ACK, 1)
        for pin in D:
            self.side.drive(pin, None)
        while True:
            sym, mark = await self._listen()
            fault, self.fault = self.fault, 0                   # fixed now: a 46 that this frame sets free comes too late
            answer = self._answer(sym)
            if self.bug == "no_nak" and answer[0] == NAK:
                continue
            if not await self._req(mark + self.t["lost"]):
                if self.bug == "missed_counts" and answer[0] == DATA:
                    self.sends, self.sent_s = self.sends + 1, answer[1]
                if self.bug != "missed_fault":
                    self.fault = self.fault or fault
                continue
            if self.bug == "freed_fault" and self.fault:        # looks for a fault only now
                fault, self.fault = self.fault, 0
            kind, s, *payload = answer
            mark = await self._send(kind, s, *payload, fault=fault)
            if kind == DATA:
                got = await self._listen(mark + self.t["shut"])
                self._closed(got)
                if self.bug == "close_answered" and got:
                    if await self._req(got[1] + self.t["lost"]):
                        await self._send(IDLE, 0)
