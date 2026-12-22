# RTL 과 ISS 참조 모델을 같은 무작위 프로그램과 자극으로 클록마다 비교하는 차등 시험(lockstep)
# SPDX-License-Identifier: Apache-2.0
"""Differential test: the RTL against the reference model in tools/peiss, clock by clock.

Each seed gives a random program (tools/peiss/gen.py) and random stimulus: the test toggles
the pins it drives and ui[7:3], and a host task offers bytes to the input FIFO and reads the
output FIFO over the real host SPI link. At every rising clock edge the model takes the
same inputs (run bits and soft reset from CTRL, the bytes the host SPI offers to the FIFO,
the host pops, the levels the test drives) and the full architectural state is compared:
for both harts PC, return address, Z, C, halted, late, timer, period, freeze, CRC,
polynomial, timer prescale and unit count, the hart's own pin outputs and enables and
r0-r7, then the pads' outputs and enables (the wired AND of the two harts), general
outputs, the launcher reference, the FIFO counts, the synchronized pins and the pin bus. The data memory and the
frame buffer are compared after every store and at the end, every byte the host pops is
compared, and the bytes the host received over MISO must equal the model's.

RTL only: the comparison reads internal signals (dut.user_project.u_core..., as
test_spi.py does for the slot), so it does not run on the gate-level netlist (GATES=yes).

With the shift unit (int7, test_iss_random_su) the programs also use pbread/pbwrite (gen.py su=True),
the host names the owner hart of the unit (SU_OWN 0x46, drawn per seed), and every flip-flop
of the unit (tools/su_model.FIELDS) is compared with the model in every clock as well; the
unit's pins are part of the pads in every test.

Environment:
  ISS_SEEDS      seeds, "a-b" or "a,b,c" (default 0-49)
  ISS_TICK_SEEDS seeds of test_iss_random_tick (default 0-29)
  ISS_SU_SEEDS   seeds of test_iss_random_su (default 0-39)
  ISS_COV_GOAL   1: after ISS_SEEDS, keep adding seeds until every coverage goal is hit
  ISS_MAX_SEEDS  limit for ISS_COV_GOAL (default 2000)
  ISS_OUT        folder for the summary JSON and failure reports (default sim_build/iss)
  ISS_MODEL_BUG  name of a deliberate model error (see MODEL_BUGS), for the control run
"""
import json
import os
import random
import sys
import time

import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge
from late_check import late_on_purpose, no_late_at_end

from test import Bench, assemble

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import peiss.isa as isa  # noqa: E402
from peiss import Machine, STATE_FIELDS, SU_FIELDS, TG_FIELDS  # noqa: E402
from peiss.cov import Coverage  # noqa: E402
from peiss.gen import generate  # noqa: E402

GL = os.environ.get("GATES") == "yes"
S_FIFO_W = 10  # pe_hostif state that takes FIFO_W data bytes
OUT = os.environ.get("ISS_OUT", os.path.join(HERE, "sim_build", "iss"))
MAX_CLOCKS = 400_000  # per seed; generated programs end far earlier


def _bad_sub(m, h, rd, rs):
    a, b = h.r[rd], h.r[rs]
    v = (a - b) & 0xFF
    h.r[rd] = v
    h.z = v == 0
    h.c = a > b  # wrong: borrow means a < b


MODEL_BUGS = {"sub_carry": ("sub", _bad_sub)}


def _apply_model_bug():
    name = os.environ.get("ISS_MODEL_BUG")
    if not name:
        return None
    row_name, fn = MODEL_BUGS[name]
    for i, row in enumerate(isa.ROWS):
        if row.name == row_name:
            isa.ROWS[i] = row._replace(fn=fn)
    isa._cache.clear()
    return name


def _seeds(var="ISS_SEEDS", default="0-49"):
    spec = os.environ.get(var, default)
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += range(int(a), int(b) + 1)
        elif part:
            out.append(int(part))
    return out


class Mismatch(AssertionError):
    pass


class Probe:
    """Handles of the RTL state the model is compared with, and of the host-side inputs."""

    def __init__(self, dut):
        u = dut.user_project
        c = u.u_core
        self.dut, self.u, self.c = dut, u, c
        self.slot = c.slot
        self.harts = [[getattr(hr, n) for n in ("pc", "lr", "z", "c", "halted", "late", "tmr",
                                                 "per", "frozen", "crc", "poly", "psc", "pre")]
                      + [getattr(c, f"out{i}_q"), getattr(c, f"oe{i}_q")]
                      for i, hr in enumerate((c.u_hart0, c.u_hart1))]
        self.rf = c.u_rf.flat
        # The tick generators of both harts (int6): their registers, compared in every clock.
        self.tg = [[getattr(t, n) for n in TG_FIELDS] for t in (c.g_tg.u_tg0, c.g_tg.u_tg1)]
        # The shift unit of core 0 (int7): every flip-flop, and its owner hart (SU_OWN).
        self.su = [getattr(u.u_pblock, n) for n in SU_FIELDS]
        self.su_owner = u.u_host.su_owner
        self.others = [dut.uio_out, dut.uio_oe, c.gpo, c.pel_ref_pin, c.pel_ref_pol,
                       u.in_count, u.out_count, u.pins_s, u.gpi_s, dut.bus]
        # The data memory (SRAM words 0 to 63) and the frame buffer (words 256 to 319) are
        # in the core's shared SRAM since branch int5: read the macro model's array.
        self.shm = u.u_shm.u_sram.u_sram.i_SRAM_1P_behavioral_bm_bist.memory
        self.steal = u.steal_s
        self.dm_we = c.dm_we
        h = u.u_host
        self.run, self.soft_rst = h.run, h.soft_rst
        self.byte_valid, self.hstate, self.rx_byte = h.byte_valid, h.state, h.rx_byte
        self.out_pop, self.out_rdata = u.out_pop, u.out_rdata
        self.ext_out, self.ext_oe, self.ui = dut.ext_out, dut.ext_oe, dut.ui_in

    def hart_state(self, i, rf):
        v = [int(s.value) for s in self.harts[i]]
        regs = tuple((rf >> (8 * (8 * i + k))) & 0xFF for k in range(8))
        return tuple(v) + (regs,)

    def inputs(self):
        push = None
        if int(self.byte_valid.value) and int(self.hstate.value) == S_FIFO_W:
            push = int(self.rx_byte.value)
        return {
            "run": int(self.run.value), "soft_rst": bool(int(self.soft_rst.value)),
            "ext_out": int(self.ext_out.value), "ext_oe": int(self.ext_oe.value),
            "gpi": int(self.ui.value) >> 3, "host_push": push,
            "host_pop": bool(int(self.out_pop.value)),
        }, int(self.out_rdata.value), bool(int(self.dm_we.value))

    def word(self, k):
        v = self.shm[k].value
        try:
            return int(v)
        except ValueError:  # never written (the SRAM has no reset): read as 0 on both sides
            return int(str(v).lower().replace("x", "0").replace("z", "0"), 2)

    def memories(self):
        # byte 2k is the hi byte of word k
        dmem, fb = [], []
        for k in range(64):
            w = self.word(k)
            dmem += [w >> 8, w & 0xFF]
            w = self.word(256 + k)
            fb += [w >> 8, w & 0xFF]
        return dmem, fb

    def byte(self, b):
        """Byte b (0 to 1023) of the shared SRAM."""
        w = self.word(b >> 1)
        return (w & 0xFF) if b & 1 else (w >> 8)

    def shm_all(self):
        out = []
        for k in range(512):
            w = self.word(k)
            out += [w >> 8, w & 0xFF]
        return out

    def fifo(self, f):
        mem = [int(getattr(f, f"mem{i}").value) for i in range(4)]
        rptr, count = int(f.rptr.value), int(f.count.value)
        return [mem[(rptr + i) % 4] for i in range(count)]


class Lockstep:
    """Steps the model at every rising edge and compares it with the RTL."""

    def __init__(self, bench, probe, seed, prog_text, ext_rng=None, stim=None, schedule=None):
        self.b, self.p, self.seed = bench, probe, seed
        self.prog_text = prog_text
        self.ext_rng = ext_rng
        self.stim = stim
        self.schedule = schedule or {}
        self.stop = False
        self.edges = 0
        self.m = None
        self.pin_log = []  # (edge, bus) whenever the bus changes, model side
        self.rtl_pin_log = []
        self.su_cmp = False  # compare the shift unit's flip-flops in every clock

    def inject(self, prog_words, start1, cov):
        """Take the RTL state as the model's start (harts stopped, before a soft reset)."""
        p = self.p
        # The whole 1 KB of the shared SRAM (ldx/stx reach all of it since branch int5).
        m = Machine(prog_words, start1=start1, cov=cov, trace=48, shm=p.shm_all())
        rf = int(p.rf.value)
        for i, h in enumerate(m.harts):
            st = p.hart_state(i, rf)
            (h.pc, h.lr, z, c, hl, late, h.tmr, h.per, frz, h.crc, h.poly, h.psc, h.pre, h.out,
             h.oe, regs) = st
            h.z, h.c, h.halted, h.late, h.frz = bool(z), bool(c), bool(hl), bool(late), bool(frz)
            h.r = list(regs)
            m.set_tg_state(i, [int(x.value) for x in p.tg[i]])
        m.set_su_state([int(x.value) for x in p.su], int(p.su_owner.value) & 1)
        m.slot = int(p.slot.value)
        # The pads (pin_out, pin_oe) are registers of their own (a staged move may be under
        # way), so they are taken from the RTL too.
        (m.pin_out, m.pin_oe, m.gpo, m.pel_ref_pin, m.pel_ref_pol, _, _, m.pins_s, m.gpi_s,
         _) = [int(s.value) for s in p.others]
        m.pins_m, m.gpi_m = int(p.u.pins_m.value), int(p.u.gpi_m.value)
        m.su_pin_s, m.su_pin_m = int(p.u.su_pin_s.value), int(p.u.su_pin_m.value)
        m.in_fifo.extend(p.fifo(p.u.u_in_fifo))
        m.out_fifo.extend(p.fifo(p.u.u_out_fifo))
        self.m = m
        self.inp, self.rdata, self.dm_we = p.inputs()

    def _drive(self):
        """Pin and ui[7:3] stimulus for the clock after this edge."""
        dut, b = self.b.dut, self.b
        e = self.edges
        if e in self.schedule:
            out, oe = self.schedule[e]
            dut.ext_out.value, dut.ext_oe.value = out, oe
        if self.ext_rng is not None:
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

    def fail(self, what, model, rtl):
        m = self.m
        lines = [f"seed {self.seed}: mismatch at edge {self.edges} (model clock {m.clock}): {what}",
                 f"  model: {model}", f"  rtl:   {rtl}", "last instructions (model):",
                 m.format_trace(), "program:", self.prog_text]
        msg = "\n".join(lines)
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, f"fail_seed{self.seed}.txt"), "w") as f:
            f.write(msg)
        raise Mismatch(msg)

    async def run(self):
        p, clk = self.p, self.b.dut.clk
        while not self.stop:
            await RisingEdge(clk)
            self.edges += 1
            self._drive()
            await ReadOnly()
            m = self.m
            inp, rdata, dm_we = self.inp, self.rdata, self.dm_we
            popped = m.step(**inp)
            if popped is not None and popped != rdata:
                self.fail("byte popped by the host", popped, rdata)
            self.inp, self.rdata, self.dm_we = p.inputs()
            self.compare(dm_we)
            self.pin_log_add()

    def pin_log_add(self):
        m = self.m
        bus = m.bus(self.inp["ext_out"], self.inp["ext_oe"])
        if not self.pin_log or self.pin_log[-1][1] != bus:
            self.pin_log.append((self.edges, bus))

    def compare(self, dm_we):
        p, m = self.p, self.m
        rf = int(p.rf.value)
        slot = int(p.slot.value)
        if slot != m.slot:
            self.fail("slot", m.slot, slot)
        for i in (0, 1):
            rtl = p.hart_state(i, rf)
            mod = m.harts[i].state()
            if rtl != mod:
                diff = [f"{n}: model {a} rtl {b}" for n, a, b in zip(STATE_FIELDS, mod, rtl)
                        if a != b]
                self.fail(f"hart {i} " + "; ".join(diff), mod, rtl)
            rtl = tuple(int(x.value) for x in p.tg[i])
            mod = m.tg_state(i)
            if rtl != mod:
                diff = [f"{n}: model {a} rtl {b}" for n, a, b in zip(TG_FIELDS, mod, rtl) if a != b]
                self.fail(f"hart {i} tick generator " + "; ".join(diff), mod, rtl)
        if self.su_cmp:
            rtl, mod = tuple(int(x.value) for x in p.su), m.su.state()
            if rtl != mod:
                diff = [f"{n}: model {a:#x} rtl {b:#x}" for n, a, b in zip(SU_FIELDS, mod, rtl) if a != b]
                self.fail("shift unit " + "; ".join(diff), mod, rtl)
        others = [int(s.value) for s in p.others]
        if not self.rtl_pin_log or self.rtl_pin_log[-1][1] != others[9]:
            self.rtl_pin_log.append((self.edges, others[9]))
        mod = [m.pin_out, m.pin_oe, m.gpo, m.pel_ref_pin, m.pel_ref_pol, len(m.in_fifo),
               len(m.out_fifo), m.pins_s, m.gpi_s, m.bus(self.inp["ext_out"], self.inp["ext_oe"])]
        if others != mod:
            names = ("pin_out", "pin_oe", "gpo", "pel_ref_pin", "pel_ref_pol", "in_count",
                     "out_count", "pins_s", "gpi_s", "bus")
            diff = [f"{n}: model {a:#x} rtl {b:#x}" for n, a, b in zip(names, mod, others)
                    if a != b]
            self.fail("; ".join(diff), mod, others)
        stored = m.last_exec is not None and m.last_exec[1] in ("st", "st[]", "stx") \
            and m.last_exec[2] is None
        if stored and m.stores:
            # The store's own byte now (stores hold the SRAM byte); all of it at the end.
            _, _, b, _, _ = m.stores[-1]
            want, got = m.shm[b], self.p.byte(b)
            if got != want:
                self.fail(f"shared SRAM byte {b:#05x} after a store", want, got)
        elif dm_we:
            self.compare_memories()

    def compare_memories(self):
        shm = self.p.shm_all()
        if shm != self.m.shm:
            bad = [i for i in range(1024) if shm[i] != self.m.shm[i]]
            self.fail(f"shared SRAM bytes {bad[:8]}", [self.m.shm[i] for i in bad[:8]],
                      [shm[i] for i in bad[:8]])
        dmem, fb = self.p.memories()
        if dmem != self.m.dmem:
            bad = [i for i in range(128) if dmem[i] != self.m.dmem[i]]
            self.fail(f"data memory bytes {bad[:8]}", [self.m.dmem[i] for i in bad[:8]],
                      [dmem[i] for i in bad[:8]])
        if fb != self.m.fb:
            bad = [i for i in range(128) if fb[i] != self.m.fb[i]]
            self.fail(f"frame buffer bytes {bad[:8]}", [self.m.fb[i] for i in bad[:8]],
                      [fb[i] for i in bad[:8]])


class DiffBench(Bench):
    async def start(self):
        await super().start()
        self.probe = Probe(self.dut)
        self.ls_seconds, self.ls_edges = 0.0, 0
        self.loaded = 0

    async def host(self, rng, stim, ls, harts, cov):
        """Host traffic until ls.stop_host: FIFO_W bursts and FIFO_R reads over SPI. A read
        happens only while uo[1] (core has data) is set, one byte per read, or after STATUS
        exactly the count it gives, so every byte read is a byte popped. Now and then the
        host stops the harts for a while (CTRL run bits 0) or soft resets them once (the
        program starts again)."""
        got = []
        reset_done = False
        while not ls.stop_host:
            a = rng.random()
            if a < 0.03:
                await self.xfer([0x01, 0])
                await ClockCycles(self.dut.clk, rng.randrange(1, 300))
                await self.xfer([0x01, harts])
                cov.hits[("host", "pause_resume")] += 1
            elif a < 0.045 and not reset_done:
                ls.resetting = True
                await self.xfer([0x01, 4 | harts])
                ls.resetting = False
                reset_done = True
                cov.hits[("host", "soft_reset_while_running")] += 1
            elif a < 0.4:
                n = rng.randint(1, stim["push_burst"])
                await self.xfer([0x20] + [rng.randrange(256) for _ in range(n)])
                await ClockCycles(self.dut.clk, 1 + rng.randrange(stim["push_gap"] + 1))
            elif a < 0.8:
                if int(self.dut.uo_out.value) & 2:
                    if rng.random() < 0.7:
                        got += (await self.xfer([0x21, 0]))[1:]
                    else:
                        st = (await self.xfer([0x03, 0, 0, 0, 0]))[1:]
                        n = st[3] & 7
                        if n:
                            got += (await self.xfer([0x21] + [0] * n))[1:]
                await ClockCycles(self.dut.clk, 1 + rng.randrange(stim["read_gap"] + 1))
            else:
                await ClockCycles(self.dut.clk, rng.randrange(1, 200))
        while int(self.dut.uo_out.value) & 2:
            got += (await self.xfer([0x21, 0]))[1:]
        return got

    async def load_program(self, words, start1, backdoor=False):
        """PROG_W over SPI, or (backdoor) straight into the SRAM model's array: the host
        link is slow in simulation and the program load is not what this test checks
        (test_mem512.py does). The first seed and every 20th use PROG_W."""
        await self.xfer([0x01, 0])
        if backdoor:
            mem = self.dut.user_project.u_prog.u_sram.i_SRAM_1P_behavioral_bm_bist.memory
            for i, w in enumerate(words):
                mem[i].value = w
            await ClockCycles(self.dut.clk, 1)
        else:
            await self.load(words)
        await self.xfer([0x02] + ([start1 >> 8, start1 & 0xFF] if start1 > 255 else [start1]))

    async def one_seed(self, seed, cov, su_owner=None, **gen_kw):
        dut = self.dut
        prog = generate(seed, **gen_kw)
        rng = random.Random(seed * 104729 + 7)
        await self.xfer([0x01, 0])
        if su_owner is not None:
            await self.xfer([0x46, su_owner])
        if rng.random() < 0.5:  # a few new settings bytes, as a host would write them
            base = rng.choice((0x00, 0xA0))
            n = rng.randint(1, 8)
            addr = base + rng.randrange((32 if base == 0 else 96) - n)
            await self.xfer([0x12, addr] + [rng.randrange(256) for _ in range(n)])
        await self.load_program(prog.words, prog.start1, backdoor=self.loaded % 20 != 0)
        self.loaded += 1
        ext_out = rng.randrange(256) & prog.ext_pins
        dut.ext_oe.value, dut.ext_out.value = prog.ext_pins, ext_out
        self.ui = (self.ui & 7) | (rng.randrange(32) << 3)
        dut.ui_in.value = self.ui
        await ClockCycles(dut.clk, 4)
        await ReadOnly()
        ls = Lockstep(self, self.probe, seed, prog.text, random.Random(seed * 31 + 3), prog.stim)
        ls.ext_out, ls.ext_oe = ext_out, prog.ext_pins
        ls.stop_host = False
        ls.su_cmp = su_owner is not None
        ls.inject(prog.words, prog.start1, cov)
        t_ls = time.time()
        mon = cocotb.start_soon(ls.run())
        await RisingEdge(dut.clk)
        await self.xfer([0x01, 4])
        await self.xfer([0x01, prog.harts])
        ls.resetting = False
        host = cocotb.start_soon(self.host(rng, prog.stim, ls, prog.harts, cov))
        m = ls.m
        running = [i for i in (0, 1) if prog.harts >> i & 1]
        start = ls.edges
        while ls.resetting or not all(m.harts[i].halted for i in running):
            await ClockCycles(dut.clk, 64)
            if mon.done():
                mon.result()  # raises the mismatch
            if ls.edges - start > MAX_CLOCKS:
                raise AssertionError(f"seed {seed}: no halt after {MAX_CLOCKS} clocks")
        ls.stop_host = True
        got = await host
        await ClockCycles(dut.clk, 8)
        ls.stop = True
        await mon
        await RisingEdge(dut.clk)  # leave the ReadOnly phase the monitor ended in
        ls.compare_memories()
        if got != m.host_rx or m.out_fifo:
            ls.fail("bytes the host read over SPI", m.host_rx, got)
        # The model has no host or line-unit access to the shared SRAM: no hart may have
        # waited for it (the host only reads STATUS and the FIFOs here).
        if int(self.probe.steal.value):
            ls.fail("steal flag (a hart waited for the shared SRAM)", 0, 1)
        self.ls_seconds += time.time() - t_ls
        self.ls_edges += ls.edges
        return prog, ls.edges - start


def _summary_path(name):
    os.makedirs(OUT, exist_ok=True)
    return os.path.join(OUT, name)


@cocotb.test(skip=GL)
@no_late_at_end
async def test_iss_random(dut):
    """Random programs on one or both harts, RTL and model in lockstep at every clock."""
    bug = _apply_model_bug()
    b = DiffBench(dut)
    await b.start()
    rng = random.Random(1)
    # Fill the data memory and the frame buffer once; later seeds start from whatever the
    # previous program left there (soft reset keeps both).
    await b.xfer([0x12, 0x00] + [rng.randrange(256) for _ in range(32)])
    await b.xfer([0x12, 0xA0] + [rng.randrange(256) for _ in range(96)])
    await b.xfer([0x40, 0] + [rng.randrange(256) for _ in range(128)])
    # The rest of the shared SRAM has no reset (unknown in simulation): fill it, as the
    # random programs read it with ldx.
    shm = b.probe.shm
    for k in list(range(64, 256)) + list(range(320, 512)):
        shm[k].value = rng.randrange(65536)
    await ClockCycles(dut.clk, 1)
    cov = Coverage()
    seeds = _seeds()
    goal = os.environ.get("ISS_COV_GOAL") == "1"
    limit = int(os.environ.get("ISS_MAX_SEEDS", "2000"))
    t0 = time.time()
    done, clocks, closed_at = [], 0, None
    i = 0
    while i < len(seeds) or (goal and not cov.done() and len(done) < limit):
        seed = seeds[i] if i < len(seeds) else seeds[-1] + 1 + i - len(seeds)
        i += 1
        prog, n = await b.one_seed(seed, cov)
        done.append(seed)
        clocks += n
        if closed_at is None and cov.done():
            closed_at = len(done)
        if len(done) % 10 == 0:
            dut._log.info(f"{len(done)} seeds, {clocks} clocks, {cov.summary()}, "
                          f"{time.time() - t0:.0f} s")
    summary = {
        "seeds": [done[0], done[-1]], "count": len(done), "clocks": clocks,
        "seconds": round(time.time() - t0, 1), "coverage": cov.summary(),
        "coverage_closed_after_seeds": closed_at, "missing": [str(g) for g in cov.missing()],
        "hits": {" ".join(str(x) for x in k): v for k, v in sorted(cov.hits.items(), key=str)},
        "model_bug": bug,
        "lockstep_edges": b.ls_edges, "lockstep_seconds": round(b.ls_seconds, 1),
    }
    tag = f"{done[0]}_{done[-1]}" + (f"_{bug}" if bug else "")
    with open(_summary_path(f"summary_{tag}.json"), "w") as f:
        json.dump(summary, f, indent=1)
    dut._log.info(f"PASS {len(done)} seeds {done[0]}..{done[-1]}, {clocks} clocks, "
                  f"{cov.summary()}, missing {summary['missing']}")


@cocotb.test(skip=GL)
# The programs leave ticks of their generators untaken on purpose (twait.f.nb, a period that
# runs on while the hart does other work), which sets the generator's late flag; it is
# compared with the model's in every clock instead (TG_FIELDS).
@late_on_purpose
async def test_iss_random_tick(dut):
    """Random programs with the tick generator instructions (int6, tools/peiss/gen.py
    tick=True: tfn, tfk, tfm, twait.f, twait.f.nb) in lockstep with the model at every clock,
    the registers of both harts' generators included; every tick goal of the coverage is
    hit."""
    from peiss.cov import TICK_GOALS
    b = DiffBench(dut)
    await b.start()
    rng = random.Random(3)
    await b.xfer([0x12, 0x00] + [rng.randrange(256) for _ in range(32)])
    await b.xfer([0x12, 0xA0] + [rng.randrange(256) for _ in range(96)])
    await b.xfer([0x40, 0] + [rng.randrange(256) for _ in range(128)])
    shm = b.probe.shm
    for k in list(range(64, 256)) + list(range(320, 512)):
        shm[k].value = rng.randrange(65536)
    await ClockCycles(dut.clk, 1)
    cov = Coverage()
    seeds = _seeds("ISS_TICK_SEEDS", "0-29")
    t0, clocks = time.time(), 0
    for seed in seeds:
        _, n = await b.one_seed(seed, cov, tick=True)
        clocks += n
    hits = {str(g): cov.hits.get(g, 0) for g in sorted(TICK_GOALS, key=str)}
    missing = [g for g, v in hits.items() if not v]
    dut._log.info(f"TICK lockstep: {len(seeds)} seeds {seeds[0]}..{seeds[-1]}, {clocks} clocks, "
                  f"{time.time() - t0:.0f} s, tick goals {hits}")
    assert not missing, f"tick goals not hit: {missing}"


@cocotb.test(skip=GL)
# As test_iss_random_tick: the random programs keep twaits that come late on purpose; the
# late flags are compared with the model's in every clock instead.
@late_on_purpose
async def test_iss_random_su(dut):
    """Random programs with the shift unit (int7, tools/peiss/gen.py su=True: pbread, pbwrite and
    their .nb forms; configurations of every mode, pushes, pops, SYNC, flushes) in lockstep
    with the model at every clock, the unit's flip-flops included; the owner hart is drawn per
    seed, so both the owner's and the other hart's forms run. Every SU coverage goal is hit."""
    from peiss.cov import SU_GOALS
    b = DiffBench(dut)
    await b.start()
    rng = random.Random(5)
    await b.xfer([0x12, 0x00] + [rng.randrange(256) for _ in range(32)])
    await b.xfer([0x12, 0xA0] + [rng.randrange(256) for _ in range(96)])
    await b.xfer([0x40, 0] + [rng.randrange(256) for _ in range(128)])
    shm = b.probe.shm
    for k in list(range(64, 256)) + list(range(320, 512)):
        shm[k].value = rng.randrange(65536)
    await ClockCycles(dut.clk, 1)
    cov = Coverage()
    seeds = _seeds("ISS_SU_SEEDS", "0-39")
    t0, clocks, owners = time.time(), 0, [0, 0]
    for seed in seeds:
        owner = random.Random(seed * 7 + 1).randrange(2)
        owners[owner] += 1
        _, n = await b.one_seed(seed, cov, su_owner=owner, su=True)
        clocks += n
    hits = {str(g): cov.hits.get(g, 0) for g in sorted(SU_GOALS, key=str)}
    missing = [g for g, v in hits.items() if not v]
    dut._log.info(f"SU lockstep: {len(seeds)} seeds {seeds[0]}..{seeds[-1]} (owner hart 0: {owners[0]}, "
                  f"hart 1: {owners[1]}), {clocks} clocks, {time.time() - t0:.0f} s, SU goals {hits}")
    assert not missing, f"SU goals not hit: {missing}"


# ---------------------------------------------------------------- firmware in lockstep
FW = os.path.join(HERE, "..", "firmware")
UART_BIT_CLOCKS = 100  # uart.pe: BIT = 50 ticks


def uart_frames(log, pin, bit):
    """8N1 frames on one pin of a bus log [(edge, bus)]: (byte, transitions relative to the
    start bit's falling edge) per frame."""
    tr = []
    for edge, bus in log:
        lvl = bus >> pin & 1
        if not tr or tr[-1][1] != lvl:
            tr.append((edge, lvl))

    def level(t):
        lvl = tr[0][1]
        for e, v in tr:
            if e > t:
                break
            lvl = v
        return lvl

    frames, i = [], 1
    while i < len(tr):
        start, lvl = tr[i]
        if lvl != 0:
            i += 1
            continue
        if start + 10 * bit > tr[-1][0] + 2 * bit and level(start + int(9.5 * bit)) != 1:
            break  # incomplete frame at the end of the log
        byte = sum(level(start + int((k + 1.5) * bit)) << k for k in range(8))
        rel = tuple((e - start, v) for e, v in tr if start <= e < start + 10 * bit)
        frames.append((byte, rel))
        while i < len(tr) and tr[i][0] < start + int(9.5 * bit):
            i += 1
    return frames


async def _fw_start(b, name, harts, defines=None, schedule=None, ext_oe=0, ext_out=0):
    dut = b.dut
    with open(os.path.join(FW, name), encoding="utf8") as f:
        text = f.read()
    words, labels = assemble(text, defines)
    start1 = labels.get("hart1", 0)
    await b.load_program(words, start1)  # PROG_W over SPI
    dut.ext_oe.value, dut.ext_out.value = ext_oe, ext_out
    await ClockCycles(dut.clk, 4)
    await ReadOnly()
    ls = Lockstep(b, b.probe, name, text, schedule=schedule)
    ls.inject(words, start1, None)
    mon = cocotb.start_soon(ls.run())
    await RisingEdge(dut.clk)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    return ls, mon, words, start1


async def _fw_stop(b, ls, mon):
    ls.stop = True
    await mon
    await RisingEdge(b.dut.clk)
    ls.compare_memories()


def _uart_schedule(start, data, bit, pin, idle_oe):
    """Edge -> (ext_out, ext_oe) for 8N1 frames the test sends on a pin, idle high."""
    sched, t = {}, start
    for c in data:
        bits = [0] + [(c >> k) & 1 for k in range(8)] + [1]
        for v in bits:
            sched[t] = ((v << pin), idle_oe)
            t += bit
        t += bit // 2
    return sched, t


@cocotb.test(skip=GL)
@no_late_at_end
async def test_iss_firmware_uart(dut):
    """firmware/uart.pe on both harts in lockstep: the chip sends "Hi!" on P0 and receives
    "OK" on P1. The pin bus is equal at every clock; then the model alone, with its own
    host timing, must send the same frames: same bytes, same edges inside each frame."""
    b = DiffBench(dut)
    await b.start()
    tx_msg, rx_msg = list(b"Hi!"), list(b"OK")
    sched, end = _uart_schedule(1500, rx_msg, UART_BIT_CLOCKS, 1, 0b10)
    ls, mon, words, start1 = await _fw_start(b, "uart.pe", 3, schedule=sched, ext_oe=0b10,
                                             ext_out=0b10)
    await b.send(tx_msg)
    got = await b.recv(len(rx_msg))
    while ls.edges < end + 12 * UART_BIT_CLOCKS * len(tx_msg):
        await ClockCycles(dut.clk, 100)
    await _fw_stop(b, ls, mon)
    assert got == rx_msg, got
    assert ls.pin_log == ls.rtl_pin_log, "pin logs differ"
    rtl_frames = uart_frames(ls.rtl_pin_log, 0, UART_BIT_CLOCKS)
    assert [f[0] for f in rtl_frames] == tx_msg, rtl_frames
    # Bit width to the clock: every transition of a frame is a whole number of bit times
    # after its start edge (the model below must then give the same transitions).
    for byte, rel in rtl_frames:
        assert all(e % UART_BIT_CLOCKS == 0 for e, _ in rel), (hex(byte), rel)

    # The model alone: host bytes offered whenever the FIFO has room, P1 kept idle.
    m = Machine(words, start1=start1)
    pending = list(tx_msg)
    log = []

    def stim(mm):
        kw = {"ext_out": 0b10, "ext_oe": 0b10, "host_pop": bool(mm.out_fifo)}
        if pending and mm.clock % 97 == 0:
            kw["host_push"] = pending.pop(0)
        bus = mm.bus(0b10, 0b10)
        if not log or log[-1][1] != bus:
            log.append((mm.clock, bus))
        return kw

    m.run(5000 + 12 * UART_BIT_CLOCKS * len(tx_msg), stim)
    model_frames = uart_frames(log, 0, UART_BIT_CLOCKS)
    dut._log.info(f"RTL frames {[(hex(f[0]), len(f[1])) for f in rtl_frames]}, model alone "
                  f"{[(hex(f[0]), len(f[1])) for f in model_frames]}")
    assert model_frames == rtl_frames, (model_frames, rtl_frames)


@cocotb.test(skip=GL)
@no_late_at_end
async def test_iss_firmware_crc(dut):
    """firmware/crc.pe in lockstep for CRC-16/CCITT-FALSE (MSB first) and CRC-16/USB (LSB
    first) of "123456789": the reply bytes match the catalogue check values."""
    b = DiffBench(dut)
    await b.start()
    msg = list(b"123456789")
    cases = [("CRC-16/CCITT-FALSE", {}, lambda r: r, 0x29B1),
             ("CRC-16/USB", {"POLYH": 0xA0, "POLYL": 0x01, "LSB": 1}, lambda r: r ^ 0xFFFF,
              0xB4C8)]
    for name, defines, final, check in cases:
        ls, mon, words, start1 = await _fw_start(b, "crc.pe", 1, defines=defines)
        await b.send([len(msg)] + msg)
        hi, lo = await b.recv(2)
        await ClockCycles(dut.clk, 20)
        await _fw_stop(b, ls, mon)
        assert ls.m.host_rx == [hi, lo]
        dut._log.info(f"{name}: register {hi << 8 | lo:#06x} in lockstep, edges {ls.edges}")
        assert final(hi << 8 | lo) == check, name


# ---------------------------------------------------------------- SU count read (B6b)
COUNT_SELS = (16, 17, 18, 23, 31)   # sels that read the counts (31 on pages other than 2)


def su_counts(v):
    """The count byte of docs/pblock.md (since B6b, RX FIFO of up to 31 entries):
    {0, rx[4], tx[1:0], rx[3:0]} -> (rx, tx)."""
    return (v & 15) | (v >> 6 & 1) << 4, v >> 4 & 3


def su_count_prog(combos):
    """Hart 0: for every (rx, tx) of combos, rx words in through SPI (MISO held 0, nobody
    pops), tx words left in the TX FIFO with the unit off, then each sel of COUNT_SELS read
    with pbread and stored from 0xA0 on."""
    t = ["        ldi r0, 0x01", "        pbwrite PINS, r0        ; MOSI P0, MISO P1",
         "        ldi r0, 0x0A", "        pbwrite PIN2, r0        ; SCK on P2, driven",
         "        ldi r0, 0x10", "        pbwrite CLKC, r0", "        ldi r0, 1", "        pbwrite DIVI, r0",
         "        ldi r0, 1", "        pbwrite SMP, r0         ; rpt off: one entry per word",
         "        ldi r0, 0", "        pbwrite LEN, r0", "        ldi r4, 0xA0", "        ldi r1, 0x5A"]
    for rx, tx in combos:
        t += ["        ldi r0, 0x00", "        pbwrite CTRL, r0        ; off",
              "        ldi r0, 0x03", "        pbwrite CMD, r0         ; flush TX and RX",
              "        ldi r0, 0x80", "        pbwrite CTRL, r0        ; on, clocked, one lane"]
        t += ["        pbwrite TXD, r1"] * rx
        t += ["        pbread r0, SYNC        ; the last word is in the RX FIFO",
              "        ldi r0, 0x00", "        pbwrite CTRL, r0        ; off: the TX words stay"]
        t += ["        pbwrite TXD, r1"] * tx
        for sel in COUNT_SELS:
            t += [f"        pbread r2, {sel}", "        st r2, [r4]", "        addi r4, 1"]
    return "\n".join(t + ["        halt", ""])


@cocotb.test(skip=GL)
@no_late_at_end
async def test_iss_su_count_read(dut):
    """The count byte after B6b (RX count 0 to 16, bit 4 at bit 6): RX counts 0, 1, 15, 16
    with TX counts 0, 1, 2 made on the chip by a hart program, read with pbread from every
    count sel and stored to data memory, in lockstep with the model (registers and the
    unit's flip-flops every clock, memories at the end). The bytes the host reads back
    (DATA_R) must equal the model's and the layout of docs/pblock.md, and su_counts must give
    (rx, tx) back. Control: the old 4-bit read (in the RTL or in tools/su_model.py) fails
    at the first read with 16 entries."""
    b = DiffBench(dut)
    await b.start()
    combos = [(rx, tx) for rx in (0, 1, 15, 16) for tx in (0, 1, 2)]
    text = su_count_prog(combos)
    words, labels = assemble(text)
    await b.load_program(words, 0)
    dut.ext_oe.value, dut.ext_out.value = 0b10, 0     # MISO P1 held 0
    await ClockCycles(dut.clk, 4)
    await ReadOnly()
    ls = Lockstep(b, b.probe, "su_count_read", text)
    ls.su_cmp = True
    ls.inject(words, 0, None)
    mon = cocotb.start_soon(ls.run())
    await RisingEdge(dut.clk)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    while not ls.m.harts[0].halted:
        await ClockCycles(dut.clk, 64)
        if mon.done():
            mon.result()  # raises the mismatch
        assert ls.edges < MAX_CLOCKS, "no halt"
    await ClockCycles(dut.clk, 8)
    ls.stop = True
    await mon
    await RisingEdge(dut.clk)
    ls.compare_memories()
    n = len(combos) * len(COUNT_SELS)
    host = list(await b.xfer([0x13, 0xA0] + [0] * n))[2:]
    model = [ls.m.dmem[(0xA0 + i) & 0x7F] for i in range(n)]
    want = [(rx >> 4) << 6 | tx << 4 | (rx & 15) for rx, tx in combos for _ in COUNT_SELS]
    dec = [su_counts(v) for v in host]
    dut._log.info("SU count read: " + "; ".join(
        f"rx {rx} tx {tx}: {[hex(v) for v in host[5 * k:5 * k + 5]]}" for k, (rx, tx) in enumerate(combos))
        + f"; lockstep edges {ls.edges}")
    assert host == model == want, (host, model, want)
    assert dec == [c for c in combos for _ in COUNT_SELS], dec
