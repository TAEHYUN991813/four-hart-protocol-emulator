# TWINSTROKE 노드 모형: 칩이 없을 때 시험이 본문대로인지 먼저 확인하는 노드(느린 노드, 빠른 노드, 일부러 틀리는 노드 포함)
"""A simple model of the node of TWINSTROKE (spec.md) on drive, line, level and other. It works from the moment it is made.

style  how a node that keeps to the text may differ: "plain", "fast" (everything as early as allowed), "slow" (as late as
       allowed), "slower" (it also takes the early bytes of a command late), "skew" (every change of a wire up to 15 ns off),
       "patient" (signs of life pause while reports wait), "blocking" (nothing goes on before the chip has room for the whole
       report), "random" (each of these times is drawn anew for every exchange).
bug    names of errors made on purpose, for the proof that the partner and the tests notice them; see the "in self.bug".
These two and the seed can also come from the environment (NODE_STYLE, NODE_BUG, NODE_SEED), so that ./run model can try the
tests of the chip on them."""
import os
import random

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

SEL, CK, DN, DP = 0, 1, 2, 3
STYLES = {                   # wake: us until the rest levels; sign: us from the end to the next sign of life; think: us from
    "plain": {},             # the last command byte to the start, at least; eye: us in which a new command byte is noticed
    "fast": dict(wake=0, sign=1000.001, think=0, report=0),
    "slow": dict(wake=99.9, sign=1099, think="last", report="last", skew=15, eye=19, take=0),
    "slower": dict(wake=99.9, sign=1099, think="last", report="last", skew=-15, eye=19, take=740),
    "skew": dict(skew="random", sign=1000.001, think=7),
    "patient": dict(patient=True, sign=1070, wake=60, report=40),
    "blocking": dict(blocking=True),
    "random": dict(random=True),
}


def t_us():
    return get_sim_time("ps") / 1e6


def bits_of(data):
    return [b >> i & 1 for b in data for i in range(7, -1, -1)]


def shift_register(start):
    """Section 5 with one list entry for each stage: stage[1] to stage[15]."""
    stage = [None] + [start >> i & 1 for i in range(15)]
    while True:
        out = stage[15]
        yield out
        stage = [None, stage[15] ^ stage[3]] + stage[1:15]


def mixed(bits, start):
    return [b ^ s for b, s in zip(bits, shift_register(start))]


def check_bits(bits, first=(1,) * 8):
    """Section 6 with one list entry for each bit of C, bit 7 first; every byte gives its bit 0 first."""
    c = list(first)
    for i in range(0, len(bits), 8):
        for b in reversed(bits[i:i + 8]):
            f = c[0] ^ b
            c = c[1:] + [0]
            if f:
                c = [x ^ y for x, y in zip(c, (1, 0, 1, 1, 0, 1, 0, 1))]
    return c


def number(bits):
    return int("".join(map(str, bits)), 2)


class Node:
    def __init__(self, side, pc, style=None, bug=None, seed=None):
        self.side, self.pc, self.rng = side, pc, random.Random(seed or int(os.environ.get("NODE_SEED", 5)))
        self.bug = set((os.environ.get("NODE_BUG", "") if bug is None else bug).split())
        self.wake, self.sign, self.think, self.report, self.skew = 5, 1040, 12, 3, 0
        self.eye, self.take, self.patient, self.blocking, self.random = 0, 0, False, False, False
        self.__dict__.update(STYLES[style or os.environ.get("NODE_STYLE", "plain")])
        if self.random:
            self.wake = self.rng.uniform(0, 99.9)
        self.missing, self.end, self.taken, self.back, self.last = 0, 0, 0, [], (0, (1,) * 8)
        self.flag_before, self.wrong_before, self.kind, self.begin, self.timer = 0, False, "", 0, 0
        cocotb.start_soon(self._run())
        cocotb.start_soon(self._reports())

    # ---- the computer
    async def _byte(self, after=0):
        """The next byte. after: how many more bytes this command has at least; only if they do not fit into the queue of the
        chip can the node take its time, because the last one starts the time of section 9 for the exchange. Four bytes may
        wait in the queue, so 740 us for each keep the 3000 us of the last one."""
        late = self.rng.choice((0, 0, 0, 0, 0, 0, 0, self.rng.uniform(0, 740))) if self.random else self.take
        if late and after >= 4:
            await Timer(round(late * 1000), "ns")
        return await self.pc.take()

    def _draw(self):
        """Style "random": the times of the next exchange."""
        if self.random:
            r = self.rng
            self.sign, self.eye, self.patient, self.skew = r.uniform(1000.1, 1099.5), r.uniform(0, 19.5), r.random() < 0.5, "random"
            self.think, self.report = r.choice(("last", r.uniform(0, 199))), r.choice(("last", r.uniform(0, 199)))

    async def _reports(self):
        """Hands over what the exchanges gave: jobs of (time of the last byte, bytes)."""
        while True:
            while not self.back:
                await Timer(100, "ns")
            due, data = self.back[0]
            if "no_room" in self.bug and data[0] > 0xE0 and len(self.pc._back) == 4:
                data = data[1:]                           # handed over without a look at the queue: it is lost
            wait = due - t_us()
            for b, at in zip(data, sorted(self.rng.uniform(0, wait) for _ in data)) if self.random and wait > 0 else ():
                pause = due - wait + at - t_us()          # the bytes come one by one
                if pause > 0:
                    await Timer(round(pause * 1000) or 1, "ns")
                await self.pc.give([b])
                data = data[1:]
            wait = due - t_us()
            if wait > 0 and data:
                await Timer(round(wait * 1000), "ns")
            await self.pc.give(data)
            while self.style_late() and self.pc._back:    # only a node that uses up its limits has to know this moment
                await Timer(100, "ns")
            self.taken = t_us()
            self.back.pop(0)

    def style_late(self):
        return self.think == "last" or self.patient or self.random

    # ---- the order of things; "in self.bug" marks what is wrong on purpose
    async def _run(self):
        bug = self.bug
        await Timer(round(self.wake * 1000) or 1, "ns")
        if "late_rest" in bug:
            await Timer(110, "us")
        if "dn_dip" in bug:
            self.side.drive(DN, 0)
            await Timer(50, "ns")
        for pin, level in ((SEL, 1), (CK, 0), (DN, 1)):
            if not ("free_sel" in bug and pin == SEL):
                self.side.drive(pin, level)
            await Timer(50, "ns")
        self.end = self.timer = t_us() - 0.1
        self.missing, self.told = 3 * ("disarmed" in bug), False
        if "hello" in bug:
            await self.pc.give([0])
        if "first_sign" in bug:
            await Timer(25, "us")
            await self._sign()
        first = cocotb.start_soon(self._byte())
        while True:
            if await self._idle(first):
                n, data = first.result(), []
                for i in range(n + 2):
                    data.append(await self._more(n + 1 - i))
                came = t_us()
                first = cocotb.start_soon(self._byte())
                await self._start(n, came)
                await self._data(n, data)
            else:
                await self._sign()
                self.timer = self.end
            while self.blocking and self.back:
                await Timer(100, "ns")

    async def _more(self, after):
        """One more byte of a command that has begun."""
        byte = cocotb.start_soon(self._byte(after))
        while "sign_in_command" in self.bug and not byte.done():
            await First(byte, Timer(round(max(self.end + self.sign - t_us(), 0.001) * 1000), "ns"))
            if not byte.done():
                await self._sign()
        if "command_timeout" in self.bug and not byte.done():
            await First(byte, Timer(2000, "us"))
            if not byte.done():
                byte.cancel()
                return 0
        return await byte

    async def _idle(self, first):
        """True: a command begins. False: a sign of life is due."""
        bug = self.bug
        self._draw()
        while True:
            base = self.begin if "sign_from_start" in bug else self.timer if "old_timer" in bug else self.end
            if self.style_late() and self.taken > base:
                base = self.taken
            due = base + self.sign - 65 * ("early_sign" in bug) + 70 * ("late_sign" in bug)
            if "stop_after_e2" in bug and self.missing == 3:
                due = 1e12
            wait = due - t_us()
            if wait > 0:
                await First(first, Timer(round(min(wait, 1e6) * 1000), "ns"))
            if "timer_first" in bug and t_us() >= due:
                return False
            if first.done():
                wait = due - t_us()
                eye = 45 if "slow_eye" in bug else self.eye
                if 0 < wait < eye and not self.back:      # the byte came too late to be noticed before this sign of life
                    await Timer(round(wait * 1000), "ns")
                    return False
                return True
            if t_us() < due - 0.01:
                continue
            if self.back and (self.patient or self.style_late() and not self.random):
                await Timer(1, "us")
                continue
            return False

    async def _start(self, n, came):
        """Section 9: the start of a data exchange; at least 20 us after the last one."""
        bug, think = self.bug, 200 + 10 * (n + 3) - 1 if self.think == "last" else self.think
        think += 300 * ("slow_start" in bug)
        while self.think == "last" and self.back:
            await Timer(100, "ns")
        latest = max(came, self.end, self.taken if self.think == "last" else 0)
        free = self.end + (18 if "gap" in bug else 20.02)
        if "gap_after_sign" in bug and self.kind == "sign" or "gap_late_byte" in bug and came > self.end:
            free = 0
        wait = max(latest + think - t_us(), free - t_us())
        if wait > 0:
            await Timer(round(wait * 1000), "ns")

    # ---- what an exchange causes
    def _hand_over(self, data):
        if data:
            late = 200 + 10 * len(data) - 1 if self.report == "last" else self.report
            late += 270 * ("late_report" in self.bug)
            store = 40 if "small_store" in self.bug else 64 if "store_64" in self.bug else 1e9
            if sum(len(d) for _, d in self.back) + len(data) > store:
                return
            if "mix_reports" in self.bug and self.kind == "sign":
                cocotb.start_soon(self.pc.give(data))     # does not wait for the bytes of the report before
                return
            if "e_first" in self.bug and len(data) == 1 and len(self.back) > 1:
                self.back.insert(1, (self.end + late, data))
                return
            self.back.append((self.end + late, data))

    async def _data(self, n, data):
        bug, start = self.bug, number(bits_of(data[:2]))
        self.kind = "data"
        if "report_early" in bug:
            self.back.append((0, [n]))
        right, flag, theirs = await self._exchange(start, data[2:])
        self.kind = "data"
        if "repeat" in bug and not right:
            self._hand_over([0xE1])
            await self._start(n, 0)
            right, flag, theirs = await self._exchange(start, data[2:])
        if right:
            if "data_no_reset" not in bug:
                self.missing = 0
            e3 = [0xE3] * (flag and not ("e3_once" in bug and self.flag_before))
            self.flag_before = flag
            self._hand_over([n] + theirs + e3 if "e3_after" in bug else e3 + [n] + theirs)
        else:
            if "wrong_data_resets" in bug:
                self.missing = 0
            if "wrong_data_counts" in bug:
                self.missing = min(self.missing + 1, 3)
            self._hand_over([0xE3] * (flag and "e3_wrong" in bug) + [0xE1] * (1 + ("e1_twice" in bug)))

    async def _sign(self):
        bug = self.bug
        right, flag, _ = await self._exchange(self.last[0] if "sign_start" in bug else 0, [])
        self.kind = "sign"
        if right:
            if not ("sign_no_reset" in bug or "flag_no_reset" in bug and flag):
                self.missing = 0
            e3 = [0xE3] * (flag and not ("e3_once" in bug and self.flag_before))
            self.flag_before = flag
            self._hand_over(e3 or [0] * ("sign_report" in bug))
        elif self.missing < 3 or "e2_each" in bug:
            self.missing += 1
            if self.missing >= 3 + ("e2_late" in bug):
                if not ("e2_only_once" in bug and self.told):
                    self._hand_over([0xE2])
                self.told = True
                self.missing = 0 if "e2_restart" in bug else 3
        if "e3_wrong" in bug and flag and not right:
            self._hand_over([0xE3])

    # ---- the wires
    def _skew(self):
        return self.rng.uniform(-14.9, 14.9) if self.skew == "random" else self.skew

    def _plan(self, n, out):
        """Section 3 as a list of (time in ns after the fall of SEL, wire, level)."""
        bug = self.bug
        slow = 120.3 if "ck_slow" in bug else 120
        plan = [(180 + 960 * (n + 2) + self._skew() + 60 * ("sel_late" in bug), SEL, 1),
                (240 + 960 * (n + 3) + self._skew() + 3000 * ("dn_stays" in bug), DN, None if "free_dn" in bug else 1)]
        for k, bit in enumerate(out + [1] * ("extra_ck" in bug)):
            plan += [(240 + slow * k + self._skew(), CK, 1), (240 + slow * k + self._skew() + 20 * ("dn_late" in bug), DN, bit)]
            plan += [(300 + slow * k + self._skew(), CK, 0)]
        return sorted(plan, key=lambda change: change[0])

    async def _sample(self, k, bits, got):
        """DP is taken at the fall of CK, or a little off it on purpose."""
        if "sample_late" in self.bug:
            await Timer(68, "ns")
        if "last_bit_late" in self.bug and k == bits - 1:
            await Timer(79, "ns")
        got[k] = self.side.level(DP)

    async def _exchange(self, start, payload):
        """Returns whether the partner's frame is right, its loss flag and its payload."""
        bug, n = self.bug, len(payload)
        head = [0] + bits_of([start >> 8, start & 0xFF])[1:]
        use = start & 0x3FFF if "start_14_bits" in bug else self.last[0] if "register_kept" in bug and start == self.last[0] else start
        body = mixed([0] * 8 * ("register_kept" in bug and start == self.last[0]) + bits_of(payload), use)[-8 * n or None:] if n else []
        first = self.last[1] if "crc_carry" in bug and self.wrong_before else (1,) * 8
        out = head + body + check_bits(head + body, first)
        if "n24" in bug and n == 24:
            out[-9] ^= 1
        if "blink_sel" in bug:
            self.side.drive(SEL, None)
            await Timer(40, "ns")
            self.side.drive(SEL, 1)
            await Timer(100, "ns")
        plan, k = self._plan(n, out), 0
        t0, got = get_sim_time("ps"), [1] * len(out)
        self.begin = t0 / 1e6
        self.side.drive(SEL, 0)
        for at, pin, level in plan:
            wait = round(t0 + at * 1000 - get_sim_time("ps"))
            if wait > 0:
                await Timer(wait, "ps")
            self.side.drive(pin, level)
            if pin == CK and level == 1 and "sample_early" in bug and k < len(got):
                await Timer(15, "ns")
                got[k] = self.side.level(DP)
            if pin == CK and level == 0:
                if k < len(got) and "sample_early" not in bug:
                    if "sample_late" in bug or "last_bit_late" in bug:
                        cocotb.start_soon(self._sample(k, len(got), got))
                    else:
                        got[k] = self.side.level(DP)
                k += 1
                self.end = t_us()
        if "sample_late" in bug or "last_bit_late" in bug:
            await Timer(40, "ns")
        if "drive_dp" in bug:
            self.side.drive(DP, 1)
            await Timer(1, "us")
            self.side.drive(DP, None)
        want = check_bits(got[:-8])
        right = want == got[-8:] or "check_7" in bug and want[:7] == got[-8:-1]
        right = right or "flag_uncovered" in bug and check_bits([1 - got[0]] + got[1:-8]) == got[-8:]
        self.last, self.wrong_before = (start, check_bits(head + body)), not right
        theirs = number(got[1:16]) if "unmix_own" not in bug else start
        if "flag_in_register" in bug and got[0]:
            theirs ^= 1
        return right, got[0], [number(mixed(got[16:-8], theirs)[i:i + 8]) for i in range(0, 8 * n, 8)]
