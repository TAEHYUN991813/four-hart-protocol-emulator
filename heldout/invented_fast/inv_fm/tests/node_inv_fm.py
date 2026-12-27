# TWINSTROKE 노드의 간단한 모형: 본문대로 교환하고 보고하며, 빠른 판과 느린 판, 일부러 틀린 판을 고를 수 있음
"""A simple model of the node of TWINSTROKE (inv_fm).

Node(side, pc) works from the moment it is made. side has drive(pin, level or None), line(pin), level(pin) and other(pin),
pc has take() and give(). Two more arguments choose
  style: how it uses the freedom that the text leaves (STYLES; every one of them keeps to the text),
  wrong: one thing that it does wrong on purpose (WRONG; each with the statement that it breaks).
Without them it looks at the environment variables INV_FM_STYLE and INV_FM_WRONG, so that ./run model can choose too."""
import os
import random

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

SEL, CK, DN, DP = 0, 1, 2, 3
NS, US = 1000, 1000000                          # ps


def now():
    return round(get_sim_time("ps"))


async def at(moment):
    if moment > now():
        await Timer(round(moment) - now(), "ps")


class Node:
    def __init__(self, side, pc, style=None, wrong=None):
        self.side, self.pc, self.rng = side, pc, random.Random(5)
        self.t_start = 5                        # us from the start to the rest levels: 0 to 100
        self.t_gap = 20                         # us from the end of an exchange to the next one: at least 20
        self.t_sign = lambda: 1002              # us from the end of the last exchange to a sign of life: 1000 to 1100
        self.t_work = lambda n: 1               # us from the latest moment of section 9 to a data exchange: 0 to 200+10(n+3)
        self.t_tell = lambda r: 1               # us from the end of an exchange to its report: 0 to 200+10r
        self.miss = lambda: 0                   # ns by which a change misses its time: -15 to 15
        self.patient = False                    # True: waits until the computer has taken the report and counts from there
        self.pile = None                        # a list: goes on with the next exchange while its reports still wait
        self.end = self.free = self.missing = 0
        STYLES[style or os.environ.get("INV_FM_STYLE") or "plain"](self)
        wrong = wrong or os.environ.get("INV_FM_WRONG")
        if wrong:
            WRONG[wrong][1](self)
        self.tasks = [cocotb.start_soon(self.run())]
        if self.pile is not None:
            self.tasks.append(cocotb.start_soon(self.second_hand()))

    def stop(self):
        for task in self.tasks:
            task.cancel()

    # ---- sections 5 and 6
    def mixed(self, start, data):
        """Payload to wire and back. stage[1] to stage[15] are the stages of the text."""
        stage, out = [None] + [start >> i & 1 for i in range(15)], []
        for byte in data:
            wire = 0
            for i in range(7, -1, -1):
                wire = wire << 1 | (byte >> i & 1) ^ stage[15]
                stage = [None, stage[15] ^ stage[3]] + stage[1:15]
            out.append(wire)
        return out

    def unmixed(self, start, wire):
        return self.mixed(start, wire)

    def check(self, data):
        c = [1] * 8                             # c[7] is bit 7
        for byte in data:
            for i in range(8):
                f = c[7] ^ (byte >> i & 1)
                c = [0] + c[:7]
                if f:
                    c = [bit ^ (0xB5 >> place & 1) for place, bit in enumerate(c)]
        return sum(bit << place for place, bit in enumerate(c))

    def right(self, frame):
        return self.check(frame[:-1]) == frame[-1]

    # ---- section 3
    def rest_levels(self):
        for pin, level in ((SEL, 1), (DN, 1), (CK, 0)):
            self.side.drive(pin, level)

    def head(self, start):
        return [start >> 8, start & 0xFF]

    def plan(self, n, bits):
        """What happens in an exchange: (ns after the fall of SEL, pin, new level). DP is taken at every fall of CK."""
        plan = [(180 + 960 * (n + 2) + self.miss(), SEL, 1), (240 + 960 * (n + 3) + self.miss(), DN, 1)]
        for k, bit in enumerate(bits):
            fall = 300 + 120 * k + self.miss()
            plan += [(240 + 120 * k + self.miss(), CK, 1), (240 + 120 * k + self.miss(), DN, bit), (fall, CK, 0), (fall, DP, 0)]
        return plan

    async def exchange(self, start, payload):
        """Sends a frame and returns the partner's."""
        frame = self.head(start) + self.mixed(start, payload)
        frame.append(self.check(frame))
        bits, got, begin = [byte >> i & 1 for byte in frame for i in range(7, -1, -1)], [], now()
        self.side.drive(SEL, 0)
        for ns, pin, level in sorted(self.plan(len(payload), bits)):
            await at(begin + ns * NS)
            if pin == DP:
                got.append(self.side.level(DP))
            else:
                self.side.drive(pin, level)
            if pin == CK and not level:
                self.end = now()
        return [int("".join(map(str, got[i:i + 8])), 2) for i in range(0, len(bits), 8)]

    # ---- sections 7 to 9
    def third_time(self, n, right):
        """Counts the missing signs of life; True when the count has just reached 3."""
        if right:
            self.missing = 0
        elif not n and self.missing < 3:
            self.missing += 1
            return self.missing == 3
        return False

    def report(self, n, frame):
        right = self.right(frame)
        if self.third_time(n, right):
            return [0xE2]
        if not right:
            return [0xE1] if n else []
        report = [0xE3] if frame[0] >> 7 else []
        return report + ([n] + self.unmixed((frame[0] & 0x7F) << 8 | frame[1], frame[2:-1]) if n else [])

    async def tell(self, report):
        if not report:
            return
        if self.pile is not None:
            self.pile.append((self.end + self.t_tell(len(report)) * US, report))
            return
        await at(self.end + self.t_tell(len(report)) * US)
        await self.pc.give(report)
        if self.patient:
            while getattr(self.pc, "_back", None):
                await Timer(40, "ns")
            self.free = now()

    async def second_hand(self):
        while True:
            while not self.pile:
                await Timer(100, "ns")
            moment, report = self.pile.pop(0)
            await at(moment)
            await self.pc.give(report)

    async def data(self, command):
        n = command[0]
        await at(max(max(now(), self.free) + self.t_work(n) * US, self.end + self.t_gap * US))
        await self.tell(self.report(n, await self.exchange(command[1] << 8 | command[2], command[3:])))

    async def sign(self):
        await self.tell(self.report(0, await self.exchange(0, [])))

    async def rest_of(self, command):
        while len(command) < command[0] + 3:
            command.append(await self.pc.take())
        return command

    async def run(self):
        await at(now() + self.t_start * US)
        self.rest_levels()
        self.end = self.free = now()
        first = None
        while True:
            first = first or cocotb.start_soon(self.pc.take())
            due = max(self.end, self.free) + self.t_sign() * US
            if not first.done():                # at least one look at the computer, however late it is
                await First(first, Timer(max(round(due) - now(), 100 * NS), "ps"))
            if first.done():
                command, first = [first.result()], None
                await self.data(await self.rest_of(command))
            else:
                await self.sign()


# ---- right nodes: how they use the freedom of the text
def quick(node):
    """Everything at the first allowed moment; the wires miss their times by 15 ns, now early, now late."""
    node.t_start, node.t_sign = 0, lambda: 1000
    node.t_work = node.t_tell = lambda _: 0
    node.miss = lambda: node.rng.choice((-15, 15))


def slow(node):
    """Everything at the last allowed moment, counted from the byte that the computer took last."""
    node.t_start, node.t_sign, node.patient = 100, lambda: 1100, True
    node.t_work, node.t_tell = lambda n: 200 + 10 * (n + 3), lambda r: 200 + 10 * r
    node.miss = lambda: node.rng.choice((-15, 15))


def shaky(node):
    """Everything at any allowed moment."""
    node.t_start, node.t_sign = 40, lambda: node.rng.uniform(1000, 1100)
    node.t_work, node.t_tell = lambda n: node.rng.uniform(0, 200 + 10 * (n + 3)), lambda r: node.rng.uniform(0, 200 + 10 * r)
    node.miss = lambda: node.rng.randint(-15, 15)


def two_handed(node):
    """The next exchange does not wait for the report of the last one."""
    node.pile, node.t_tell = [], lambda r: 200 + 10 * r


def stubborn(node):
    """A sign of life that is due in less than 20 us goes ahead although a command byte has come, 18 us after this byte."""
    node.t_sign, right = lambda: 1100, node.rest_of

    async def rest_of(command):
        if node.end + (1100 - 20) * US < now():
            await Timer(18, "us")
            await node.sign()
        return await right(command)
    node.rest_of = rest_of


def one_by_one(node, between=17.5):
    """It hands over a report byte only when the computer has taken the one before. Of its own 200+10r us it spends 17.5 before
    each further byte, so that this one just misses the next look of the computer, and what is left before the first."""
    async def tell(report):
        r = len(report)
        pause = min(between, (199 + 10 * r) / max(r, 1))
        for i, byte in enumerate(report):
            await Timer(round((pause if i else 199 + 10 * r - pause * (r - 1)) * US), "ps")
            await node.pc.give([byte])
            while node.pc._back:
                await Timer(40, "ns")
            node.free = now()
    node.tell = tell


def slowest(node, wait=2999):
    """slow and one_by_one together; and it takes a command byte only 2999 us after the latest of the three moments of section 9,
    unless the last one has come."""
    slow(node)
    one_by_one(node)

    async def rest_of(command):
        queue, whole, came = node.pc._in, command[0] + 3, []
        queue.insert(0, command.pop())                      # run() has only looked at it
        while len(command) < whole:
            came += [now()] * (len(command) + len(queue) - len(came))
            k = len(command)
            if len(came) < whole and (k == len(came) or now() < max(node.end, node.free, came[k]) + wait * US):
                await Timer(1, "us")
            else:
                command.append(queue.pop(0))
        return command
    node.rest_of = rest_of


STYLES = {"plain": lambda node: None, "quick": quick, "slow": slow, "shaky": shaky, "two_handed": two_handed,
          "stubborn": stubborn, "one_by_one": one_by_one, "slowest": slowest}


# ---- wrong nodes: name -> (the statement that it breaks, what is changed in the node)
def put(**values):
    return lambda node: [setattr(node, name, value) for name, value in values.items()]


def wrap(name, make):
    """The method `name` becomes make(node, the right method)."""
    return lambda node: setattr(node, name, make(node, getattr(node, name)))


def moved(change):
    """The plan of an exchange becomes change(plan, n)."""
    return wrap("plan", lambda node, right: lambda n, bits: change(right(n, bits), n))


def _dn_low_first(node, right):
    def rest_levels():
        node.side.drive(DN, 0)
        cocotb.start_soon(_later(1, right))
    return rest_levels


async def _later(us, do):
    await Timer(us, "us")
    do()


def _repeats(node, right):
    async def data(command):
        before = len(node.told)
        await right(command)
        if node.told[before:] == [[0xE1]]:
            await right(command)
    return data


def _remembers(node):
    """told: every report so far."""
    right, node.told = node.tell, []

    async def tell(report):
        node.told.append(report)
        await right(report)
    node.tell = tell


def _after(*patches):
    return lambda node: [patch(node) for patch in patches]


def _ignores_one(node, right):
    async def data(command):
        if node.told and node.told[-1] == [0xE1]:
            node.told.append([])
            return
        await right(command)
    return data


def _early_n(node, right):
    async def data(command):
        await node.pc.give(command[:1])
        await right(command)
    return data


def _without_n(node, right):
    def report(n, frame):
        told = right(n, frame)
        return told[1:] if n and told[0] == n else told
    return report


def _flush(node, right):
    async def data(command):
        await right(command)
        node.pc._in.clear()
    return data


def _stops(node, right):
    """It takes three bytes of a command with n > 4 and then no more."""
    async def rest_of(command):
        if command[0] > 4:
            command += [await node.pc.take(), await node.pc.take()]
            await Event().wait()
        return await right(command)
    return rest_of


def _waits_for_four(node, right):
    """It sees that a command begins, but leaves the bytes in the chip until four of them are there."""
    async def rest_of(command):
        node.pc._in.insert(0, command.pop())
        while len(node.pc._in) < 4:
            await Timer(1, "us")
        return await right([node.pc._in.pop(0)])
    return rest_of


def _sign_while_reading(node, right):
    async def rest_of(command):
        while len(command) < command[0] + 3:
            byte = cocotb.start_soon(node.pc.take())
            while not byte.done():
                due = node.end + node.t_sign() * US
                if now() < due:
                    await First(byte, Timer(round(due) - now(), "ps"))
                if not byte.done():
                    await node.sign()
            command.append(byte.result())
        return command
    return rest_of


def _early_decision(node, right):
    async def sign():
        await at(node.end + 1050 * US)
        await right()
    node.t_sign = lambda: 1003
    return sign


def _start_of_last(node, right):
    last = [0]

    async def exchange(start, payload):
        if payload:
            last[0] = start
        return await right(start if payload else last[0], payload)
    return exchange


def _count(rule):
    """rule(node, n, right frame) -> True for a report 0xE2."""
    return wrap("third_time", lambda node, right: lambda n, ok: rule(node, n, ok, right))


def _always(node, n, ok, right):
    return right(n, ok) or (not ok and not n and node.missing == 3)


def _every_third(node, n, ok, right):
    if right(n, ok):
        node.missing = 0
        return True
    return False


def _data_keeps(node, n, ok, right):
    return False if n and ok else right(n, ok)


def _sign_keeps(node, n, ok, right):
    return False if not n and ok else right(n, ok)


def _once(node, n, ok, right):
    third = right(n, ok) and not getattr(node, "said", False)
    node.said = getattr(node, "said", False) or third
    return third


def _data_counts(node, n, ok, right):
    return right(0, ok) if n and not ok else right(n, ok)


def _data_clears(node, n, ok, right):
    if n and not ok:
        node.missing = 0
        return False
    return right(n, ok)


def _second(node, n, ok, right):
    return right(n, ok) or (not ok and not n and node.missing == 2)


def _silent_after_e2(node, right):
    async def sign():
        if node.missing == 3:
            await Timer(100, "us")
        else:
            await right()
    return sign


def _e3_last(node, right):
    def report(n, frame):
        told = right(n, frame)
        return told[1:] + told[:1] if told and told[0] == 0xE3 else told
    return report


def _e3_only(node, right, keep):
    def report(n, frame):
        told = right(n, frame)
        return told[1:] if told and told[0] == 0xE3 and not keep(node, n) else told
    return report


def _news(node, n):
    """True if the last right frame had loss flag 0."""
    new, node.flagged = not getattr(node, "flagged", False), True
    return new


def _e3_once(node, right):
    inner = _e3_only(node, right, _news)

    def report(n, frame):
        if node.right(frame) and not frame[0] >> 7:
            node.flagged = False
        return inner(n, frame)
    return report


def _e3_always(node, right):
    def report(n, frame):
        told = right(n, frame)
        return [0xE3] + told if frame[0] >> 7 and not node.right(frame) else told
    return report


def _loses(node, right):
    async def give(report):
        for byte in report:
            if len(node.pc._back) < 4:
                node.pc._back.append(byte)
            await Timer(1, "us")

    async def tell(report):
        await at(node.end + US)
        await give(report)
    return tell


def _releases(pin):
    """The node lets the wire go instead of driving it high."""
    def patch(node):
        side = node.side

        class Loose:
            drive = staticmethod(lambda p, level: side.drive(p, None if p == pin and level == 1 else level))
            level, line, other = side.level, side.line, side.other
        node.side = Loose
    return patch


def _lets_go_early(node, right):
    """It drives the rest levels, lets SEL go for a while, and drives it again before 100 us are over."""
    def rest_levels():
        right()
        cocotb.start_soon(_later(20, lambda: node.side.drive(SEL, None)))
        cocotb.start_soon(_later(60, lambda: node.side.drive(SEL, 1)))
    return rest_levels


def _drives_dp(node, right):
    async def exchange(start, payload):
        node.side.drive(DP, None)
        frame = await right(start, payload)
        await at(node.end + 200 * NS)
        node.side.drive(DP, 1)
        return frame
    return exchange


def _carries_check(node, right):
    """The check register does not start anew after a wrong partner frame."""
    async def exchange(start, payload):
        check, node.check = node.check, (lambda data: check(data) ^ 0x5A) if getattr(node, "bad", False) else node.check
        try:
            frame = await right(start, payload)
        finally:
            node.check = check
        node.bad = not node.right(frame)
        return frame
    return exchange


def _own_start(node, right):
    async def exchange(start, payload):
        node.mine = start
        return await right(start, payload)
    node.unmixed = lambda start, wire: node.mixed(node.mine, wire)
    return exchange


def _register_goes_on(node, right):
    used = [0]

    def mixed(start, data):
        wire = right(start ^ used[0], data)
        used[0] = 1 if data else used[0]
        return wire
    return mixed


def _other_tap(node, right):
    def mixed(start, data):
        stage, out = [None] + [start >> i & 1 for i in range(15)], []
        for byte in data:
            for i in range(7, -1, -1):
                byte ^= stage[15] << i
                stage = [None, stage[15] ^ stage[4]] + stage[1:15]
            out.append(byte)
        return out
    return mixed


def _mirror(byte):
    return int(f"{byte:08b}"[::-1], 2)


def _shift(chosen, ns):
    """Those changes of the plan that chosen(ns, pin, level, n) picks come ns later."""
    return moved(lambda plan, n: [(t + ns if chosen(t, pin, level, n) else t, pin, level) for t, pin, level in plan])


# "R14/R16": the partner may name either of them, what it sees first depends on the traffic
WRONG = {
    "rest_late": ("R1", put(t_start=130)),
    "dn_low_at_start": ("R1", wrap("rest_levels", _dn_low_first)),
    "sel_released": ("section 2", _releases(SEL)),
    "dn_released": ("section 2", _releases(DN)),
    "sel_released_early": ("section 2", wrap("rest_levels", _lets_go_early)),
    "drives_dp": ("section 2", wrap("exchange", _drives_dp)),
    "ck_20_late": ("R2", _shift(lambda t, pin, level, n: pin == CK and level and t == 240 + 120 * 21, 20)),
    "ck_fall_early": ("R2", _shift(lambda t, pin, level, n: pin == CK and not level and t == 300 + 120 * 9, -20)),
    "ck_one_more": ("R2", moved(lambda plan, n: plan + [(240 + 960 * (n + 3), CK, 1), (300 + 960 * (n + 3), CK, 0)])),
    "ck_one_less": ("R4", moved(lambda plan, n: [c for c in plan if c[0] < 240 + 120 * (8 * (n + 3) - 1) or c[1] == DN])),
    "ck_pulse_at_rest": ("R2", moved(lambda plan, n: plan + [(1500 + 960 * (n + 3), CK, 1), (1560 + 960 * (n + 3), CK, 0)])),
    "dn_with_fall": ("R3", _shift(lambda t, pin, level, n: pin == DN and t < 240 + 960 * (n + 3), 60)),
    "dn_back_late": ("R3", _shift(lambda t, pin, level, n: pin == DN and t == 240 + 960 * (n + 3), 40)),
    "dn_back_early": ("R3", _shift(lambda t, pin, level, n: pin == DN and t == 240 + 960 * (n + 3), -60)),
    "dn_stays": ("R3", moved(lambda plan, n: [c for c in plan if c[:2] != (240 + 960 * (n + 3), DN)])),
    "dn_spike": ("R3", moved(lambda plan, n: plan + [(260, DN, 1), (270, DN, 0)])),
    "sel_byte_late": ("R4", _shift(lambda t, pin, level, n: pin == SEL, 960)),
    "sel_20_late": ("R4", _shift(lambda t, pin, level, n: pin == SEL, 20)),
    "gap_10": ("R5", put(t_gap=10)),
    "header_swapped": ("R6", wrap("head", lambda node, right: lambda start: right(start)[::-1])),
    "header_mirrored": ("R6", wrap("head", lambda node, right: lambda start: [_mirror(b) for b in right(start)])),
    "register_goes_on": ("R7/R11", wrap("mixed", _register_goes_on)),
    "other_tap": ("R7", wrap("mixed", _other_tap)),
    "check_mirrored": ("R8", wrap("check", lambda node, right: lambda data: _mirror(right(data)))),
    "check_inverted": ("R8", wrap("check", lambda node, right: lambda data: right(data) ^ 0xFF)),
    "check_carried_over": ("R8", wrap("exchange", _carries_check)),
    "only_23_bytes": ("R7", wrap("exchange", lambda node, right: lambda start, data: right(start, (data[:23] + [0])[:len(data)]))),
    "start_14_bits": ("R7/R11", wrap("mixed", lambda node, right: lambda start, data: right(start & 0x3FFF, data))),
    "takes_dp_early": ("R11", _shift(lambda t, pin, level, n: pin == DP, -40)),
    "takes_dp_late": ("R11", _shift(lambda t, pin, level, n: pin == DP, 76)),
    "tells_the_wire": ("R11", put(unmixed=lambda start, wire: wire)),
    "own_start": ("R11", wrap("exchange", _own_start)),
    "no_n": ("R11", wrap("report", _without_n)),
    "believes_all": ("R12/R26", put(right=lambda frame: True)),
    "flag_not_checked": ("R12/R26", wrap("right", lambda node, right: lambda f: right(f) or right([f[0] ^ 0x80] + f[1:]))),
    "silence_unsaid": ("R12", wrap("report", lambda node, right: lambda n, f: [] if n and set(f) == {0xFF} else right(n, f))),
    "repeats": ("R12", _after(_remembers, wrap("data", _repeats))),
    "deaf_after_e1": ("R13", _after(_remembers, wrap("data", _ignores_one))),
    "work_late": ("R14", put(t_work=lambda n: 210 + 10 * (n + 3))),
    "tells_late": ("R15", put(t_tell=lambda r: 300 + 10 * r)),
    "tells_n_early": ("R15/R11/R12", wrap("data", _early_n)),
    "forgets_early_bytes": ("R16/R14/R4", wrap("data", _flush)),
    "stops_in_command": ("section 9", wrap("rest_of", _stops)),
    "takes_bytes_late": ("section 9", lambda node: slowest(node, 3100)),
    "waits_for_four": ("section 9", wrap("rest_of", _waits_for_four)),
    "sign_early": ("R17", put(t_sign=lambda: 995)),
    "sign_late": ("R17", put(t_sign=lambda: 1105)),
    "sign_with_start": ("R18", wrap("exchange", _start_of_last)),
    "sign_in_command": ("R19", wrap("rest_of", _sign_while_reading)),
    "sign_decided_early": ("R19", wrap("sign", _early_decision)),
    "tells_n_0": ("R20", wrap("report", lambda node, right: lambda n, f: right(n, f) or ([] if n or not node.right(f) else [0]))),
    "e2_at_second": ("R21", _count(_second)),
    "e2_always": ("R21", _count(_always)),
    "e2_every_third": ("R21", _count(_every_third)),
    "data_keeps_count": ("R22", _count(_data_keeps)),
    "sign_keeps_count": ("R22", _count(_sign_keeps)),
    "e2_once": ("R22", _count(_once)),
    "wrong_data_counts": ("R23", _count(_data_counts)),
    "wrong_data_clears": ("R23", _count(_data_clears)),
    "no_signs_after_e2": ("R24", wrap("sign", _silent_after_e2)),
    "e3_after_data": ("R25", wrap("report", _e3_last)),
    "e3_not_in_data": ("R25", wrap("report", lambda node, right: _e3_only(node, right, lambda node, n: not n))),
    "e3_not_in_sign": ("R25", wrap("report", lambda node, right: _e3_only(node, right, lambda node, n: n))),
    "e3_once": ("R25", wrap("report", _e3_once)),
    "e3_of_wrong_frame": ("R26", wrap("report", _e3_always)),
    "loses_bytes": ("R27/R11/R15", wrap("tell", _loses)),
}
