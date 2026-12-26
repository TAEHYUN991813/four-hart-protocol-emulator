# 지어낸 규약 Longburst 의 노드 모형: 칩 자리에 서서 REQ 의 요청을 받고, ANS 로 답하고, 컴퓨터에 보고
"""A simple node of the bus "Longburst" (spec.md) on the four functions drive, line, level and other.

  Node(side, pc)                         works from now on: power on
  Node(side, pc, answer=1800, ...)       other numbers than the ones of PACE and LIMITS: a slow, a quick or a wrong node
  Node(side, pc, wrong="answer stays")   does one thing wrong on purpose, see the places with self.wrong

All times are in us. The wire side never waits for the computer: the reports go through a queue."""
from math import ceil, floor

import cocotb
from cocotb.queue import Queue
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

REQ, ANS = 0, 1                           # the wires in the order of the text: REQ = P0, ANS = P1

PACE = dict(ready=10000, answer=1500, period=27.778, low=13.889, gap=350,
            clock=1, drift=0,                                           # T: its speed; 1 or -1: as far ahead or behind as allowed
            take=0,                                                     # from one command byte to the next
            reply=50, request=150, none=200, sent=150, error=1050,      # when the reports are handed over
            later=0,                                                    # from the first byte of a reply to the second
            hold=False)                                                 # True: 52, after its first byte, waits for the answer's end
LIMITS = dict(zero=range(10, 15), one=range(22, 27), mark=range(46, 51), controls=(0x00, 0x80),
              bits=512, data=60,                                        # the most bits of a request, the most data of a load
              over=100, missing=1000, quiet=1000)                       # the end of a burst, error 2, the wait after a wrong request


def now():
    return get_sim_time("us")


async def us(t):
    if t > 0:
        await Timer(max(1, round(t * 1000)), "ns")


def check(data):
    k = 0
    for i, b in enumerate(data):
        k ^= (b << i % 8 | b >> 8 - i % 8) & 0xFF
    return k


class Node:
    def __init__(self, side, pc, wrong=None, **other):
        self.side, self.pc, self.wrong, self.pace = side, pc, wrong, {**PACE, **LIMITS, **other}
        self.loaded, self.fault, self.ref = None, 0, None
        self.part = []                                      # the bytes of a command that is not complete yet
        self.greedy = None
        self.falls, self.fell = [], Event()                 # falling edges on REQ since the node was idle
        self.used = 0                                       # so many of them belong to bursts that are over
        self.reports, self.over = Queue(), Event()
        self.over.set()                                     # no answer is on its way
        side.drive(ANS, 1 if wrong == "drives high" else None)
        for job in (self._listen(), self._talk(), self._run()):
            cocotb.start_soon(job)

    async def _run(self):
        await us(self.pace["ready"])
        while True:
            await self._idle()
            await self._request()

    async def _listen(self):
        line = self.side.line(REQ)
        while True:
            await line.value_change
            if not self.side.level(REQ):
                self.falls.append(now())
                self.fell.set()

    # ---- the computer -----------------------------------------------------------------------------------------------------
    def _report(self, at, data):
        self.reports.put_nowait((at, data))

    async def _talk(self):
        while True:
            at, data = await self.reports.get()
            await us(at - now())
            await self.pc.give(data[:1])
            if data[0] == 0x52 and self.pace["hold"]:
                await self.over.wait()
            if data[0] in (0x61, 0x66, 0x3F):
                await us(self.pace["later"])
            await self.pc.give(data[1:])

    async def _idle(self):
        """Takes command bytes until a request starts."""
        self.falls = self.falls[self.used:] if self.wrong == "hears REQ during its answer" else []
        self.used = 0
        self.fell.clear()
        while not self.falls:
            take = cocotb.start_soon(self.pc.take())
            await First(take, self.fell.wait())
            if take.done():
                self._byte(take.result())
                await us(self.pace["take"])
            else:
                take.cancel()

    def _byte(self, b):
        self.part.append(b)
        cmd, at = self.part, now() + self.pace["reply"]
        if cmd == [0x41] and self.wrong not in ("41 keeps the answer", "41 removes the answer late"):
            self.loaded = None
        size = 1 if cmd[0] not in (0x41, 0x46) else 2 if cmd[0] == 0x46 or len(cmd) < 2 else 2 + cmd[1]
        if len(cmd) < (size if self.wrong != "counts a load in 8 bits" else size % 256):
            return
        self.part = []
        if cmd[0] == 0x41 and self.wrong == "41 removes the answer late":
            self.loaded = None
        if cmd[0] == 0x41 and cmd[1] <= self.pace["data"]:
            self.loaded = cmd[2:]
            self._report(at, [0x61, cmd[1]])
        elif cmd[0] == 0x46 and cmd[1] <= 3:
            self.fault = cmd[1]
            self._report(at, [0x66, cmd[1]])
        else:
            self._report(at, [0x3F, cmd[0]])

    # ---- a request ----------------------------------------------------------------------------------------------------------
    async def _burst(self):
        """The number of periods of the next burst, 51 for every longer one, 0 if none comes within 1.0 ms."""
        if self.used:
            await self._quiet(self.pace["missing"], self.used)
        first, most = self.used, 51 if self.wrong != "counts to 255" else 10000
        if len(self.falls) == first:
            return 0
        while now() < self.falls[-1] + self.pace["over"] - 0.001 and len(self.falls) < first + most:
            await us(self.falls[-1] + self.pace["over"] - now())
        self.used = len(self.falls)
        return min(most, self.used - first) % 256

    async def _quiet(self, time, known):
        """Waits until time has passed since the last falling edge, or until there are more falling edges than known."""
        while len(self.falls) == known and now() < self.falls[-1] + time - 0.001:
            self.fell.clear()
            await First(Timer(max(1, round((self.falls[-1] + time - now()) * 1000)), "ns"), self.fell.wait())

    async def _take_all(self):
        while True:
            self._byte(await self.pc.take())

    async def _request(self):
        answer, fault = self.loaded, self.fault             # fixed at the first falling edge
        error, bits = 0, []
        accept = {n: v for v, name in enumerate(("zero", "one", "mark")) for n in self.pace[name]}
        if self.wrong == "takes commands in a frame":
            self.greedy = cocotb.start_soon(self._take_all())
        while not error:
            n = await self._burst()
            if not n:
                error = 2
            elif n not in accept:
                error = 1
            elif accept[n] < 2:
                bits.append(accept[n])
                error = 4 if len(bits) > self.pace["bits"] and self.wrong != "error 4 only at the end mark" else 0
            else:
                break
        data = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) - 7, 8)]
        if not error:
            error = (3 if len(bits) % 8 else 4 if not 32 <= len(bits) <= self.pace["bits"] else
                     5 if check(data[:-1]) != data[-1] else 6 if data[0] not in self.pace["controls"] else 0)
        if self.greedy:
            self.greedy.cancel()
            answer = self.loaded
        if self.wrong == "C first" and error == 5 and data[0] not in (0, 0x80):
            error = 6
        if error:
            if self.wrong == f"error {error} removes the answer":
                self.loaded = None
            if self.wrong == f"error {error} disarms":
                self.fault = 0
            if self.wrong == f"error {error} resets T":
                self.ref = self.falls[-1]
            if self.wrong == "reports an error at once":
                self._report(now(), [0x45, error])
            known = 0
            while known != len(self.falls):                 # the rest of the request, until 1.0 ms of quiet
                known = len(self.falls)
                await self._quiet(self.pace["quiet"], known)
            self.used = known
            if self.wrong != "reports an error at once":
                self._report(self.falls[-1] + self.pace["error"], [0x45, error])
            return
        end = self.falls[-1]
        if data[0] == 0x80 and not (self.wrong == "a reset needs an answer" and answer is None or
                                    self.wrong == "only the first reset counts" and self.ref is not None):
            self.ref = end
        report = [0x52, *data[:3], len(data) - 4, *data[3:-1]]
        if answer is not None:
            self.over.clear()
        if self.wrong == "waits for the computer":
            await self.pc.give(report)
        else:
            self._report(end + self.pace["request"], report)
        if answer is None:
            if self.wrong != "no 4E":
                self._report(end + self.pace["none"], [0x4E])
            await us(end + 1000 - now())
            return
        await us(end + self.pace["answer"] - now())
        t, last = await self._answer(data[0], answer, fault)
        self.over.set()
        self._report(last + self.pace["sent"], [0x53, fault, t >> 8, t & 0xFF])
        if self.wrong != f"fault {fault} stays":
            self.fault = 0
        if fault == 0 and self.wrong != "answer stays" or self.wrong == f"fault {fault} removes the answer":
            self.loaded = None
        await us(last + 1000 - now())

    async def _answer(self, c, answer, fault):
        t = 0xFFFF
        if self.ref is not None:
            ms, drift = (now() - self.ref) / 1000 * self.pace["clock"], self.pace["drift"]
            t = 1 if c else floor(ms + drift * (1 + ms / 1000)) if drift >= 0 else ceil(int(ms) * 0.999 - 1)
            t = min(0xFFFF, t) if self.wrong != "T starts again after FFFF" else t & 0xFFFF
        if self.wrong == "T from 0" and self.ref is None:
            t = 0
        if self.wrong == "T 0002" and c:
            t = 2
        if self.wrong == "T has 8 bits" and self.ref is not None:
            t &= 0xFF
        if self.wrong == "32 data bytes":
            answer = [answer[i % 32] for i in range(len(answer))]
        data = [c if self.wrong != "C is 0" else 0, t >> 8, t & 0xFF, *answer]
        k = check(data if self.wrong != "K of 8 bytes" else data[:8])
        if self.wrong == "K without turns":
            k = 0
            for b in data:
                k ^= b
        if fault == 1:
            k ^= 0xFF
        row = [24 if b >> i & 1 else 12 for b in data + [k] for i in range(7, -1, -1)]
        if fault == 3:
            row[0] = 18
        if fault != 2:
            row.append(48 if self.wrong != "end mark 47" else 47)
        for i, n in enumerate(row):
            if i:
                await us(self.pace["gap"])
            for j in range(n):
                if j:
                    await us(self.pace["period"] - self.pace["low"])
                self.side.drive(ANS, 0)
                last = now()
                await us(self.pace["low"])
                self.side.drive(ANS, 1 if self.wrong == "drives high" else None)
        return t, last
