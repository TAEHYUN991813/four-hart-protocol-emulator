# Quadrille(inv_f4) 노드 모형: 컴퓨터의 명령을 프레임으로 보내고, 답을 판정해 되풀이하고, 보고를 돌려줌
"""A simple node of protocol inv_f4: Node(side, pc) works from the moment it is made.

side has drive, line, level and other; pc has take() and give(). The further arguments choose how fast the node is, always
inside the limits of the text; without them the environment decides (INV_F4_SPEED, a key of SPEEDS), so that the tests of
the chip can be tried on the fastest and the slowest node:  INV_F4_SPEED=slow ./run model test_inv_f4"""
import importlib
import os
import random

import cocotb
from cocotb.queue import Queue
from cocotb.triggers import Event, Timer
from cocotb.utils import get_sim_time

CK, FR, DATA = 0, 1, (2, 3, 4, 5)       # P0 CK, P1 FR, P2 to P5 D0 to D3

# ready: from the start of the program. start: from the last byte of a command of b bytes, or from the moment when the
# computer has taken the report before. answer, again: from the end of the frame before. report: from the end of the
# answer frame to its last byte. jitter: each edge, in ns. early: T is that much ahead. ahead: frames before the report.
SPEEDS = {
    "usual": dict(ready=20, start=lambda b: 30 + 2 * b, answer=28, again=45, report=15, jitter=0, early=0, ahead=False),
    "fast": dict(ready=1, start=lambda b: 0, answer=20, again=20, report=0, jitter=0, early=1, ahead=True),
    "slow": dict(ready=99.9, start=lambda b: 199.9 + 10 * b, answer=40, again=100, report=229.9, jitter=15, early=-10, ahead=False),
    "mixed": dict(ready=50, start=lambda b: random.uniform(0, 199 + 10 * b), answer=33, again=71, report=120, jitter=15, early=-4, ahead=True),
}


def now():
    return get_sim_time("ns")


def crc(data):
    r = 0xFFFF
    for bit in (byte >> i & 1 for byte in data for i in range(8)):
        r = (r >> 1) ^ 0x8A68 if (r ^ bit) & 1 else r >> 1
    return [~r & 255, ~r >> 8 & 255]


class Node:
    tries, look = 4, 210                # node frames for one command; when it takes nibble 0, in ns after the fall of FR

    def __init__(self, side, pc, speed=None):
        self.side, self.pc = side, pc
        self.o = SPEEDS[speed or os.environ.get("INV_F4_SPEED") or "usual"]
        self.random = random.Random(4)
        self.s = 0                      # S of the command before
        self.end = 0                    # end of the last frame
        self.zero = None                # end of the last ZERO frame
        self.reports, self.given = Queue(), Event()     # those that are on their way; the last one is given and taken
        self.task = cocotb.start_soon(self._run())

    async def _until(self, t):
        if t > now():
            await Timer(round((t - now()) * 1000), "ps")

    async def _ready(self):
        await self._until(now() + self.o["ready"] * 1000)
        self.side.drive(CK, 0)
        self.side.drive(FR, 1)
        self.end = now()

    async def _run(self):
        await self._ready()
        cocotb.start_soon(self._reporter())
        while True:
            command = await self._command()
            await self._until(max(now() + self.o["start"](len(command)) * 1000, self.end + 20000))
            self.s = self._sequence(command[0])
            report = await self._exchange(command)
            self.reports.put_nowait((self.end, report))
            if not self.o["ahead"]:
                await self.given.wait()
                self.given.clear()

    async def _command(self):
        n = await self.pc.take()
        return [n] + [await self.pc.take() for _ in range(n)]

    def _sequence(self, n):
        return 1 - self.s if n else 0

    # ---- one command: up to four node frames, each with its answer frame
    async def _exchange(self, command):
        kind = 0x30 + self.s if command[0] else 0x60
        for repeats in range(self.tries):
            count = self._count()
            data = [kind, count & 255, count >> 8] + command[1:]
            await self._frame(self._edges(data + crc(data)))
            if kind == 0x60:
                self.zero = self.end
            await self._until(self.end + self.o["answer"] * 1000)
            answer = await self._frame(self._edges(None))
            if self._good(answer, self.s):
                return self._report(repeats, answer)
            if repeats < self.tries - 1:
                await self._until(self.end + self.o["again"] * 1000)
        return self._report(None, answer)

    def _report(self, repeats, answer):
        return [0xEE, 0, 0] if repeats is None else [repeats, answer[1], answer[2]]

    def _count(self):
        """T at the fall of FR, which is now."""
        if self.zero is None:
            return 65535
        return min(65535, int((now() - self.zero) // 1000) + self.o["early"])

    def _good(self, answer, s):
        return answer[0] == 0x50 + s and crc(answer[:3]) == answer[3:]

    # ---- one frame
    def _edges(self, data):
        """What happens in a frame, as (time after the fall of FR, pin, level); data None: an answer frame of 5 bytes, where
        the pin "read" stands for a look at the data wires."""
        n = len(data) if data else 5
        j = self.o["jitter"]
        at = lambda t: t + self.random.choice((-j, 0, j))
        out = [(0, FR, 0), (at(140 + 280 * n), FR, 1)]
        for k in range(2 * n):
            out += [(at(140 + 140 * k), CK, 1), (at(210 + 140 * k), CK, 0)]
            if data:
                nibble = data[k // 2] >> 4 * (k % 2) & 15
                out += [(at(140 + 140 * k), p, nibble >> i & 1) for i, p in enumerate(DATA)]
            else:
                out.append((self.look + 140 * k, "read", None))
        if data:
            out += [(at(140 + 280 * n), p, None) for p in DATA]
        return out

    async def _frame(self, edges):
        start, nibbles = now(), []
        for t, pin, level in sorted(edges, key=lambda e: e[0]):
            await self._until(start + t)
            if pin == "read":
                nibbles.append(sum(self.side.level(p) << i for i, p in enumerate(DATA)))
            else:
                self.side.drive(pin, level)
                self.end = now() if pin == FR else self.end
        return [a | b << 4 for a, b in zip(nibbles[::2], nibbles[1::2])]

    # ---- the reports, in order
    async def _give(self, report):
        await self.pc.give(report)

    async def _reporter(self):
        while True:
            end, report = await self.reports.get()
            await self._until(end + self.o["report"] * 1000)
            await self._give(report)
            while self.pc._back and not self.o["ahead"]:        # the next start counts from the moment when they are taken
                await Timer(40, "ns")
            self.given.set()


if os.environ.get("INV_F4_WRONG"):      # a node that is wrong on purpose, from selftalk_inv_f4.py, for the tests of the chip
    Node = getattr(importlib.import_module("selftalk_inv_f4"), os.environ["INV_F4_WRONG"])
