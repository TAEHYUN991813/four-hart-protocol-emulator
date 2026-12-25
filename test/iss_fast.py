# 참조 모델(tools/peiss)로 펌웨어 하나를 긴 시간 돌리는 실행기: 두 hart 가 모두 기다리는 구간은 timer 를 계산으로 건너뛴다
# SPDX-License-Identifier: Apache-2.0
"""One core of the chip on the reference model (docs/iss.md), for lines too slow for the RTL
simulator: a 256-byte Modbus frame at 9600 bit/s lasts 293 ms, 15 million clocks.

FastCore steps peiss.machine.Machine clock by clock as long as a hart does something. When
every running hart is stalled in twait, waitp, waitp2, rxb or txb and the pins have been
still for the two synchronizer stages, nothing can change before the next of: the end of a
hart's timer, a change of a driven pin, a host FIFO byte. The clocks up to two ticks before
it are skipped, and each hart's count and prescaler are set to what counting would give.
skip=False steps every clock; the tests compare both, and both with the RTL.

Times are in clocks (20 ns) from the start of the program. The bytes of the shared SRAM the
chip does not clear after reset (all but 0x000-0x07F and 0x200-0x27F) start random.
"""
import heapq
import os
import random
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from peiss.machine import Machine  # noqa: E402

WAITS = ("twait", "waitp", "waitp2", "rxb", "txb")
HOST_GAP = 80  # clocks per host FIFO byte: SCK at a tenth of the clock


class FastCore:
    def __init__(self, words, run=1, start1=0, data=None, drive=None, skip=True, seed=1):
        """data: {ld/st address: byte}; drive: {pin: level} the pins the test drives."""
        rng = random.Random(seed)
        shm = [rng.randrange(256) for _ in range(1024)]
        shm[0x000:0x080] = [0] * 128
        shm[0x200:0x280] = [0] * 128
        for a, v in (data or {}).items():
            shm[Machine.shm_byte(a)] = v
        self.m = Machine(words, start1=start1, shm=shm, su=False)
        self.m.step(soft_rst=True, run=0)
        self.t0 = self.m.clock
        self.run_bits, self.skip = run, skip
        self.ext_oe = self.ext_out = 0
        for p, v in (drive or {}).items():
            self.ext_oe |= 1 << p
            self.ext_out |= v << p
        self.events = []              # heap of (clock, order, pin, level)
        self.order = 0
        self.host_out = deque()       # bytes for the input FIFO
        self.next_push = self.next_pop = 0
        self.reading = True           # the host takes output FIFO bytes
        self.got = []                 # (clock, byte)
        self.bus = self.m.bus(self.ext_out, self.ext_oe)
        self.edges = [[] for _ in range(8)]  # per pin: (clock, level)
        self.stalled = [False, False]
        self.quiet = 0                # edges since the pins or a FIFO last changed
        self.steps = 0
        self.shins = []               # clock of every shin: when the line was sampled
        self.log = []                 # every drive() so far, to replay it on the RTL

    def now(self):
        return self.m.clock - self.t0

    def drive(self, clock, pin, level):
        self.order += 1
        self.log.append((clock, pin, level))
        heapq.heappush(self.events, (clock, self.order, pin, level))

    def late(self):
        return tuple(h.late for h in self.m.harts)

    def mem(self, addr, n=1):
        """What DATA_R (0x00-0x1F, 0xA0-0xFF) or CAP_R (0x20-0x9F) would give."""
        return [self.m.shm[Machine.shm_byte(addr + k)] for k in range(n)]

    def _next_event(self, end):
        t = end
        if self.events:
            t = min(t, self.events[0][0])
        if self.host_out and len(self.m.in_fifo) < 4:
            t = min(t, self.next_push)
        if self.reading and self.m.out_fifo:
            t = min(t, self.next_pop)
        return t

    def _skip(self, end):
        m = self.m
        if self.quiet < 3 or m.late is not None:  # both harts have run since the last change
            return
        ticks = (self._next_event(end) - self.now()) // 2 - 2
        live = [h for h in m.harts if self.run_bits >> h.id & 1 and not h.halted]
        for h in live:
            if not self.stalled[h.id] or h.frz or h.hp is not None:
                return
            if self.stalled[h.id] == "timed":
                ticks = min(ticks, (h.tmr << h.psc) - h.pre - 2)
        if ticks <= 0:
            return
        for h in live:
            left = (h.tmr << h.psc) - h.pre - ticks
            h.pre = (h.pre + ticks) & ((1 << h.psc) - 1)
            h.tmr = max(0, -(-left >> h.psc))
        m.clock += 2 * ticks

    def run_to(self, end):
        """Run until clock `end`."""
        m = self.m
        while self.now() < end:
            t = self.now()
            while self.events and self.events[0][0] <= t:
                _, _, pin, lv = heapq.heappop(self.events)
                self.ext_out = (self.ext_out & ~(1 << pin)) | (lv << pin)
            kw = {}  # the host's FIFO byte of this edge
            if self.host_out and t >= self.next_push and len(m.in_fifo) < 4:
                kw["host_push"] = self.host_out.popleft()
                self.next_push = t + HOST_GAP
            if self.reading and m.out_fifo and t >= self.next_pop:
                kw["host_pop"] = True
                self.next_pop = t + HOST_GAP
            slot = m.slot
            b = m.step(run=self.run_bits, ext_out=self.ext_out, ext_oe=self.ext_oe, **kw)
            self.steps += 1
            if b is not None:
                self.got.append((t, b))
            ex = m.last_exec
            if ex is not None:
                timed = ex[1] == "twait" or ".to" in ex[1]
                self.stalled[slot] = ex[2] in WAITS and ("timed" if timed else "free")
                if ex[1].startswith("shin"):
                    self.shins.append(t)
            bus = m.bus(self.ext_out, self.ext_oe)
            if bus != self.bus:
                for p in range(8):
                    if (bus ^ self.bus) >> p & 1:
                        self.edges[p].append((t + 1, bus >> p & 1))
                self.bus = bus
            if kw or m.pins_s != bus or m.pins_m != bus:
                self.quiet = 0
            else:
                self.quiet += 1
                if self.skip:
                    self._skip(end)
