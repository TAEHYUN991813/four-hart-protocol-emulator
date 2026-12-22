# late flag 가 선 twait 마다 기한 초과가 대기(호스트 FIFO, 핀) 때문인지 계산 경로 때문인지 가르는 RTL 전용 진단
# SPDX-License-Identifier: Apache-2.0
"""LATE_TRACE=1 make ... : the decorators of late_check.py start a Tracer beside every test.
RTL only (it reads u_core and u_core1; harts 2 and 3 are those of core 1). For each hart it follows the instruction of every own clock
and, at every twait that arrives with the timer already at 0 (the event that sets the late
flag, src/pe_core.v SYS_TWAIT), logs one line:

  LATE_TRACE hart=H t=<ns> twait_pc=<pc> elapsed=E period=P blocked=B (<kind>@<pc>:<n> ...) -> blocked|computed

All counts are clocks of that hart (one in two clocks of the chip) since the timer was last
loaded (tset, tsetr, or the twait before). P is how long the timer took to reach 0, E how
long the hart took to reach this twait, B how many of those clocks it stood at a blocking
instruction (host: rxb/txb with the FIFO empty or full; pin: waitp; pel: plaunch; eth).
"blocked" means E - B < P: without the wait the twait would have been in time, so the
host or the other device set its length. "computed" means the instructions alone took
longer than the period. At most LATE_TRACE_MAX lines per hart and kind (default 12); the
totals of both kinds are logged when the test ends, and with the trace on a test fails if
it had a "computed" one (late_check.py). LATE_TRACE_MS stops the trace after that many
ms of simulated time (the trace costs a callback per clock)."""
import os

import cocotb
from cocotb.triggers import RisingEdge
from cocotb.utils import get_sim_time

ON = os.environ.get("LATE_TRACE", "") not in ("", "0")
MAX = int(os.environ.get("LATE_TRACE_MAX", "12"))
STOP_MS = float(os.environ.get("LATE_TRACE_MS", "0"))
KIND = {0x8: "pin", 0xB: "host", 0xC: "pel"}


class Hart:
    def __init__(self):
        self.pc = None       # pc of the hart's last clock
        self.e = 0           # clocks since the timer was loaded
        self.p = None        # clocks until the timer was first seen at 0
        self.blocks = {}     # (kind, pc) -> clocks spent standing there
        self.at_twait = None
        self.n = {"blocked": 0, "computed": 0}


class Tracer:
    def __init__(self, dut, name):
        self.dut, self.name = dut, name
        self.harts = [Hart(), Hart(), Hart(), Hart()]
        self.task = cocotb.start_soon(self.run())

    def stop(self):
        """End the trace; the number of late twaits of the kind "computed", both harts."""
        self.task.cancel()
        h = self.harts
        self.dut._log.info(f"LATE_TRACE_TOTAL {self.name} " + " ".join(
            f"hart{k} blocked={s.n['blocked']} computed={s.n['computed']}" for k, s in enumerate(h)))
        return sum(s.n["computed"] for s in h)

    async def run(self):
        dut, harts = self.dut, self.harts
        cores = []
        for base, core in ((0, dut.user_project.u_core), (2, dut.user_project.u_core1)):
            cores.append((base, core, [(core.pc0_q, core.tmr0_q), (core.pc1_q, core.tmr1_q)]))
        edge = RisingEdge(dut.clk)
        while True:
            await edge
            if STOP_MS and get_sim_time("ms") > STOP_MS:
                return
            for base, core, sig in cores:
                self.step(base, core, sig)

    def step(self, base, core, sig):
        dut, harts = self.dut, self.harts
        try:
            if not int(core.exec.value):
                return
            h = int(core.slot.value)
            ins = int(core.ins.value)
            pc, tmr = int(sig[h][0].value), int(sig[h][1].value)
        except ValueError:
            return
        h += base
        s = harts[h]
        op, stood = ins >> 12, pc == s.pc
        s.pc = pc
        twait = op == 0 and ins & 15 == 2
        if op in (0x9, 0xA):          # tset, tsetr: the timer is loaded in this clock
            s.e, s.p, s.blocks, s.at_twait = 0, None, {}, None
            return
        s.e += 1
        if tmr == 0 and s.p is None:
            s.p = s.e - 1
        if stood and not twait:
            kind = KIND.get(op, "eth" if op == 0 else "loop")
            s.blocks[(kind, pc)] = s.blocks.get((kind, pc), 0) + 1
        if twait and tmr == 0 and s.at_twait != pc:
            b = sum(s.blocks.values())
            verdict = "blocked" if s.e - 1 - b < s.p else "computed"
            s.n[verdict] += 1
            if s.n[verdict] <= MAX:
                where = " ".join(f"{k}@{a}:{n}" for (k, a), n in sorted(s.blocks.items(), key=lambda x: -x[1])[:4])
                dut._log.info(f"LATE_TRACE hart={h} t={get_sim_time('ns'):.0f} twait_pc={pc} elapsed={s.e - 1} "
                              f"period={s.p} blocked={b} ({where}) -> {verdict}")
        if twait:
            s.at_twait = pc
            if tmr <= 1:  # this twait ends at the next prescaler tick and loads the timer
                s.e, s.p, s.blocks = 0, None, {}
        else:
            s.at_twait = None


def start(dut, name):
    return Tracer(dut, name) if ON else None
