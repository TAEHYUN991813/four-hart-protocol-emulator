# Tiltpair(inv_fp) 노드 모형: 두 선의 변화를 모아 요청을 풀고, 컴퓨터의 load 로 답하고 보고하는 단순한 기준 구현
"""A simple node of Tiltpair, written from spec.md on drive, line, level and other. It writes down every change of the two
wires, and reads the frame when both wires have been high for 2 us; the answer is due 10 us after the end at the earliest.

  Node(side, pc)                     works from the moment it is made
  style   how it uses the freedom of the text: plain, early, slow, mixed (default: the variable NODE_STYLE, else plain)
  bug     one thing that it does wrong on purpose (default: the variable NODE_BUG, else none); the names are in the list
          BUGS of selftalk_inv_fp.py"""
import os
import random

import cocotb
from cocotb.triggers import Event, First, ReadOnly, Timer
from cocotb.utils import get_sim_time

P, N = 0, 1
NS, US = 1_000, 1_000_000
BIT = 150 * NS
FULL, EMPTY = 0xA0, 0x50
EMPTY1 = [EMPTY + 1] + [0] * 9
#          start of the answer (us), shift of the changes (ns), a 1-byte / 10-byte report leaves after (us), looks for bytes every (us)
STYLES = {"plain": (12.0, "0", 3, 3, 2), "early": (10.02, "-", 2.2, 2.2, 2), "slow": (19.96, "+", 298, 205, 480),
          "mixed": (15.0, "r", 50, 25, 100)}


def now():
    return int(get_sim_time("ps"))


def crc(data):
    reg = 0
    for byte in data:
        for i in range(7, -1, -1):
            out = reg >> 10 & 1
            reg = reg << 1 & 0x7FF
            if out ^ (byte >> i & 1):
                reg ^= 0x5F3
    return reg


def total(payload):
    s = 0
    for b in payload:
        s += b
        if s >= 255:
            s -= 255
    return s


class Node:
    def __init__(self, side, pc, style=None, bug=None, seed=7):
        self.side, self.pc, self.rng = side, pc, random.Random(seed)
        self.bug = bug or os.environ.get("NODE_BUG") or None
        self.start, self.shift, self.rep1, self.rep10, self.look = STYLES[style or os.environ.get("NODE_STYLE") or "plain"]
        self.grid = now() % (10 * NS)               # the changes of the pins lie on a grid of 10 ns
        self.seq = 1 if self.bug == "first bit 1 is a repeat" else None
        self.last = self.encode(EMPTY1) if self.bug == "first bit 1 is a repeat" else None
        self.load, self.part, self.waiting, self.told = None, [], [], False
        self.changes, self.wake, self.rise = [], Event(), 0
        self.jobs = [cocotb.start_soon(job) for job in (self.record(), self.listen(), self.feed(), self.report())]

    async def until(self, t):
        if t > now():
            await Timer(t - now(), "ps")

    # ---- the wires
    async def record(self):
        p, n = self.side.line(P), self.side.line(N)
        while True:
            await First(p.value_change, n.value_change)
            await ReadOnly()
            try:
                self.changes.append((now(), self.side.level(P), self.side.level(N)))
            except ValueError:                      # both sides drive, with different levels
                self.changes.append((now(), 0, 0))
            self.wake.set()

    def at(self, t):
        return next((c[1:] for c in reversed(self.changes) if c[0] <= t), (1, 1))

    async def listen(self):
        low = 0
        while True:
            self.changes.clear()
            self.wake.clear()
            await self.wake.wait()
            begin = self.changes[0][0]
            await Timer(20, "ns")
            if self.at(now()) == (0, 0):            # both low from rest: a restart or a short low
                early = self.bug == "0xB0 before the end of the restart"
                while self.at(now()) == (0, 0):
                    await Timer(20, "ns")
                    if early and now() - begin > 10 * US:
                        early = False
                        self.tell([0xB0], now() - 3 * US)
                rise = next(c[0] for c in self.changes if c[0] > begin + 20 * NS and c[1:] != (0, 0))
                low = rise - begin + (low if self.bug == "short lows add up" else 0)
                await Timer(20, "ns")
                again = self.bug == "a low soon after a restart is another one" and self.rise and begin - self.rise < 10 * US
                if low >= (4 if self.bug == "restart after 4 us" else 7.5) * US or again:
                    self.restart(begin, rise)
                    low = 0
                continue
            rest = 0.5 if self.bug == "a short rest is enough" else 2
            while not (self.at(now()) == (1, 1) and now() - self.changes[-1][0] >= rest * US):
                await Timer(50, "ns")
                if self.bug in ("0xE2 before the end", "0xE1 before the end") and not self.told:
                    v = self.read(begin, now() - BIT)
                    if v == (0xE2 if "E2" in self.bug else 0xE1):
                        self.told = True
                        self.tell([v], now() - 3 * US)
            await self.frame(begin, self.changes[-1][0])
            self.told = False

    def restart(self, begin, rise):
        self.rise = rise
        if self.bug != "a restart keeps the sequence bit":
            self.seq = self.last = None
        if self.bug == "a restart drops the load":
            self.load = None
        if self.bug == "a restart drops a part of a load":
            self.part.clear()
        if self.bug != "0xB0 before the end of the restart":
            self.tell([0xB0], rise)

    # ---- reading a frame
    def symbols(self, begin, end):
        """One symbol a bit: 0, 1, H (both high), L (both low), following the changes of the wires."""
        out, pos = "", begin
        early, late = self.bug == "samples 25 ns into each bit", self.bug == "samples 125 ns into each bit"
        while pos < end + BIT:
            out += {(0, 1): "0", (1, 0): "1", (1, 1): "H", (0, 0): "L"}[self.at(pos + (BIT // 6 if early else BIT * 5 // 6 if late else BIT // 2))]
            pos += BIT
            near = [c[0] for c in self.changes if abs(c[0] - pos) < 40 * NS]
            if near and not early and not late:
                pos = sum(near) // len(near)
        if self.bug == "reads P only":
            out = out.replace("L", "0")
            out = out[:-1].replace("H", "1") + "H" if out.endswith("H") else out.replace("H", "1")
        return out

    def read(self, begin, end):
        """None: no frame; 0xE1 to 0xE3: a wrong one; else (sequence bit, tag, payload)."""
        bug, s = self.bug, self.symbols(begin, end)
        j = next((k for k in range(1, len(s)) if s[k] == s[k - 1] or s[k] in "HL"), 0) - 1
        if bug == "hunts for the start word":
            j = s.find("00100111")
        word = s[j:j + 8]
        if j < 0 or word != "00100111":
            if bug == "0xE1 for eight equal bits after a wrong start word" and ("0" * 8 in s or "1" * 8 in s):
                return 0xE1
            if bug == "0xE1 for a wrong start word" and j >= 0 and len(word) == 8 and word[7] in "HL":
                return 0xE1
            if not (bug == "looks at the first two bits of the start word only" and word[:2] == "00" and set(word) == {"0", "1"}):
                return None
        data, last, n, k, fault = "", None, 0, j, None
        if bug == "counts equal bits from the kind on (rx)":
            data, k = word, j + 8
        while not fault and (len(data) < 112 or n == 7 and bug != "expects no stuffed bit at the end"):
            b = s[k] if k < len(s) else "H"
            k += 1
            if b in "HL":
                fault = 0xE1
            elif n == 7:
                if b == last and bug != "drops an eighth equal bit":
                    fault = 0xE1
                last, n = b, 0 if bug == "a stuffed bit does not count (rx)" else 1
            else:
                n = n + 1 if b == last else 1
                last = b
                data += b
        if not fault and s[k:k + 1] != "H" and bug != "does not look at the end":
            fault = 0xE1
        got = [int(data[i:i + 8], 2) for i in range(8, len(data) - 7, 8)]
        if len(got) >= 4 and (fault is None or bug in ("the first fault in time wins", "0xE2 before the end")):
            check = got[2] << 8 | got[3]
            if bug == "does not compare the five zeros":
                check &= 0x7FF
            kinds = [0xF0, 0xF1] if bug != "looks at the high half of the kind only" else range(0xF0, 0x100)
            if check != crc(got[:2]) or got[0] not in kinds:
                return 0xE2
        if fault:
            return fault
        want = total(got[4:12])
        if got[12] != want and not (bug == "takes 0xFF for 0x00" and want == 0 and got[12] == 0xFF):
            return 0xE3
        return got[0] & 1, got[1], got[4:12]

    # ---- requests, answers, reports
    async def frame(self, begin, end):
        v, bug = self.read(begin, end), self.bug
        if bug == "takes both wires low as a restart anywhere":
            lows = [(a, b) for a, b in zip(self.changes, self.changes[1:]) if a[1:] == (0, 0) and b[0] - a[0] > 7.5 * US]
            if lows:
                self.restart(begin, end)
                return
        if v is None or self.told:
            return
        if isinstance(v, int):
            self.tell([v], end)
            if bug == "a wrong payload check changes the sequence bit" and v == 0xE3:
                self.seq = 1 - (self.seq or 0)
            if bug == "a wrong frame uses up the load":
                self.load = None
            if bug == "a wrong frame forgets the last answer":
                self.seq = None
            if bug == "a wrong frame drops a part of a load":
                self.part.clear()
            if bug == "answers a wrong payload check" and v == 0xE3 and self.last:
                await self.send(self.last, end + int(self.start * US))
            return
        seq, tag, payload = v
        if seq == self.seq and not (bug == "a repeat with other bytes is new" and self.what != v):
            if bug == "a repeat uses a load that came since" and self.load:
                self.last, self.load = self.encode([FULL + seq, *self.load[0]]), None
            if bug == "the next load overwrites the answer" and self.load:
                self.last = self.encode([FULL + seq, *self.load[0]])
            if bug == "reports a repeat":
                self.tell([0x60, tag, *payload], end)
            await self.send(self.last, end + int(self.start * US))
            return
        if bug == "a load counts until the answer starts":
            await self.until(end + int(self.start * US) - US)
            end_of_loads = now()
        else:
            end_of_loads = end
        self.seq, self.what, use = seq, v, None
        if self.load and self.load[1] <= end_of_loads:
            use, self.load = self.load[0], None
        elif bug == "a part of a load counts" and self.part:
            use, self.part = (self.part + [0] * 8)[:9], []
        kind = (FULL if use else EMPTY) + (0 if bug == "answers with sequence bit 0" else seq)
        self.last = self.encode([kind, *(use or [0] * 9)])
        report = [0x61 if use else 0x60, tag, *payload]
        if bug == "reports before it answers":
            await self.pc.give(report)
        else:
            self.tell(report, end)
        await self.send(self.last, end + int(self.start * US))

    def encode(self, head_and_payload):
        kind, tag, *payload = head_and_payload
        c, s, bug = crc([kind, tag]), total(payload), self.bug
        if bug == "sends 0xFF for a sum of 255" and s == 0 and any(payload):
            s = 0xFF
        data = "".join(f"{b:08b}" for b in [0x27, kind, tag, c >> 8, c & 0xFF, *payload, s])
        out, last, n = "01" * 12, None, 0
        for i, b in enumerate(data):
            n = n + 1 if b == last else 1
            last = b
            out += b
            if n == 7 and not (bug == "no stuffed bit at the end" and i == len(data) - 1):
                last, n = "1" if b == "0" else "0", 0 if bug == "a stuffed bit does not count (tx)" else 1
                out += last
        return out

    async def send(self, bits, t0):
        """Drives both wires from the start of the frame to its end."""
        bug, step = self.bug, 10 * NS
        t0 += {"starts the answer after 21 us": 9 * US, "starts the answer after 9 us": -3 * US}.get(bug, 0)
        t0 += (self.grid - t0) % step
        old, moves = (None, None), []
        for k, b in enumerate(bits + "Z"):
            new = {"0": (0, 1), "1": (1, 0), "Z": (None, None)}[b]
            if bug == "drives both wires high in one bit" and k == 70:
                new = (1, 1)
            if bug == "releases a wire instead of driving it high":
                new = tuple(v or None if v != 0 else 0 for v in new)
                new = tuple(None if v == 1 else v for v in new)
            for pin in (P, N):
                if new[pin] != old[pin]:
                    off = {"0": 0, "-": -step, "+": step, "r": self.rng.choice((-step, 0, step))}[self.shift]
                    if k == 0 and pin == P:
                        off = 0
                    if bug == "one change 20 ns late" and k == 70:
                        off = 2 * step
                    if bug == "releases the wires 1 us late" and b == "Z":
                        off = US
                    moves.append((t0 + k * BIT + off, pin, new[pin]))
            old = new
        if bug == "a short low drops the answer":
            await self.until(t0 - US)
            if self.changes[-1][0] > t0 - self.start * US + 2 * US:
                return
        for t, pin, v in sorted(moves, key=lambda m: m[0]):
            await self.until(t)
            self.side.drive(pin, v)
        if bug == "keeps N driven after its answer":
            self.side.drive(N, 1)
        await Timer(100, "ns")

    # ---- the computer
    async def try_take(self):
        job = cocotb.start_soon(self.pc.take())
        await Timer(100, "ns")
        if job.done():
            return job.result()
        job.cancel()
        return None

    async def feed(self):
        """Fills the place for one load; the bytes after it wait in the queue."""
        while True:
            await Timer(self.look, "us")
            while not self.load:
                b = await self.try_take()
                if b is None:
                    break
                self.part.append(b)
                if len(self.part) == 9:
                    self.load, self.part = (self.part, now()), []

    def tell(self, data, end):
        wait = 330 if self.bug == "reports after 330 us" else self.rep10 if len(data) > 1 else self.rep1
        self.waiting.append((end + int(wait * US), data))

    async def report(self):
        while True:
            if self.waiting:
                due, data = self.waiting.pop(0)
                await self.until(due)
                if self.bug == "loses the bytes that a slow computer does not take":
                    job = cocotb.start_soon(self.pc.give(data))
                    await Timer(200, "us")
                    if not job.done():
                        job.cancel()
                    continue
                await self.pc.give(data[:-1] if self.bug == "loses the last byte of a report" and len(data) > 1 else data)
            await Timer(1, "us")
