# inv_ds 의 노드 모형: 컴퓨터의 명령으로 요청 프레임을 보내고 답을 판정해 보고하는, 칩 자리에 서는 단순 모형
"""A simple node of inv_ds on drive(pin, level), line(pin), level(pin) and the computer's take() and give().

It is written from the text alone and takes nothing from partner_inv_ds.py: each of the two models checks how the other one
reads the text. The steps are small methods and the limits are class attributes, so that selftalk_inv_ds.py can make a node
that does one thing wrong.

  lag     us from the moment when all of 5.1 is true to the first change of a request (the text allows 1000)
  slip    slip(k): ns by which change k is off its time (the text allows -100 to 100); 128 and 129 are the two last changes
  think   us from C of 6.3 to the first byte of a report, and pace: us between its bytes (300 in all and 100 at the computer)"""
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

ND, NS, PD, PS = 0, 1, 2, 3


def now():
    return round(get_sim_time("ns"))


class Node:
    QUIET = 100_000             # 5.1, ns without a change on PD and PS
    EARLY = 9_500               # 5.3, ns after Z: a first change before it is too early
    MISSING = 51_000            # 5.3: without a change until then there is no answer
    GAP = 3_000                 # 5.4: so long after a change the answer has ended

    def __init__(self, side, pc, lag=1, slip=None, think=0, pace=0):
        self.side, self.pc = side, pc
        self.lag, self.slip, self.think, self.pace = lag * 1000, slip or (lambda k: 0), think * 1000, pace * 1000
        self.heard = []                         # every change on PD and PS: (time, level of PD)
        self.said = 0                           # bytes of reports so far
        self.start()
        for pin in (PD, PS):
            cocotb.start_soon(self.listen(pin))
        cocotb.start_soon(self.work())

    def start(self):
        self.side.drive(ND, 0)
        self.side.drive(NS, 0)

    async def until(self, t):
        if t > now():
            await Timer(t - now(), "ns")

    async def listen(self, pin):
        while True:
            await self.side.line(pin).value_change
            self.heard.append((now(), self.side.level(PD)))

    # ---- 6: the computer
    async def work(self):
        while True:
            if await self.pc.take() != 0x51:
                await self.report([0x15, 0x01])
                continue
            code, length = await self.pc.take(), await self.pc.take()
            payload = [await self.pc.take() for _ in range(length)]
            field = self.squeeze(payload)
            if code > 0x7F or length > 0x40:
                await self.report([0x15, 0x02])
            elif len(field) > 13:
                await self.report([0x15, 0x03])
            else:
                await self.ask(code, field)

    async def ask(self, code, field):
        await self.quiet()
        z = await self.send(self.bits(self.frame(code, field)))
        await self.report(*await self.answer(z, code))

    async def report(self, data, c=None):
        """c: the time C of 6.3; without it the later of now and the end of the last report."""
        if c is None:
            while self.think and len(self.pc.got) < self.said:
                await Timer(200, "ns")
            c = now()
        for i, byte in enumerate(data):
            await self.until(c + self.think + i * self.pace)
            await self.pc.give([byte])
            self.said += 1

    # ---- 5.1 and sections 2 to 4: the request
    async def quiet(self):
        """Returns when all of 5.1 has been true for the time lag."""
        arrived = now()
        while True:
            if len(self.pc.got) >= self.said:
                met = max(arrived, self.pc.got.at[self.said - 1] * 1000 if self.said else 0, self.last_change() + self.QUIET)
                if now() >= met + self.lag:
                    return
            await Timer(100, "ns")

    def last_change(self):
        return self.heard[-1][0] if self.heard else -self.QUIET

    def squeeze(self, payload):
        field, rest = [], list(payload)
        while rest:
            value, count = rest[0], 0
            while rest and rest[0] == value:
                rest.pop(0)
                count += 1
            if count >= 3 or value == 0xB7:
                field += [0xB7, count, value]
            else:
                field += count * [value]
        return field

    def check(self, data):
        return sum(data) % 255

    def frame(self, code, field):
        data = [code, len(field)] + field + (13 - len(field)) * [0]
        return data + [self.check(data)]

    def bits(self, data):
        text = "".join(f"{b:08b}" if i in (0, 1, 15) else f"{b:08b}"[::-1] for i, b in enumerate(data))
        return [int(c) for c in text]

    async def send(self, bits):
        """Sends a frame and returns Z."""
        t0, data, strobe, z = now(), 0, 0, 0
        for k, bit in enumerate(bits):
            await self.until(t0 + 1600 * k + (self.slip(k) if k else 0))
            if bit != data:
                data = bit
                self.side.drive(ND, data)
            else:
                strobe = 1 - strobe
                self.side.drive(NS, strobe)
            z = now()
        if data:
            await self.close(t0)
        return z

    async def close(self, t0):
        await self.until(t0 + 204_800 + self.slip(128))
        self.side.drive(NS, 0)
        await self.until(t0 + 205_600 + self.slip(129))
        self.side.drive(ND, 0)

    # ---- 5.3 to 5.5: the answer
    async def answer(self, z, code):
        """The report for the answer to a request that ended at z, and its time C."""
        start = len([1 for t, _ in self.heard if t <= z])
        while len(self.heard) == start:
            if now() >= z + self.MISSING:
                return [0x15, 0x04], z + 52_000
            await Timer(100, "ns")
        first = self.heard[start][0]
        if first < z + self.EARLY:
            return [0x15, 0x05], first
        while len(self.heard) < start + 128:
            if now() > self.heard[-1][0] + self.GAP:
                return [0x15, 0x06], self.heard[-1][0] + 4_000
            await Timer(100, "ns")
        return self.judge([level for _, level in self.heard[start:start + 128]], code), self.heard[start + 127][0]

    def bytes(self, bits):
        text = "".join(map(str, bits))
        parts = [text[i:i + 8] for i in range(0, 128, 8)]
        return [int(p if i in (0, 1, 15) else p[::-1], 2) for i, p in enumerate(parts)]

    def judge(self, bits, code):
        data = self.bytes(bits)
        if data[15] != self.check(data[:15]):
            return [0x15, 0x07]
        if data[0] != code + 0x80 or data[1] > 13:
            return [0x15, 0x08]
        payload = self.expand(data[2:2 + data[1]])
        if payload is None:
            return [0x15, 0x09]
        return [0x06, code, len(payload)] + payload

    def expand(self, field):
        """The payload, or None if the coding is wrong."""
        payload = []
        while field:
            if field[0] != 0xB7:
                payload.append(field.pop(0))
                continue
            if len(field) < 3 or not 1 <= field[1] <= 64:
                return None
            payload += field[1] * [field[2]]
            field = field[3:]
        return payload if len(payload) <= 64 else None
