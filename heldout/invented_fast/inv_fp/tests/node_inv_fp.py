# 지어낸 버스 Tiltpair(inv_fp)의 노드 모형: 요청을 읽어 판정하고 응답과 보고를 내는 단순한 노드
"""A simple node of Tiltpair, written from the text alone and without the arithmetic of the partner.

Node(side, pc) works from the moment it is made. The arguments move it inside the ranges that the text allows:

  answer   us from the end of a request to the start of its answer: 10 to 20
  shift    shift(k, pin) in ps: how far a change of an answer is from k x 150 ns: up to 15 ns
  tell     tell(i, n) in us: when byte i of a report of n bytes is handed over, from the end of its cause: 0 to 300

Each habit of the node is a method of its own, so that a wrong node is a subclass with one method changed.
All times are in ps. P is pin 0 and N pin 1."""
import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

P, N = 0, 1
NS, US = 1_000, 1_000_000
BIT = 150 * NS
START = [0, 0, 1, 0, 0, 1, 1, 1]
HIGH, LOW = "both high", "both low"         # what a bit is if it is neither 0 nor 1


def now():
    return round(get_sim_time("ps"))


async def until(t):
    if t > now():
        await Timer(t - now(), "ps")


def slowest(i, n):
    """The last byte of a report 300 us after the end of its cause, each byte 27 us after the one before."""
    return 300 - 27 * (n - 1 - i)


class Node:
    def __init__(self, side, pc, answer=15, shift=lambda k, pin: 0, tell=lambda i, n: 1):
        self.side, self.pc, self.answer, self.shift, self.tell = side, pc, answer, shift, tell
        self.load = None                    # nine bytes that wait for a new request
        self.memory = None                  # the sequence bit of the last good request and the bits of its answer
        self.changed = now()                # when a wire changed last
        self.reports = []
        self.tasks = [cocotb.start_soon(task) for task in
                      (self._follow(P), self._follow(N), self._listen(), self._take_loads(), self._report())]

    def stop(self):
        for task in self.tasks:
            task.cancel()
        self.release()

    # ---- the wires

    async def _follow(self, pin):
        while True:
            await self.side.line(pin).value_change
            self.changed = now()

    async def change(self):
        await First(self.side.line(P).value_change, self.side.line(N).value_change)

    def read(self):
        """0, 1, HIGH or LOW: what the two wires say now."""
        p, n = self.side.level(P), self.side.level(N)
        return p if p != n else HIGH if p else LOW

    async def bit(self):
        """The next bit, read in its middle. The bit borders follow the changes of the wires."""
        self.border += BIT
        await until(self.border + BIT // 2)
        if self.changed > self.border - BIT // 2:
            self.border = self.changed
        return self.read()

    async def rest(self, us=2):
        """Waits until both wires have been high for 2 us and returns the beginning of this time."""
        while self.read() != HIGH or now() - self.changed < us * US:
            await Timer(100, "ns")
        return self.changed

    def release(self):
        self.side.drive(P, None)
        self.side.drive(N, None)

    # ---- from the wires to a request

    async def _listen(self):
        while True:
            while self.read() == HIGH:
                await self.change()
            fall = now()
            await until(fall + BIT // 2)
            if self.read() == LOW:
                await self.both_low(fall)
            else:
                self.border = fall - BIT
                await self.frame()
            await self.rest(0)              # its own answer is over, too

    async def both_low(self, fall):
        while self.read() == LOW:
            await self.change()
        if self.is_restart((now() - fall) / US):
            self.memory = None
            self.tell_later([0xB0], await self.rest(0))

    async def frame(self):
        if not await self.start_word():
            await self.rest()
            return
        data = await self.body()
        fault = self.fault(data)
        if fault:
            self.wrong(data)
            self.tell_later([fault], await self.rest())
        else:
            await self.good(data[0], data[1], data[4:12], self.changed)

    async def start_word(self):
        """Whether the first two equal bits begin the right start word."""
        word = [await self.bit()]
        while word[-1] in (0, 1):
            word.append(await self.bit())
            if len(word) == 2 and word[0] != word[1]:
                del word[0]                 # still the run
            if len(word) == 8:
                break
        return self.is_start(word)

    async def body(self):
        """The 13 bytes after the start word, or None if the frame is broken."""
        bits, last, count = [], 1, 3        # the start word ends with three ones
        while len(bits) < 104 or count == 7:
            bit = await self.bit()
            if count == 7:
                if not self.is_stuffed(bit, last, len(bits)):
                    return None
                last, count = 1 - last, 1
            elif bit in (0, 1):
                last, count = bit, count + 1 if bit == last else 1
                bits.append(bit)
            else:
                return None
        if not self.is_end(await self.bit()):
            return None
        return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, 104, 8)]

    # ---- what the text says about a request

    def is_restart(self, us):
        return us > 7.5

    def is_start(self, word):
        return word == START

    def is_stuffed(self, bit, last, place):
        return bit == 1 - last

    def is_end(self, after):
        return after == HIGH

    def header_check(self, kind, tag):
        """The remainder of the header, followed by eleven zeros, divided by x^11 + 0x5F3."""
        rest = (kind << 8 | tag) << 11
        for i in range(26, 10, -1):
            if rest >> i & 1:
                rest ^= 0xDF3 << i - 11
        return rest

    def payload_check(self, payload):
        total = 0
        for byte in payload:
            total += byte
            total -= 255 if total >= 255 else 0
        return total

    def is_header(self, kind, tag, check):
        return check == self.header_check(kind, tag)

    def is_kind(self, kind):
        return kind in (0xF0, 0xF1)

    def is_payload(self, payload, check):
        return check == self.payload_check(payload)

    def fault(self, data):
        """The byte that reports a wrong frame, or None for a good one."""
        if data is None:
            return 0xE1
        if not self.is_header(data[0], data[1], data[2] << 8 | data[3]) or not self.is_kind(data[0]):
            return 0xE2
        if not self.is_payload(data[4:12], data[12]):
            return 0xE3

    def wrong(self, data):
        """What a wrong frame changes: nothing."""

    # ---- the answer

    def is_new(self, s, data):
        return self.memory is None or self.memory[0] != s

    async def good(self, kind, tag, payload, end):
        if self.is_new(kind & 1, [tag, *payload]):
            load, self.load = self.load, None
            self.memory = kind & 1, self.build(kind & 1, load)
            self.tell_later([0x61 if load else 0x60, tag, *payload], end)
        await self.send(self.memory[1], end + round(self.answer * US))

    def build(self, s, load):
        """The bits of an answer, full with a load and empty without one."""
        kind, tag, payload = (0xA0 | s, load[0], load[1:]) if load else (0x50 | s, 0, [0] * 8)
        return self.pack([kind, tag, *divmod(self.header_check(kind, tag), 256), *payload, self.payload_check(payload)])

    def pack(self, data):
        bits, count, out = [byte >> i & 1 for byte in data for i in range(7, -1, -1)], 3, []
        for i, bit in enumerate(bits):
            out.append(bit)
            count = count + 1 if bit == (out[-2] if i else 1) else 1
            if count == 7:
                out.append(1 - bit)
                count = 1
        return [0, 1] * 12 + START + out

    async def send(self, bits, begin):
        for k, bit in enumerate([*bits, None]):
            for off, pin in sorted((self.shift(k, pin) if k else 0, pin) for pin in (P, N)):
                await until(begin + k * BIT + off)
                self.side.drive(pin, None if bit is None else bit ^ pin)

    # ---- the computer

    async def _take_loads(self):
        while True:
            while self.load:
                await Timer(1, "us")
            self.load = [await self.pc.take() for _ in range(9)]

    def tell_later(self, data, end):
        self.reports.append((data, end))

    async def _report(self):
        while True:
            while not self.reports:
                await Timer(500, "ns")
            data, end = self.reports.pop(0)
            for i, byte in enumerate(data):
                await until(end + round(self.tell(i, len(data)) * US))
                await self.pc.give([byte])
