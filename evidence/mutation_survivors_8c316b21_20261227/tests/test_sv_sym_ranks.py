# 기호층의 세 class(H, M, N)에 기호를 하나씩 세워 두고 CLS 의 64 가지 순위 모두에서 line 에 나가는 차례를 핀에서 판정하는 시험
# SPDX-License-Identifier: Apache-2.0
"""docs/pblock.md, "Symbol layer pe_sym", register 0x15 CLS: {0, 0, rank N[1:0], rank M[1:0],
rank H[1:0]}: "the lower rank goes first, equal ranks in the order H, M, N".

The firmware uses the SpaceWire character settings without fill symbols, on the lane pair P4/P5.
For every value of CLS it queues one character, which goes on the line at once, and while that
is being sent one more character into the queue (class N), an FCT into class M and a data
character into class H. The bench decodes the pins with the decoder of test_pe_sym (written
from ECSS-E-ST-50-12C 5.4.3, every parity checked) and compares the order with the rule above.
Run: make COCOTB_TEST_MODULES=test_sv_sym_ranks"""
import cocotb
from cocotb.triggers import ClockCycles
from late_check import no_late_at_end

import test_pe_sym as ps
from test import Bench
from test_su_chip import GL, start_fw, wait_halt
from test_su_sym import PINS, TABLE, sym_setup, watch_pair, xq, xu, xw

BIT = 10                                # clocks a bit (DIVI)
HEAD, QUEUED, CLASS_H = 0x33, 0x44, 0x15    # the character on the line first, class N, class H


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_sym_class_ranks(dut):
    b = Bench(dut)
    await b.start()
    c = ps.spw_cfg(False)
    data = lambda v: ps.spw_value(("D", v))
    fw = (f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n" + TABLE.replace("ldi r0, 4\n", f"ldi r0, {BIT}\n", 1)
          + "        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2\n" + sym_setup(c)
          + "        ldi r0, 0x05\n        pbwrite 27, r0          ; SLNK pair_tx, sym_tx\n"
          + "        ldi r0, 0xA4\n        pbwrite CTRL, r0        ; on, table, LSB first\n" + xw(ps.A_CTRL, c.ctrl)
          + "        ldi r3, 0               ; CLS\n        ldi r5, 64\n"
          + f"round:  ldi r0, {0x80 | ps.A_CLS}\n        pbwrite 24, r0\n        pbwrite 25, r3\n"
          + xq(data(HEAD)) + xq(data(QUEUED)) + xu(2, ps.spw_value(ps.FCT)) + xu(1, data(CLASS_H))
          + f"        ldi r1, {(34 * BIT + 60) // 2}\nidle:   djnz r1, idle           ; all four are out\n"
          + "        addi r3, 1\n        djnz r5, round\n        halt\n")
    bits, stats = [], {"both": 0, "undriven": 0}
    await start_fw(b, fw)
    w = cocotb.start_soon(watch_pair(dut, bits, stats))
    await ClockCycles(dut.clk, 64 * (34 * BIT + 150))
    await wait_halt(b, timeout_us=200)
    w.cancel()
    chars, _ = ps.spw_decode(bits)
    name = {("D", HEAD): "head", ("D", QUEUED): "N", ps.FCT: "M", ("D", CLASS_H): "H"}
    line = [name.get(ch, str(ch)) for ch in chars]
    bad = []
    for cls in range(64):
        rank = {"H": cls & 3, "M": cls >> 2 & 3, "N": cls >> 4 & 3}
        want = ["head"] + sorted("HMN", key=lambda k: (rank[k], "HMN".index(k)))
        got = line[4 * cls:4 * cls + 4]
        if got != want:
            bad.append((f"rank N {rank['N']} M {rank['M']} H {rank['H']}", got[1:], want[1:]))
    dut._log.info(f"SV SYM ranks: {len(line)} characters on the pins (expected 256), 64 values of CLS, wrong order "
                  f"for {len(bad)}; first (ranks, order on the line, expected) {bad[:3]}")
    assert stats["both"] == 0 and stats["undriven"] == 0, stats
    assert len(line) == 256, len(line)
    assert not bad, f"the order on the line does not follow CLS for {len(bad)} of 64 values: {bad[:4]}"
