# DALI gear 확장판 두 개(dali_gear_addr.pe 주소 지정, dali_gear_scene.pe scene/fade)를 python-dali 설명으로 쓴 gear 모델, 두 gear 이진 탐색, fade 시간 표본으로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/dali_gear_addr.pe and firmware/dali_gear_scene.pe. Run from a private
run directory (docs/dali.md), COCOTB_TEST_MODULES=test_dali_ext. DALI_ADDR_FW and
DALI_SCENE_FW select other firmware files (controls).

IEC 62386 was not read. The model extends test_dali.GearModel with the command
descriptions of python-dali (sde1000) dali/gear/general.py, written from IEC 62386-102:
- INITIALISE (0xA5, sent twice): data 0 every gear, 0AAAAAA1 the gear with that short
  address, 0xFF gear without one; the addressing commands are processed only after it.
- RANDOMISE (0xA7, twice): a new 24-bit random address.
- COMPARE (0xA9): yes if the random address <= the search address and not withdrawn.
- WITHDRAW (0xAB): the gear whose random address equals the search address no longer
  answers COMPARE. SEARCHADDR H/M/L (0xB1, 0xB3, 0xB5).
- PROGRAM SHORT ADDRESS (0xB7): stored if random = search; 0xFF deletes it.
- VERIFY SHORT ADDRESS (0xB9): yes if it equals the own short address.
- QUERY SHORT ADDRESS (0xBB): the short address (0AAAAAA1 or 0xFF) if random = search.
- TERMINATE (0xA1): the addressing ends.
- GO TO SCENE (0x10 + n): the scene level with the fade time; MASK leaves the level.
  SET SCENE (0x40 + n, DTR0, twice), REMOVE FROM SCENE (0x50 + n, twice) = MASK,
  QUERY SCENE LEVEL (0xB0 + n).
- SET FADE TIME (0x2E, DTR0, twice): T = 0.5 s x sqrt(2^X), X = 1 to 15; QUERY FADE
  TIME/FADE RATE (0xA5) = X << 4 | rate; DAPC fades with it, DAPC MASK stops a fade, OFF
  and RECALL MAX/MIN act without fading; status bit 4 = fade running.
A yes is any backward frame activity: two gears answering COMPARE at once collide on
the line, and the master takes that as yes, as the addressing procedure needs.
Assumptions where the sources are silent are those of docs/dali.md (the fade runs
between MIN and the target, starting at MIN from off and ending at MIN then off for a
fade to 0; the fade rate is not kept, 7). Results are printed as 'DALIX ...' lines.
"""
import math
import os
import random
import sys

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test import CLK_PS, Bench  # noqa: E402
import test_dali as td  # noqa: E402

FWD = os.path.join(HERE, "..", "firmware")
ADDR_FW = os.environ.get("DALI_ADDR_FW", os.path.join(FWD, "dali_gear_addr.pe"))
SCENE_FW = os.environ.get("DALI_SCENE_FW", os.path.join(FWD, "dali_gear_scene.pe"))
td.MEM.update(INIT=12, FD=17, FTR=18, FTH=20, FTL=21, RH=25, RM=26, RL=27, SH=28, SM=29, SL=30)
SCN = 0xB0


def now():
    return get_sim_time("ps")


def enc(sa):
    return 0xFF if sa == 0xFF else (sa << 1) | 1


def fade_s(x):
    """SET FADE TIME: T = 0.5 s x sqrt(2^X)."""
    return 0.5 * math.sqrt(2 ** x)


class GearExt(td.GearModel):
    """test_dali.GearModel plus the addressing ('addr') or scenes and fade ('scene')."""

    TWICE = set(range(0x20, 0x82))

    def __init__(self, build, sa=0xFF):
        super().__init__(sa)
        self.build = build
        self.scenes = [0xFF] * 16
        self.x = 0
        self.init = 0
        self.rnd = 0xFFFFFF
        self.search = 0xFFFFFF
        self.fade = None          # (start level, end level, final level) of a fade

    def go(self, lv):
        """Arc power with the fade time (DAPC, GO TO SCENE)."""
        self.arc(lv)
        final = self.act
        if self.build != "scene" or self.x == 0:
            self.fade = None
            return
        start = self.prev_act or self.min
        end = final or self.min
        self.fade = (start, end, final) if start != end else None
        self.act = final          # the level once the fade is over

    def frame(self, a, o, gap_ms):
        self.prev_act = self.act
        pend, self.pend = self.pend, None
        if pend == (a, o) and gap_ms <= 82:
            self.config2(a, o)
            return None
        if 0xA0 <= a <= 0xDF:
            return self.special(a, o)
        if not self.addressed(a):
            return None
        if not a & 1:
            if o == 0xFF:
                self.fade = None   # MASK: stops a fade (the level stays where it is)
                return None
            self.go(o)
            return None
        if o in (0, 5, 6):
            self.arc({0: 0, 5: self.max, 6: self.min}[o])
            self.fade = None
            return None
        if self.build == "scene" and 0x10 <= o <= 0x1F:
            if self.scenes[o & 15] != 0xFF:
                self.go(self.scenes[o & 15])
            return None
        if o in self.TWICE:
            self.pend = (a, o)
            return None
        if o == 0x90:
            return self.status() | (0x10 if self.fade else 0)
        if self.build == "scene" and o == 0xA5:
            return self.x << 4 | 7
        if self.build == "scene" and 0xB0 <= o <= 0xBF:
            return self.scenes[o & 15]
        return td.GearModel.frame(self, a, o, 1e9) if o >= 0x91 else None

    def special(self, a, o):
        if a == 0xA3:
            self.dtr0 = o
            return None
        if self.build != "addr" or not a & 1:
            return None
        if a in (0xA5, 0xA7):
            self.pend = (a, o)
            return None
        if not self.init:
            return None
        if a == 0xA1:
            self.init = 0
        elif a in (0xB1, 0xB3, 0xB5):
            sh = {0xB1: 16, 0xB3: 8, 0xB5: 0}[a]
            self.search = self.search & ~(0xFF << sh) | o << sh
        elif a == 0xB9:
            return 0xFF if enc(self.sa) == o else None
        elif a == 0xA9:
            return 0xFF if self.init == 1 and self.rnd <= self.search else None
        elif self.rnd == self.search:
            if a == 0xAB:
                self.init = 3
            elif a == 0xB7:
                if o == 0xFF:
                    self.sa = 0xFF
                elif o & 0x81 == 1:
                    self.sa = o >> 1
            elif a == 0xBB:
                return enc(self.sa)
        return None

    def config2(self, a, o):
        if a == 0xA5:
            if o == 0 or o == enc(self.sa):
                self.init = 1
            return
        if a == 0xA7:
            if self.init:
                self.rnd = None    # new random address: read back from the chip
            return
        v = self.dtr0
        if o == 0x20:
            self.config(o)
            self.scenes, self.x, self.fade = [0xFF] * 16, 0, None
            self.rnd = self.search = 0xFFFFFF if self.build == "addr" else self.rnd
        elif o in (0x2A, 0x2B, 0x2D, 0x80) or 0x60 <= o <= 0x7F:
            self.config(o)
        elif self.build == "scene" and o == 0x2E:
            self.x = min(v, 15)
        elif self.build == "scene" and 0x40 <= o <= 0x5F:
            self.scenes[o & 15] = v if o < 0x50 else 0xFF

    def mem(self):
        m = super().mem()
        if self.build == "addr":
            m["INIT"] = self.init
            m.update(SH=self.search >> 16, SM=self.search >> 8 & 0xFF, SL=self.search & 0xFF)
        else:
            m["FTR"] = self.x << 4 | 7
        if self.fade:
            del m["ACT"]           # moving
        return m


class SimGear:
    """A second gear on the line, only for the addressing procedure: it keeps its own
    random address and short address and answers COMPARE (and its own VERIFY/QUERY SHORT
    ADDRESS) with a backward frame 0xFF driven from the test side."""

    def __init__(self, rnd, sa=0xFF):
        self.m = GearExt("addr", sa)
        self.m.rnd = rnd
        self.fixed_rnd = rnd

    def frame(self, a, o, gap_ms):
        r = self.m.frame(a, o, gap_ms)
        if self.m.rnd is None:
            self.m.rnd = self.fixed_rnd
        return r


async def drive_backward(b, te, value, delay_ps):
    await Timer(delay_ps, unit="ps")
    seq = [0, 1] + [x for i in range(7, -1, -1) for x in ((0, 1) if value >> i & 1 else (1, 0))]
    for lv in seq:
        b.drive(td.DP, 0 if lv == 0 else None)
        await Timer(te, unit="ps")
    b.drive(td.DP, None)


async def any_answer(m):
    """True if anything was sent on the line after the last forward frame (any gear)."""
    t_end = m.end
    await Timer(max(1, round(t_end + m.te * 44 - now())), unit="ps")
    return any(t > t_end for t, _ in m.ev)


class Bus:
    """Forward frames to the chip and to the models (chip model and simulated gears)."""

    def __init__(self, dut, b, scale, chip, others=()):
        self.dut, self.b, self.scale = dut, b, scale
        self.m = td.Master(b, scale)
        self.chip, self.others = chip, list(others)
        self.n = 0
        self.settle = []

    async def send(self, a, o, kind="exact", gap_te=22, check_mem=False):
        """kind: 'exact' decodes the chip's answer (no other gear may answer), 'any'
        checks only whether any gear answered."""
        m = self.m
        prev = m.end
        if prev is not None:
            await Timer(max(1, round(prev + gap_te * m.te - now())), unit="ps")
        start = await m.forward((a << 8) | o)
        gap_ms = (start - prev) / 1e9 * self.scale if prev is not None else 1e9
        want = self.chip.frame(a, o, gap_ms)
        others = [g.frame(a, o, gap_ms) for g in self.others]
        for g, r in zip(self.others, others):
            if r is not None:
                cocotb.start_soon(drive_backward(self.b, m.te, r, round(18 * m.te)))
        self.n += 1
        tag = f"frame {self.n} {a:02x} {o:02x}"
        if kind == "any":
            got = await any_answer(m)
            exp = want is not None or any(r is not None for r in others)
            assert got == exp, f"{tag}: answer seen {got}, models {want} {others}"
            return got
        assert all(r is None for r in others), f"{tag}: a simulated gear answers too"
        got = await m.backward()
        if want is None:
            assert got is None, f"{tag}: gear answered {got}, model expects no answer"
        else:
            assert got is not None, f"{tag}: no answer, model expects {want:02x}"
            value, off, widths = got
            assert value == want, f"{tag}: answer {value:02x}, model {want:02x}"
            two = 2 * round(td.TE_TICKS / self.scale)
            assert all(w in (two, 2 * two) for w in widths), f"{tag}: backward widths {widths} clocks"
            ms = off / 1e9 * self.scale
            self.settle.append(ms)
            assert 5.5 <= ms <= 22 * 416.67e-3, f"{tag}: settling {ms:.3f} ms"
        if check_mem:
            await self.check()
        return got and got[0]

    async def check(self, tag=""):
        if self.chip.rnd is None:     # learn the new random address from the chip
            r = await td.mem(self.b, "RH", 3)
            self.chip.rnd = r[0] << 16 | r[1] << 8 | r[2]
        for k, v in self.chip.mem().items():
            chip = await td.mem(self.b, k)
            assert chip == v, f"{tag} {k}: chip {chip:02x}, model {v:02x}"


async def twice(bus, a, o):
    await bus.send(a, o, kind="any")
    await bus.send(a, o, kind="any")


async def search_lowest(bus, cur):
    """Successive approximation of the lowest random address that answers COMPARE.
    cur: the search address bytes last sent [H, M, L] (updated)."""
    async def setsearch(v):
        for k, (cmd, sh) in enumerate(((0xB1, 16), (0xB3, 8), (0xB5, 0))):
            byte = v >> sh & 0xFF
            if cur[k] != byte:
                await bus.send(cmd, byte, kind="any")
                cur[k] = byte
    await setsearch(0xFFFFFF)
    if not await bus.send(0xA9, 0, kind="any"):
        return None
    lo, hi = 0, 0xFFFFFF
    while lo < hi:
        mid = (lo + hi) // 2
        await setsearch(mid)
        if await bus.send(0xA9, 0, kind="any"):
            hi = mid
        else:
            lo = mid + 1
    await setsearch(lo)
    return lo


async def boot(dut, fw, scale, presets=None):
    b = Bench(dut)
    await b.start()
    td.FW = fw
    words = await td.load(b, scale, presets=presets)
    return b, words


@cocotb.test(timeout_time=1200, timeout_unit="ms")
@no_late_at_end
async def test_dali_addressing(dut):
    """dali_gear_addr.pe, times / 40, with a simulated second gear on the line: the
    addressing commands are ignored before INITIALISE; INITIALISE (0xFF: gear without a
    short address) twice, RANDOMISE twice; the master's successive approximation with
    SEARCHADDR and COMPARE finds the lower random address, PROGRAM SHORT ADDRESS, VERIFY,
    QUERY SHORT ADDRESS, WITHDRAW; the second search finds the other gear; COMPARE then
    gets no answer; TERMINATE; INITIALISE with a short address that only the chip has;
    PROGRAM 0xFF deletes it."""
    scale = 40
    b, words = await boot(dut, ADDR_FW, scale)
    chip = GearExt("addr")
    rng = random.Random(1102)
    bus = Bus(dut, b, scale, chip)
    await Timer(td.te_ps(scale) * 30, unit="ps")
    await bus.send(0xA9, 0, check_mem=True)          # COMPARE before INITIALISE: ignored
    await bus.send(0xB1, 0x12, check_mem=True)       # SEARCHADDR before INITIALISE: ignored
    await bus.send(0xA5, 0xFF)
    await bus.send(0xA5, 0xFF, gap_te=22 * 30)        # too late: not executed
    await bus.check("late INITIALISE")
    await bus.send(0xA5, 0xFF)
    await bus.send(0xA5, 0xFF, check_mem=True)       # initialisation state
    await bus.send(0xA7, 0)
    await bus.send(0xA7, 0, check_mem=True)          # RANDOMISE: new random address
    r1 = chip.rnd
    assert r1 != 0xFFFFFF, "RANDOMISE left the reset value"
    await bus.send(0xA7, 0)
    await bus.send(0xA7, 0, check_mem=True)
    r2 = chip.rnd
    assert r2 != r1, f"two RANDOMISE gave the same address {r1:06x}"
    # the simulated gear: one random address below the chip's, so it is found first
    sim = SimGear(rng.randrange(0, chip.rnd))
    sim.m.init = 1
    bus.others.append(sim)
    cur = [0xFF, 0xFF, 0xFF]
    found = []
    for sa in (7, 21):
        lo = await search_lowest(bus, cur)
        found.append(lo)
        await bus.send(0xB7, enc(sa), kind="any")    # PROGRAM SHORT ADDRESS
        await bus.send(0xB9, enc(sa), kind="any")    # VERIFY: the programmed gear says yes
        await bus.send(0xBB, 0, kind="any")          # QUERY SHORT ADDRESS
        await bus.send(0xAB, 0, kind="any")          # WITHDRAW
    assert found == sorted([sim.m.rnd, chip.rnd]), (found, sim.m.rnd, chip.rnd)
    assert await search_lowest(bus, cur) is None, "a withdrawn gear still answers COMPARE"
    await bus.check("after the search")
    assert chip.sa == 21 and sim.m.sa == 7
    bus.others.clear()
    await bus.send(0xB9, enc(21))                    # VERIFY on its own: yes
    await bus.send(0xB9, enc(20))                    # another address: no
    await bus.send(0xBB, 0)                          # random != search: no answer
    await bus.send(0xA1, 0, check_mem=True)          # TERMINATE
    await bus.send(0xB9, enc(21))                    # no longer in the initialisation state
    await bus.send(0xA5, enc(5))
    await bus.send(0xA5, enc(5), check_mem=True)     # INITIALISE for short address 5: not this one
    await bus.send(0xA5, enc(21))
    await bus.send(0xA5, enc(21), check_mem=True)    # for 21: this one
    for cmd, byte in ((0xB1, chip.rnd >> 16), (0xB3, chip.rnd >> 8 & 0xFF), (0xB5, chip.rnd & 0xFF)):
        await bus.send(cmd, byte)
    await bus.send(0xBB, 0)                          # QUERY SHORT ADDRESS: 21
    await bus.send(0xB7, 0xFF, check_mem=True)       # PROGRAM 0xFF: no short address
    await bus.send(0xFD, 0x91)                       # unaddressed again
    await bus.send(0xA1, 0, check_mem=True)
    assert ((await b.status())[3] >> 3) & 1 == 0, "late flag"
    dut._log.info(f"DALIX addressing: {bus.n} frames, {words} words, random addresses chip "
                  f"{r1:06x} then {chip.rnd:06x}, simulated gear {sim.m.rnd:06x}; found {found[0]:06x} "
                  f"(short address 7) then {found[1]:06x} (21); settling {min(bus.settle):.4f} to "
                  f"{max(bus.settle):.4f} ms (x {scale})")


async def sample_act(b, dur_ps, step_ps):
    """(time ps, ACTUAL LEVEL) whenever it changes, read with DATA_R every step_ps."""
    out, last, t_end = [], None, now() + dur_ps
    while now() < t_end:
        v = await td.mem(b, "ACT")
        if v != last:
            out.append((now(), v))
            last = v
        await Timer(step_ps, unit="ps")
    return out


def fade_check(samples, t0, pre, start, end, final, x, scale, tag):
    """The level must move one step at a time from start to end and be `final` at the
    end; step j comes at j / D of the fade time T after the forward frame ended, later
    by the 3 Te frame timeout (1.25 ms), the first 1 ms tick and the phase of the 2 ms
    grid (2 ms), a step falling on the next grid point (2 ms), the 10 us sampling (0.2 ms
    scaled back) and the firmware's T kept to 2 ms units (0.2 % of T); earlier by at
    most 1 ms. t0: end of the forward frame; pre: the level before it."""
    if samples[0][1] == pre and pre != start:
        samples = samples[1:]
    d = abs(end - start)
    t_ms = fade_s(x) * 1000
    lv = [v for _, v in samples]
    assert lv[-1] == final, f"{tag}: ended at {lv[-1]}, not {final}"
    path = lv[:-1] if final != end else lv
    sgn = 1 if end > start else -1
    assert path[0] in (start, start + sgn), f"{tag}: started at {path[0]}, not {start}"
    assert all(b - a == sgn for a, b in zip(path, path[1:])), f"{tag}: not one step at a time {path[:12]}"
    early, late = 0, 0
    for t, v in samples[1:]:
        j = abs(v - start) if v != final or final == end else d
        off = (t - (t0 + j / d * t_ms * 1e9 / scale)) / 1e9 * scale
        early, late = min(early, off), max(late, off)
    bound = 1.25 + 2 + 2 + 0.2 + 0.002 * t_ms
    assert -1.0 <= early and late <= bound, (f"{tag}: steps {early:.2f} to {late:.2f} ms from the "
                                             f"linear schedule (T {t_ms:.1f} ms, bound {bound:.2f})")
    total = (samples[-1][0] - t0) / 1e9 * scale
    return total, early, late


@cocotb.test(timeout_time=1500, timeout_unit="ms")
@no_late_at_end
async def test_dali_scene_fade(dut):
    """dali_gear_scene.pe, times / 20: SET SCENE and QUERY SCENE LEVEL, GO TO SCENE at
    once (fade time 0), a scene over MAX (clamped, limit error), REMOVE FROM SCENE and a
    MASK scene (no change); SET FADE TIME 2 and 3 (clamped 15 for 20), QUERY FADE TIME;
    fades measured from the data memory every 10 us (DAPC up and down, GO TO SCENE, a fade
    to off through MIN, a fade from off from MIN), status bit 4 while fading, DAPC MASK
    and OFF in the middle of a fade, RESET."""
    scale = 20
    b, words = await boot(dut, SCENE_FW, scale)
    chip = GearExt("scene")
    bus = Bus(dut, b, scale, chip)
    await Timer(td.te_ps(scale) * 30, unit="ps")
    BC, BD = 0xFF, 0xFE                              # broadcast command, broadcast DAPC
    for n, lv in ((0, 100), (1, 200), (15, 30)):
        await bus.send(0xA3, lv)
        await bus.send(BC, 0x40 | n)
        await bus.send(BC, 0x40 | n, check_mem=True)
        await bus.send(BC, 0xB0 | n)
    await bus.send(BC, 0xB5)                          # a scene never set: MASK
    await bus.send(0xA3, 180)
    await bus.send(BC, 0x2A)
    await bus.send(BC, 0x2A, check_mem=True)          # MAX 180
    await bus.send(BC, 0x10, check_mem=True)          # GO TO SCENE 0: 100 at once
    await bus.send(BC, 0x11, check_mem=True)          # scene 1 = 200 > MAX: 180, limit error
    await bus.send(BC, 0x94)
    await bus.send(BC, 0x51)
    await bus.send(BC, 0x51, check_mem=True)          # REMOVE FROM SCENE 1
    await bus.send(BC, 0xB1)
    await bus.send(BC, 0x10, check_mem=True)          # back to 100, below MAX
    await bus.send(BC, 0x11, check_mem=True)          # scene 1 is MASK: no change (not MAX)
    for x, want in ((20, 15), (3, 3)):
        await bus.send(0xA3, x)
        await bus.send(BC, 0x2E)
        await bus.send(BC, 0x2E, check_mem=True)
        await bus.send(BC, 0xA5)                      # QUERY FADE TIME/FADE RATE
    th, tl = await td.mem(b, "FTH", 2)
    t2 = th << 8 | tl
    assert abs(t2 * 2 - fade_s(3) * 1000) < 3, f"T for X = 3: {t2} x 2 ms, spec {fade_s(3) * 1000:.1f} ms"
    results = []

    async def fade_to(a, o, tag, cut=None):
        """Forward frame (a, o) that starts a fade; sample the level until it is over."""
        pre = chip.act
        await bus.m.forward((a << 8) | o)
        chip.frame(a, o, 1e9)
        f = chip.fade
        assert f is not None, f"{tag}: model sees no fade"
        t0 = bus.m.end
        dur = fade_s(chip.x) * 1e12 / scale
        if cut:
            samples = await sample_act(b, round(dur * cut), round(10e6))
            return samples, f
        samples = await sample_act(b, round(dur + 6e9 / scale), round(10e6))
        total, early, late = fade_check(samples, t0, pre, f[0], f[1], f[2], chip.x, scale, tag)
        results.append((tag, total, early, late, len(samples)))
        chip.fade = None
        bus.m.end = now()
        await bus.check(tag)
        return samples, f

    await fade_to(BD, 40, "DAPC 180 -> 40, X 3")
    await bus.send(0xA3, 2)
    await bus.send(BC, 0x2E)
    await bus.send(BC, 0x2E)                          # X 2: 1 s
    await fade_to(BD, 160, "DAPC 40 -> 160, X 2")
    await fade_to(BC, 0x10, "GO TO SCENE 0 (100), X 2")
    await bus.send(0xA3, 50)
    await bus.send(BC, 0x2B)
    await bus.send(BC, 0x2B, check_mem=True)          # MIN 50
    await fade_to(BD, 0, "DAPC 0: to MIN, then off, X 2")
    await fade_to(BD, 120, "from off: MIN, then up to 120, X 2")
    # status during a fade, then MASK stops it
    samples, f = await fade_to(BD, 170, "cut by MASK", cut=0.4)
    chip.fade = None
    bus.m.end = now()
    await bus.m.forward((BC << 8) | 0x90)
    got = await bus.m.backward()
    assert got and got[0] & 0x10, f"status during a fade {got}"
    await bus.m.forward((BD << 8) | 0xFF)            # DAPC MASK: stop
    await Timer(td.te_ps(scale) * 44, unit="ps")
    a1 = await td.mem(b, "ACT")
    await Timer(round(fade_s(2) * 1e12 / scale / 4), unit="ps")
    a2 = await td.mem(b, "ACT")
    assert a1 == a2 and 120 < a1 < 170, f"MASK did not stop the fade: {a1} then {a2}"
    assert await td.mem(b, "FD") == 0
    chip.act, chip.fade = a1, None
    bus.m.end = now()
    await bus.send(BC, 0x90)
    samples, f = await fade_to(BD, 60, "cut by OFF", cut=0.3)
    chip.fade = None
    bus.m.end = now()
    await bus.send(BC, 0x00, check_mem=True)          # OFF: at once
    await Timer(round(fade_s(2) * 1e12 / scale / 2), unit="ps")
    assert await td.mem(b, "ACT") == 0
    await bus.send(BC, 0x20)
    await bus.send(BC, 0x20, check_mem=True)          # RESET: scenes MASK, fade time 0
    await bus.send(BC, 0xB0)
    await bus.send(BC, 0xA5)
    assert await td.mem(b, "STAT") == 0
    assert ((await b.status())[3] >> 3) & 1 == 0, "late flag"
    for tag, total, early, late, n in results:
        dut._log.info(f"DALIX fade {tag}: over {total:.1f} ms after the frame, {n} levels seen, "
                      f"steps {early:+.2f} to {late:+.2f} ms from j/D x T")
    dut._log.info(f"DALIX scenes and fade: {bus.n} frames like the model, {words} words")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_dali_commission_then_scene(dut):
    """The split: dali_gear_addr.pe gives the chip a short address by the addressing
    procedure (the only gear), then dali_gear_scene.pe is loaded over it with a soft
    reset; the short address, the levels and the groups stay, scenes and fades work."""
    scale = 20
    b, w1 = await boot(dut, ADDR_FW, scale)
    chip = GearExt("addr")
    bus = Bus(dut, b, scale, chip)
    await Timer(td.te_ps(scale) * 30, unit="ps")
    await bus.send(0xA5, 0)
    await bus.send(0xA5, 0)                           # INITIALISE every gear
    await bus.send(0xA7, 0)
    await bus.send(0xA7, 0, check_mem=True)
    rnd = chip.rnd
    for cmd, byte in ((0xB1, rnd >> 16), (0xB3, rnd >> 8 & 0xFF), (0xB5, rnd & 0xFF)):
        await bus.send(cmd, byte)
    await bus.send(0xA9, 0)                           # COMPARE: yes
    await bus.send(0xB7, enc(33))
    await bus.send(0xA1, 0)
    await bus.send(0x43, 0x62)
    await bus.send(0x43, 0x62, check_mem=True)        # short address 33, group 2
    td.FW = SCENE_FW
    w2 = await td.load(b, scale)                      # the data memory stays
    model = GearExt("scene", sa=33)
    model.g = chip.g
    bus2 = Bus(dut, b, scale, model)
    await Timer(td.te_ps(scale) * 30, unit="ps")
    assert await td.mem(b, "SA") == 33
    await bus2.send(0xA3, 77)
    await bus2.send(0x43, 0x47)
    await bus2.send(0x43, 0x47)                       # SET SCENE 7 = 77
    await bus2.send(0x80 | 2 << 1 | 1, 0x17, check_mem=True)  # GO TO SCENE 7 by group 2
    await bus2.send(0x43, 0xA0)
    dut._log.info(f"DALIX commission then scene: addressing build {w1} words gave short address 33, "
                  f"scene build {w2} words kept it")
