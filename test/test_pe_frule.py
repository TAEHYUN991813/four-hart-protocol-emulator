# 프레임 판정 장치(pe_frule)에 바이트 흐름과 선로 표본을 몰아 f_hit, f_drop, f_rearm, f_ln_ev 를 손으로 계산한 기대값과 규격 모델에 대조하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Frame rules (src/pe_frule.v, docs/pblock.md, Frame rules) on their own, through
test/tb_pe_frule.v.

Run from a private folder:
    make -f Makefile.frule -B [COCOTB_TEST_FILTER=<test>] [FR_SRC=<folder with pe_frule.v>]

The test plays the shift unit: one byte at a time with its position (rb_v, rb_d, rb_idx),
the frame start and end, and lane samples. Every output is read once per clock, after the
inputs of that clock are set (the value the unit would see at the next rising edge). The
directed tests compare with values worked out by hand; test_random_frames compares with
model() below, written from docs/pblock.md and not from the RTL.
"""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge

CLK_NS = 20
VAL, MSK, LINE, LPAT, LRUN = 0x00, 0x08, 0x10, 0x20, 0x21
INPUTS = ("x_we", "clear", "rb_v", "rf_start", "rf_end", "ln_v")


def cfgb(length, ones=0, drop=0, rearm=0, rep=0, neg=0):
    return (neg << 7) | (rep << 6) | (rearm << 5) | (drop << 4) | (ones << 3) | length


def lpatb(mask, value, drop=0, rearm=0, rep=0):
    return (rep << 6) | (rearm << 5) | (drop << 4) | (value << 2) | mask


class Fr:
    def __init__(self, dut):
        self.dut = dut
        self.log = []   # one dict per clock

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, CLK_NS, unit="ns").start())
        for n in INPUTS:
            getattr(d, n).value = 0
        d.rst_n.value = 0
        for _ in range(3):
            await RisingEdge(d.clk)
        d.rst_n.value = 1
        await RisingEdge(d.clk)

    async def step(self, **inp):
        """One clock: the given inputs for this clock, the others at 0 (strobes)."""
        d = self.dut
        for n in INPUTS:
            getattr(d, n).value = inp.get(n, 0)
        for n in ("x_addr", "x_wd", "rb_d", "rb_idx", "ln"):
            if n in inp:
                getattr(d, n).value = inp[n]
        await ReadOnly()
        o = {"drop": int(d.f_drop.value), "rearm": int(d.f_rearm.value),
             "ev": int(d.f_ln_ev.value), "hit": int(d.f_hit.value), "rd": int(d.x_rd.value)}
        o.update({k: inp.get(k, 0) for k in ("rb_v", "rf_start", "rf_end", "ln_v")})
        self.log.append(o)
        await RisingEdge(d.clk)
        return o

    async def w(self, addr, data):
        await self.step(x_we=1, x_addr=addr, x_wd=data)

    async def r(self, addr):
        return (await self.step(x_addr=addr))["rd"]

    async def slot(self, s, value, mask=0xFF):
        await self.w(VAL + s, value)
        await self.w(MSK + s, mask)

    async def line(self, r, pos, base, cfg):
        await self.w(LINE + 4 * r, pos)
        await self.w(LINE + 4 * r + 1, base)
        await self.w(LINE + 4 * r + 2, cfg)

    async def off(self):
        for r in range(4):
            await self.w(LINE + 4 * r + 2, 0)
        await self.w(LRUN, 0)

    async def frame(self, data, gap=2, last_in_end=False, first_in_start=False, idx0=0):
        """rf_start, then the bytes (gap idle clocks after each), then rf_end. Returns the
        f_drop value in each byte's clock, f_drop and f_rearm in the rf_end clock, f_hit
        after the end, and the f_rearm pulses seen before the end."""
        drops, early_rearm = [], 0
        n = len(data)
        if not first_in_start:
            o = await self.step(rf_start=1)
            early_rearm += o["rearm"]
        for k, b in enumerate(data):
            last = (k == n - 1) and last_in_end
            o = await self.step(rb_v=1, rb_d=b, rb_idx=idx0 + k,
                                rf_start=int(first_in_start and k == 0), rf_end=int(last))
            drops.append(o["drop"])
            if last:
                end = o
                break
            early_rearm += o["rearm"]
            for _ in range(gap):
                o = await self.step()
                early_rearm += o["rearm"]
        else:
            end = await self.step(rf_end=1)
        after = await self.step()
        return {"drops": drops, "end_drop": end["drop"], "end_rearm": end["rearm"],
                "hit": after["hit"], "early_rearm": early_rearm, "after_drop": after["drop"]}


def model(lines, slots, data):
    """docs/pblock.md, Frame rules. lines: (pos, base, cfg) per line; slots: (value, mask) per
    slot; data: the frame's bytes at positions 0, 1, ... Returns f_hit, the f_drop value at
    each byte, f_drop and f_rearm at rf_end."""
    hit, end_drop, end_rearm = 0, 0, 0
    drop_after = None  # byte index after which f_drop is high
    for r, (pos, base, cfg) in enumerate(lines):
        length = cfg & 7
        if length == 0:
            continue
        ones, drop, rearm, rep, neg = (cfg >> 3) & 1, (cfg >> 4) & 1, (cfg >> 5) & 1, \
            (cfg >> 6) & 1, (cfg >> 7) & 1
        done = pos + length <= len(data)
        m = False
        if done:
            got = [(data[pos + j], slots[(base + j) % 8]) for j in range(length)]
            eq = all(((b ^ v) & mk) == 0 for b, (v, mk) in got)
            al = all((b & mk) == mk for b, (v, mk) in got)
            m = eq or (ones and al)
        fire = (not m) if neg else m
        if fire:
            hit |= rep << r
            end_drop |= drop
            end_rearm |= rearm
            if drop and done:
                k = pos + length - 1
                drop_after = k if drop_after is None else min(drop_after, k)
    drops = [int(drop_after is not None and k > drop_after) for k in range(len(data))]
    return hit, drops, end_drop, end_rearm


async def setup(dut):
    fr = Fr(dut)
    await fr.start()
    return fr


def check(name, got, exp):
    assert got == exp, f"{name}: got {got}, expected {exp}"
    dut_log(f"FRULE {name}: {got} ok")


def dut_log(msg):
    cocotb.log.info(msg)


@cocotb.test()
async def test_reset_and_readback(dut):
    """Reset: every byte reads 0 and no rule acts. Written bytes read back with their unused
    bits 0; addresses without a register read 0."""
    fr = await setup(dut)
    for a in range(64):
        check(f"reset read {a:#04x}", await fr.r(a), 0)
    res = await fr.frame([0x00, 0xFF, 0x12])
    check("reset frame", (res["hit"], res["drops"], res["end_drop"], res["end_rearm"]),
          (0, [0, 0, 0], 0, 0))
    rng = random.Random(1)
    want = {}
    for a in range(64):
        v = rng.randrange(256)
        await fr.w(a, v)
        if a < 0x10:
            want[a] = v
        elif a < 0x20:
            want[a] = (v & 0x3F, v & 0x07, v, 0)[a & 3]
        elif a == LPAT:
            want[a] = v & 0x7F
        elif a == LRUN:
            want[a] = v
        else:
            want[a] = 0
    for a in range(64):
        check(f"read back {a:#04x}", await fr.r(a), want[a])


@cocotb.test()
async def test_each_line_match(dut):
    """Each line alone: 2 bytes at position 1 against two slots; the matching frame sets only
    its f_hit bit at rf_end, a frame with one compared bit different sets none."""
    fr = await setup(dut)
    await fr.slot(2, 0x3C)
    await fr.slot(3, 0xC3)
    for r in range(4):
        await fr.off()
        await fr.line(r, 1, 2, cfgb(2, rep=1))
        res = await fr.frame([0x00, 0x3C, 0xC3, 0x55])
        check(f"line {r} match", res["hit"], 1 << r)
        res = await fr.frame([0x00, 0x3C, 0xC2, 0x55])
        check(f"line {r} mismatch", res["hit"], 0)
        res = await fr.frame([0x3C, 0xC3, 0x00, 0x00])   # right bytes, wrong position
        check(f"line {r} other position", res["hit"], 0)


@cocotb.test()
async def test_mask(dut):
    """Mask 0xF0: the low nibble is not compared; a high-nibble difference is a mismatch."""
    fr = await setup(dut)
    await fr.slot(0, 0xA0, 0xF0)
    await fr.line(0, 0, 0, cfgb(1, rep=1))
    check("mask low nibble free", (await fr.frame([0xA7, 1]))["hit"], 1)
    check("mask high nibble", (await fr.frame([0xB0, 1]))["hit"], 0)
    await fr.slot(0, 0xA0, 0x00)
    check("mask 0 matches anything", (await fr.frame([0x5A]))["hit"], 1)


@cocotb.test()
async def test_ones_allowed(dut):
    """ones: n bytes all ones (under the mask) also match; without it they do not. A mix of
    value bytes and all-ones bytes matches neither form."""
    fr = await setup(dut)
    for s, v in enumerate([0x02, 0x11, 0x22, 0x33, 0x44, 0x55]):
        await fr.slot(s, v)
    await fr.line(0, 0, 0, cfgb(6, rep=1, ones=1))
    await fr.line(1, 0, 0, cfgb(6, rep=1, ones=0))
    val = [0x02, 0x11, 0x22, 0x33, 0x44, 0x55, 0x99]
    check("value", (await fr.frame(val))["hit"], 0b11)
    check("all ones", (await fr.frame([0xFF] * 6 + [0x01]))["hit"], 0b01)
    check("mix", (await fr.frame([0x02, 0xFF, 0x22, 0x33, 0x44, 0x55, 0]))["hit"], 0)
    check("five ones", (await fr.frame([0xFF] * 5 + [0xFE, 0]))["hit"], 0)
    await fr.w(MSK + 5, 0x0F)   # last byte: only its low nibble compared
    check("ones under mask", (await fr.frame([0xFF] * 5 + [0x0F, 0]))["hit"], 0b01)


@cocotb.test()
async def test_length_1_6_7(dut):
    """len 1 and 6 (and 7: the 3-bit field allows it); a frame one byte short of the
    window does not match."""
    fr = await setup(dut)
    vals = [0x10, 0x21, 0x32, 0x43, 0x54, 0x65, 0x76, 0x87]
    for s, v in enumerate(vals):
        await fr.slot(s, v)
    await fr.line(0, 4, 0, cfgb(1, rep=1))
    await fr.line(1, 0, 0, cfgb(6, rep=1))
    await fr.line(2, 0, 0, cfgb(7, rep=1))
    data = vals[:4] + [0x10] + [0] * 3
    check("len1 at 4", (await fr.frame(data))["hit"], 0b001)
    check("len6 and len7", (await fr.frame(vals))["hit"], 0b110)
    check("len6 one short", (await fr.frame(vals[:5]))["hit"], 0)
    check("len7 one short", (await fr.frame(vals[:6]))["hit"], 0b010)
    bad = list(vals)
    bad[5] ^= 0x80
    check("len6 last byte wrong", (await fr.frame(bad))["hit"], 0)


@cocotb.test()
async def test_position_past_frame(dut):
    """Window past the end of the frame: no match; with neg it fires (no match), also with
    drop and rearm in the rf_end clock."""
    fr = await setup(dut)
    await fr.slot(0, 0x00, 0x00)
    await fr.line(0, 40, 0, cfgb(1, rep=1))
    check("pos 40, 10 bytes", (await fr.frame(list(range(10))))["hit"], 0)
    await fr.line(0, 40, 0, cfgb(1, rep=1, neg=1, drop=1, rearm=1))
    res = await fr.frame(list(range(10)))
    check("pos 40 neg", (res["hit"], res["drops"], res["end_drop"], res["end_rearm"],
                         res["after_drop"]), (1, [0] * 10, 1, 1, 0))
    res = await fr.frame(list(range(41)))
    check("pos 40 neg, 41 bytes", (res["hit"], res["end_drop"], res["end_rearm"]), (0, 0, 0))


@cocotb.test()
async def test_two_lines(dut):
    """Two lines in one frame: both match (f_hit 0b1010); lines sharing slots (line 3 reads
    the pool from slot 1 at another position); one matches, the other not."""
    fr = await setup(dut)
    for s, v in enumerate([0x01, 0x02, 0x03, 0x04]):
        await fr.slot(s, v)
    await fr.line(1, 0, 0, cfgb(2, rep=1))     # bytes 0, 1 = 01 02
    await fr.line(3, 5, 1, cfgb(3, rep=1))     # bytes 5..7 = 02 03 04
    data = [0x01, 0x02, 0, 0, 0, 0x02, 0x03, 0x04]
    check("both", (await fr.frame(data))["hit"], 0b1010)
    data[6] = 0
    check("first only", (await fr.frame(data))["hit"], 0b0010)
    data[0] = 0
    data[6] = 0x03
    check("second only", (await fr.frame(data))["hit"], 0b1000)


@cocotb.test()
async def test_filter_drop(dut):
    """A first-n-bytes filter (n 6, ones, neg, drop, rearm): its own value and all ones pass;
    another value raises f_drop from the byte after the sixth to rf_end and gives f_rearm
    only in the rf_end clock; f_drop is low after rf_end. A short frame (4 bytes) fires at
    rf_end only."""
    fr = await setup(dut)
    me = [0x02, 0x00, 0x5E, 0x10, 0x20, 0x30]
    for s, v in enumerate(me):
        await fr.slot(s, v)
    await fr.line(0, 0, 0, cfgb(6, ones=1, neg=1, drop=1, rearm=1))
    body = [0x40 + k for k in range(6)]
    for name, head, d in (("own", me, 0), ("all ones", [0xFF] * 6, 0),
                          ("other", me[:5] + [0x31], 1)):
        res = await fr.frame(head + body)
        exp_drops = [0] * 6 + [d] * 6
        check(f"filter {name}", (res["hit"], res["drops"], res["end_drop"], res["end_rearm"],
                                 res["early_rearm"], res["after_drop"]),
              (0, exp_drops, d, d, 0, 0))
    res = await fr.frame(me[:4])
    check("filter short", (res["drops"], res["end_drop"], res["end_rearm"], res["after_drop"]),
          ([0] * 4, 1, 1, 0))


@cocotb.test()
async def test_rearm_on_match(dut):
    """First byte = a value (rearm, no report): f_rearm in the rf_end clock only, f_hit 0;
    another first byte: nothing."""
    fr = await setup(dut)
    await fr.slot(7, 0x96)
    await fr.line(2, 0, 7, cfgb(1, rearm=1))
    res = await fr.frame([0x96, 0x12, 0x34])
    check("rearm match", (res["hit"], res["end_rearm"], res["early_rearm"], res["drops"]),
          (0, 1, 0, [0, 0, 0]))
    res = await fr.frame([0x69, 0x12, 0x34])
    check("rearm other", (res["end_rearm"], res["early_rearm"]), (0, 0))


@cocotb.test()
async def test_generic_combinations(dut):
    """Combinations of no particular format: position 3, 2 bytes, second byte masked to
    bits 6..4; position 9, 3 bytes from slot 6 (slots 6, 7, 0: the pool wraps); position 63
    (the last one), 1 byte, in a long frame with positions above 63."""
    fr = await setup(dut)
    await fr.slot(4, 0x7E)
    await fr.slot(5, 0x50, 0x70)
    await fr.slot(6, 0xAB)
    await fr.slot(7, 0xCD)
    await fr.slot(0, 0xEF)
    await fr.slot(1, 0x31)
    await fr.line(0, 3, 4, cfgb(2, rep=1))
    await fr.line(1, 9, 6, cfgb(3, rep=1))
    await fr.line(2, 63, 1, cfgb(1, rep=1))
    data = [0] * 70
    data[3:5] = [0x7E, 0xDF]      # 0xDF & 0x70 = 0x50
    data[9:12] = [0xAB, 0xCD, 0xEF]
    data[63] = 0x31
    check("pos3 len2, pos9 wrap, pos63", (await fr.frame(data, gap=0))["hit"], 0b111)
    data[4] = 0xA0                # 0xA0 & 0x70 = 0x20
    data[11] = 0xEE
    check("pos3 masked bit, pos9 last", (await fr.frame(data, gap=0))["hit"], 0b100)
    # positions offset: the same bytes 64 positions later are not the window
    check("idx + 64", (await fr.frame(data, gap=0, idx0=64))["hit"], 0)


@cocotb.test()
async def test_frame_edges(dut):
    """A byte in the rf_end clock belongs to the ending frame; a byte in the rf_start clock
    to the new one; back-to-back bytes (no idle clock) work."""
    fr = await setup(dut)
    await fr.slot(0, 0x11)
    await fr.slot(1, 0x22)
    await fr.line(0, 1, 0, cfgb(2, rep=1))
    check("last byte with rf_end", (await fr.frame([0, 0x11, 0x22], last_in_end=True))["hit"], 1)
    check("first byte with rf_start",
          (await fr.frame([0, 0x11, 0x22, 0], first_in_start=True, gap=0))["hit"], 1)
    # rf_start without rf_end (a frame given up) restarts the lines: the wrong byte of the
    # first try does not spoil the second
    await fr.step(rf_start=1)
    await fr.step(rb_v=1, rb_d=0, rb_idx=0)
    await fr.step(rb_v=1, rb_d=0x99, rb_idx=1)
    await fr.step(rf_start=1)
    for k, b in enumerate([0, 0x11, 0x22]):
        await fr.step(rb_v=1, rb_d=b, rb_idx=k)
    await fr.step(rf_end=1)
    o = await fr.step()
    check("restart by rf_start", o["hit"], 1)


@cocotb.test()
async def test_hit_holds(dut):
    """f_hit is set at rf_end and holds until the next rf_end (not at rf_start, not at a
    settings write)."""
    fr = await setup(dut)
    await fr.slot(0, 0x42)
    await fr.line(0, 0, 0, cfgb(1, rep=1))
    check("hit", (await fr.frame([0x42]))["hit"], 1)
    o = await fr.step(rf_start=1)
    check("hit kept at rf_start", o["hit"], 1)
    await fr.w(LINE + 2, 0)
    o = await fr.step(rb_v=1, rb_d=0x42, rb_idx=0)
    check("hit kept at write", o["hit"], 1)
    await fr.step(rf_end=1)
    check("hit after off", (await fr.step())["hit"], 0)


async def lane_run(fr, levels, gap=1):
    """One ln_v sample per level, gap clocks without ln_v between; returns per sample
    (f_ln_ev, f_rearm) in the sample's clock, and checks both are 0 between samples."""
    out = []
    for lv in levels:
        o = await fr.step(ln_v=1, ln=lv)
        out.append((o["ev"], o["rearm"]))
        for _ in range(gap):
            o = await fr.step(ln=lv ^ 3)   # the level between samples does not count
            assert (o["ev"], o["rearm"]) == (0, 0)
    return out


@cocotb.test()
async def test_lane_rule(dut):
    """n = 5 on both lanes low: four samples give nothing, the fifth gives f_ln_ev (and
    f_rearm) in its clock, more samples none; after a break, five again. n = 1; mask on
    lane 0 only; report off keeps f_ln_ev 0 with rearm on."""
    fr = await setup(dut)
    await fr.w(LPAT, lpatb(3, 0, rearm=1, rep=1))
    await fr.w(LRUN, 5)
    res = await lane_run(fr, [0, 0, 0, 0])
    check("n-1 samples", res, [(0, 0)] * 4)
    res = await lane_run(fr, [0, 0, 0, 1, 0, 0, 0, 0, 0])
    check("n-th, more, break, again", res,
          [(1, 1), (0, 0), (0, 0), (0, 0), (0, 0), (0, 0), (0, 0), (0, 0), (1, 1)])
    await fr.w(LRUN, 1)
    check("n 1", await lane_run(fr, [2, 0, 0, 1, 0]),
          [(0, 0), (1, 1), (0, 0), (0, 0), (1, 1)])
    await fr.w(LPAT, lpatb(1, 1, rep=1))           # lane 0 high, lane 1 any
    await fr.w(LRUN, 3)
    check("mask lane 0", await lane_run(fr, [1, 3, 1, 1, 0, 3, 3, 3], gap=0),
          [(0, 0), (0, 0), (1, 0), (0, 0), (0, 0), (0, 0), (0, 0), (1, 0)])
    await fr.w(LPAT, lpatb(3, 2, rearm=1))
    await fr.w(LRUN, 2)
    check("report off", await lane_run(fr, [2, 2, 2]), [(0, 0), (0, 1), (0, 0)])
    # a write of LRUN restarts the count
    await lane_run(fr, [0])
    await lane_run(fr, [2])
    await fr.w(LRUN, 2)
    check("write restarts", await lane_run(fr, [2, 2]), [(0, 0), (0, 1)])
    await fr.w(LRUN, 255)
    res = await lane_run(fr, [2] * 256, gap=0)
    check("n 255", [k for k, x in enumerate(res) if x != (0, 0)], [254])


@cocotb.test()
async def test_lane_drop(dut):
    """Lane rule with drop inside a frame: f_drop from the clock after the event to rf_end."""
    fr = await setup(dut)
    await fr.w(LPAT, lpatb(3, 0, drop=1))
    await fr.w(LRUN, 2)
    await fr.step(rf_start=1)
    o1 = await fr.step(rb_v=1, rb_d=1, rb_idx=0, ln_v=1, ln=0)
    o2 = await fr.step(rb_v=1, rb_d=2, rb_idx=1, ln_v=1, ln=0)   # event
    o3 = await fr.step(rb_v=1, rb_d=3, rb_idx=2)
    o4 = await fr.step(rf_end=1)
    o5 = await fr.step()
    check("lane drop", [o["drop"] for o in (o1, o2, o3, o4, o5)], [0, 0, 1, 1, 0])
    check("lane drop no report", [o["ev"] for o in (o1, o2, o3)], [0, 0, 0])


@cocotb.test()
async def test_clear(dut):
    """clear: every rule off (len and LRUN read 0), f_hit 0, run state gone; the slot bytes
    are kept."""
    fr = await setup(dut)
    await fr.slot(0, 0x42)
    await fr.line(0, 0, 0, cfgb(1, rep=1, drop=1, neg=1, rearm=1))
    await fr.w(LPAT, lpatb(3, 0, rep=1, rearm=1))
    await fr.w(LRUN, 2)
    check("before clear", (await fr.frame([0x00, 0x00]))["hit"], 1)
    await fr.step(rf_start=1)
    await fr.step(rb_v=1, rb_d=0x00, rb_idx=0)       # f_drop rises after this byte
    o = await fr.step(ln_v=1, ln=0)
    check("drop before clear", o["drop"], 1)
    o = await fr.step(clear=1)
    o = await fr.step()
    check("after clear", (o["hit"], o["drop"]), (0, 0))
    check("cfg len after clear", await fr.r(LINE + 2), cfgb(0, rep=1, drop=1, neg=1, rearm=1))
    check("LRUN after clear", await fr.r(LRUN), 0)
    check("slot kept", await fr.r(VAL), 0x42)
    res = await fr.frame([0x00, 0x00])
    check("frame after clear", (res["hit"], res["drops"], res["end_drop"], res["end_rearm"],
                                res["early_rearm"]), (0, [0, 0], 0, 0, 0))
    check("lane after clear", await lane_run(fr, [0] * 4), [(0, 0)] * 4)


@cocotb.test()
async def test_random_frames(dut):
    """300 random frames with random settings of the four lines, against model()."""
    fr = await setup(dut)
    rng = random.Random(20261125)
    for t in range(300):
        if t % 10 == 0:
            slots = []
            for s in range(8):
                v, m = rng.randrange(256), rng.choice([0xFF, 0xFF, 0xF0, 0x0F, rng.randrange(256)])
                slots.append((v, m))
                await fr.slot(s, v, m)
            lines = []
            for r in range(4):
                pos, base = rng.randrange(8), rng.randrange(8)
                cfg = rng.randrange(256) if rng.random() < 0.8 else 0
                lines.append((pos, base, cfg))
                await fr.line(r, pos, base, cfg)
        n = rng.randrange(0, 16)
        data = []
        for k in range(n):
            pick = rng.random()
            if pick < 0.4:
                # a byte that satisfies some line's slot at this position
                cand = [slots[(b + k - p) % 8][0] for (p, b, c) in lines if p <= k < p + (c & 7)]
                data.append(rng.choice(cand) if cand else rng.randrange(256))
            elif pick < 0.6:
                data.append(0xFF)
            else:
                data.append(rng.randrange(256))
        exp_hit, exp_drops, exp_ed, exp_er = model(lines, slots, data)
        lie = n > 0 and rng.random() < 0.3
        if lie:
            exp_drops[-1] |= exp_ed   # in the rf_end clock f_drop also shows the end decision
        res = await fr.frame(data, gap=rng.randrange(3), last_in_end=lie)
        got = (res["hit"], res["drops"], res["end_drop"], res["end_rearm"], res["early_rearm"],
               res["after_drop"])
        assert got == (exp_hit, exp_drops, exp_ed, exp_er, 0, 0), \
            f"frame {t}: lines {lines} slots {slots} data {data}: got {got}"
    dut_log("FRULE random 300 frames ok")
