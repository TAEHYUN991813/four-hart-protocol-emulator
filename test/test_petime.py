# 정적 deadline 검사기(tools/petime.py)의 판정을 RTL 의 late flag 와 대조하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run: make -B COCOTB_TEST_MODULES=test_petime NODUMP=1 (docs/petime.md).

For every sample the static checker gives a verdict per hart before the program is loaded;
the program then runs on the RTL and the sticky late flags are read from STATUS:
  PASS       the late flag of that hart must stay 0
  VIOLATION  the late flag of that hart must be 1 once the run has taken the reported path
Samples: programs written for the edges of the rule (one instruction below and at the
limit, with and without the prescaler, a loop, a call), shipped firmware as it is, and
shipped firmware changed so that it misses its period. Two tests show both sides of a
"worst-path" violation (the flag is set only when the host makes the run take that path)
and one shows an UNDECIDED program whose flag depends on a pin.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles
from late_check import late_on_purpose, late_only_by_wait, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
# PETIME_DIR: a folder with another petime.py (and peasm.py), for the control runs in
# docs/petime.md that plant an error in the checker and expect this module to fail.
sys.path.insert(0, os.environ.get("PETIME_DIR", os.path.join(HERE, "..", "tools")))
import petime  # noqa: E402
from test import Bench  # noqa: E402
from fw_host import late, load  # noqa: E402

FW = os.path.join(HERE, "..", "firmware")


def fw_text(name):
    with open(os.path.join(FW, name), encoding="utf8") as f:
        return f.read()


def before_fix(name, new, old):
    """The shipped firmware `name` with the fragment `new` put back to `old`: the text as it
    was before the deadline fix, kept here so that both sides stay under test."""
    text = fw_text(name)
    assert text.count(new) == 1, f"{name}: the fixed fragment is not there once"
    return text.replace(new, old)


# firmware/spi_master.pe before the fix: one tset before the first wait for the host.
SPI_NEW = """next:   rxb r2
        low CS
xfer:   rxb r0
        ldi r1, 8
        ldi r3, 0
        tset HALF               ; per byte: the wait for the host lies outside the period
"""
SPI_OLD = """        tset HALF
next:   rxb r2
        low CS
xfer:   rxb r0
        ldi r1, 8
        ldi r3, 0
"""
# firmware/can.pe before the fix: SOF went through the twait at tdrv.
CAN_NEW = """        ldi r6, 0xFF            ; SOF: r2 bit 7 is 1 here
        xor r6, r2
        jmp tdr1
txst:"""
CAN_OLD = "txst:"
# firmware/mil1553.pe before the fix: mode codes from 16 on took two instructions more.
MIL_NEW = """        addi r6, 0xF0           ; C = 1 from code 16 on
        ldi r6, 0
        rlc r6
        ldi r5, 4
        and r5, r1
        ret
"""
MIL_OLD = """        ldi r0, 0x10
        and r6, r0
        jz nw1
        ldi r6, 1
        jmp nw1
"""


def nops(n):
    return "\n".join(["        nop"] * n)


# name, text, expected verdict of hart 0. Each loops for ever or halts; none needs the host.
EDGE = [
    # tset P to the first twait: P - 1 instructions fit.
    ("first_fit", f"tset 4\n{nops(3)}\ntwait\nhalt", "PASS"),
    ("first_over", f"tset 4\n{nops(4)}\ntwait\nhalt", "VIOLATION"),
    # twait to twait in a loop: the jmp counts.
    ("loop_fit", f"tset 5\nl: twait\n{nops(3)}\njmp l", "PASS"),
    ("loop_over", f"tset 5\nl: twait\n{nops(4)}\njmp l", "VIOLATION"),
    # Prescaler: the period is 3 units of 4 ticks, so 11 instructions fit.
    ("pre_fit", f"tpre 2\ntset 3\nl: twait\n{nops(10)}\njmp l", "PASS"),
    ("pre_over", f"tpre 2\ntset 3\nl: twait\n{nops(11)}\njmp l", "VIOLATION"),
    # A counted loop between two twaits: ldi + K djnz + jmp.
    ("djnz_fit", "tset 20\nl: twait\nldi r0, 17\nd: djnz r0, d\njmp l", "PASS"),
    ("djnz_over", "tset 20\nl: twait\nldi r0, 18\nd: djnz r0, d\njmp l", "VIOLATION"),
    # The period from registers, and a subroutine.
    ("tsetr_call_fit", "ldi r1, 0\nldi r2, 8\ntsetr r1, r2\nl: twait\ncall f\njmp l\n"
                       f"f: {nops(4).strip()}\nret", "PASS"),
    ("tsetr_call_over", "ldi r1, 0\nldi r2, 8\ntsetr r1, r2\nl: twait\ncall f\njmp l\n"
                        f"f: {nops(5).strip()}\nret", "VIOLATION"),
    # The period from registers known only as a range: a pin value raised to at least 5,
    # so 4 instructions fit (the RTL run takes the lowest period, 5, while the pins are 0).
    ("tsetr_range_fit", "ldi r6, 0\nl: gpi r7\ncmpi r7, 5\njnc ok\nldi r7, 5\n"
                        f"ok: tsetr r6, r7\n{nops(4)}\ntwait\njmp l", "PASS"),
    # No period set: the timer is 0 after a soft reset.
    ("no_tset", "twait\nhalt", "VIOLATION"),
    # Period 1: nothing fits between two twaits, but twait after twait does.
    ("period1_fit", "tset 1\nl: twait\ntwait\ntwait\nhalt", "PASS"),
    ("period1_over", "tset 1\ntwait\nnop\ntwait\nhalt", "VIOLATION"),
]


async def run_and_compare(dut, b, name, text, harts, expect, defines=None, data=None,
                          host=None, clocks=4000, kind=None):
    """Static verdict first, then the RTL. `expect` is {hart: verdict}; `host` feeds and
    drains the FIFOs while the program runs."""
    res = petime.analyse(text, defines, data, data_default=0, harts=sorted(expect))
    verdicts = {h: r["verdict"] for h, r in res["harts"].items()}
    assert verdicts == expect, f"{name}: static verdict {verdicts}, expected {expect}"
    await load(b, text, harts, defines, data)
    if host:
        await host(b)
    await ClockCycles(dut.clk, clocks)
    flags = await late(b)
    if kind:
        assert res["kind"] == kind, f"{name}: violation kind {res['kind']}, expected {kind}"
    for h, v in verdicts.items():
        want = {"PASS": 0, "VIOLATION": 1}[v]
        assert flags[h] == want, f"{name}: hart {h} is {v} but the RTL late flag is {flags[h]}"
    dut._log.info(f"PETIME {name}: static {verdicts}, RTL late flags {flags}")
    return res


@cocotb.test(timeout_time=100, timeout_unit="ms")
# programs with the verdict VIOLATION are run to set the flag; the test compares the flag with the verdict
@late_on_purpose
async def test_petime_edges(dut):
    """Fourteen programs at the edges of the rule: the verdict flips with one instruction
    and the RTL late flag flips with it."""
    b = Bench(dut)
    await b.start()
    for name, text, verdict in EDGE:
        await run_and_compare(dut, b, name, text, 1, {0: verdict},
                              kind="every-run" if verdict == "VIOLATION" else None)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_petime_firmware_pass(dut):
    """Shipped firmware the checker passes: uart.pe (both harts, bytes both ways) and
    apa102.pe at HALF 5 (three LED frames). No late flag."""
    b = Bench(dut)
    await b.start()

    async def uart_traffic(b):
        from test import uart_send
        for v in (0x55, 0xA3, 0x00, 0xFF):
            await b.send([v])
            await uart_send(b, 1, v ^ 0xFF, 50 * 40000)
        assert await b.recv(4) == [0xAA, 0x5C, 0xFF, 0x00]

    b.drive(1, 1)
    await run_and_compare(dut, b, "uart.pe", fw_text("uart.pe"), 3, {0: "PASS", 1: "PASS"},
                          host=uart_traffic)
    b.drive(1, None)

    async def leds(b):
        await b.send([3] + [0xE5, 1, 2, 3, 0xFF, 0x80, 0x40, 0x20, 0x01, 0xAA, 0x55, 0x00])
        assert await b.recv(1) == [3]

    await run_and_compare(dut, b, "apa102.pe HALF 5", fw_text("apa102.pe"), 1, {0: "PASS"},
                          data={0: 5}, host=leds)


@cocotb.test(timeout_time=200, timeout_unit="ms")
# programs with the verdict VIOLATION are run to set the flag; the test compares the flag with the verdict
@late_on_purpose
async def test_petime_firmware_violations(dut):
    """Shipped firmware made too fast: the checker rejects each, and the RTL sets the flag.
    apa102.pe at HALF 4 (docs/led.md says the same), uart.pe with a bit of 2 ticks,
    spi_master.pe with a half period of 3 ticks."""
    b = Bench(dut)
    await b.start()

    async def leds(b):
        await b.send([1, 0xE5, 1, 2, 3])
        assert await b.recv(1) == [1]

    res = await run_and_compare(dut, b, "apa102.pe HALF 4", fw_text("apa102.pe"), 1,
                                {0: "VIOLATION"}, data={0: 4}, host=leds, kind="worst-path")
    lines = [t["line"] for t in res["harts"][0]["twaits"] if t["cls"] == "late"]
    dut._log.info(f"PETIME apa102.pe HALF 4: late twait at source line(s) {lines}")

    async def one_byte(b):
        await b.send([0x5A])

    await run_and_compare(dut, b, "uart.pe BIT 2", fw_text("uart.pe"), 1, {0: "VIOLATION"},
                          defines={"BIT": 2, "BIT15": 3}, host=one_byte, kind="every-run")

    async def one_transfer(b):
        await b.send([1, 0x3C])
        await b.recv(1)

    await run_and_compare(dut, b, "spi_master.pe HALF 3", fw_text("spi_master.pe"), 1,
                          {0: "VIOLATION"}, defines={"HALF": 3}, host=one_transfer, kind="every-run")


@cocotb.test(timeout_time=200, timeout_unit="ms")
# programs with the verdict VIOLATION are run to set the flag; the test compares the flag with the verdict
@late_on_purpose
async def test_petime_worst_path_spi_master(dut):
    """spi_master.pe. Before the fix it was a worst-path VIOLATION: the period was set
    once, so the first twait after a wait for the host came after it had run out. The RTL
    shows both sides: flag 0 after one transfer whose bytes were in the FIFO before the
    hart started (no wait for the host inside a period), 1 once the host starts a second
    one. As shipped the period is set for every byte after the host's byte has arrived:
    PASS, and the flag stays 0 after the same two transfers."""
    b = Bench(dut)
    await b.start()
    for name, text, want in (("before the fix", before_fix("spi_master.pe", SPI_NEW, SPI_OLD), 1),
                             ("as shipped", fw_text("spi_master.pe"), 0)):
        res = petime.analyse(text, harts=[0])
        assert (res["verdict"], res["kind"]) == (("VIOLATION", "worst-path") if want else ("PASS", None)), res
        await load(b, text, 0)
        await b.send([2, 0x12, 0x34])                   # in the FIFO while the hart is stopped
        await b.xfer([0x01, 1])
        await b.recv(2)
        await ClockCycles(dut.clk, 500)
        one = (await late(b))[0]
        await b.send([1, 0x56])
        await b.recv(1)
        two = (await late(b))[0]
        assert (one, two) == (0, want), f"spi_master.pe {name}: late flag after one transfer {one}, after two {two}"
        dut._log.info(f"PETIME spi_master.pe {name}: {res['verdict']}; RTL late flag {one} after one "
                      f"transfer, {two} after the second")


@cocotb.test(timeout_time=200, timeout_unit="ms")
# programs with the verdict VIOLATION are run to set the flag; the test compares the flag with the verdict
@late_on_purpose
async def test_petime_worst_path_can_tx(dut):
    """can.pe (hart 1). Before the fix it was a worst-path VIOLATION at its `tdrv: twait`:
    the idle loop ends with a waitp.to that has used the period up, and the first twait of
    a transmission followed without a new tset. RTL: flag 0 while the bus idles, 1 after
    one frame is sent. As shipped, SOF does not pass that twait: no late twait is found
    (the verdict is UNDECIDED, the host FIFO lies inside two periods) and the flag stays 0
    after the same frame."""
    b = Bench(dut)
    await b.start()
    for name, text, want in (("before the fix", before_fix("can.pe", CAN_NEW, CAN_OLD), 1),
                             ("as shipped", fw_text("can.pe"), 0)):
        res = petime.analyse(text, harts=[1])
        late_tw = [t for t in res["harts"][1]["twaits"] if t["cls"] == "late"]
        if want:
            assert res["verdict"] == "VIOLATION" and late_tw and all(t["timeout"] for t in late_tw), res
        else:
            assert res["verdict"] == "UNDECIDED" and not late_tw, res
            assert set(res["reasons"]) <= {"host-fifo", "merged-paths"}, res["reasons"]
        await load(b, text, 2)
        await ClockCycles(dut.clk, 3 * 2200 * 2)        # three idle periods
        idle = (await late(b))[1]
        await b.send([0x02, 0x24, 0x60])                # ID 0x123, DLC 0
        await ClockCycles(dut.clk, 4 * 2200 * 2)
        sent = (await late(b))[1]
        assert (idle, sent) == (0, want), f"can.pe {name}: late flag idle {idle}, after a frame {sent}"
        dut._log.info(f"PETIME can.pe {name}: {res['verdict']}, late twait at line(s) "
                      f"{[t['line'] for t in late_tw]}; RTL late flag {idle} while idle, {sent} after "
                      "the first transmission")


@cocotb.test(timeout_time=200, timeout_unit="ms")
# the sample's flag depends on how long the pin wait lasts; the test compares it with the verdict
@late_only_by_wait
async def test_petime_undecided_depends_on_pin(dut):
    """A waitp between two twaits: UNDECIDED (pin-wait), PASS under --wait-max 10. The RTL
    flag is 0 while the pin answers at once and 1 after the pin has kept the hart waiting
    for longer than the period."""
    b = Bench(dut)
    await b.start()
    text = "tset 50\nl: twait\nwaitp 0, 0\njmp l"
    res = petime.analyse(text, harts=[0])
    assert res["verdict"] == "UNDECIDED" and res["reasons"] == ["pin-wait"], res
    assert petime.analyse(text, harts=[0], wait_max=10)["verdict"] == "PASS"
    b.drive(0, 0)
    await load(b, text, 1)
    await ClockCycles(dut.clk, 2000)
    fast = (await late(b))[0]
    b.drive(0, 1)
    await ClockCycles(dut.clk, 300)                 # 150 ticks, three periods
    b.drive(0, 0)
    await ClockCycles(dut.clk, 300)
    slow = (await late(b))[0]
    b.drive(0, None)
    assert (fast, slow) == (0, 1), f"late flag {fast} with a quick pin, {slow} after a slow one"
    dut._log.info("PETIME waitp between twaits: UNDECIDED (pin-wait), PASS with --wait-max 10; "
                  "RTL late flag 0 with a quick pin, 1 after a slow one")


@cocotb.test(timeout_time=200, timeout_unit="ms")
# programs with the verdict VIOLATION are run to set the flag; the test compares the flag with the verdict
@late_on_purpose
async def test_petime_worst_path_mil1553_mode_code(dut):
    """mil1553.pe, hart 1 (RT). Before the fix the checker found one path from `tset RTDLY`
    (50 ticks) to the `twait` before the answer that was 50 instructions long: a mode
    command through subaddress 31 with a mode code of 16 or more. The RTL agreed: the late
    flag stayed 0 after mode code 2 through subaddress 31 (48 instructions) and was 1 after
    mode code 16. As shipped both harts are PASS and the flag stays 0 after both."""
    from test_mil1553 import RBCR, RCMD, RME, RMERR, RRSP, RTADR, RTXN, RTXP, RWERR, ModelBC, Pair, command, start
    b, bus, _ = await start(dut, 2)
    bc = ModelBC(bus, Pair(b, RTXP, RTXN))
    for name, text, want in (("before the fix", before_fix("mil1553.pe", MIL_NEW, MIL_OLD), 1),
                             ("as shipped", fw_text("mil1553.pe"), 0)):
        res = petime.analyse(text, data_default=0)
        tw = [t for t in res["harts"][1]["twaits"] if t["cls"] == "late"]
        if want:
            assert res["harts"][0]["verdict"] == "PASS" and len(tw) == 1, res["harts"]
            seg = tw[0]["segment"]
            assert (seg["instructions"], seg["period"], tw[0]["kind"]) == (50, 50, "worst-path"), tw
        else:
            assert {h: r["verdict"] for h, r in res["harts"].items()} == {0: "PASS", 1: "PASS"}, res["harts"]
        await load(b, text, 2, data={RTADR: 5, RME: 0, RBCR: 0, RCMD: 0, RRSP: 0, RWERR: 0, RMERR: 0})
        await ClockCycles(dut.clk, 200)
        r2, words2, _ = await bc.message(command(5, 1, 31, 2))
        after2 = (await late(b))[1]
        r16, words16, _ = await bc.message(command(5, 1, 31, 16))
        after16 = (await late(b))[1]
        assert r2 is not None and r16 is not None, "the RT did not answer"
        assert (after2, after16) == (0, want), \
            f"mil1553.pe {name}: late flag after mode code 2: {after2}, after 16: {after16}"
        dut._log.info(f"PETIME mil1553.pe {name}: {res['verdict']}; RTL late flag {after2} after mode "
                      f"code 2 (response {r2:.2f} us), {after16} after mode code 16 (response {r16:.2f} us)")
