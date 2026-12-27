# 지어낸 버스 Quadrille(inv_f4)의 노드 모형: 글대로 움직이고, 빠르기와 일부러 하는 잘못을 골라 켤 수 있음
"""A simple node of Quadrille (inv_f4) on drive(pin, level or None), line(pin), level(pin) and other(pin).

Node(side, pc) keeps to the text, with times like those of its examples. Everything that may differ between two nodes, and
everything that a wrong node does otherwise, is one entry of `how`: RIGHT has the entries of the normal node, PACES what
other nodes that keep to the text change in it, FAULTS what a wrong node changes, with the statement that it breaks.
Node(side, pc, "slow") or Node(side, pc, "report_late") takes such a set; without one the names in the environment
variable NODE_INV_F4 count (joined by +), so that  NODE_INV_F4=slow ./run model test_inv_f4  tries the tests of the chip on
the slowest node that is right. Times are in us, those inside a frame in ns."""
import os
import random

import cocotb
from cocotb.triggers import Lock, Timer
from partner_inv_f4 import ACK, CK, D, DATA, FR, US, ZERO, crc, frame, joined, nibbles, now, until

dice = random.Random(4)


def right_answer(ans, s):
    return ans == frame(ACK + s, ans[1] | ans[2] << 8)


RIGHT = dict(
    ready=5,                                    # from the start of the program to CK low and FR high
    ready_ends=True,                            # does this moment count as the end of a frame?
    start=lambda b: 100,                        # from the last byte of a command of b bytes to its node frame
    apart=20,                                   # the least time between the end of an exchange and the next node frame
    gap=30.5, again=50,                         # from a node frame to its answer frame, from a bad answer to the repeat
    report=(5, 10, 15),                         # from the last answer frame to each byte of the report
    slow_computer=False,                        # True: waits until the report is taken, and counts its times from then
    aside=False,                                # True: goes on with the next command before the report is handed over
    edge=lambda pin, level: 0,                  # ns by which a change misses its time
    lag=0,                                      # added to T when it is sent
    period=140, answer_bytes=5, answers=1, tries=4,
    whole=lambda n: n,                          # payload bytes that the node waits for
    keep_s=lambda s, zero, good, before: s,     # what the node keeps of S after an exchange; before: what it had kept
    kind=lambda zero, s, tries: ZERO if zero else DATA + s,
    payload=lambda data, tries: data,
    sign=frame,
    count=lambda node, tries: node.time(),
    events=lambda ev, data: ev,                 # the changes of one frame: (ns after the fall of FR, wire, level or None)
    judge=right_answer,
    zero_ends=lambda good: True,                # does this ZERO frame set T to 0?
    after_good=0,                               # repeats after a good answer
    say=lambda tries, ans, count: [tries, ans[1], ans[2]],
    give_up=(0xEE, 0, 0),
    hasty=False,                                # True: gives up after the last node frame, before its answer
    rest=lambda side: None,                     # done to the wires after each frame
    clear=False,                                # forgets what has come from the computer during an exchange
    full=lambda data: False,                    # True: drops bytes of this report when the computer is slow
)


def only_on(pins, ns):
    """An edge function: these wires change ns late."""
    return lambda pin, level: ns if pin in pins else 0


def open_drain(ev, data):
    return [(t, p, None if p in D and level == 1 else level) for t, p, level in ev]


def drives_early(ev, data):
    return ev + [(0, p, 1) for p in D] if data else ev


# ---- nodes that keep to the text
PACES = {
    "normal": {},
    "fast": dict(ready=0, start=lambda b: 0, gap=20, again=20, report=(0, 0, 0), lag=1, edge=lambda pin, level: -15),
    "slow": dict(ready=99.9, start=lambda b: 199.9 + 10 * b, gap=40, again=100, report=(230, 230, 230), slow_computer=True, lag=-10,
                 edge=lambda pin, level: -15 if pin == CK and level == 0 else 15),
    "aside": dict(start=lambda b: 0, gap=20, again=20, report=(0, 115, 230), aside=True, edge=lambda pin, level: 15 if pin == CK and level == 0 else -15),
    "ragged": dict(ready=60, start=lambda b: dice.uniform(0, 200 + 10 * b), gap=33, again=77, report=(3, 50, 200), lag=-4,
                   edge=lambda pin, level: dice.uniform(-15, 15)),
    "brisk": dict(start=lambda b: 20, gap=25, again=30),
    "grid": dict(edge=lambda pin, level: dice.choice((-10, 0, 10))),
    "ones_released": dict(events=open_drain),
    "ones_from_the_start": dict(events=drives_early),
}


# ---- nodes that do something wrong on purpose: (the statement that they break, what they change)
def shifted(which, ns):
    """Moves the changes of one frame for which which(time, pin, level, data) is true."""
    return lambda ev, data: [(t + ns if which(t, p, level, data) else t, p, level) for t, p, level in ev]


def drives_in_answer(ev, data):
    return ev if data else ev + [(0, p, 1) for p in D] + [(1540, p, None) for p in D]


def no_last_clock(ev, data):
    return [(t, p, level) for t, p, level in ev if p != CK or t < 140 + 140 * (2 * (len(data) if data else 5) - 1)]


def takes_late(ans, s):
    nib = nibbles(ans)
    late = next((i for i, n in enumerate(nib) if n != 15), 0)
    return right_answer(ans, s) or late and nib[late:late + 2] == [s, 5][:10 - late]


def ignores(bit):
    """Takes an answer in which only this bit is wrong."""
    def judge(ans, s):
        nib = nibbles(ans)
        nib[bit // 4] ^= 1 << bit % 4
        return right_answer(ans, s) or right_answer(joined(nib), s)
    return judge


def signed(ans):
    return ans[3] | ans[4] << 8 == crc(ans[:3])


def torn(node, tries):
    """T is kept in two bytes, and the low one is read 0.1 us before the high one."""
    return node.time() if node.zero is None else node.time() & 0xFF00 | node.time(node.zero + 100) & 255


def swapped(kind, count, payload):
    return frame(kind, count >> 8 | (count & 255) << 8, payload)


FAULTS = {
    "ready_late": ("R1", dict(ready=100.2)),
    "never_ready": ("R1", dict(ready=10000)),
    "no_rest_after_ready": ("R1", dict(ready=60, start=lambda b: 0, ready_ends=False)),
    "ck_high_in_rest": ("R1", dict(rest=lambda side: side.drive(CK, 1))),
    "ck_released": ("R1", dict(rest=lambda side: side.drive(CK, None))),
    "fr_released": ("R1", dict(rest=lambda side: side.drive(FR, None))),
    "frames_too_near": ("R1", dict(start=lambda b: 0, apart=19)),
    "clock_slow": ("R2", dict(period=141)),
    "one_edge_late": ("R2", dict(events=shifted(lambda t, p, level, data: p == CK and t == 210 + 140 * 4, 20))),
    "fr_late": ("R2", dict(events=shifted(lambda t, p, level, data: p == FR, 20))),
    "answer_fr_early": ("R2", dict(events=shifted(lambda t, p, level, data: p == FR and not data, -20))),
    "clock_missing": ("R2", dict(events=no_last_clock)),
    "data_late": ("R3", dict(edge=only_on(D, 20))),
    "release_late": ("R3", dict(events=shifted(lambda t, p, level, data: level is None, 20))),
    "release_early": ("R3", dict(events=shifted(lambda t, p, level, data: level is None, -70))),
    "drives_in_answer": ("R4", dict(events=drives_in_answer)),
    "drives_in_rest": ("R4", dict(rest=lambda side: [side.drive(p, 1) for p in D])),
    "zero_kind": ("R5", dict(kind=lambda zero, s, tries: ZERO + 1 if zero else DATA + s)),
    "zero_with_payload": ("R5", dict(payload=lambda data, tries: data or [0])),
    "payload_backwards": ("R6", dict(payload=lambda data, tries: data[::-1])),
    "payload_31": ("R6", dict(payload=lambda data, tries: data[:31])),
    "check_not_inverted": ("R7", dict(sign=lambda *a: frame(*a)[:-2] + [b ^ 255 for b in frame(*a)[-2:]])),
    "check_of_long_frame": ("R7", dict(sign=lambda k, c, p: frame(k, c, p)[:-1] + [frame(k, c, p)[-1] ^ (len(p) > 31)])),
    "start_late": ("R8", dict(start=lambda b: 200.2 + 10 * b)),
    "never_starts": ("R8", dict(start=lambda b: 10000)),
    "start_before_last_byte": ("R8", dict(whole=lambda n: n - 1 if n > 2 else n)),
    "answer_frame_early": ("R9", dict(gap=19)),
    "answer_frame_late": ("R9", dict(gap=41)),
    "answer_frame_short": ("R9", dict(answer_bytes=4)),
    "answer_frame_long": ("R9", dict(answer_bytes=6)),
    "two_answer_frames": ("R9", dict(answers=2)),
    "repeat_after_good": ("R10", dict(after_good=1)),
    "report_swapped": ("R10", dict(say=lambda tries, ans, count: [tries, ans[2], ans[1]])),
    "report_own_count": ("R10", dict(say=lambda tries, ans, count: [tries, count & 255, count >> 8])),
    "report_tries": ("R10", dict(say=lambda tries, ans, count: [tries + 1, ans[1], ans[2]])),
    "report_three_as_two": ("R10", dict(say=lambda tries, ans, count: [min(tries, 2), ans[1], ans[2]])),
    "takes_silence": ("R11", dict(judge=lambda ans, s: right_answer(ans, s) or ans == [255] * 5)),
    "repeat_early": ("R11", dict(again=19)),
    "repeat_late": ("R11", dict(again=103)),
    "takes_late": ("R12", dict(judge=takes_late)),
    "takes_begun": ("R13", dict(judge=lambda ans, s: right_answer(ans, s) or ans == [ACK + s] + [255] * 4)),
    "no_check": ("R13", dict(judge=lambda ans, s: ans[0] == ACK + s)),
    "check_low_byte": ("R13", dict(judge=lambda ans, s: ans[:4] == frame(ACK + s, ans[1] | ans[2] << 8)[:4])),
    **{f"ignores_bit_{b}": ("R13", dict(judge=ignores(b))) for b in (6, 21, 39)},
    "any_s": ("R14", dict(judge=lambda ans, s: signed(ans) and ans[0] & 0xFE == ACK)),
    "any_kind": ("R14", dict(judge=lambda ans, s: signed(ans))),
    "kind_high_nibble": ("R14", dict(judge=lambda ans, s: signed(ans) and ans[0] >> 4 == 5 and ans[0] & 1 == s)),
    "kind_low_nibble": ("R14", dict(judge=lambda ans, s: signed(ans) and ans[0] & 15 == s)),
    "repeat_with_other_s": ("R15", dict(kind=lambda zero, s, tries: ZERO if zero else DATA + (s ^ tries & 1))),
    "third_repeat_wrong": ("R15", dict(payload=lambda data, tries: data[:-1] + [data[-1] ^ 1] if data and tries == 3 else data)),
    "five_tries": ("R16", dict(tries=5)),
    "three_tries": ("R11", dict(tries=3)),
    "give_up_report": ("R16", dict(give_up=(0xEE, 0xFF, 0xFF))),
    "s_kept_after_give_up": ("R17", dict(keep_s=lambda s, zero, good, before: s if good else before)),
    "given_up_zero_keeps_s": ("R17", dict(keep_s=lambda s, zero, good, before: before if zero and not good else s)),
    "zero_keeps_s": ("R17", dict(keep_s=lambda s, zero, good, before: before if zero else s)),
    "zero_changes_s": ("R17", dict(keep_s=lambda s, zero, good, before: 1 - before if zero else s)),
    "count_from_power_on": ("R18", dict(count=lambda node, tries: node.time(node.born))),
    "count_wraps_at_power_on": ("R18", dict(count=lambda node, tries: node.time() if node.zero else 65535 + int((now() - node.born) // US) & 65535)),
    "count_ahead": ("R19", dict(lag=2)),
    "count_behind": ("R19", dict(lag=-11)),
    "count_swapped": ("R19", dict(sign=swapped)),
    "count_torn": ("R19", dict(count=torn)),
    "count_kept_in_repeat": ("R19", dict(count=lambda node, tries: node.kept if tries else node.time())),
    "count_of_10_bits": ("R19", dict(count=lambda node, tries: node.time() if node.time() == 65535 else node.time() & 1023)),
    "count_stops_in_frames": ("R19", dict(count=lambda node, tries: node.time() if node.zero is None else node.time() - int(node.in_frames / US))),
    "zero_only_if_good": ("R20", dict(zero_ends=lambda good: good)),
    "gives_up_early": ("R22", dict(hasty=True, report=(0, 0, 0), gap=40)),
    "report_late": ("R22", dict(report=(5, 10, 330))),
    "report_13_us_late": ("R22", dict(report=(5, 10, 243))),
    "forgets_early_commands": ("R23", dict(clear=True)),
    "loses_report_bytes": ("R24", dict(full=lambda data: True)),
    "loses_give_up_report": ("R24", dict(full=lambda data: data[0] == 0xEE)),
}


class Node:
    def __init__(self, side, pc, way=None, **how):
        self.side, self.pc = side, pc
        self.how = dict(RIGHT)
        for name in (os.environ.get("NODE_INV_F4", "") if way is None else way).split("+"):
            self.how.update(PACES[name] if name in PACES else FAULTS[name][1] if name else {})
        self.how.update(how)
        self.s = 0
        self.zero = self.end = None             # the end of the last ZERO frame, of the last frame
        self.born, self.kept, self.in_frames, self.one_by_one = now(), 65535, 0, Lock()
        self.task = cocotb.start_soon(self._run())

    def time(self, zero=None):
        """T: whole microseconds since the end of the last ZERO frame."""
        zero = self.zero if zero is None else zero
        return 65535 if zero is None else min(65535, max(0, int((now() - zero) // US) + self.how["lag"]))

    async def _run(self):
        await until(self.born + self.how["ready"] * US)
        self.side.drive(CK, 0)
        self.side.drive(FR, 1)
        self.end = now() - (0 if self.how["ready_ends"] else 10 * US)
        while True:
            while self.how["slow_computer"] and self.pc._back:
                await Timer(40, "ns")
            cmd = [await self.pc.take()]
            n = self.how["whole"](cmd[0])
            while len(cmd) <= n:
                cmd.append(await self.pc.take())
            report = await self._exchange(cmd[0] == 0, cmd[1:] + [0] * (cmd[0] - n), len(cmd))
            if self.how["clear"]:
                self.pc._in.clear()
            if self.how["aside"]:
                cocotb.start_soon(self._report(report, self.end))
            else:
                await self._report(report, self.end)

    async def _exchange(self, zero, payload, b):
        how, s = self.how, 0 if zero else 1 - self.s
        start = max(now() + how["start"](b) * US, self.end + how["apart"] * US)
        for tries in range(how["tries"]):
            await until(start)
            self.kept = count = how["count"](self, tries)
            await self._frame(how["sign"](how["kind"](zero, s, tries), count, how["payload"](payload, tries)))
            sent = self.end
            if how["hasty"] and tries == 3:
                await self._report(how["give_up"], self.end)
            for _ in range(how["answers"]):
                await until(self.end + how["gap"] * US)
                ans = await self._frame()
            good = how["judge"](ans, s)
            if zero and how["zero_ends"](good):
                self.zero, self.in_frames = sent, 0
            if good:
                break
            start = self.end + how["again"] * US
        for _ in range(how["after_good"] if good else 0):
            await until(self.end + how["again"] * US)
            await self._frame(frame(how["kind"](zero, s, 0), self.time(), payload))
        self.s = how["keep_s"](s, zero, good, self.s)
        if how["hasty"] and tries == 3:
            return ()
        return how["say"](tries, ans, count) if good else how["give_up"]

    async def _report(self, data, end):
        async with self.one_by_one:
            for byte, us in zip(data, self.how["report"]):
                if self.how["slow_computer"] and len(self.pc._back) >= 4:
                    while len(self.pc._back) >= 4:
                        await Timer(40, "ns")
                    end = now()
                await until(end + us * US)
                if not self.how["full"](data) or len(self.pc._back) < 4:
                    await self.pc.give([byte])

    def _nibble(self):
        try:
            return sum(self.side.level(p) << i for i, p in enumerate(D))
        except ValueError:                      # x: this node drives in an answer frame, on purpose
            return 15

    async def _frame(self, data=None):
        """A node frame with these bytes, or an answer frame; returns the bytes on the wires when CK falls."""
        how, t0 = self.how, now()
        n, p, nib = len(data) if data else how["answer_bytes"], how["period"], nibbles(data or [])
        ev = [(140 + p * 2 * n, FR, 1)]
        for k in range(2 * n):
            ev += [(140 + p * k, CK, 1), (210 + p * k, CK, 0)]
            ev += [(140 + p * k, D[i], nib[k] >> i & 1) for i in range(4 if data else 0)]
        ev += [(140 + p * 2 * n, w, None) for w in (D if data else ())]
        ev = [(t + (how["edge"](w, level) if t else 0), w, level) for t, w, level in how["events"](ev, data)]
        self.side.drive(FR, 0)
        got = []
        for t, w, level in sorted(ev, key=lambda e: e[0]):
            await until(t0 + t)
            self.side.drive(w, level)
            if w == CK and level == 0:
                got.append(self._nibble())
            if w == FR:
                self.end = now()
        self.in_frames += now() - t0
        how["rest"](self.side)
        return joined(got)
