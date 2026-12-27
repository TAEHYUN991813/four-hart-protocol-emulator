# FourDrop 노드 모형: 다섯 선에서 요청을 받아 응답하고 컴퓨터에 보고함. 시간 종류(가장 빠름 ~ 가장 느림)와 일부러 틀리는 스위치를 가짐
"""A simple node of the FourDrop bus on the same four functions as the partner.

Node(side, pc) works from the moment it is made. speed picks the times inside the limits of the text: "mid", "fast" (every
time at its lower end), "slow" (every time at its upper end), "any" (random, fixed seed) or "jump" (like "mid", but the
delay of each reply is drawn anew from the whole allowed range, its two ends included). bugs is a set of names of things that
the node does wrong on purpose. All can come from the environment (NODE_SPEED, NODE_SEED, NODE_BUGS) for ./run model."""
import os
import random

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

D = (0, 1, 2, 3)
A = 4
WIRES = D + (A,)

# lower end, middle, upper end of what the text allows, in us
RANGE = {
    "step2": (0.5, 0.7, 10.0), "step3": (0.5, 0.7, 10.0), "step4": (0.5, 0.6, 10.0), "gap": (0.5, 0.9, 20.0),
    "end": (90.1, 100.0, 109.9), "fault": (45.1, 50.0, 54.9), "reply": (150.02, 170.0, 599.9), "timer": (2800.1, 2850.0, 3299.9),
    "report": (90.2, 105.0, 499.0), "f_report": (0.0, 5.0, 499.0), "bad": (0.0, 5.0, 499.0), "give_up": (2800.1, 2860.0, 3799.0),
}


def now():
    return get_sim_time("ns") / 1000.0


def par(b):
    return (b ^ b >> 1 ^ b >> 2 ^ b >> 3 ^ b >> 4 ^ b >> 5 ^ b >> 6 ^ b >> 7) & 1


class Fault(Exception):
    pass


class Node:
    def __init__(self, side, pc, speed=None, bugs=None):
        self.w, self.pc = side, pc
        self.speed = speed or os.environ.get("NODE_SPEED", "mid")
        self.bugs = set(bugs if bugs is not None else filter(None, os.environ.get("NODE_BUGS", "").split(",")))
        self.rng = random.Random(int(os.environ.get("NODE_SEED", "4711")))
        self.open, self.s, self.sends, self.payload = False, 0, 0, []
        self.loaded = None              # a complete payload that waits for its exchange
        self.entry = [[], 0, True]      # the report 81 of the open exchange
        self.plan = None                # (time, latest time, "reply" / "again" / "give up")
        self.queue, self.more = [], Event()
        self.free = Event()             # set when an exchange ends or a payload is used
        self.last_low = now()
        self.jobs = [cocotb.start_soon(job()) for job in (self._watch, self._bus, self._commands, self._reporter)]

    def stop(self):
        """Takes the node off the wires, so that another one can take its place."""
        for job in self.jobs:
            job.cancel()
        for p in WIRES:
            self.w.drive(p, None)

    def t(self, name):
        lo, mid, hi = RANGE[name]
        if self.speed == "jump":
            return self.rng.choice((lo, hi, self.rng.uniform(lo, hi))) if name in ("reply", "timer") else mid
        return {"fast": lo, "mid": mid, "slow": hi}[self.speed] if self.speed != "any" else self.rng.uniform(lo, hi)

    # ---- wires
    def lows(self):
        return [k for k in D if self.w.level(k) == 0]

    def all_high(self):
        return all(self.w.level(p) for p in WIRES)

    async def _watch(self):
        """last_low: the last moment at which one of the five wires was low."""
        lines = [self.w.line(p) for p in WIRES]
        while True:
            if not self.all_high():
                self.last_low = now()
            await First(*[ln.value_change for ln in lines])
            self.last_low = now()       # one of them has just gone low or was low until now

    async def change(self, until, pins=WIRES):
        """Wait for a change of one of the wires or for the time; False if the time came."""
        dt = round((until - now()) * 1000)
        if dt <= 0:
            return False
        timer = Timer(dt, "ns")
        return await First(*[self.w.line(p).value_change for p in pins], timer) is not timer

    async def wait(self, us):
        if round(us * 1000) > 0:
            await Timer(round(us * 1000), "ns")

    async def level(self, pin, want, limit):
        """Wait for the level; a wire fault if it does not come within the limit."""
        t = now() + limit
        while self.w.level(pin) != want:
            if not await self.change(t, (pin,)) and self.w.level(pin) != want:
                raise Fault

    async def quiet(self, us):
        """Ignore the wires until all five have been high for so long; returns the moment they became high."""
        while True:
            while not self.all_high():
                await self.change(now() + 1000)
            t = now()
            if not await self.change(t + us):
                return t

    # ---- reports: in the order of their causes, each not before its time
    def report(self, data, due):
        self.queue.append([data, due, False])
        self.more.set()
        return self.queue[-1]

    async def _reporter(self):
        while True:
            while not self.queue:
                self.more.clear()
                await self.more.wait()
            entry = self.queue[0]
            await self.wait(entry[1] - now())
            await self.pc.give(entry[0])
            entry[2] = True
            self.queue.pop(0)

    # ---- one frame from the partner (sections 2, 3 and 6)
    async def receive(self):
        """A D wire is low. Returns (pulses, t0); raises Fault."""
        got = []
        while True:
            t1 = now()
            step2 = self.t("step2")
            await self.wait(step2 * 0.6)                        # the reading lies between step 1 and step 2
            low = self.lows()
            if len(low) > 1 and "no_double" not in self.bugs:
                raise Fault
            if low:
                k = low[-1 if "no_double" in self.bugs else 0]
                await self.wait(t1 + step2 + (11 if "late_a" in self.bugs and len(got) == 7 else 0) - now())
                self.w.drive(A, 0)
                await self.level(k, 1, self.t("fault") if "short_wait" not in self.bugs else 20)
                await self.wait(self.t("step4"))
                self.w.drive(A, None)
                got.append(k)
                await self.wait(0.02)
            t0 = now() - (0.02 if low else 0)
            end = t0 + (self.t("end") if "short_end" not in self.bugs else 60)
            while not self.lows():
                if not await self.change(end):
                    return got, t0

    def judge(self, pulses):
        """The bytes of the frame and its code: 3, 1, 2, or 0 for a good frame."""
        data, code1 = [], False
        if len(pulses) % 5:
            return [], 3
        for i in range(0, len(pulses), 5):
            p = pulses[i:i + 5]
            if p[4] > 1:
                return [], 3
            b = p[0] | p[1] << 2 | p[2] << 4 | p[3] << 6
            code1 |= par(b) != p[4]
            data.append(b)
        if not 2 <= len(data) <= 66 or data[0] not in (0, 1, 4, 5) or data[0] & 4 and len(data) > 2:
            return data, 3
        if code1:
            return data, 1
        x = 0
        for b in data:
            x ^= b
        return data, 2 if x else 0

    @staticmethod
    def table(n):
        return [i for c in range(4) for i in range(c, n, 4)]

    # ---- one reply to the partner
    def reply_pulses(self):
        data = [2 | self.s] + [self.payload[i] for i in self.table(len(self.payload))]
        x = 0
        for b in data:
            x ^= b
        if "bad_check" in self.bugs:
            x ^= 0x11
        if "bad_order" in self.bugs:
            data = [2 | self.s] + self.payload
        out = []
        for b in data + [x]:
            out += [b & 3, b >> 2 & 3, b >> 4 & 3, b >> 6, par(b) ^ ("bad_parity" in self.bugs and b == 0x5A)]
        return out

    async def send(self):
        self.plan = None
        self.sends += 1
        pulses = self.reply_pulses()
        for i, k in enumerate(pulses):
            t1 = now()
            self.w.drive(k, 0)
            await self.level(A, 0, self.t("fault"))
            await self.wait(self.t("step3") if not ("fast_release" in self.bugs and i == 9) else 0.2)
            self.w.drive(k, None if "drives_high" not in self.bugs else 1)
            await self.level(A, 1, self.t("fault"))
            t0 = now()
            if i < len(pulses) - 1:
                await self.wait(max(self.t("gap"), t1 + 2.0 - t0) + (30 if "long_gap" in self.bugs and i == 7 else 0))
        self.timer(t0)

    def timer(self, t0):
        """The resend timer, from t0 of the last frame on the wires."""
        if not self.open:
            self.plan = None
        elif self.sends < 4:
            self.plan = [t0 + self.t("timer"), t0 + 3300, "again"]
        else:
            self.plan = [t0 + self.t("give_up"), 1e12, "give up"]

    async def fault(self):
        for p in WIRES:
            self.w.drive(p, None)
        self.report([0x84, 0x04], now() + self.t("f_report"))
        self.timer(await self.quiet(100))

    # ---- the exchange (section 5)
    def close(self, data, due):
        self.report(data, due)
        self.open, self.payload = False, []
        self.free.set()

    async def _bus(self):
        await self.quiet(100)
        while True:
            try:
                if self.lows():
                    self.plan = None
                    await self.frame_in()
                elif self.plan is None:
                    await self.change(now() + 1000)
                elif not await self.change(self.plan[0]):
                    await self.planned()
            except Fault:
                await self.fault()

    async def planned(self):
        due, limit, kind = self.plan
        if self.lows():
            return
        if kind == "give up":
            self.plan = None
            return self.close([0x83], now())
        ready = self.last_low + 150.0
        if not self.all_high():
            if now() + 150.01 >= limit:
                raise Fault
            self.plan[0] = limit - 150.0
        elif ready > limit:
            raise Fault
        elif now() < ready:
            self.plan[0] = ready + 0.02
        elif kind == "reply" and not self.entry[2] and len(self.entry[0]) <= 16 and now() < limit - 10:
            self.plan[0] = now() + 3
        else:
            await self.send()

    def report_time(self, t0, n, before=0):
        """Slow nodes start a long report so that its last byte still keeps the time."""
        late = 500 + (8 * n if n > 16 else 0) - 26 * ((n + before + 3) // 4) - 1
        return t0 + max(90.1, min(self.t("report"), late))

    async def frame_in(self):
        pulses, t0 = await self.receive()
        data, code = self.judge(pulses)
        if code:
            self.report([0x84, code], self.report_time(t0, 2))
            return self.timer(t0)
        s, ack = data[0] & 1, data[0] & 4
        if ack:
            if self.open and s == self.s:
                return self.close([0x82, self.sends], self.report_time(t0, 2))
            return self.timer(t0)
        if self.open and s == self.s:
            if self.sends < 4:
                self.plan = [t0 + self.t("reply"), t0 + 600, "reply"]
                return None
            return self.timer(t0)
        n = len(data) - 2
        if self.open:
            self.close([0x82, self.sends], self.report_time(t0, 2, n + 2))
        payload = [0] * n
        for i, b in zip(self.table(n), data[1:-1]):
            payload[i] = b
        self.entry = self.report([0x81, n] + payload, self.report_time(t0, n + 2, 2))
        self.open, self.s, self.sends = True, s, 0
        self.payload, self.loaded = self.loaded or [], None
        self.plan = [t0 + self.t("reply"), t0 + 600, "reply"]
        return None

    # ---- the computer (section 7)
    async def until_free(self, payload_too=True):
        while self.open or payload_too and self.loaded is not None:
            self.free.clear()
            await self.free.wait()

    async def rest(self):
        """The next byte of a command already begun: the slow node takes it only when no exchange is open."""
        if self.speed == "slow":
            await self.until_free(False)
        return await self.pc.take()

    async def _commands(self):
        while True:
            b = await self.pc.take()
            await self.until_free()
            if b != 0x01:
                self.report([0x85], now() + self.t("bad"))
                continue
            n = await self.rest()
            if not 1 <= n <= 64:
                await self.until_free(False)
                self.report([0x85], now() + self.t("bad"))
                for _ in range(n if n > 64 else 0):
                    await self.rest()
                continue
            data = [await self.rest() for _ in range(n)]
            if self.speed == "slow":
                await self.wait(900)                            # the text gives the node 1 ms
                await self.until_free(False)
            self.loaded = data
