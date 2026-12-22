# shift 장치 RTL(pe_pblock)과 clock 단위 Python 모델(tools/su_model.py)을 무작위 접근과 핀 자극으로 clock 마다 비교하는 lockstep 시험
# SPDX-License-Identifier: Apache-2.0
"""tools/su_model.ShiftUnit against src/pe_pblock.v in the standalone wrapper (test/tb_su.v).

Run like test_su (docs/pblock.md, Tests) with COCOTB_TEST_MODULES=test_su_model.

Every clock the test may make one hart access (a random register, written or read; a
stalled access is dropped, as the .nb form would be), drive or release bench pins, and
pulse the soft reset. The model takes the same inputs (the access, the wrapper's two
synchronizer stages, clear) and after every edge every flip-flop of tools/su_model.STATE is
compared with the RTL's flip-flop of the same name; before every edge the hart side
(stall, rdata) is compared too. Scenarios draw a configuration (clocked, table, external
clock, off; lanes, bit order, open drain, stuffing, NRZI, read-back, fraction, sample
delay) and a burst of pushes, pops, status reads, flag clears and flushes, so that the
engine runs in every mode. SU_MODEL_CLOCKS (default 60000) sets the length.

Scope (2026-11-24, PE_SU_ABSORB_PLAN 9): the model is the shift unit of 8a469be. The random
accesses stay inside it (model_scope() checks every write); the features added since then
are checked elsewhere, until the model is extended (plan item before absorption step 4):
  feature (where)                                      checked by
  hart sel 24..28: immediate table, lcfg (0684405)     test_su_line test_line_immediate_byte; formal su_line
  CLK bit 1: half-clock units, pin_x (4cdcd25)         test_su_line test_half_clock_units; test_su_chip
                                                       test_su_chip_half_clock_pads; formal su_pins (P1, P2,
                                                       P6, P7), pad (P1 to P5)
  sel 29, 30 [3:0]: finit (1a2721f)                    test_su_line test_unit_start_accumulator
  CLK bit 0, sel 30 [7:4]: fine taps (91600d4)         test_su_line test_fine_tap_residue; test_su_chip
                                                       test_su_chip_fine_edges; test_su_usb_ref tsel
  PINS bit 7 (rel_idle), bit 3 (lead1)                 test_su_usb_ref (ACK with and without them)
  W01 or W11 = 0: one-segment bits                     test_su_usb_ref
  sel 31: raw entries, fraction restart, tap freeze    test_su_usb_ref (six cases, pins and tsel)
PINS bits 7 and 3 had no function until then, and this test used to write 0x88 there to check
that; they are now settings, so it writes 0 there.
"""
import os
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, "..", "tools"), os.path.join(os.environ.get("SU_TOOLS", ""), ".")):
    if p not in sys.path:
        sys.path.insert(0, p)
import su_model as sm  # noqa: E402

CLOCKS = int(os.environ.get("SU_MODEL_CLOCKS", "60000"))


def model_scope(sel, val):
    """A write the model covers (see Scope above); a random write outside it would compare the
    model with features it does not have."""
    assert sel < 24, ("sel", sel)
    if sel == sm.R_CLK:
        assert val & 0x03 == 0, ("CLK", hex(val))
    if sel == sm.R_PINS:
        assert val & 0x88 == 0, ("PINS", hex(val))
    if sel in (sm.R_W01, sm.R_W11):
        assert val != 0, ("W01/W11", val)


def in_scope(sel, val):
    """(sel, val) moved into the model's scope: the new setting bits cleared, W01/W11 not 0."""
    if sel == sm.R_CLK:
        val &= ~0x03
    if sel == sm.R_PINS:
        val &= ~0x88
    if sel in (sm.R_W01, sm.R_W11) and val == 0:
        val = 1
    return sel, val


def config(rng):
    """One random configuration: (register, value) writes, CTRL last."""
    mode = rng.choice((0, 0, 1, 1, 2, 2, 3))
    lanes = rng.choice((0, 0, 1, 2, 3))
    txp, rxp, ckp, selp = (rng.randrange(8) for _ in range(4))
    regs = [
        (sm.R_PINS, (txp << 4) | rxp),
        (sm.R_PIN2, (rng.randrange(2) << 7) | (selp << 4) | (rng.randrange(2) << 3) | ckp),
        (sm.R_CLK, rng.randrange(256) & ~0x03),
        (sm.R_DIVI, rng.choice((1, 1, 2, 3, 4, 7, rng.randrange(256)))),
        (sm.R_DIVK, rng.randrange(256) if rng.random() < 0.5 else rng.randrange(4)),
        (sm.R_DIVM, rng.randrange(256) if rng.random() < 0.5 else rng.randrange(8)),
        (sm.R_DIVH, rng.randrange(256) if rng.random() < 0.2 else 0),
        (sm.R_W00, rng.choice((1, 2, 3, rng.randrange(256)))),
        (sm.R_W01, rng.choice((1, 2, 3, 5))),
        (sm.R_W10, rng.choice((1, 2, 3, 4))),
        (sm.R_W11, rng.choice((1, 2, 3, rng.randrange(1, 8)))),
        (sm.R_LVL, rng.randrange(256)),
        (sm.R_LEN, rng.randrange(256)),
        (sm.R_STUF, rng.randrange(256) if rng.random() < 0.6 else 0),
        (sm.R_SMP, rng.randrange(256)),
    ]
    rng.shuffle(regs)
    ctrl = (rng.choice((1, 1, 1, 0)) << 7) | (mode << 5) | (lanes << 3) | rng.randrange(8)
    return regs + [(sm.R_CTRL, ctrl)]


class Env:
    def __init__(self, dut, rng):
        self.dut, self.rng = dut, rng
        self.oe = self.out = 0
        self.ckpin, self.selpin = 0, 1
        self.ck_period = 6
        self.queue = []      # pending hart accesses: (write, sel, data)

    def pins(self):
        """Bench pins: release or drive random pins; toggle the device clock pin every
        ck_period clocks and the select pin now and then."""
        r = self.rng
        if r.random() < 0.02:
            p = r.randrange(8)
            if r.random() < 0.5:
                self.oe &= ~(1 << p)
            else:
                self.oe |= 1 << p
        if r.random() < 0.05:
            self.out ^= 1 << r.randrange(8)
        if r.random() < 1.0 / self.ck_period:
            self.oe |= 1 << self.ckpin
            self.out ^= 1 << self.ckpin
        if r.random() < 0.004:
            self.oe |= 1 << self.selpin
            self.out ^= 1 << self.selpin
        self.dut.ext_oe.value = self.oe
        self.dut.ext_out.value = self.out

    def burst(self):
        r = self.rng
        q = []
        if r.random() < 0.3:
            q += [(True, s, v) for s, v in config(r)]
            self.ckpin = r.randrange(8)
            self.selpin = r.randrange(8)
            self.ck_period = r.choice((3, 4, 6, 10, 30))
        for _ in range(r.randint(1, 12)):
            k = r.random()
            if k < 0.45:
                q.append((True, r.choice((sm.R_TXD, sm.R_TXO, sm.R_TXD, sm.R_RXW)),
                          r.randrange(256) if r.random() < 0.7 else r.randrange(4)))
            elif k < 0.7:
                q.append((False, sm.R_RXD, 0))
            elif k < 0.8:
                q.append((False, r.choice((sm.R_STAT, sm.R_SYNC, sm.R_FLAG, sm.R_TXD, sm.R_CMD,
                                           r.randrange(24))), 0))
            elif k < 0.85:
                q.append((True, sm.R_FLAG, r.randrange(16)))
            elif k < 0.88:
                q.append((True, sm.R_CMD, r.randrange(4)))
            elif k < 0.95:
                q.append((True, sm.R_CTRL, r.randrange(256)))
            else:
                q.append((True,) + in_scope(r.randrange(24), r.randrange(256)))
        self.queue += q


@cocotb.test(timeout_time=3600, timeout_unit="sec")
async def test_su_model_lockstep(dut):
    """Random accesses, pins and clears: the model equals the RTL in every flip-flop after
    every edge, and in stall and rdata before every edge."""
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    seed = int(os.environ.get("SU_MODEL_SEED", "7"))
    dut._log.info(f"SU MODEL seed {seed}")
    rng = random.Random(seed)
    dut.rst_n.value = 0
    for s in ("clear", "wr", "rd", "sel", "wdata", "ext_oe", "ext_out"):
        getattr(dut, s).value = 0
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)
    await ReadOnly()
    u = dut.dut
    regs = [getattr(u, n) for n in sm.FIELDS]
    model = sm.ShiftUnit(adv=not os.environ.get("SU_ADV0"))   # Makefile.su SU_ADV0=1: pe_pblock ADV = 0
    model.set_state([int(x.value) for x in regs])
    env = Env(dut, rng)
    # inputs of the first clock: no access, the wrapper's synchronizer stages
    inp = dict(wr=False, rd=False, sel=0, wdata=0, pins_in=int(dut.pins_s.value),
               pins_pre=int(dut.pins_m.value), clear=False)
    counts = {"wr": 0, "rd": 0, "stall": 0, "clear": 0, "act": 0, "ext": 0, "tbl": 0, "rxw": 0,
              "rx_words": 0, "lost": 0, "serr": 0, "under": 0, "over": 0, "tbl_rxw_wdiff": 0,
              "late": 0}
    for clk in range(CLOCKS):
        await RisingEdge(dut.clk)
        model.step(**inp)
        # inputs for the coming clock
        acc = None
        clear = rng.random() < 0.0005
        if not env.queue and rng.random() < 0.05:
            env.burst()
        if env.queue and clk % 2 == 0:
            acc = env.queue.pop(0)
            # scope also covers the reset values: W01/W11 are 0 after reset and clear, and a
            # CTRL write turning table mode on would start frames with W = 0 (one-segment bits
            # with a long unit, outside the model). Write 1 to them first (PE_SU_W0_LONG 0).
            if acc[0] and acc[1] == sm.R_CTRL and (acc[2] >> 5) & 3 == 1:
                for wsel, name in ((sm.R_W01, "w01"), (sm.R_W11, "w11")):
                    if int(getattr(dut.dut, name).value) == 0:
                        env.queue.insert(0, acc)
                        acc = (True, wsel, 1)
                        break
        dut.clear.value = int(clear)
        if acc is not None:
            w, sel, data = acc
            dut.wr.value, dut.rd.value, dut.sel.value, dut.wdata.value = int(w), int(not w), sel, data
        else:
            dut.wr.value = dut.rd.value = 0
        env.pins()
        await ReadOnly()
        got = tuple(int(x.value) for x in regs)
        want = model.state()
        if got != want:
            diff = [f"{n}: model {a:#x} rtl {b:#x}" for n, a, b in zip(sm.FIELDS, want, got) if a != b]
            raise AssertionError(f"clock {clk}: " + "; ".join(diff))
        w = acc is not None and acc[0]
        if w:
            model_scope(acc[1], acc[2])
        r = acc is not None and not acc[0]
        sel = acc[1] if acc is not None else 0
        data = acc[2] if acc is not None else 0
        st = model.stall(w, r, sel)
        if int(dut.stall.value) != int(st):
            raise AssertionError(f"clock {clk}: stall model {st} rtl {int(dut.stall.value)} for {acc}")
        if r and not st and int(dut.rdata.value) != model.rdata(sel):
            raise AssertionError(f"clock {clk}: rdata of {sel} model {model.rdata(sel):#x} "
                                 f"rtl {int(dut.rdata.value):#x}")
        inp = dict(wr=w, rd=r, sel=sel, wdata=data, pins_in=int(dut.pins_s.value),
                   pins_pre=int(dut.pins_m.value), clear=clear)
        counts["wr"] += w and not st
        counts["rd"] += r and not st
        counts["stall"] += bool(st)
        counts["clear"] += clear
        counts["act"] += model.act
        counts["ext"] += model.act and (model.ctrl >> 5 & 3) == 2
        counts["tbl"] += model.act and (model.ctrl >> 5 & 3) == 1
        counts["rxw"] += model.act and model.wkind == 2
        # table mode, a receive-only word past its first bit, W0x != W1x: the clocks where the
        # RXW timing fix of 4d+ (every bit the bit-1 timing) is seen
        counts["tbl_rxw_wdiff"] += (model.act and (model.ctrl >> 5 & 3) == 1 and model.wkind == 2
                                    and model.tleft != 0
                                    and (model.w00 != model.w10 or model.w01 != model.w11))
        counts["rx_words"] += model.rp_v
        for f in ("lost", "serr", "under", "over"):
            counts[f] += getattr(model, f)
        counts["late"] += model.cfg_late   # clocks with FLAG.late from a refused CTRL mode switch (4f)
    dut._log.info(f"SU MODEL lockstep: {CLOCKS} clocks, {len(sm.FIELDS)} flip-flop groups equal in "
                  f"every clock; counts {counts}")
    for k in ("act", "ext", "tbl", "rxw", "rx_words", "lost", "serr", "under", "over", "stall", "clear",
              "tbl_rxw_wdiff", "late"):
        assert counts[k] > 0, f"not reached: {k} ({counts})"
