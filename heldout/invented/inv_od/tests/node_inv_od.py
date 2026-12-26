# inv_od 버스의 노드 모형: 컴퓨터의 명령을 받아 두고 상대 장치의 요청에 답하는 단순한 기준 구현
"""A simple node of the inv_od bus, written from spec.md alone; it shares no code with the partner.

  Node(side, pc)                 works from now on; side has drive, line, level (and other, which it does not need)
  Node(side, pc, pace="slow")    the latest times that the text allows; "fast": the earliest; "any": random ones;
                                 "middle": values in between. The environment variable NODE_PACE gives the default, so
                                 NODE_PACE=slow ./run model test_inv_od   runs the tests of the chip on the slowest node
  Node(side, pc, times={...})    other times than the text allows, for a node that is wrong on purpose"""
import os
import random
from collections import deque

import cocotb
from cocotb.triggers import First, ReadOnly, Timer
from cocotb.utils import get_sim_time

US = 1000                                  # every time is in ns
TIMES = {                                  # what the text allows: earliest, latest
    "power": (0, 1000 * US),               # power-on to the pull of CLK
    "load": (0, 300 * US),                 # the latest of the pull, the last command byte and, if the node waits for
                                           # it, the last byte of the reports before, to the release of CLK
    "mark": (5 * US, 10 * US),             # rise of request bit 128 to the start mark of the answer
    "start": (1150, 1350),                 # start mark to the fall of bit 1
    "data": (500, 750),                    # fall to the change of DATA
    "low": (1190, 1310),                   # fall to the release of CLK
    "high": (1190, 1310),                  # rise to the next fall
    "held": (1190, 1750),                  # the same after a hold by the partner
    "f3": (3650, 3850),                    # the same after bit 12 with F = 03
    "free": (1150, 1350),                  # last rise to the release of DATA
    "freed": (1150, 1750),                 # the same if the partner held that bit
    "pull": (20 * US, 25 * US),            # last rise to the pull of CLK
    "reject": (20 * US, 30 * US),          # that pull to the release, after a rejection
    "gap": (8 * US + 1, 16 * US),          # without a rise for so long, a request has a missing end; 8 us are accepted
    "abort": (100 * US, 120 * US),         # fall to the end of the patience with a hold
    "report": (0, 500 * US),               # cause to the report; the time that the computer needs to fetch it is added
}
MIDDLE = {"power": 100 * US, "load": 40 * US, "report": 20 * US}


def now():
    return round(get_sim_time("ns"))       # whole ns: cocotb starts each later test 1 ps later


class Node:
    def __init__(self, side, pc, clk=0, data=1, pace=None, times=None, seed=None):
        self.side, self.pc, self.clk, self.dat = side, pc, clk, data
        self.pace = pace or os.environ.get("NODE_PACE", "middle")
        self.times = {**TIMES, **(times or {})}
        self.random = random.Random(seed or int(os.environ.get("NODE_SEED", "1")))
        self.answer = None                 # the loaded answer: (coded bytes, fault)
        self.pulled = 0                    # when CLK was pulled low last
        self.mail = deque()                # reports on their way: (time, bytes)
        self.told = 0                      # bytes of all reports so far
        self.tasks = [cocotb.start_soon(self.work()), cocotb.start_soon(self.post())]

    def stop(self):
        for task in self.tasks:
            task.cancel()
        self.side.drive(self.clk, None)
        self.side.drive(self.dat, None)

    # ---- times
    def time(self, name):
        first, last = self.times[name]
        if self.pace == "middle":
            return MIDDLE[name] if self.times[name] == TIMES[name] and name in MIDDLE else (first + last) // 2
        return {"fast": first, "slow": last}.get(self.pace) if self.pace != "any" else self.random.randint(first, last)

    async def until(self, t):
        if t > now():
            await Timer(round((t - now()) * 1000), "ps")

    # ---- wires
    def hold_clk(self):
        self.side.drive(self.clk, 0)
        self.pulled = now()

    async def start_mark(self):
        """The time of the next fall of DATA with CLK high; everything else is ignored."""
        while True:
            await self.side.line(self.dat).value_change
            await ReadOnly()
            if self.side.level(self.dat) == 0 and self.side.level(self.clk) == 1:
                return now()

    async def rise(self, end):
        """The time of the next rise of CLK, or None if there is none before `end`."""
        while now() < end:
            await First(self.side.line(self.clk).value_change, Timer(round((end - now()) * 1000), "ps"))
            if now() < end:
                await ReadOnly()
                if self.side.level(self.clk) == 1:
                    return now()
        return None

    # ---- frames
    def check(self, body):
        return sum(body) % 255

    def frame(self, coded, fault):
        body = [0x80 + len(coded)] + coded + [0] * (14 - len(coded))
        return body + [(self.check(body) + (fault == 1)) % 255]

    def wire_bits(self, data):
        bits = []
        for k in range(16):
            text = f"{data[k]:08b}"
            bits += [int(b) for b in (text if k in (0, 15) else reversed(text))]
        return bits

    def bytes_of(self, bits):
        parts = ["".join(str(b) for b in bits[i:i + 8]) for i in range(0, 128, 8)]
        return [int(p if k in (0, 15) else p[::-1], 2) for k, p in enumerate(parts)]

    def code(self, payload):
        coded, rest = [], list(payload)
        while rest:
            value, n = rest[0], 0
            while rest and rest[0] == value:
                rest.pop(0)
                n += 1
            coded += [0x7D, n, value] if n > 2 or value == 0x7D else [value] * n
        return coded

    def decode(self, coded):
        """The payload, or None for a wrong run code."""
        payload, rest = [], list(coded)
        while rest:
            value = rest.pop(0)
            if value != 0x7D:
                payload.append(value)
                continue
            if len(rest) < 2:
                return None
            n, value = rest.pop(0), rest.pop(0)
            if not 1 <= n <= 64 or (n <= 2 and value != 0x7D):
                return None
            payload += [value] * n
        return payload if len(payload) <= 64 else None

    def judge(self, data):
        """The error code of a request, 0 if it is good, and its payload."""
        if self.check(data[:15]) != data[15]:
            return 2, None
        if data[0] > 14:                   # bit 7 or one of the bits 6 to 4 is set, or LEN is 15
            return 3, None
        payload = self.decode(data[1:1 + data[0]])
        return (4, None) if payload is None else (0, payload)

    # ---- the computer
    def report(self, data, cause):
        """In order; the computer can fetch a report from the time "report" after its cause on."""
        self.mail.append((cause + self.time("report"), data))
        self.told += len(data)

    async def post(self):
        while True:
            while not self.mail:
                await Timer(500, "ns")
            t, data = self.mail.popleft()
            await self.until(t)
            await self.pc.give(data)

    async def fetched(self):
        """Waits until the computer has all reports up to now; returns the time of the last byte."""
        while len(self.pc.got) < self.told:
            await Timer(200, "ns")
        return round(self.pc.got.at[self.told - 1] * US) if self.told else 0

    async def command(self):
        """Takes commands until one is valid; returns the time of its last byte."""
        while True:
            first = await self.pc.take()
            if first not in (1, 2):
                self.report([0xE1, 1], now())
                continue
            fault = await self.pc.take() if first == 2 else 0
            n = await self.pc.take()
            payload = [await self.pc.take() for _ in range(n)]
            error = self.wrong(first, fault, n, payload)
            if not error:
                self.answer = self.code(payload), fault
                return now()
            self.report([0xE1, error], now())

    def wrong(self, first, fault, n, payload):
        """The lowest code of what is wrong with a command, 0 if nothing is."""
        if n > 64:
            return 2
        if first == 2 and not 1 <= fault <= 3:
            return 3
        return 4 if len(self.code(payload)) > 14 else 0

    # ---- the work
    async def work(self):
        await self.until(now() + self.time("power"))
        self.hold_clk()
        while True:
            if self.answer is None:
                got = await self.command()
                if self.pace == "slow" or self.pace == "any" and self.random.random() < 0.5:
                    got = max(got, await self.fetched())       # the text allows to wait for the reports too
                await self.until(max(self.pulled + 10 * US, max(self.pulled, got) + self.time("load")))
            self.side.drive(self.clk, None)
            await self.serve(await self.start_mark())

    async def serve(self, start):
        """One request, from its start mark on: an answer or a rejection."""
        bits, last = [], start
        while len(bits) < 128:
            t = await self.rise(last + self.time("gap"))
            if t is None:
                return await self.reject(1, last)
            bits.append(self.side.level(self.dat))
            last = t
        error, payload = self.judge(self.bytes_of(bits))
        if error:
            return await self.reject(error, last)
        first = [0x81, len(payload)] + payload
        if self.pace == "fast":            # the request can be reported while the answer runs
            self.report(first, last)
            first = []
        end, how = await self.send(last)
        self.report(first + [0x82, how], end)
        self.answer = None
        if how != 4:
            await self.until(end + self.time("pull"))
            self.hold_clk()

    async def reject(self, error, last):
        self.report([0xE0, error], last + (8 * US if error == 1 else 0))
        await self.until(last + self.time("pull"))
        self.hold_clk()
        await self.until(self.pulled + self.time("reject"))

    async def send(self, last):
        """Sends the loaded answer. Returns the time of its last rise, or of the abort, and the second byte of report 82."""
        coded, fault = self.answer
        bits = self.wire_bits(self.frame(coded, fault))[:120 if fault == 2 else 128]
        await self.until(last + self.time("mark"))
        self.side.drive(self.dat, 0)
        fall = now() + self.time("start")
        for n, bit in enumerate(bits, 1):
            await self.until(fall)
            self.side.drive(self.clk, 0)
            await self.until(fall + self.time("data"))
            self.side.drive(self.dat, None if bit else 0)
            await self.until(fall + self.time("low"))
            self.side.drive(self.clk, None)
            rise, high = now(), "high"
            await Timer(1, "ns")
            if self.side.level(self.clk) == 0:       # the partner holds it
                rise, high = await self.rise(fall + self.time("abort")), "held"
                if rise is None:
                    self.side.drive(self.dat, None)
                    self.hold_clk()
                    return now(), 4
            fall = rise + self.time("f3" if fault == 3 and n == 12 else high)
        await self.until(rise + self.time("freed" if high == "held" else "free"))
        self.side.drive(self.dat, None)
        return rise, fault
