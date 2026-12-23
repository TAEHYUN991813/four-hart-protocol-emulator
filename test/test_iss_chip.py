# 코어 두 개(hart 4개)의 RTL 과 참조 모델(peiss.Chip)을 무작위 프로그램 두 벌과 자극으로 클록마다 비교하는 차등 시험(lockstep)
# SPDX-License-Identifier: Apache-2.0
"""Differential test of the two-core chip (branch int5, part A): the RTL against
tools/peiss.Chip, clock by clock, as test_iss_diff.py does for one core.

Each seed gives two random programs (tools/peiss/gen.py with peer=True: rxp.nb and txp.nb
between the cores, the same pin roles for both), one per core, and random stimulus: the
test toggles the pins it drives and ui[7:3], and a host task feeds both input FIFOs and
reads both output FIFOs over the real host SPI link (FIFO_W/R 0x20/0x21 for core 0,
0x22/0x23 for core 1). At every rising edge the model takes the same inputs (the four
run bits, soft reset, the host FIFO events and which core they are for, the pins) and is
compared with the RTL: the state of all four harts (registers, r0-r7, their own pin
registers), the pads (the wired AND of four harts), general outputs and launcher
reference (core 0 wins a write in the same clock), the counts of the four host FIFOs and
the two peer FIFOs, the synchronizers and the pin bus. Both shared SRAMs are compared
after every store and at the end, the steal flag must stay 0, and the bytes the host
read must be the model's. The programs also have short loops of gpo and pelsel writes
(gen.py b_race), so that both cores write them in the same clock; with the default seeds
the test fails unless that happens for both registers. The same for the delay line
registers (gen.py b_dly; branch int5 part D1): they are compared in every clock, and both
cores must write one of them in the same clock. The programs leave the lines bypassed
(enable bit 0), since the model has no delay. The model has no launcher either: what pelper
reads (v4) is the RTL's period estimate before each edge, so this checks the read, not the
estimate (test_pel_model does). Each seed starts with a random estimate by backdoor, which
stays until the second reference edge: the random pins never make a period of 256 clocks.
With the default seeds each of the three bytes must be read with a value other than 0.

With the shift units (test_iss_chip_random_su) both programs also use pbread/pbwrite (gen.py su=True);
each core's owner hart (SU_OWN bit 0 for core 0, bit 1 for core 1) reaches its core's unit
(core 1's is ADV 0), the other hart's forms do nothing, and both units' flip-flops are compared
in every clock.

Environment: ISS_SEEDS (default 0-29), ISS_SU_SEEDS (default 0-14), ISS_OUT as in
test_iss_diff.py.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge
from late_check import late_on_purpose

from test import Bench
from test_iss_diff import OUT, S_FIFO_W, Mismatch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peiss import Chip, STATE_FIELDS, SU_FIELDS, TG_FIELDS  # noqa: E402
from peiss.gen import generate  # noqa: E402

GL = os.environ.get("GATES") == "yes"
MAX_CLOCKS = 400_000
NAMES = ("pin_out", "pin_oe", "gpo", "pel_ref_pin", "pel_ref_pol", "in_count", "out_count",
         "in_count1", "out_count1", "p01_count", "p10_count", "pins_s", "gpi_s", "bus", "dly_en",
         "dly_tap")


def _seeds(var="ISS_SEEDS", default="0-29"):
    spec = os.environ.get(var, default)
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += range(int(a), int(b) + 1)
        elif part:
            out.append(int(part))
    return out


def _int(v):
    try:
        return int(v)
    except ValueError:  # never written SRAM word: 0 on both sides
        return int(str(v).lower().replace("x", "0").replace("z", "0"), 2)


class ChipProbe:
    def __init__(self, dut):
        u = dut.user_project
        self.dut, self.u = dut, u
        self.cores = [u.u_core, u.u_core1]
        self.slots = [c.slot for c in self.cores]
        self.harts = []
        for c in self.cores:
            for i, hr in enumerate((c.u_hart0, c.u_hart1)):
                self.harts.append([getattr(hr, n) for n in ("pc", "lr", "z", "c", "halted", "late",
                                                            "tmr", "per", "frozen", "crc", "poly",
                                                            "psc", "pre")]
                                  + [getattr(c, f"out{i}_q"), getattr(c, f"oe{i}_q")])
        self.rf = [c.u_rf.flat for c in self.cores]
        # The tick generators of the four harts (int6), compared in every clock.
        self.tg = [[getattr(t, n) for n in TG_FIELDS] for c in self.cores for t in (c.g_tg.u_tg0, c.g_tg.u_tg1)]
        # The shift units of core 0 and core 1 and their owner harts (SU_OWN bits 0 and 1).
        self.su = [getattr(u.u_pblock, n) for n in SU_FIELDS]
        self.su1 = [getattr(u.u_pblock1, n) for n in SU_FIELDS]
        self.su_owner = u.u_host.su_owner
        self.others = [dut.uio_out, dut.uio_oe, u.u_core.gpo, u.u_core.pel_ref_pin,
                       u.u_core.pel_ref_pol, u.in_count, u.out_count, u.in_count1, u.out_count1,
                       u.p01_count, u.p10_count, u.pins_s, u.gpi_s, dut.bus, u.u_dly.en_q,
                       u.u_dly.tap_q]
        self.shm = [u.u_shm.u_sram.u_sram.i_SRAM_1P_behavioral_bm_bist.memory,
                    u.u_shm1.u_sram.u_sram.i_SRAM_1P_behavioral_bm_bist.memory]
        self.steal = u.steal_s
        h = u.u_host
        self.run, self.soft_rst, self.hcore = h.run, h.soft_rst, h.hcore
        self.byte_valid, self.hstate, self.rx_byte = h.byte_valid, h.state, h.rx_byte
        self.pel_per = u.u_pel.per
        self.pops = [u.out_pop, u.out_pop1]
        self.out_rdata = [u.out_rdata, u.out_rdata1]
        self.ext_out, self.ext_oe, self.ui = dut.ext_out, dut.ext_oe, dut.ui_in

    def hart_state(self, k):
        rf = int(self.rf[k // 2].value)
        v = [int(s.value) for s in self.harts[k]]
        regs = tuple((rf >> (8 * (8 * (k % 2) + j))) & 0xFF for j in range(8))
        return tuple(v) + (regs,)

    def shm_all(self, c):
        out = []
        for k in range(512):
            w = _int(self.shm[c][k].value)
            out += [w >> 8, w & 0xFF]
        return out

    def byte(self, c, b):
        w = _int(self.shm[c][b >> 1].value)
        return (w & 0xFF) if b & 1 else (w >> 8)

    def inputs(self):
        push = core = None
        if int(self.byte_valid.value) and int(self.hstate.value) == S_FIFO_W:
            push, core = int(self.rx_byte.value), int(self.hcore.value)
        pop0, pop1 = int(self.pops[0].value), int(self.pops[1].value)
        if pop1:
            core = 1
        elif pop0:
            core = 0
        rdata = int(self.out_rdata[core or 0].value)
        return {"run": int(self.run.value), "soft_rst": bool(int(self.soft_rst.value)),
                "ext_out": int(self.ext_out.value), "ext_oe": int(self.ext_oe.value),
                "gpi": int(self.ui.value) >> 3, "host_push": push,
                "host_pop": bool(pop0 or pop1), "host_core": core or 0}, rdata


class ChipLockstep:
    def __init__(self, bench, probe, seed, texts, ext_rng, stim):
        self.b, self.p, self.seed, self.texts = bench, probe, seed, texts
        self.ext_rng, self.stim = ext_rng, stim
        self.stop = False
        self.edges = 0
        # clocks where both cores wrote gpo / pelsel / one delay line register, different values
        self.races = [0, 0, 0]
        self.per_reads = [0, 0, 0]   # pelper frac, int, hi that read a value other than 0
        self.pel_per = 0             # the RTL's period estimate before the next edge
        self.c = None
        self.su_cmp = False

    def inject(self, words, starts):
        p = self.p
        c = Chip(words[0], words[1], starts[0], starts[1], shm0=p.shm_all(0), shm1=p.shm_all(1),
                 trace=48)
        for k, h in enumerate(c.harts):
            (h.pc, h.lr, z, cc, hl, late, h.tmr, h.per, frz, h.crc, h.poly, h.psc, h.pre, h.out,
             h.oe, regs) = p.hart_state(k)
            h.z, h.c, h.halted, h.late, h.frz = bool(z), bool(cc), bool(hl), bool(late), bool(frz)
            h.r = list(regs)
            c.cores[k // 2].set_tg_state(k % 2, [int(x.value) for x in p.tg[k]])
        own = int(p.su_owner.value)
        c.cores[0].set_su_state([int(x.value) for x in p.su], own & 1)
        c.cores[1].set_su_state([int(x.value) for x in p.su1], own >> 1 & 1)
        u = p.u
        for k, m in enumerate(c.cores):
            m.slot = int(p.slots[k].value)
            m.pins_m, m.gpi_m = int(u.pins_m.value), int(u.gpi_m.value)
            m.su_pin_s, m.su_pin_m = int(u.su_pin_s.value), int(u.su_pin_m.value)
        (c.pin_out, c.pin_oe, gpo, rp, rpol) = [int(s.value) for s in p.others[:5]]
        for m in c.cores:
            m.gpo, m.pel_ref_pin, m.pel_ref_pol = gpo, rp, rpol
            m.pin_out, m.pin_oe = c.pin_out, c.pin_oe
            m.pins_s, m.gpi_s = int(u.pins_s.value), int(u.gpi_s.value)
        en, tap = int(u.u_dly.en_q.value), int(u.u_dly.tap_q.value)
        c.cores[0].dly[:] = [(en >> k & 1) << 7 | (tap >> 6 * k & 63) for k in range(8)]
        for f, q in ((u.u_in_fifo, c.cores[0].in_fifo), (u.u_out_fifo, c.cores[0].out_fifo),
                     (u.u_in_fifo1, c.cores[1].in_fifo), (u.u_out_fifo1, c.cores[1].out_fifo),
                     (u.u_p01, c.p01), (u.u_p10, c.p10)):
            mem = [int(getattr(f, f"mem{i}").value) for i in range(4)]
            rptr, count = int(f.rptr.value), int(f.count.value)
            q.extend(mem[(rptr + i) % 4] for i in range(count))
        self.c = c
        self.inp, self.rdata = p.inputs()
        self.pel_per = int(p.pel_per.value)

    def fail(self, what, model, rtl):
        lines = [f"seed {self.seed}: mismatch at edge {self.edges}: {what}", f"  model: {model}",
                 f"  rtl:   {rtl}", "last instructions (model, core 0 then core 1):",
                 self.c.cores[0].format_trace(), self.c.cores[1].format_trace(),
                 "program core 0:", self.texts[0], "program core 1:", self.texts[1]]
        msg = "\n".join(lines)
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, f"fail_chip_seed{self.seed}.txt"), "w") as f:
            f.write(msg)
        raise Mismatch(msg)

    def _drive(self):
        dut, b = self.b.dut, self.b
        r, s = self.ext_rng, self.stim
        out = self.ext_out
        for pin in range(8):
            if self.ext_oe >> pin & 1 and r.random() < s["ext_toggle"][pin]:
                out ^= 1 << pin
        if out != self.ext_out:
            self.ext_out = out
            dut.ext_out.value = out
        if r.random() < s["gpi_toggle"]:
            b.ui ^= 8 << r.randrange(5)
            dut.ui_in.value = b.ui

    async def run(self):
        clk = self.b.dut.clk
        while not self.stop:
            await RisingEdge(clk)
            self.edges += 1
            self._drive()
            await ReadOnly()
            inp, rdata = self.inp, self.rdata
            c0, c1 = self.c.cores
            c0.pel_per = c1.pel_per = self.pel_per
            popped = self.c.step(**inp)
            for m in (c0, c1):
                if m.last_exec is not None and m.last_exec[1] == "pelper":
                    sel = (m.trace[-1][3] & 3) - 1
                    self.per_reads[sel] += (self.pel_per >> 8 * sel & 0xFF) != 0
            for k, (a, b) in enumerate(((c0.wr_gpo, c1.wr_gpo), (c0.wr_sel, c1.wr_sel))):
                self.races[k] += a is not None and b is not None and a != b
            a, b = c0.wr_dly, c1.wr_dly
            self.races[2] += a is not None and b is not None and a[0] == b[0] and a[1] != b[1]
            if inp["host_pop"] and popped is not None and popped != rdata:
                self.fail(f"byte popped by the host from core {inp['host_core']}", popped, rdata)
            self.inp, self.rdata = self.p.inputs()
            self.pel_per = int(self.p.pel_per.value)
            self.compare()

    def compare(self):
        p, c = self.p, self.c
        for k, m in enumerate(c.cores):
            s = int(p.slots[k].value)
            if s != m.slot:
                self.fail(f"slot of core {k}", m.slot, s)
        for k, h in enumerate(c.harts):
            rtl, mod = p.hart_state(k), h.state()
            if rtl != mod:
                diff = [f"{n}: model {a} rtl {b}" for n, a, b in zip(STATE_FIELDS, mod, rtl) if a != b]
                self.fail(f"hart {k} " + "; ".join(diff), mod, rtl)
            rtl, mod = tuple(int(x.value) for x in p.tg[k]), c.cores[k // 2].tg_state(k % 2)
            if rtl != mod:
                diff = [f"{n}: model {a} rtl {b}" for n, a, b in zip(TG_FIELDS, mod, rtl) if a != b]
                self.fail(f"hart {k} tick generator " + "; ".join(diff), mod, rtl)
        if self.su_cmp:
            for k, sig in enumerate((p.su, p.su1)):
                rtl, mod = tuple(int(x.value) for x in sig), c.cores[k].su.state()
                if rtl != mod:
                    diff = [f"{n}: model {a:#x} rtl {b:#x}" for n, a, b in zip(SU_FIELDS, mod, rtl) if a != b]
                    self.fail(f"shift unit of core {k} " + "; ".join(diff), mod, rtl)
        c0, c1 = c.cores
        others = [int(s.value) for s in p.others]
        mod = [c.pin_out, c.pin_oe, c0.gpo, c0.pel_ref_pin, c0.pel_ref_pol, len(c0.in_fifo),
               len(c0.out_fifo), len(c1.in_fifo), len(c1.out_fifo), len(c.p01), len(c.p10),
               c0.pins_s, c0.gpi_s, c.bus(self.inp["ext_out"], self.inp["ext_oe"]),
               sum((v >> 7) << k for k, v in enumerate(c0.dly)),
               sum((v & 63) << 6 * k for k, v in enumerate(c0.dly))]
        if others != mod:
            diff = [f"{n}: model {a:#x} rtl {b:#x}" for n, a, b in zip(NAMES, mod, others) if a != b]
            self.fail("; ".join(diff), mod, others)
        for k, m in enumerate(c.cores):
            if m.last_exec is not None and m.last_exec[1] in ("st", "st[]", "stx") and \
                    m.last_exec[2] is None and m.stores:
                b = m.stores[-1][2]
                if p.byte(k, b) != m.shm[b]:
                    self.fail(f"core {k} shared SRAM byte {b:#05x} after a store", m.shm[b], p.byte(k, b))

    def compare_memories(self):
        for k, m in enumerate(self.c.cores):
            got = self.p.shm_all(k)
            if got != m.shm:
                bad = [i for i in range(1024) if got[i] != m.shm[i]]
                self.fail(f"core {k} shared SRAM bytes {bad[:8]}", [m.shm[i] for i in bad[:8]],
                          [got[i] for i in bad[:8]])


class ChipBench(Bench):
    async def start(self):
        await super().start()
        self.probe = ChipProbe(self.dut)
        self.per_reads = [0, 0, 0]

    async def host(self, rng, stim, ls, run):
        got = [[], []]
        while not ls.stop_host:
            a = rng.random()
            core = rng.randrange(2)
            if a < 0.03:
                await self.xfer([0x01, 0])
                await ClockCycles(self.dut.clk, rng.randrange(1, 300))
                await self.xfer([0x01, run])
            elif a < 0.4:
                n = rng.randint(1, stim["push_burst"])
                await self.xfer([0x20 + 2 * core] + [rng.randrange(256) for _ in range(n)])
                await ClockCycles(self.dut.clk, 1 + rng.randrange(stim["push_gap"] + 1))
            elif a < 0.8:
                st = (await self.xfer([0x03 + 2 * core, 0, 0, 0, 0]))[1:]
                n = st[3] & 7
                if n:
                    got[core] += (await self.xfer([0x21 + 2 * core] + [0] * n))[1:]
                await ClockCycles(self.dut.clk, 1 + rng.randrange(stim["read_gap"] + 1))
            else:
                await ClockCycles(self.dut.clk, rng.randrange(1, 200))
        for core in (0, 1):
            while True:
                n = (await self.xfer([0x03 + 2 * core, 0, 0, 0, 0]))[4] & 7
                if not n:
                    break
                got[core] += (await self.xfer([0x21 + 2 * core] + [0] * n))[1:]
        return got

    async def one_seed(self, seed, tick=False, isa3=False, su_owner=None):
        dut = self.dut
        su = su_owner is not None
        kw = {"su": True} if su else {}
        p0 = generate(seed, peer=True, tick=tick, isa3=isa3, **kw)
        p1 = generate(seed + 50000, peer=True, pins=(p0.chip_pins, p0.ext_pins), tick=tick, isa3=isa3, **kw)
        rng = random.Random(seed * 104729 + 11)
        await self.xfer([0x01, 0])
        if su:
            await self.xfer([0x46, su_owner])
        u = dut.user_project
        for mem, words in ((u.u_prog.u_sram.i_SRAM_1P_behavioral_bm_bist.memory, p0.words),
                           (u.u_prog1.u_sram.i_SRAM_1P_behavioral_bm_bist.memory, p1.words)):
            for i, w in enumerate(words):
                mem[i].value = w
        u.u_pel.per.value = random.Random(seed).randrange(1 << 23)   # for pelper, no reset clears it but rst_n
        await ClockCycles(dut.clk, 1)
        for cmd, s1 in ((0x02, p0.start1), (0x04, p1.start1)):
            await self.xfer([cmd] + ([s1 >> 8, s1 & 0xFF] if s1 > 255 else [s1]))
        ext_out = rng.randrange(256) & p0.ext_pins
        dut.ext_oe.value, dut.ext_out.value = p0.ext_pins, ext_out
        self.ui = (self.ui & 7) | (rng.randrange(32) << 3)
        dut.ui_in.value = self.ui
        await ClockCycles(dut.clk, 4)
        await ReadOnly()
        ls = ChipLockstep(self, self.probe, seed, (p0.text, p1.text), random.Random(seed * 31 + 5),
                          p0.stim)
        ls.ext_out, ls.ext_oe = ext_out, p0.ext_pins
        ls.stop_host = False
        ls.su_cmp = su
        ls.inject((p0.words, p1.words), (p0.start1, p1.start1))
        mon = cocotb.start_soon(ls.run())
        await RisingEdge(dut.clk)
        run = p0.harts | (p1.harts << 3)
        await self.xfer([0x01, 4])
        await self.xfer([0x01, run])
        host = cocotb.start_soon(self.host(rng, p0.stim, ls, run))
        bits = p0.harts | (p1.harts << 2)
        start = ls.edges
        while not all(ls.c.harts[i].halted for i in range(4) if bits >> i & 1):
            await ClockCycles(dut.clk, 64)
            if mon.done():
                mon.result()
            if ls.edges - start > MAX_CLOCKS:
                raise AssertionError(f"seed {seed}: no halt after {MAX_CLOCKS} clocks")
        ls.stop_host = True
        got = await host
        await ClockCycles(dut.clk, 8)
        ls.stop = True
        await mon
        await RisingEdge(dut.clk)
        ls.compare_memories()
        for k, m in enumerate(ls.c.cores):
            if got[k] != m.host_rx or m.out_fifo:
                ls.fail(f"bytes the host read from core {k}", m.host_rx, got[k])
        if int(self.probe.steal.value):
            ls.fail("steal flag", 0, 1)
        peer = (p0.text + p1.text).count("rxp") + (p0.text + p1.text).count("txp")
        self.per_reads = [x + y for x, y in zip(self.per_reads, ls.per_reads)]
        return ls.edges - start, peer, ls.races


@cocotb.test(skip=GL)
# The random programs of tools/peiss/gen.py hold twaits that come after their period on
# purpose (LATE_TRACE: 77 late twaits on the four harts with seeds 0 to 29, all "computed");
# the late flag of every hart is compared with the model's in every clock instead.
@late_on_purpose
async def test_iss_chip_random(dut):
    """Two random programs, one per core, four harts in lockstep with the model."""
    b = ChipBench(dut)
    await b.start()
    rng = random.Random(2)
    # Both shared SRAMs: data memory and frame buffer by the host, the rest by backdoor
    # (no reset; the programs read it with ldx).
    await b.xfer([0x12, 0x00] + [rng.randrange(256) for _ in range(32)])
    await b.xfer([0x16, 0x00] + [rng.randrange(256) for _ in range(32)])
    for k in (0, 1):
        shm = b.probe.shm[k]
        for w in list(range(64, 256)) + list(range(320, 512)):
            shm[w].value = rng.randrange(65536)
    await ClockCycles(dut.clk, 1)
    total = peer = 0
    races = [0, 0, 0]
    seeds = _seeds()
    for seed in seeds:
        n, pk, rc = await b.one_seed(seed)
        total += n
        peer += pk
        races = [x + y for x, y in zip(races, rc)]
    # Coverage: core 0 and core 1 writing gpo, pelsel and one delay line register in the
    # same clock (core 0 wins)
    assert len(seeds) < 30 or all(races), f"same-clock writes not reached: {races}"
    assert len(seeds) < 30 or all(b.per_reads), f"pelper bytes not reached: {b.per_reads}"
    dut._log.info(f"PASS {len(seeds)} seeds {seeds[0]}..{seeds[-1]}, {total} clocks, "
                  f"{peer} rxp/txp in the programs, both cores writing in one clock: "
                  f"gpo {races[0]}, pelsel {races[1]}, delay line register {races[2]}; pelper "
                  f"frac, int, hi not 0: {b.per_reads}")


@cocotb.test(skip=GL)
# As test_iss_chip_random; the programs also leave generator ticks untaken on purpose, and the
# generators' late flags are compared with the model's in every clock (TG_FIELDS).
@late_on_purpose
async def test_iss_chip_random_tick(dut):
    """Two random programs with the tick generator instructions (int6, gen.py tick=True), one
    per core: four harts and their four generators in lockstep with the model."""
    b = ChipBench(dut)
    await b.start()
    rng = random.Random(4)
    await b.xfer([0x12, 0x00] + [rng.randrange(256) for _ in range(32)])
    await b.xfer([0x16, 0x00] + [rng.randrange(256) for _ in range(32)])
    for k in (0, 1):
        shm = b.probe.shm[k]
        for w in list(range(64, 256)) + list(range(320, 512)):
            shm[w].value = rng.randrange(65536)
    await ClockCycles(dut.clk, 1)
    seeds = _seeds("ISS_TICK_SEEDS", "0-14")
    total = 0
    for seed in seeds:
        n, _, _ = await b.one_seed(seed, tick=True)
        total += n
    dut._log.info(f"TICK chip lockstep: {len(seeds)} seeds {seeds[0]}..{seeds[-1]}, {total} clocks")


@cocotb.test(skip=GL)
# As test_iss_chip_random_tick, with the int6 ISA additions (gen.py isa3=True: .h writes,
# waitm, waite, evs, evc, twait.t) in the same programs, on both cores.
@late_on_purpose
async def test_iss_chip_isa3_tick(dut):
    """Two random programs that mix the int6 ISA additions with the tick generator
    instructions, one per core: four harts and their generators in lockstep with the model."""
    b = ChipBench(dut)
    await b.start()
    rng = random.Random(4)
    await b.xfer([0x12, 0x00] + [rng.randrange(256) for _ in range(32)])
    await b.xfer([0x16, 0x00] + [rng.randrange(256) for _ in range(32)])
    for k in (0, 1):
        shm = b.probe.shm[k]
        for w in list(range(64, 256)) + list(range(320, 512)):
            shm[w].value = rng.randrange(65536)
    await ClockCycles(dut.clk, 1)
    seeds = _seeds("ISS_ISA3_SEEDS", "0-11")
    total = 0
    for seed in seeds:
        n, _, _ = await b.one_seed(seed, tick=True, isa3=True)
        total += n
    dut._log.info(f"ISA3 TICK chip lockstep: {len(seeds)} seeds {seeds[0]}..{seeds[-1]}, {total} clocks")


@cocotb.test(skip=GL)
# As test_iss_chip_random: late twaits on purpose, compared in every clock.
@late_on_purpose
async def test_iss_chip_random_su(dut):
    """Two random programs with the shift unit instructions (gen.py su=True), one per core:
    four harts and both shift units in lockstep with the model, the owner hart of each unit
    drawn per seed."""
    b = ChipBench(dut)
    await b.start()
    rng = random.Random(6)
    await b.xfer([0x12, 0x00] + [rng.randrange(256) for _ in range(32)])
    await b.xfer([0x16, 0x00] + [rng.randrange(256) for _ in range(32)])
    for k in (0, 1):
        shm = b.probe.shm[k]
        for w in list(range(64, 256)) + list(range(320, 512)):
            shm[w].value = rng.randrange(65536)
    await ClockCycles(dut.clk, 1)
    seeds = _seeds("ISS_SU_SEEDS", "0-14")
    total, owners = 0, [0, 0, 0, 0]
    for seed in seeds:
        owner = random.Random(seed * 7 + 2).randrange(2)
        owner |= random.Random(seed * 11 + 5).randrange(2) << 1    # core 1's owner, SU_OWN bit 1
        owners[owner & 1] += 1
        owners[2 + (owner >> 1)] += 1
        n, _, _ = await b.one_seed(seed, su_owner=owner)
        total += n
    dut._log.info(f"SU chip lockstep: {len(seeds)} seeds {seeds[0]}..{seeds[-1]} (core 0 owner hart 0: {owners[0]}, "
                  f"hart 1: {owners[1]}; core 1 owner hart 2: {owners[2]}, hart 3: {owners[3]}), {total} clocks")
