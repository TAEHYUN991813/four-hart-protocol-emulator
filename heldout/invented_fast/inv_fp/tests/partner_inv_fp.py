# 지어낸 버스 Tiltpair(inv_fp)의 요청 쪽(partner) 모형: 요청과 재시작을 보내고 노드의 응답·구동·보고를 문장 번호로 판정
"""The partner of Tiltpair, and the judge of the node.

Partner(side, pc) speaks through the four functions of `side`: drive(pin, level or None), line(pin), level(pin) and
other(pin). It reads the reports of the node from pc.got and pc.got.at and gives the loads through pc.out. Each method is
one event on the wires and starts as early as the text allows it, 500 us after the event before it:

  new(frame, load)          a good request that is new, with the load that counts for it (None: an empty answer)
  repeat(frame)             a good request with the sequence bit of the last one
  wrong(bits, byte, ...)    a wrong frame and the byte that reports it
  silent(bits, ...)         a frame without a right start word: neither answer nor report
  restart(us)               both wires low for so long; low(us) is one that is too short to be a restart
  finish()                  call it last: waits for the last report and checks that nothing else has come

What the node does is judged from a record of the two wires and of what the node drives on them, so nothing that happens
between two events is missed. A failure is an AssertionError that begins with the statement of the text that was broken.

All times here are in ps. P is on pin 0 and N on pin 1, the order in which the text names them."""
import bisect
import random

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

P, N = 0, 1
NS, US = 1_000, 1_000_000
BIT = 150 * NS                              # one bit of the node
EDGE = 15 * NS                              # how far a change of the node may be from its time
PAUSE = 500 * US                            # from the end of a request or restart to the start of the next one
TOLD = (300 + 70) * US                      # a report is complete after 300 us; a byte needs some 60 us more to pc.got
REST = (1, 1, None, None)                   # both wires high, nobody drives them

RUN, START = "01" * 12, 0x27
LEVELS = {"0": (0, 1), "1": (1, 0), "H": (1, 1), "L": (0, 0), "-": (None, None)}    # what P and N do in one bit


def now():
    return round(get_sim_time("ps"))


async def until(t):
    if t > now():
        await Timer(t - now(), "ps")


# ---- the frame

def crc11(data):
    """The header check: 11 bits, polynomial 0x5F3, the register starts at 0."""
    reg = 0
    for bit in "".join(f"{byte:08b}" for byte in data):
        differ = (reg >> 10) != int(bit)
        reg = (reg << 1) & 0x7FF
        if differ:
            reg ^= 0x5F3
    return reg


def check255(payload):
    """The payload check: the sum modulo 255, 0x00 to 0xFE."""
    return sum(payload) % 255


class Frame:
    """A frame as it is sent. bits: 0 and 1 for each bit time, stuffed bits included; stuffed: the places of the stuffed bits;
    place: the place of the first bit of the start word and of each of the 13 bytes. header, total and start stand in for the
    right values; the stuffed bits always fit the bits that are sent."""

    def __init__(self, kind, tag, payload, header=None, total=None, start=START):
        self.kind, self.tag, self.payload = kind, tag, bytes(payload)
        self.header = crc11((kind, tag)) if header is None else header
        self.total = check255(self.payload) if total is None else total
        self.bits, self.stuffed, self.place = RUN, [], []
        last, count = "", 0
        for byte in (start, kind, tag, self.header >> 8, self.header & 0xFF, *self.payload, self.total):
            self.place.append(len(self.bits))
            for bit in f"{byte:08b}":
                last, count = bit, count + 1 if bit == last else 1
                self.bits += bit
                if count == 7:
                    last, count = "10"[int(bit)], 1
                    self.stuffed.append(len(self.bits))
                    self.bits += last


def answer_to(s, load):
    """The answer with the nine bytes of a load, or the empty one."""
    return Frame(0xA0 + s, load[0], load[1:]) if load else Frame(0x50 + s, 0, bytes(8))


def put(bits, place, symbol):
    """The same bits with another symbol at one place."""
    return bits[:place] + symbol + bits[place + 1:]


class Source:
    """Requests, loads and ways to send them, with random contents from a fixed seed. `like` picks among them."""

    def __init__(self, seed):
        self.random = random.Random(seed)

    def payload(self, total=None):
        """Eight bytes; total: their sum."""
        while total is not None:
            cuts = sorted(self.random.randint(0, total) for _ in range(7))
            parts = [b - a for a, b in zip([0, *cuts], [*cuts, total])]
            if max(parts) <= 255:
                return bytes(parts)
        return self.random.randbytes(8)

    def request(self, s, total=None, like=lambda frame: True):
        while True:
            frame = Frame(0xF0 + s, self.random.randrange(256), self.payload(total))
            if like(frame):
                return frame

    def load(self, s=0, total=None, like=lambda frame: True):
        """Nine bytes: a tag and a payload; `like` sees the answer with sequence bit s that they make."""
        while True:
            load = self.random.randbytes(1) + self.payload(total)
            if like(answer_to(s, load)):
                return load

    def way(self):
        """A bit time of 149.7 to 150.3 ns, often one of the two ends, and changes that are up to 5 ns off."""
        bit = self.random.choice((149_700, 150_300, self.random.randint(149_700, 150_300)))
        return dict(bit=bit, shift=self.random.choice((self.anywhere, late, early, skew, squeeze)))

    def anywhere(self, k, wire):
        return self.random.randint(-5 * NS, 5 * NS)


def late(k, wire):
    return 5 * NS


def early(k, wire):
    return -5 * NS


def skew(k, wire):
    """P late and N early: both wires are equal for 10 ns at each change."""
    return 5 * NS if wire == P else -5 * NS


def squeeze(k, wire):
    """Bits that are 10 ns too long and 10 ns too short in turn."""
    return 5 * NS if k % 2 else -5 * NS


# ---- what happens on the wires

class Record:
    """Each change of the two wires and of what the node drives on them, with its time, from the moment it is made.

    The wires are followed by line(pin).value_change. What the node drives is read at each of these changes, every 200 ns,
    whenever note() is called and, if there are any, at each change of the signals in `wake`."""

    def __init__(self, line, other, wake=()):
        self.line, self.other, self.times, self.states = line, other, [], []
        self.note()
        self.tasks = [cocotb.start_soon(self._follow(signal)) for signal in (line(P), line(N), *wake)]
        self.tasks.append(cocotb.start_soon(self._look()))

    async def _follow(self, signal):
        while True:
            await signal.value_change
            self.note()

    async def _look(self):
        while True:
            await Timer(200, "ns")
            self.note()

    def note(self):
        levels = [{"0": 0, "1": 1}.get(str(self.line(wire).value), "x") for wire in (P, N)]
        t, state = now(), (*levels, self.other(P), self.other(N))
        if self.times and self.times[-1] == t:
            self.states[-1] = state         # several signals change at one moment: the last look counts
        elif not self.states or self.states[-1] != state:
            self.times.append(t)
            self.states.append(state)

    def between(self, a, b):
        """[(time, (P, N, node on P, node on N))]: the state at time a and each one that began after it, up to time b."""
        i, j = max(bisect.bisect_right(self.times, a) - 1, 0), bisect.bisect_right(self.times, b)
        return list(zip(self.times[i:j], self.states[i:j]))

    def stop(self):
        for task in self.tasks:
            task.cancel()


class Load:
    """Nine bytes of the computer for one answer, or a part of them. sent: when it had given the last of these bytes, the
    one with the number `upto` of all; given: the same for a whole load."""

    def __init__(self):
        self.data, self.upto, self.sent, self.used = b"", 0, None, False

    @property
    def given(self):
        return self.sent if len(self.data) == 9 else None


# ---- the partner

class Partner:
    """side: the four functions. pc: the computer. xfer: its link, for a byte at an exact time while pc.lock is held.
    on: the time of power-on. record: a Record that has begun before, or wake: signals for a new one."""

    def __init__(self, side, pc, xfer=None, on=None, record=None, wake=()):
        self.side, self.pc, self.xfer = side, pc, xfer
        self.record = record or Record(side.line, side.other, wake)
        self.end = now() if on is None else on          # end of the last event; power-on is the first one
        self.ready = self.end + PAUSE                   # the earliest start of the next one
        self.checked = self.record.times[0]             # up to here the record has been judged
        self.want, self.seen = [], 0                    # each byte for the computer: (byte, statement, not before, not after)
        self.memory = None                              # sequence bit and answer that the node has to remember
        self.before = None                              # the last answer, also after a restart
        self.cause = None                               # what came after it: R23 a wrong frame, R24, R25 a restart, R27
        self.loads, self.queued = [], 0
        self.count, self.what, self.past = 0, "before the first request", "nothing"
        self.drives = self.tells = "R1"                 # the statement that is broken if the node drives or tells more now

    def fail(self, statement, text):
        raise AssertionError(f"{statement}: {text} [{self.what}, {(now() - self.end) / US:.1f} us after its end; before it: "
                             f"{self.past}]")

    def stop(self):
        self.record.stop()

    # ---- the computer

    def give(self, data):
        """The computer gives a load, a part of one, or bytes that the last part still lacks, as soon as the node takes them."""
        if not self.loads or len(self.loads[-1].data) == 9:
            self.loads.append(Load())
        load = self.loads[-1]
        load.data += bytes(data)
        assert len(load.data) <= 9, "script: more than one load at once"
        self.pc.out.extend(data)
        self.queued += len(data)
        load.sent, load.upto = None, self.queued
        cocotb.start_soon(self._sent(load, self.queued))
        return load

    async def _sent(self, load, upto):
        while self.queued - len(self.pc.out) < upto:
            await Timer(1, "us")
        async with self.pc.lock:                        # its last byte is on the way: wait for the end of the transfer
            if load.upto == upto:                       # no more bytes of it have come since
                load.sent = now()

    async def _wait_sent(self, load):
        """While the node holds no load, a byte waits for at most 500 us in its queue, which has room for four (section 9). So the
        last of nine bytes has left the computer after little more than 1 ms, and 2 ms are far more than that."""
        judged = False
        while load.sent is None:
            if now() >= self.ready and not judged:      # first of all what the event before this one has led to
                self._settle()
                judged = True
            if now() > self.ready + 2000 * US:
                self.fail("R11", f"the node does not take the loads: the computer still sits on {len(self.pc.out)} bytes")
            await Timer(1, "us")

    async def _room(self):
        """Whether the queue of the chip has room for a byte. Call it with pc.lock held."""
        return (await self.xfer([0x03] + [0] * 6))[4] >> 4 & 7 < 4

    # ---- events

    async def new(self, frame, load=None, hold=0, last=None, during=b"", **way):
        """A good request that is new. load: the Load that counts for it, else the answer must be empty. hold: the computer
        does nothing from before the request until so many us after it. last: the ninth byte for a Load of eight, given just
        after the end of the request, so the load does not count for this one. during: a part of a load that the computer
        gives while the node reads the request and answers it."""
        s, held = frame.kind & 1, 0
        assert self.memory is None or self.memory[0] != s, "script: this request is a repeat"
        if load:                                        # it counts if its last byte came 500 us before the request
            await self._wait_sent(load)
            self.ready = max(self.ready, load.sent + PAUSE)
        if last is not None:
            part = next(x for x in self.loads if len(x.data) == 8)
            await self._wait_sent(part)
            self.ready = max(self.ready, now() + 100 * US)
        start = self.ready + way.get("more", 0) * US
        if hold or last is not None:
            await until(start - 100 * US)
            await self.pc.lock.acquire()
            room = last is not None and await self._room()        # only the node can change that now, to more room
        if during:
            await until(start - 30 * US)
            self.give(during)
        await self._send(frame.bits, f"new request {frame.kind:02X} {frame.tag:02X}"
                         + ", while the computer takes no byte" * bool(hold), **way)
        end = self.end
        if last is not None:
            if room:
                await until(end + US // 2)
                await self.xfer([0x20, last])
                part.data += bytes([last])
                part.sent = now()
            else:
                self.give([last])
            self.pc.lock.release()
            held = now() - end
        unused = [x for x in self.loads if not x.used]
        assert load is unused[0] if load else all(x.given is None or x.given > end for x in unused), "script: another load"
        answer = await self._answer(end)
        if answer == self.before != answer_to(s, load and load.data).bits:
            self.fail(self.cause or "section 6", "a new request gets the answer to the one before it")
        self._contents(answer, s, load and load.data)
        if load:
            load.used = True
        self.memory, self.before, self.cause = (s, answer), answer, None
        if hold:
            await until(end + hold * US)
            self.pc.lock.release()
            held = now() - end
        self._told([0x61 if load else 0x60, frame.tag, *frame.payload], "R13", end, held)
        self.ready = end + held + PAUSE                 # what the computer takes late moves every later time
        self.drives, self.tells = "R1", "R13"

    async def repeat(self, frame, **way):
        """A good request with the sequence bit of the last one: the same answer bit for bit, and no report."""
        assert frame.kind & 1 == self.memory[0], "script: this request is new"
        await self._send(frame.bits, f"repeat {frame.kind:02X} {frame.tag:02X}", **way)
        answer, first = await self._answer(self.end), self.memory[1]
        if answer != first:
            k = next((k for k, (a, b) in enumerate(zip(answer, first)) if a != b), min(len(answer), len(first)))
            newer = any(answer == answer_to(self.memory[0], x.data).bits for x in self.loads if x.given and not x.used)
            self.fail("R15" if newer else self.cause or "R14", "the answer to a repeat differs from the first one from "
                      f"bit {k} on: {answer[k:k + 24]}.. in place of {first[k:k + 24]}.."
                      + f" It has the load that came since; the event before may be the reason ({self.cause})"
                      * bool(newer and self.cause))
        self.drives, self.tells, self.cause = "R1", "R14", None

    async def wrong(self, bits, byte, statement, what, **way):
        """A wrong frame: no answer, and one byte for the computer."""
        await self._send(bits, what, **way)
        self._told([byte], statement, self.end)
        self.drives = self.tells = statement
        self.cause = "R23"

    async def silent(self, bits, statement, what, **way):
        """No frame at all for the node: no answer and no report."""
        await self._send(bits, what, **way)
        self.drives = self.tells = self.cause = statement

    async def restart(self, us):
        """From rest, both wires low for `us`. The node forgets its last answer and reports 0xB0."""
        await self._begin(f"restart of {us} us")
        self.end = await self._both_low(us)
        self.ready = self.end + PAUSE
        self.memory = None
        self._told([0xB0], "R25", self.end)
        self.drives, self.tells, self.cause = "R1", "R25", "R25"

    async def low(self, us, after=380):
        """Both wires low for 5 us or less, `after` us after the last event and so in the pause before the next one."""
        await until(self.ready - PAUSE + after * US)
        self._settle()
        await self._both_low(us)
        self.what += f", then both wires low for {us} us"
        self.drives = self.tells = "R27"
        self.cause = self.cause or "R27"

    async def finish(self):
        await until(self.ready - PAUSE + TOLD + US)
        self._settle()

    # ---- driving

    async def _begin(self, what, more=0):
        await until(self.ready + more * US)
        self._settle()
        self.count += 1
        self.what, self.past = f"event {self.count}: {what}", self.what

    async def _send(self, symbols, what, bit=BIT, shift=lambda k, wire: 0, more=0):
        """One symbol of LEVELS for each bit time, then both wires released. `more`: us on top of the shortest pause."""
        await self._begin(what, more)
        begin, changes, last = now(), [], (None, None)
        for k, symbol in enumerate(symbols + "-"):
            for wire in (P, N):
                if LEVELS[symbol][wire] != last[wire]:
                    changes.append((begin + k * bit + (shift(k, wire) if k else 0), wire, LEVELS[symbol][wire]))
            last = LEVELS[symbol]
        self.drives, low, rise = "R1", set(), begin
        for t, wire, level in sorted(changes, key=lambda change: change[0]):
            await until(t)
            self.side.drive(wire, level)
            if level == 0:
                low.add(wire)
            elif wire in low:
                low.remove(wire)
                rise = t
        self.end = rise                                 # from here on both wires are high: the end of the frame
        self.ready = self.end + PAUSE

    async def _both_low(self, us):
        """Both wires low for exactly `us`; P changes 5 ns before N. Returns the time from which on both are high."""
        for wait, wire, level in ((0, P, 0), (5 * NS, N, 0), (round(us * US), P, None), (5 * NS, N, None)):
            await until(now() + wait)
            self.side.drive(wire, level)
        return now()

    # ---- judging the answer

    async def _answer(self, end):
        """The bits of the answer to a request that ended at `end`. An answer is over 43 us after it, so 45 us tell all."""
        self._quiet(end)
        stop = end + 45 * US
        while self.side.level(P) and now() < stop:
            await First(self.side.line(P).value_change, Timer(stop - now(), "ps"))
        begin = now()
        for k in range(160):                            # a look right after the latest moment for each change
            for part in (EDGE + 1, BIT // 2):
                if begin + k * BIT + part < stop:
                    await until(begin + k * BIT + part)
                    self.record.note()
        await until(stop)
        self.checked = stop
        return self._bits(end, stop)

    def _bits(self, end, stop):
        log = self.record.between(end, stop)
        busy = [t for t, state in log if state != REST]
        falls = [t for t, state in log if state[P] == 0]
        if not busy:
            self.fail("R2", "no answer has started 45 us after the end of the request")
        if not falls:
            self.fail("R4", "the node drives the wires, but P does not fall: no frame begins")
        begin = falls[0]
        if begin - busy[0] > EDGE:
            self.fail("R1", f"the node drives a wire {(begin - busy[0]) / NS:.0f} ns before its answer starts")
        if not 10 * US <= begin - end <= 20 * US:
            self.fail("R2", f"the answer starts {(begin - end) / US:.3f} us after the end of the request, not 10 to 20")
        bits = ""
        while True:
            k = len(bits)
            at = begin + k * BIT
            if at + BIT > stop:
                self.fail("R5", f"the node still drives the wires after {k} bits")
            steady = self.record.between(at + EDGE + 1, at + BIT - EDGE - 1)
            state = p, n, node_p, node_n = steady[0][1]
            if len(steady) > 1:
                self.fail("R3", f"a wire or its driver changes {(steady[1][0] - at) / NS:.3f} ns after the beginning of bit "
                          f"{k}, in the steady part: P, N, drivers {state} to {steady[1][1]}")
            if state == REST:
                break
            if p == n:
                if k >= 136 and p == 1:
                    self.fail("R5", f"after {k} bits both wires are high, but the node still drives one: {state[2:]}")
                self.fail("R3", f"both wires are {p} in the steady part of bit {k}")
            if (node_p, node_n) != (p, n):
                self.fail("section 2", f"in bit {k} of its answer the node does not drive both wires: {state[2:]}")
            bits += str(p)
        again = [t for t, state in self.record.between(at + EDGE + 1, stop) if state != REST]
        if again:
            self.fail("R5" if k >= 136 else "R3", f"both wires are released in bit {k}, but the node drives them again "
                      f"{(again[0] - at) / NS:.0f} ns later")
        over = [t for t, state in log if t > at - BIT // 2 and state[:2] == (1, 1)][0]
        if over - end > 43 * US:
            self.fail("section 6", f"the answer ends {(over - end) / US:.3f} us after the end of the request, not within 43")
        return bits

    def _decode(self, bits):
        """Kind, tag and payload of an answer whose run, start word, stuffed bits, length and checks are right."""
        if bits[:24] != RUN:
            self.fail("R4", f"the answer does not begin with 24 bits 0101..01 but with {bits[:24]}")
        if bits[24:32] != f"{START:08b}":
            self.fail("R4", f"the start word is {bits[24:32]}, not {START:08b}")
        data, last, count, first_stuffed = "", "", 0, False
        for k, bit in enumerate(bits[24:], 24):
            if count == 7:
                if bit == last:
                    self.fail("R7" if first_stuffed else "R6", f"no stuffed bit after the seven equal bits {k - 7} to {k - 1}"
                              + (", the first of which is a stuffed one" if first_stuffed else ""))
                last, count, first_stuffed = bit, 1, True
                continue
            if bit != last:
                count, first_stuffed = 0, False
            last, count = bit, count + 1
            data += bit
        if count == 7:
            self.fail("R6", "the last seven bits are equal, and no stuffed bit follows the payload check")
        if len(data) != 14 * 8:
            self.fail("R5", f"{len(data) - 8} bits without the stuffed ones follow the start word, not 13 bytes")
        kind, tag, high, low, *payload, total = (int(data[i:i + 8], 2) for i in range(8, 112, 8))
        if kind & 0xFE not in (0xA0, 0x50):
            self.fail("section 4", f"the kind of the answer is 0x{kind:02X}")
        if high << 8 | low != crc11((kind, tag)):
            self.fail("R8", f"the header check of {kind:02X} {tag:02X} is {high:02X} {low:02X}, not {crc11((kind, tag)):04X}")
        if total != check255(payload):
            self.fail("R9", f"the payload check is {total:02X}, but the sum {sum(payload)} gives {check255(payload):02X}")
        return kind, tag, bytes(payload)

    def _contents(self, bits, s, load):
        kind, tag, payload = self._decode(bits)
        if kind & 1 != s:
            self.fail("R10", f"the answer has the sequence bit {kind & 1}, its request {s}")
        if load is None and kind & 0xF0 == 0xA0:
            self.fail("R12", f"a full answer, {tag:02X} {payload.hex(' ')}, but no load counts for this request")
        if load is None and (tag or any(payload)):
            self.fail("R12", f"the tag and the payload of an empty answer are 0x00, not {tag:02X} {payload.hex(' ')}")
        if load is not None and kind & 0xF0 == 0x50:
            self.fail({"R23": "R23", "R25": "R26"}.get(self.cause, "R11"), f"an empty answer, but the load {load.hex(' ')} counts")
        if load is not None and (tag, payload) != (load[0], load[1:]):
            self.fail("R11", f"the answer is {kind:02X} {tag:02X} {payload.hex(' ')}, but the oldest unused load that counts is "
                      f"{load.hex(' ')}")
        assert bits == answer_to(s, load).bits, "two readings of the same answer differ"

    # ---- judging the time between the events

    def _quiet(self, upto):
        """The node drives nothing from the last look at the record up to now."""
        for t, state in self.record.between(self.checked, upto):
            if state[2:] != (None, None):
                self.fail(self.drives, f"the node drives P, N = {state[2:]} at {(t - self.end) / US:+.3f} us from the end of "
                          "this event, where nothing but the answer to a good request may drive them")
        self.checked = upto

    def _told(self, data, statement, end, held=0):
        self.want += [(byte, statement, end, end + held + TOLD, self.what) for byte in data]

    def _settle(self):
        """Judges everything that has happened up to now: call it when the last report must have come."""
        self._quiet(now())
        got, at = list(self.pc.got), self.pc.got.at
        new = " ".join(f"{byte:02X}" for byte in got[self.seen:]) or "nothing"
        for i in range(self.seen, len(self.want)):
            byte, statement, first, latest, what = self.want[i]
            if i >= len(got) or got[i] != byte:
                belongs = " ".join(f"{x[0]:02X}" for x in self.want[self.seen:])
                self.fail(statement, f"the report has to be {belongs}, but the computer got {new}")
            if not first <= round(at[i] * US) <= latest:
                self.fail("R28", f"byte {i - self.seen + 1} of the report {new} came {at[i] - first / US:.1f} us after the end of "
                          f"its cause; 0 to 300 us are allowed, and 70 us more on the way (up to {(latest - first) / US:.0f})")
        if len(got) > len(self.want):
            self.fail(self.tells, f"the computer got {new}, of which {len(got) - len(self.want)} bytes too many")
        self.seen = len(self.want)
