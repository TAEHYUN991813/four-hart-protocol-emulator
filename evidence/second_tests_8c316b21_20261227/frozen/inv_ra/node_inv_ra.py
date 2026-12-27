# 지어낸 버스 inv_ra 의 노드(node) 모형: 규격대로 답하고, 시험을 시험할 때는 한 가지를 일부러 틀리게 함
"""The node of protocol inv_ra as spec.md describes it. Node(side, pc) works from the moment it is made.

  pace  where it stays inside the limits of the text: fast (shortest times), mid, slow (longest times, latest reports)
        or random; default: environment variable INV_PACE or mid
  bug   one thing that it does wrong on purpose (the names are at the places in the code); default: INV_BUG or none

Three tasks: _wires talks with the partner, _commands takes the bytes of the computer, _reports hands bytes back."""
import os
import random

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

REQ, ACK, D = 0, 1, (2, 3, 4, 5)
US, MS = 1000, 1000000                               # ns


def now():
    return round(get_sim_time("ns"))


def check_word(h0, length):
    """The 12-bit CRC over the 16 header bits, H0 bit 0 first."""
    reg, bits = 4095, h0 | length << 8
    for _ in range(16):
        out, bits = (reg >> 11) ^ (bits & 1), bits >> 1
        reg = (reg * 2) % 4096 ^ (0x807 if out else 0)
    return reg


class Node:
    def __init__(self, side, pc, pace=None, bug=None, seed=1):
        self.side, self.pc, self.rng = side, pc, random.Random(seed)
        self.pace, self.bug = pace or os.environ.get("INV_PACE") or "mid", bug or os.environ.get("INV_BUG") or ""
        self.level, self.mark = 1, 0                 # of ACK; last change on REQ or ACK
        self.x = 0
        self.payload, self.since, self.sends, self.last_s = None, 0, 0, None
        self.fault, self.fault_since = 0, 0
        self.busy, self.freed = False, Event()       # a payload is held: a further 53 waits
        self.queue, self.more = [], Event()          # reports: (bytes, time of the cause)
        side.drive(ACK, 1)
        for task in (self._wires, self._commands, self._reports):
            cocotb.start_soon(task())

    def _pick(self, lo, hi):
        """A time between two limits (us), in ns."""
        if self.pace == "random":
            return self.rng.randrange(round(lo * US), round(hi * US) + 1, 20)
        return round({"fast": lo, "mid": (lo + hi) / 2, "slow": hi}[self.pace] * US / 20) * 20

    # ---- the computer (section 8)
    unread = ()

    async def _take(self):
        return self.unread.pop(0) if self.unread else await self.pc.take()

    async def _commands(self):
        while True:
            self.partway = False
            first = await self._take()
            if first == 0x53:
                n = await self._take() if self.bug == "bad53_free" else None
                if self.busy and not (n is not None and not 1 <= n <= 64):
                    while self.busy:
                        self.freed.clear()
                        if self.bug == "fault_jumps":            # it keeps the second 53 aside and goes on with the 46 behind it
                            n = await self._take()
                            aside = [await self._take() for _ in range(n)]
                            if await self._take() == 0x46:
                                self.fault, self.fault_since = await self._take(), now()
                            self.unread = [n, *aside]
                            n = None
                        await self.freed.wait()
                    self.behind = now() + 2 * MS     # it was blocked until now, as all behind it: that counts from 2 ms on
                n = await self._take() if n is None else n
                if not 1 <= n <= (127 if self.bug == "n127" else 64):
                    self._report([0x45, 2])
                    continue
                self.partway = True
                data = [await self._take() for _ in range(n)]
                self.busy, self.payload, self.old_x = True, data, self.x
                if self.bug != "sends_kept":
                    self.sends = 0
                if self.bug != "last_s_kept":
                    self.last_s = None
                self.since = max(now() + self._pick(0, 1900), self.behind) if self.bug != "freed_counts" else now()
            elif first == 0x46:
                self.partway = True
                k = await self._take()
                if 1 <= k <= 3:
                    self.fault, self.fault_since = k, max(now() + self._pick(0, 1900), self.behind)
                elif self.bug != "bad_k_silent":
                    self._report([0x45, 3])
            else:
                self._report([0x45, 1])

    behind = 0

    def _report(self, data, cause=None):
        self.queue.append((list(data), now() if cause is None else cause))
        self.more.set()

    async def _reports(self):
        while True:
            while not self.queue:
                self.more.clear()
                await self.more.wait()
            data, cause = self.queue.pop(0)
            if self.pace in ("slow", "random"):      # the last byte still arrives within 2 ms
                late = self._pick(0, 1920 - 12 * len(data))
                if cause + late > now():
                    await Timer(cause + late - now(), "ns")
            self.handing = True
            await self._hand(data)
            self.handing = False

    handing = partway = False                        # in the middle of a report, of a command

    async def _hand(self, data):
        for i in range(len(data)):
            if self.bug == "report_buffer" and data[0] == 0x52 and i > 1:
                data[i] = self.buffer[i - 2] if i - 2 < len(self.buffer) else data[i]
            await self.pc.give([data[i]])
        if data[0] in (0x4B, 0x58):
            self.busy = False
            self.freed.set()

    buffer = ()

    # ---- the wires (section 2)
    async def _at(self, t):
        if t > now():
            await Timer(t - now(), "ns")

    async def _req(self, until):
        """Waits for a REQ change; False if none has come by the time `until` (None: no limit)."""
        change = self.side.line(REQ).value_change
        if until is None:
            await change
            return True
        if until <= now():
            return False
        timer = Timer(until - now(), "ns")
        return await First(change, timer) is not timer

    def _toggle(self):
        self.level ^= 1
        self.side.drive(ACK, self.level)
        self.mark = now()

    async def _hear(self, until):
        """A pushed frame: (symbols, time of its first REQ change) once it has ended, or None if none has begun."""
        if not await self._req(until):
            return None
        first, sym = now(), []
        while True:
            took = {"ack_late": 9 * US, "ack_early": 2 * US}.get(self.bug) or self._pick(3, 8)
            if self.bug == "levels" and self.side.level(REQ) == self.level:
                took = 0                             # it looks at levels, not at changes: nothing to do
            await self._at(now() + took)
            if took:
                while self.bug == "stall" and (self.queue or self.handing) or self.bug == "byte_blocks" and self.partway:
                    await Timer(US, "ns")            # no ACK before the computer has taken the reports, or sent the rest
                sym.append(sum(self.side.level(p) << i for i, p in enumerate(D)))
                self._toggle()
                if self.bug == "early_report" and len(sym) == 9 + 2 * (sym[2] | sym[3] << 4 if len(sym) > 3 else 0) and sym[0] == 1:
                    self._report([0x52, len(sym[7:-2]) // 2] + [a | b << 4 for a, b in zip(sym[7:-2:2], sym[8:-2:2])])
            limit = self.mark + 100 * US
            if self.bug == "close_timer" and until is not None:
                limit = min(limit, until)
            if not await self._req(limit):
                break
        self.buffer = [a | b << 4 for a, b in zip(sym[7::2], sym[8::2])]
        if self.bug == "one_buffer" and self.payload is not None and len(sym) > 9:
            self.payload[:] = (self.buffer + self.payload[len(self.buffer):])[:len(self.payload)]
        return sym, first

    async def _say(self, sym, fault, timeout, begun):
        """A fetched frame. Calls begun() at the ACK change of the first symbol; returns whether it was fetched."""
        drop = self.mark + timeout
        if not await self._req(drop):
            return False
        there, sent = len(sym) - (0 if fault != 2 else 1 if self.bug == "fault2_one" else 2), 0
        if self.bug == "ack_more":
            there += 1
            sym = sym + [0]
        while True:
            start = self.mark = now()
            if sent < there:
                data = {"data_late": 7 * US, "data_early": 2 * US}.get(self.bug) or self._pick(3, 6)
                gap = 500 if self.bug == "ack_close" else self._pick(1, 2)
                late = fault == 3 and sent == (3 if self.bug == "fault3_fourth" else 4)
                if late:
                    gap = self._pick(28, 32) - data
                    if self.bug == "fault3_data":
                        data, gap = data + gap - 1500, 1500
                await self._at(start + data)
                for i, p in enumerate(D):
                    self.side.drive(p, sym[sent] >> i & 1)
                await self._at(start + data + gap)
                self._toggle()
                sent += 1
                if sent == 1:
                    begun()
                if sent == there and self.bug in ("release_early", "release_from_ack"):
                    cocotb.start_soon(self._let_go(self.mark + (60 * US if self.bug == "release_early" else 125 * US)))
            if self.bug == "timer_runs" and self.mark > drop or self.bug == "no_end" and sent == there:
                break
            if not await self._req(self.mark + 100 * US):
                break
        self.partial = sent < there
        if self.bug not in ("release_early", "release_from_ack"):
            cocotb.start_soon(self._let_go(self.mark + (170 * US if self.bug == "release_late" else self._pick(100, 150))))
        return True

    async def _let_go(self, t):
        await self._at(t)
        for p in D:
            self.side.drive(p, None)

    partial = False

    # ---- frames (sections 3 to 7)
    def _judge(self, sym, closing):
        """Section 6: the code of the first test that fails, 0 if the frame is right."""
        count = len(sym) % 256 if self.bug == "count_byte" else len(sym)
        if count < 7:
            return 2
        h0, n = sym[0] | sym[1] << 4, sym[2] | sym[3] << 4
        kind, known = h0 & 15, h0 & 15 in (1, 2, 3, 4, 5) and h0 < 32
        known = known and ({"n65": 0 < n, "n0": n < 65}.get(self.bug, 0 < n < 65) if kind == 1 else n == 0)
        if not known and self.bug == "type_first":
            return 2
        if check_word(h0, n) != sym[4] + 16 * sym[5] + 256 * sym[6]:
            return 1
        if not known or count != 9 + 2 * n:
            return 2
        allowed = kind == 3 and (h0 >> 4 == self.last_s or self.bug == "any_s") if closing else kind in (1, 2)
        if not allowed and self.bug == "place_first":
            return 4
        total, last = sum(self.buffer[:n]) % (256 if self.bug == "sum256" else 255), self.buffer[n]
        if last != total and not (self.bug == "sum_ff" and last == 255 and total == 0):
            return 3
        return 0 if allowed else 4

    def _fix(self, sym, first):
        """The answer to a frame that has ended in WAIT: TYPE, S, payload, fault."""
        code, body = self._judge(sym, False), []
        fault = self.fault if first >= self.fault_since else 0
        if code:
            if self.bug == "wrong_poll_proves" and sym[0] == 2 and self.last_s not in (None, sym[1] & 1):
                self.payload = None
                self._report([0x4B])
            if self.bug != "short_silent" or len(sym) > 6:
                self._report([0x42, code])
            if self.bug == "wait_counts" and self.payload is not None and self.sends:
                self.sends += 1
                if self.sends > 3:
                    self.payload = None
                    self._report([0x58])
            if self.bug == "wrong_flips" and sym[0] == 1:
                self.x ^= 1
            return 5, sym[1] & 1 if self.bug == "nak_s" and len(sym) > 1 else 0, body, fault
        kind, s = sym[0], sym[1]
        if kind == 1:
            new = s == self.x
            if (new or self.bug == "repeat_told") and self.bug != "early_report":
                self._report([0x52, len(self.buffer) - 1] + self.buffer[:-1])
            if new or self.bug == "repeat_flips":
                self.x ^= 1
            return 3, s, body, fault
        if self.payload is None or first < self.since:
            return 4, s, body, fault
        if self.last_s not in (None, s) and self.bug != "other_s_data":
            self.payload = None
            self._report([0x4B])
            return 4, s, body, fault
        return 1, s, list(self.payload), fault

    def _symbols(self, kind, s, body, fault):
        h0 = kind + 16 * s + 32 * (0 if self.bug == "e_zero" and kind != 3 else self.old_x if self.bug == "old_e" and kind == 1 else self.x)
        crc, total = check_word(h0, len(body)), sum(body) % (256 if self.bug == "sum256" else 255)
        if self.bug == "sum_ff" and body and total == 0:
            total = 255
        if fault == 1:
            total = total + 1 & 255 if self.bug == "fault_plus" else total ^ 1
        data = [h0, len(body)]
        return [x for b in data for x in (b & 15, b >> 4)] + [crc & 15, crc >> 4 & 15, crc >> 8] + \
               [x for b in body + [total] for x in (b & 15, b >> 4)]

    async def _wires(self):
        await Timer(500, "us")                       # power-up: the partner makes no change before 1 ms
        while True:
            heard = await self._hear(None)                                       # WAIT
            await self._answer(*self._fix(*heard))

    async def _answer(self, kind, s, body, fault):
        def begun():                                 # the ACK change of the first symbol: a send, and the fault is used up
            if fault and self.bug != "fault_stays":
                self.fault = 0
            if kind == 1:
                self.sends, self.last_s = self.sends + 1, s

        if self.bug == "unfetched_counts" and kind == 1:
            self.sends, self.last_s = self.sends + 1, s
            begun = lambda: None  # noqa: E731
        if self.bug == "unfetched_fault":
            self.fault = 0
        if not await self._say(self._symbols(kind, s, body, fault), fault, self._pick(1900, 2100), begun):
            return
        if self.bug == "partial_no_send" and self.partial and kind == 1:
            self.sends -= 1
        if fault:
            self._report([0x46, fault])
        if kind == 1:
            await self._close()

    async def _close(self):
        """CLOSE: a matching ACK delivers the payload, everything else and no frame at all make the send fail."""
        heard, codes = await self._hear(self.mark + self._pick(1900, 2100)), []
        if heard is not None:
            code = self._judge(heard[0], True)
            if not code:
                self.payload = None
                self.x ^= self.bug == "shared_bit"
                self._report([0x4B])
                return
            codes = [[0x42, code]]
            if self.bug == "close_data" and code == 4 and heard[0][0] == 1 and heard[0][1] == self.x:
                self.x ^= 1
                codes = [[0x52, len(self.buffer) - 1] + self.buffer[:-1]]
        elif self.bug == "unclosed_dropped":
            self.payload = None
        if self.sends >= {"give_up_3": 3, "give_up_5": 5}.get(self.bug, 4) and self.payload is not None:
            self.payload = None
            codes.append([0x58])
        for data in codes[::-1] if self.bug == "58_first" else codes:
            self._report(data)
        if self.bug == "close_answered" and heard is not None:
            await self._answer(5, 0, [], 0)
