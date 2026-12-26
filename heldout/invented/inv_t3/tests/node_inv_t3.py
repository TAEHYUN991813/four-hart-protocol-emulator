# 노드 모형(inv_t3, SlotCall): 컴퓨터의 명령을 프레임으로 보내고 결과를 보고하는, 본문대로 움직이는 대조용 노드
"""A simple model of the node of SlotCall. Node(side, pc) works from the moment it is made.

  style   which times it takes out of the ranges of the text: "middle", "early" (always the shortest), "late" (always the
          longest, reports and starts included), "swing" (shortest and longest in turn) or a number: any time, drawn from
          that seed. INV_STYLE in the environment gives the default, so ./run model can put every one of them to the tests.
  faults  what it does wrong on purpose: names out of TIMES and LOGIC. INV_FAULTS gives the default, separated by commas.
  setup   how long (us) its program needs before its timers run."""
import os
import random

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

CLK, FRM, DO, DI = 0, 1, 2, 3           # the wires in the order of section 2, from P0 on
US = 1000                               # times are whole ns
NEVER = -10 ** 12
RESET, MISSED = 0x40, 0x20              # bits Z and M of CTL

RANGES = {                              # what the text allows: shortest, middle, longest
    "first": (1800, 2000, 2200),                    # FRM fall to the first CLK fall
    "low": (700, 800, 900),                         # CLK low
    "high": (700, 800, 900),                        # CLK high between two pulses of a byte
    "gap": (3800, 4000, 4200),                      # CLK high between two bytes
    "end": (1500, 1600, 1700),                      # last CLK rise to the FRM rise
    "do": (200, 300, 400),                          # CLK fall to the next bit on DO
    "do end": (700, 800, 900),                      # last CLK rise to DO high
    "look": (-100, 0, 100),                         # CLK rise to the look at DI
    "answer": (4 * US, 7 * US, 10 * US),            # call to the FRM fall
    "deadline": (119 * US, 120 * US, 121 * US),     # FRM rise to the end of the wait for a call
    "again": (100 * US, 150 * US, 200 * US),        # failure to the next attempt
    "data": (100 * US, 200 * US, 300 * US),         # reset response to the data frame
    "sign": (950 * US, 1000 * US, 1050 * US),       # last FRM rise or start of the last sign to the next sign
    "width": (3600, 4000, 4400),                    # of a sign
    "miss": (3400 * US, 3500 * US, 3600 * US),      # the timer for the partner's sign
}
TIMES = {                               # faults: one of these times is wrong
    "slow clock": {"low": 1000}, "fast clock": {"high": 600}, "short gap": {"gap": 3000}, "long gap": {"gap": 5000},
    "early DO": {"do": 100}, "late DO": {"do": 500}, "late DO end": {"do end": 1200}, "early DO end": {"do end": 300},
    "late FRM rise": {"end": 2000}, "early FRM rise": {"end": 1000}, "late first clock": {"first": 2600},
    "hasty": {"answer": 2 * US}, "lazy": {"answer": 13 * US}, "early look": {"look": -400}, "late look": {"look": 300},
    "no patience": {"deadline": 100 * US}, "patient": {"deadline": 130 * US}, "early again": {"again": 60 * US},
    "late again": {"again": 260 * US}, "early data": {"data": 60 * US}, "late data": {"data": 400 * US},
    "rare signs": {"sign": 1150 * US}, "frequent signs": {"sign": 850 * US}, "wide signs": {"width": 5000},
    "narrow signs": {"width": 3000}, "early 4C": {"miss": 3000 * US}, "late 4C": {"miss": 5000 * US},
}
LOGIC = {                               # faults: what it does wrong
    "check high bit first", "check starts at 0", "low bit first", "no reset", "S stays", "S survives a reset",
    "S turns on a retry", "always resets", "five attempts", "three attempts", "attempts shared", "first cause",
    "no reset after failure", "LEN 65 read", "LEN 65 cause 2", "wrong S taken", "wrong Z taken", "CTL bits taken",
    "reset LEN taken", "CHK high bits taken", "S before check", "M is an error", "short report", "late report", "65 sent",
    "42 early", "bad byte takes next", "n signed", "signs wait for bytes", "signs wait for computer", "sign in exchange",
    "cuts signs", "4C again", "4C in FRM low", "zero by any response", "zero by nothing", "counts short", "counts long",
    "counts in FRM low", "counts start in FRM low", "counts end in FRM low", "no 3.6", "no 4.4", "no 4D", "4D last",
    "4D for wrong", "drives DI", "open drain", "starts early", "starts late", "DI heard in request", "4C inside", "mute",
    "4C once", "sign from the failure", "request overwritten", "LEN signed", "S = 1 taken", "S = 0 taken", "no 01 for data",
    "loses reports", "64 refused", "LEN 64 refused", "early start", "no sign after a failure", "no 4D for reset", "no 4D for data",
    "stops after a response", "no zero by reset", "deaf when full", "4C ends step", "M ends step", "42 ends step",
    "failure drops all", "4D waits", "reset CTL bits taken", "4C cuts in", "buffer of 100", "one buffer", "42 in exchange",
    "stuck in a bad command", "no wait for the last call", "late power-up", "very late report", "no pause after a sign",
    "DO in responses",
}


def now():
    return round(get_sim_time("ns"))


class Node:
    def __init__(self, side, pc, style=None, faults=None, run=True, setup=0):
        self.side, self.pc = side, pc
        self.style = style if style is not None else os.environ.get("INV_STYLE", "middle")
        self.faults = set(faults if faults is not None else filter(None, os.environ.get("INV_FAULTS", "").split(",")))
        assert self.faults <= set(TIMES) | LOGIC, self.faults
        self.rng = random.Random(str(self.style))
        # what the text leaves to the node: to wait with a command until the computer has every report, to drop a sign that is
        # due while a complete command waits, and to take its time for each byte of the computer
        any_time = self.style not in ("middle", "early", "late", "swing")
        self.patient = self.style == "late" or any_time and self.rng.random() < 0.4
        self.drops = self.style in ("late", "swing") or any_time and self.rng.random() < 0.5
        self.pace = self.rng.choice((0, 0, 20, 35)) * US if any_time else 0     # four bytes wait and one is in work: 5 * 35 < 200
        self.fixed = {k: v for name in self.faults & set(TIMES) for k, v in TIMES[name].items()}
        self.turn = {}
        self.cmds, self.queue, self.told = [], [], 0        # commands (data None: a bad one); reports [when, bytes]; bytes given
        self.giving, self.size = [], 0                      # what is left of the report that is on its way, and its length
        self.data, self.extra, self.kept, self.halted = [], 0, [], False    # only for faults
        self.part, self.busy = False, False                 # a command is waiting for bytes; an exchange is running
        self.in_step, self.s = False, 0
        self.rose = self.sign1 = self.over = NEVER          # last FRM rise, end of the last sign, end of the last attempt
        t0 = now() + (setup + 90 * ("late power-up" in self.faults)) * US
        self.base, self.period = t0, self.t("sign")         # from when the next sign counts, and how long
        self.frm, self.edges = 1, 0
        self.high, self.mark, self.reported = 0, t0, False          # the timer for the partner's sign
        self.heard, self.count = False, 0
        for pin in (CLK, FRM, DO):
            self.drive(pin, 1)
        if "drives DI" in self.faults:
            side.drive(DI, 1)
        parts = (self._computer, self._reports, self._listen, self._watch, self._work)
        self.tasks = [cocotb.start_soon(part()) for part in parts] if run and "mute" not in self.faults else []

    def stop(self):
        for task in self.tasks:
            task.cancel()

    # ---- times
    def t(self, name):
        lo, middle, hi = RANGES[name]
        if name in self.fixed:
            return self.fixed[name]
        if self.style == "swing":
            self.turn[name] = not self.turn.get(name, False)
            return lo if self.turn[name] else hi
        if self.style in ("middle", "early", "late"):
            return {"middle": middle, "early": lo, "late": hi}[self.style]
        return self.rng.randrange(lo, hi + 1, 20)

    def share(self):
        """How much of a time that is only limited above it uses, 0 to 1."""
        return {"middle": 0.1, "early": 0, "late": 1, "swing": 0.5}.get(self.style, self.rng.random())

    async def _until(self, t):
        if t > now():
            await Timer(t - now(), "ns")

    def drive(self, pin, level):
        self.side.drive(pin, None if level and "open drain" in self.faults else level)

    # ---- frames
    def check(self, data):
        reg = 0 if "check starts at 0" in self.faults else 0xFFF
        for byte in data:
            for i in range(8):
                bit = byte >> (7 - i if "check high bit first" in self.faults else i) & 1
                reg = (reg << 1 & 0xFFF) ^ (0x86D if reg >> 11 ^ bit else 0)
        return reg

    def frame(self, ctl, payload=()):
        data = [ctl, len(payload), *payload]
        return data + [self.check(data) >> 8, self.check(data) & 0xFF]

    async def clock(self, out=None, cut=None, extra=0, stall=None, late=0):
        """One frame: a request with these bytes, or a response, whose bytes it returns. The rest is for wrong requests: only
        cut CLK pulses, extra pulses, more than 20 us of CLK high before pulse stall, FRM low for late ns more."""
        t, bits, k = now(), [], 0
        if self.frm:
            self.high += t - self.mark
        self.frm, self.edges = 0, self.edges + 1
        self.drive(FRM, 0)
        fall, rise = t + self.t("first"), t
        slots = len(out) if out else 4
        while k < (8 * slots + extra if cut is None else cut):
            await self._until(fall + (21 * US if k == stall else 0))
            fall = now()
            self.drive(CLK, 0)
            rise = fall + self.t("low")
            if out:
                bit = out[min(k // 8, slots - 1)] >> (k % 8 if "low bit first" in self.faults else 7 - k % 8) & 1
                await self._until(fall + self.t("do"))
                self.drive(DO, bit)
                if self.side.level(DI) == 0:
                    self.heard = True
                await self._until(rise)
                self.drive(CLK, 1)
            else:
                look = rise + self.t("look")
                await self._until(min(look, rise))
                if look < rise:
                    bits.append(self.side.level(DI))
                    await self._until(rise)
                self.drive(CLK, 1)
                if look >= rise:
                    await self._until(look)
                    bits.append(self.side.level(DI))
                if "DO in responses" in self.faults:
                    self.drive(DO, bits[-1])
            k += 1
            if k == 16 and not out:
                n = int("".join(map(str, bits[8:])), 2)
                n -= 256 if n > 127 and "LEN signed" in self.faults else 0
                slots = max(0, n) + 4 if n <= (63 if "LEN 64 refused" in self.faults else 64) or "LEN 65 read" in self.faults else 2
            fall = rise + self.t("high" if k % 8 else "gap")
        if out:
            await self._until(rise + self.t("do end"))
            self.drive(DO, 1)
        await self._until(rise + self.t("end") + late)
        self.drive(FRM, 1)
        self.frm, self.edges, self.rose = 1, self.edges + 1, now()
        self.mark = self.rose - (self.rose - t if "4C in FRM low" in self.faults else 0)
        return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]

    def judge(self, request, answer):
        """Section 7: the cause for which a response is wrong, 0 for a good one."""
        f = self.faults
        if len(answer) == 2 or answer[1] > 64 and "LEN signed" not in f:
            return 2 if "LEN 65 cause 2" in f else 3
        want, got = self.check(answer[:-2]), answer[-2] << 8 | answer[-1]
        if "CHK high bits taken" in f:
            got &= 0xFFF
        differs = answer[0] ^ request[0]
        if "S = 1 taken" in f and answer[0] & 0x80 or "S = 0 taken" in f and not answer[0] & 0x80:
            differs &= 0x7F
        if "S before check" in f and differs & 0xC0:
            return 3
        if got != want:
            return 2
        if differs & 0x80 and "wrong S taken" not in f or differs & 0x40 and "wrong Z taken" not in f:
            return 3
        bits = "CTL bits taken" in f or "reset CTL bits taken" in f and request[0] & RESET
        if differs & 0x1F and not bits or differs & 0x20 and "M is an error" in f:
            return 3
        return 3 if request[0] & RESET and answer[1] and "reset LEN taken" not in f else 0

    async def _called(self, deadline):
        """Waits for the partner's call; FRM may fall when this returns True."""
        if "DI heard in request" in self.faults and self.heard:
            self.heard = False
            return True
        change = self.side.line(DI).value_change
        while now() < deadline:
            await First(change, Timer(deadline - now(), "ns"))
            if now() < deadline and self.side.level(DI) == 0:
                await self._until(now() + self.t("answer"))
                return True
        return False

    async def _try(self, request):
        """One frame, up to four attempts. The good response, or None after the last failure."""
        f, causes = self.faults, []
        tries = 5 if "five attempts" in f else 3 if "three attempts" in f else 4
        if "attempts shared" in f and not request[0] & RESET:
            tries -= self.used
        failed = 0
        for k in range(max(1, tries)):
            self.used = k
            if k:
                await self._until(failed + self.t("again"))
                if "S turns on a retry" in f and not request[0] & RESET:
                    request = self.frame(request[0] ^ 0x80, request[2:-2])
                if "buffer of 100" in f and not request[0] & RESET:
                    request = self.frame(request[0], self.data)
            if "sign in exchange" in f and k == 2:
                await self._sign()
            await self.clock(request)
            hurry = "no wait for the last call" in f and k == 3 and self.cmds
            cause, failed = 1, self.rose + (100 * US if hurry else self.t("deadline"))
            if await self._called(failed):
                answer = await self.clock()
                cause, failed = self.judge(request, answer), self.rose
                deaf = "zero by nothing" in f or "no zero by reset" in f and request[0] & RESET
                if not cause and not deaf or "zero by any response" in f:
                    self._zero()
                    self.halted = "stops after a response" in f
                missed = [[0x4D]] if answer[0] & MISSED and "no 4D" not in f and (not cause or "4D for wrong" in f) else []
                if ("no 4D for reset" if request[0] & RESET else "no 4D for data") in f:
                    missed = []
                if "request overwritten" in f and answer[1] > 32 and len(request) > 36:
                    request = request[:34] + answer[34:len(request) - 2] + request[-2:]
                if cause:
                    self._tell(failed, *missed)
                else:
                    done = [] if request[0] & RESET else [[0x52, *answer[1:-3 if "short report" in f else -2]]]
                    if "one buffer" in f and done:          # the answer goes where the report before it still waits
                        k = self.size - len(self.giving)
                        self.giving[1:len(done[0]) - k] = done[0][k + 1:self.size]
                    if "4D waits" in f:
                        missed, self.kept = ([], missed) if request[0] & RESET else (self.kept + missed, [])
                    self._tell(failed, *(done + missed if "4D last" in f else missed + done))
                    self.over = failed
                    return answer
            causes.append(cause)
        self.in_step = "no reset after failure" in f
        if "no 01 for data" in f and cause == 1 and not request[0] & RESET:
            cause = 3
        self._tell(failed, *self.kept, [0x46, causes[0] if "first cause" in f else cause])
        self.kept, self.over = [], failed
        if "failure drops all" in f:
            self.cmds.clear()
        return None

    async def _exchange(self, data):
        self.busy, self.used, self.data, self.extra = True, 0, data, 0
        good = self.in_step or "no reset" in self.faults
        if not good:
            good = await self._try(self.frame(RESET)) is not None
            if good:
                self.in_step, self.s = True, self.s if "S survives a reset" in self.faults else 0
                await self._until(self.rose + self.t("data"))
        answer = await self._try(self.frame(self.s << 7, data)) if good else None
        if answer and "S stays" not in self.faults:
            self.s ^= 1
        if answer and answer[0] & MISSED and "M ends step" in self.faults:
            self.in_step = False
        if "always resets" in self.faults:
            self.in_step = False
        self.busy, self.base, self.period = False, self.rose, self.t("sign")
        if not self.in_step and "sign from the failure" in self.faults:
            self.base = self.over
        if not self.in_step and "no sign after a failure" in self.faults:
            self.period = 10 ** 12

    # ---- signs (section 8) and the start of a command (section 7)
    async def _sign(self):
        self.base, self.period = now(), self.t("sign")
        self.drive(DO, 0)
        await Timer(self.t("width"), "ns")
        self.drive(DO, 1)
        self.sign1 = now()

    def _start(self):
        """(earliest, planned) start of the next command. None: not known yet."""
        if not self.cmds:
            return None
        came, _, share = self.cmds[0]
        base = max(came, self.rose + (50 if "early start" in self.faults else 100) * US)
        first = max(base, self.sign1 + (0 if "cuts signs" in self.faults else 5 * US))
        if "no pause after a sign" in self.faults:
            return (max(base, self.sign1 + 200),) * 2
        if self.patient:
            if self.queue or len(self.pc.got) < self.told:
                return None
            base = max(base, round(self.pc.got.at[-1] * US) if self.told else 0)
        wait = 200 * US - 50 if share == 1 else round(share * (180 * US - 5 * self.pace))      # 1: as late as the text allows
        return first, max(first, base + wait) + (300 * US if "starts late" in self.faults else 0)

    async def _work(self):
        while True:
            if self.cmds and self.cmds[0][1] is None:       # a bad command, and those before it are done
                self._tell(max(self.cmds.pop(0)[0], self.over), [0x42])
                self.in_step = self.in_step and "42 ends step" not in self.faults
                continue
            t, start, sign = now(), self._start(), self.base + self.period
            if self.part and "signs wait for bytes" in self.faults or \
                    self.queue and self.queue[0][0] < t and "signs wait for computer" in self.faults:
                sign = t + US
            if start and (t >= start[1] or t >= sign and t >= start[0] and start[1] - t < 10 * US):
                await self._exchange(self.cmds.pop(0)[1])
            elif t >= sign and self.cmds and self.drops:    # the frame goes first, whenever it goes
                await Timer(max(20, min(200, start[1] - t if start else 200)), "ns")
            elif t >= sign and "cuts signs" in self.faults:
                self.base, self.period = t, self.t("sign")
                self.drive(DO, 0)
                while now() < t + 4 * US and not self.cmds:
                    await Timer(100, "ns")
                self.drive(DO, 1)
            elif t >= sign:
                await self._sign()
            else:
                await Timer(max(20, min(500, sign - t, *([start[1] - t] if start else []))), "ns")

    # ---- the partner's sign
    def _zero(self):
        self.high, self.mark, self.reported = 0, now(), False

    async def _listen(self):
        f, change, start, edges, whole = self.faults, self.side.line(DI).value_change, 0, 0, False
        lo, hi = 1500 if "counts short" in f else 3700 if "no 3.6" in f else 3000, \
            9000 if "counts long" in f else 4300 if "no 4.4" in f else 6000
        while True:
            await change
            if self.side.level(DI) == 0:
                start, edges, whole = now(), self.edges, self.frm == 1
            elif lo <= now() - start <= hi and not ("deaf when full" in f and len(self.pc._back) > 3):
                inside = whole and edges == self.edges
                if inside or "counts in FRM low" in f and not self.frm or "counts start in FRM low" in f and self.frm or \
                        "counts end in FRM low" in f and whole:
                    self._zero()
                    self.halted = False

    async def _watch(self):
        limit = self.t("miss") - US
        while True:
            await Timer(1, "us")
            if self.frm and not self.reported and self.high + now() - self.mark >= limit and not self.halted and \
                    not ("4C once" in self.faults and self.count):
                if "4C cuts in" in self.faults and len(self.giving) > 1:
                    self.giving.insert(1, 0x4C)
                    self.told += 1
                else:
                    self._tell(now(), [0x4C])
                self.in_step = self.in_step and "4C ends step" not in self.faults
                self.reported, limit, self.count = True, self.t("miss") - US, 1
                if "4C again" in self.faults:
                    self._zero()

    # ---- the computer (section 9)
    async def _byte(self):
        byte = await self.pc.take()
        if self.pace:
            await Timer(self.pace, "ns")
        if self.busy and "buffer of 100" in self.faults:     # what waits is written over the start of the running command
            self.extra += 1
            if 100 < len(self.data) + self.extra <= 100 + len(self.data):
                self.data[len(self.data) + self.extra - 101] = byte
        return byte

    def _bad(self):
        """A bad command has come (with a pace: up to five of them ago). It has its turn like a good one."""
        if "42 in exchange" in self.faults:
            self._tell(now(), [0x42])
        else:
            self.cmds.append((now() - 5 * self.pace, None, 0))

    async def _computer(self):
        f = self.faults
        while True:
            if self.patient and (self.busy or self.cmds):   # it takes bytes only when it has nothing else to do
                await Timer(1, "us")
                continue
            if await self._byte() != 0x53:
                self._bad()
                if "bad byte takes next" in f:
                    await self._byte()
                continue
            self.part = True
            n = await self._byte()
            if n > 127 and "n signed" in f:
                n = 0
            if n > 64 and "42 early" in f:
                self._tell(now(), [0x42])
            bad = n > (65 if "65 sent" in f else 63 if "64 refused" in f else 64)
            data = []
            while len(data) < n:
                if len(data) == n - 1 and "starts early" in f and not bad:
                    self.cmds.append((now(), data + [0], 0))
                if len(data) == 20 and bad and "stuck in a bad command" in f:
                    await Timer(1, "sec")
                data.append(await self._byte())
            self.part = False
            if bad and "42 early" not in f:
                self._bad()
            elif not bad and "starts early" not in f:
                self.cmds.append((now(), data, self.share()))

    def _tell(self, cause, *reports):
        """Reports of one cause. The latest node hands over the last byte 999 after the cause. The first four go at once, the
        computer takes the next four up to 60 later, and four more every 35."""
        late = 1300 * US if "late report" in self.faults else 2200 * US if "very late report" in self.faults else 0
        for data in reports:
            more = (len(data) - 1) // 4
            left = 999 - 35 * more - 25 * (more > 0)
            wait = self.share() if self.style not in ("middle", "swing") else 0
            self.queue.append([cause + round(wait * left) * US + late, data])
        for k in range(len(self.queue) - 2, -1, -1):        # what comes first must not make the next one late
            self.queue[k][0] = min(self.queue[k][0], self.queue[k + 1][0] - 35 * US * ((len(self.queue[k][1]) + 3) // 4))

    async def _reports(self):
        while True:
            if self.queue and now() >= self.queue[0][0]:
                data = self.queue[0][1]
                self.told += len(data)
                if "4C inside" in self.faults and data[0] == 0x52 and len(data) > 4:
                    self.told += 1
                    data = data[:4] + [0x4C] + data[4:]
                self.giving, self.size = list(data), len(data)
                if "loses reports" in self.faults:          # it does not wait long for a slow computer
                    given = cocotb.start_soon(self._give())
                    await First(given.complete, Timer(800, "us"))
                    given.cancel()
                    self.giving = []
                else:
                    await self._give()
                self.queue.pop(0)
            else:
                await Timer(500, "ns")

    async def _give(self):
        while self.giving:
            await self.pc.give(self.giving[:1])
            self.giving.pop(0)
