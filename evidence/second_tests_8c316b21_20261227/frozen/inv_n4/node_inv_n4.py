# Tessel-4 노드 모형: 컴퓨터의 명령을 받아 프레임을 보내고 보고한다. 숫자와 일부러 낸 실수는 모두 인자이다
"""class Node(side, pc): a simple node of Tessel-4, written from spec.md alone.

Every number of the text is an entry of NUMBERS (ns) and can be given as an argument; a pair (low, high) stands for a new
random number each time. `wrong` is a set of names of mistakes that the node makes on purpose, see the uses of self.bad.
STYLES are nodes that all keep to the text. The environment variable T4_NODE ("style=slow", "wrong=rows", "window=19", with
commas between them) changes the default node, so that ./run model can put another one in the place of the chip."""
import os
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

CK, D = 0, (1, 2, 3, 4)
NUMBERS = dict(
    ck_low=2000,                                   # power-up to CK low
    high=5000, low=5000, change=1000, spread=0,    # a slot: high time, low time, data change after the rising edge
    first_change=None, release=None,               # the change in slot 1 and the release, if they differ from `change`
    boot=1000_000, gap_ok=30_000, gap_failed=1000_000, after_byte=5000, start=20_000,   # E, and the start after E
    resend=45_000, report=3000, report_bad=3000,   # from the last falling edge or the offending byte
    window=20, closing=1, attempts=4, answers=(6, 9),
    crc0=0x1F, poly=0x1D, modulo=255, top=64)
STYLES = dict(
    plain={},
    fast=dict(ck_low=20, high=4900, low=4900, change=800, start=0, resend=30_000, report=0, report_bad=0),
    slow=dict(ck_low=49_900, high=5100, low=5100, change=1140, spread=60, start=499_000, resend=100_000, report=498_000,
              report_bad=498_000, apart=True),
    jitter=dict(ck_low=(20, 49_000), high=(4900, 5100), low=(4900, 5100), change=(800, 1140), spread=(0, 60), start=(0, 480_000),
                resend=(30_000, 100_000), report=(0, 480_000), report_bad=(0, 480_000), apart=True),
    patient=dict(start=300_000, report=100_000, waits=True))       # goes on only when the computer has fetched the report


def now():
    return round(get_sim_time("ns"))


async def until(t):
    if t > now():
        await Timer(t - now(), "ns")


class Node:
    def __init__(self, side, pc, style=None, wrong=(), spoil=None, seed=4, **numbers):
        env = dict(x.split("=") for x in os.environ.get("T4_NODE", "").split(",") if x) if style is None and not numbers else {}
        k = dict(NUMBERS, apart=False, waits=False)
        k.update(STYLES[style or env.pop("style", "plain")])
        self.bad = set(wrong) | set(filter(None, env.pop("wrong", "").split("+")))
        k.update({name: int(v) for name, v in env.items()}, **numbers)
        self.side, self.pc, self.k, self.spoil, self.rng = side, pc, k, spoil, random.Random(seed)
        self.seq, self.levels, self.queue, self.handed, self.blocks = 0, [None] * 4, [], 0, 0
        self.fall = now()
        self.free = now() + self.num("boot")       # no first attempt before this
        cocotb.start_soon(self._reports())
        self.task = cocotb.start_soon(self._run())

    def num(self, name):
        v = self.k[name]
        return self.rng.randint(*v) if isinstance(v, tuple) and name != "answers" else v

    # ---- the frame
    def frame(self, data):
        n = len(data)
        rows = [data[i:i + 8] for i in range(0, n, 8)]
        body = [row[c] for c in range(8) for row in rows if c < len(row)]
        if "rows" in self.bad:
            body = list(data)
        if "short_row" in self.bad and n % 8 and n > 8:
            body[-1], body[-2] = body[-2], body[-1]
        r = self.k["crc0"]
        for i in range(16):
            top, r = r >> 4, r * 2 & 31
            if top != (n | self.seq << 8) >> i & 1:
                r ^= self.k["poly"]
        total = 0
        for b in data:
            total += b
            if "sum_ff" in self.bad:
                total = (total & 255) + (total >> 8)
        total = total if "sum_ff" in self.bad else total % self.k["modulo"]
        out = []
        for b in [n, self.seq, r] + body + [total]:
            pair = [b % 16, b // 16]
            if "high_first" in self.bad:
                pair.reverse()
            if "mirror" in self.bad:
                pair = [int(f"{x:04b}"[::-1], 2) for x in pair]
            out += pair
        return self.spoil(out) if self.spoil else out

    # ---- the wires
    async def _data(self, levels):
        """The change of this slot: `levels` for D0..D3, each 0, 1 or None (released), within `spread`."""
        order, spread = [0, 1, 2, 3], self.num("spread")
        self.rng.shuffle(order)
        t = now()
        for step, i in enumerate(order):
            if levels[i] != self.levels[i]:
                await until(t + spread * step // 3)
                self.side.drive(D[i], levels[i])
        self.levels = list(levels)

    async def _slot(self, start, levels=None, change="change"):
        """One slot from its rising edge at `start` to the falling edge; returns what D0..D3 show there."""
        await until(start)
        rise = now()
        self.side.drive(CK, 1)
        if levels is not None:
            at = self.num(change) if self.k[change] is not None else self.num("change")
            await until(rise + at)
            await self._data(levels)
        if "reads_early" in self.bad:
            await until(rise + 2500)
            early = self._read()
        await until(rise + self.num("high"))
        self.side.drive(CK, 0)
        self.fall = now()
        if "reads_late" in self.bad:
            await until(self.fall + 3000)
        return early if "reads_early" in self.bad else self._read()

    def _read(self):
        return sum((str(self.side.line(p).value) == "1") << i for i, p in enumerate(D))

    async def _attempt(self, nibbles, start):
        """One attempt; True if the right answer came."""
        right = self.k["answers"][self.seq]
        for j, x in enumerate(nibbles):
            levels = [x >> i & 1 for i in range(4)]
            if "ones_open" in self.bad:
                levels = [0 if v == 0 else None for v in levels]
            await self._slot(start, levels, "change" if j else "first_change")
            start = self.fall + self.num("low")
        open_ = [1 if "keeps_ones" in self.bad and v == 1 else None for v in self.levels]
        v = await self._slot(start, open_, "release")
        for k in range(1, self.k["window"] + 1):
            if not ("turn_read" in self.bad and v != 15 and k == 1):
                v = await self._slot(self.fall + self.num("low"))
            if v != 15:
                if "early_report" in self.bad:
                    self._report([0x10, 1] if v == right else [0x11, 4], self.fall)
                closing = 0 if "no_close_w20" in self.bad and k == 20 else self.k["closing"]
                for _ in range(closing):
                    w = await self._slot(self.fall + self.num("low"))
                    v = w if "last_counts" in self.bad and w != 15 else v
                return v == right or ("any_answer" in self.bad and v in self.k["answers"])
        if "late_read" in self.bad:
            await until(self.fall + 9000)
            return self._read() == right
        return False

    # ---- the reports
    def _report(self, data, cause, bad=False):
        self.queue.append((data, cause + self.num("report_bad" if bad else "report"), bad))

    async def _reports(self):
        """Hands over the reports in their order: `report` after the last falling edge, `report_bad` after the offending byte and the
        report before it, but always early enough for the reports that wait behind."""
        while True:
            await Timer(100, "ns")
            if self.queue:
                data, due, bad = self.queue[0]
                if bad:
                    due = max(due, self.handed + self.num("report_bad"))
                due = min([due] + [d - 40_000 * i for i, (_, d, b) in enumerate(self.queue) if i and not b])
                if now() < due:
                    continue
                if not ("loses" in self.bad and len(self.pc._back) > 2):
                    await self.pc.give(data)
                self.handed = now()
                self.queue.pop(0)

    async def _settled(self):
        """Unless its reports go their own way, the node goes on only after it has handed over the report."""
        while self.queue and not self.k["apart"]:
            await Timer(100, "ns")
        while self.k["waits"] and self.pc._back:
            await Timer(100, "ns")

    # ---- the commands
    async def _take(self):
        """The next byte of the computer."""
        if "impatient" in self.bad:                # gives up a command when a byte is missing for 1 ms
            t = now()
            while not self.pc._in and now() - t < 1000_000:
                await Timer(1, "us")
            if not self.pc._in:
                return None
        return await self.pc.take()

    async def _bad_command(self, x):
        if "bad_waits" in self.bad:
            await until(self.free)
        if "bad_resets_gap" in self.bad and self.fall + 30_000 > now() - 2000_000:
            self.free = min(self.free, self.fall + 30_000)
        if "bad_sets_gap" in self.bad:
            self.free = self.fall + 1000_000
        if "bad_inverts" in self.bad:
            self.seq ^= 1
        self._report([0x1F, x], now(), bad=True)
        await self._settled()

    async def _run(self):
        await until(now() + self.num("ck_low"))
        self.side.drive(CK, 0)
        if "power_glitch" in self.bad:
            for level in (1, 0):
                await Timer(3, "us")
                self.side.drive(CK, level)
        if "ones_at_rest" in self.bad:
            self.side.drive(D[3], 1)
        while True:
            c = await self.pc.take()
            if c != 1 and not ("loose_command" in self.bad and c == 0x81):
                await self._bad_command(c)
                continue
            n = await self._take()
            if n is None:
                continue
            if n == 0 or n > self.k["top"]:
                await self._bad_command(n)
                continue
            data = [await self._take() for _ in range(n)]
            if None in data:
                continue
            start = max(now() + self.num("after_byte"), self.free) + self.num("start")
            if "boot_late" in self.bad and not self.blocks:
                start = max(start, now() + 1000_000)   # counts the 1000 us after power-up from the first block
            self.blocks += 1
            if "timer_wraps" in self.bad and now() > self.free + 655_000:
                start += 655_000 - (now() - self.free) % 655_000
            await self._block(data, start)

    async def _block(self, data, start):
        """All attempts of one block, and its report."""
        nibbles = self.frame(data)
        for a in range(1, self.k["attempts"] + 1):
            ok = await self._attempt(nibbles, start)
            if ok:
                break
            start = self.fall + self.num("resend")
            if "resend_seq" in self.bad:
                self.seq ^= 1
                nibbles = self.frame(data)
            if "resend_payload" in self.bad and len(data) > 1:
                nibbles[6:8], nibbles[8:10] = nibbles[8:10], nibbles[6:8]
            if "resend_rows" in self.bad:              # the table order is applied again to bytes that are in this order already
                body = [x | y << 4 for x, y in zip(nibbles[6:-2:2], nibbles[7:-2:2])]
                nibbles = self.frame(body)
            if "resend_slow" in self.bad:              # the frame is computed again, 1 us for each byte
                start += len(data) * 1000
        self.free = self.fall + (self.num("gap_ok") if ok else self.num("gap_failed"))
        if "early_report" not in self.bad:
            self._report([0x10, a] if ok else [0x11, 4], self.fall)
        if ok or "keeps_seq" not in self.bad:
            self.seq ^= 1
        await self._settled()
