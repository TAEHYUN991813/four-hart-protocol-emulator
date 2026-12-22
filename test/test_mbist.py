# MBIST(pe_mbist)를 PDK SRAM 모델에서 통과시키고, 결함 주입 모델에서 첫 실패를 파이썬 기준 모델과 비교하는 cocotb 시험
# Run with test/Makefile.mbist (MODEL=pdk or MODEL=fault); each test runs on one of the two.
import os
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import march_model as mm  # noqa: E402

MODEL = os.environ.get("MBIST_MODEL", "pdk")
PDK = MODEL == "pdk"
WORDS = [1024, 512, 512, 1024, 512]  # macro numbers of docs/mbist.md
OPS = {0: 10, 1: 22}  # operations per word: March C-, March SS


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.rst_n.value = 0
    dut.start.value = 0
    dut.cfg.value = 0
    dut.f_men.value = 0
    await ClockCycles(dut.clk, 3)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)


async def read_result(dut):
    b = []
    for i in range(12):
        dut.rd_idx.value = i
        await Timer(1, unit="ns")
        b.append(int(dut.rd_byte.value))
    syn = (b[5] << 8) | b[6]
    return {
        "busy": b[0] >> 7, "done": (b[0] >> 6) & 1, "fail": bool((b[0] >> 5) & 1),
        "alg": (b[0] >> 4) & 1, "allbg": (b[0] >> 3) & 1, "mac": b[0] & 7,
        "count": (b[1] << 8) | b[2], "el": b[3] >> 5, "op": (b[3] >> 2) & 7,
        "addr": ((b[3] & 3) << 8) | b[4], "syn": syn, "bg": b[7] >> 5, "bit": b[7] & 15,
        "cycles": ((b[8] & 3) << 16) | (b[9] << 8) | b[10], "id": b[11],
    }


async def run_mbist(dut, mac, alg, allbg):
    await FallingEdge(dut.clk)
    dut.cfg.value = (alg << 4) | (int(allbg) << 3) | mac
    dut.start.value = 1
    await FallingEdge(dut.clk)
    dut.start.value = 0
    assert int(dut.busy.value) == 1, "start was not taken"
    await RisingEdge(dut.done)
    await FallingEdge(dut.clk)
    return await read_result(dut)


def macro(dut, mac):
    return getattr(dut, f"u_m{mac}")


async def load_fault(dut, mac, f):
    for m in range(5):
        h = macro(dut, m)
        ff = f if m == mac else mm.Fault(mm.NONE)
        h.f_kind.value = ff.kind
        h.f_a.value = ff.a
        h.f_b.value = ff.b
        h.f_a2.value = ff.a2
        h.f_b2.value = ff.b2
        h.f_v.value = ff.v
        h.f_load.value = 0
    await Timer(1, unit="ns")
    for m in range(5):
        macro(dut, m).f_load.value = 1
    await Timer(1, unit="ns")


def check_rules(dut):
    assert int(dut.reset_clk.value) > 0, "no clock edge seen with reset low"
    assert int(dut.reset_err.value) == 0, f"BIST pins not 0 at {int(dut.reset_err.value)} edges in reset"
    assert int(dut.rule_err.value) == 0, f"datasheet rule around A_BIST_EN broken {int(dut.rule_err.value)} times"
    assert int(dut.x_err.value) == 0, f"{int(dut.x_err.value)} reads returned X"


async def func_rw(dut, mac, pairs):
    """Write and read back words through the functional port of one macro."""
    await FallingEdge(dut.clk)
    dut.f_men.value = 1 << mac
    dut.f_ren.value = 0
    dut.f_wen.value = 1
    for a, d in pairs:
        dut.f_addr.value = a
        dut.f_din.value = d
        await FallingEdge(dut.clk)
    dut.f_wen.value = 0
    dut.f_ren.value = 1
    for a, d in pairs:
        dut.f_addr.value = a
        await FallingEdge(dut.clk)
        got = int(macro(dut, mac).A_DOUT.value)
        assert got == d, f"functional read of macro {mac} word {a}: {got:#06x}, wrote {d:#06x}"
    dut.f_men.value = 0
    dut.f_ren.value = 0


def compare(got, exp, what):
    keys = ["fail", "count"] + (["el", "op", "addr", "syn", "bit", "bg"] if exp["fail"] else [])
    bad = {k: (got[k], exp[k]) for k in keys if got[k] != exp[k]}
    assert not bad, f"{what}: RTL differs from tools/march_model.py (RTL, model): {bad}"
    assert got["cycles"] == 4 + exp["ops"], f"{what}: {got['cycles']} clocks, expected {4 + exp['ops']}"


def row(name, mac, alg, allbg, got):
    where = (f"element {got['el']} op {got['op']} bg {got['bg']} addr {got['addr']} "
             f"syn {got['syn']:#06x} bit {got['bit']} count {got['count']}") if got["fail"] else "-"
    return (f"ROW {name} | macro {mac} ({WORDS[mac]}) | {'SS' if alg else 'C-'} {'5bg' if allbg else '1bg'} | "
            f"{'FAIL' if got['fail'] else 'pass'} | {where} | {got['cycles']} clocks")


async def fault_case(dut, name, mac, f, alg, allbg):
    await load_fault(dut, mac, f)
    got = await run_mbist(dut, mac, alg, allbg)
    exp = mm.expect(WORDS[mac], f, alg, allbg)
    dut._log.info(row(name, mac, alg, allbg, got) + f" | model {'FAIL' if exp['fail'] else 'pass'} | {f}")
    compare(got, exp, f"{name} {f}")
    check_rules(dut)
    return got


# ------------------------------------------------------------------ PDK model

@cocotb.test(skip=not PDK)
async def test_pdk_pass_all(dut):
    """Both algorithms with five backgrounds pass on every macro of the PDK model, in
    4 + ops x words x 5 clocks, while the functional port keeps reading; the functional
    port works again afterwards."""
    await setup(dut)
    for mac in range(5):
        for alg in (0, 1):
            await FallingEdge(dut.clk)
            dut.f_men.value = 0x1F  # every macro read at every edge through its functional port
            dut.f_ren.value = 1
            dut.f_addr.value = 0
            got = await run_mbist(dut, mac, alg, True)
            dut.f_men.value = 0
            dut.f_ren.value = 0
            dut._log.info(row("pdk", mac, alg, True, got))
            check_rules(dut)
            assert not got["fail"] and got["count"] == 0, f"macro {mac} alg {alg}: {got}"
            assert got["cycles"] == 4 + OPS[alg] * WORDS[mac] * 5, got
            assert got["mac"] == mac and got["alg"] == alg and got["done"] == 1 and got["busy"] == 0
            await func_rw(dut, mac, [(0, 0x1234), (WORDS[mac] - 1, 0xBEEF), (WORDS[mac] // 2 + 3, 0x0F0F)])


@cocotb.test(skip=not PDK)
async def test_pdk_single_background(dut):
    """The solid background alone: 4 + 10 x 512 clocks for March C- on a 512-word macro."""
    await setup(dut)
    got = await run_mbist(dut, 2, 0, False)
    dut._log.info(row("pdk", 2, 0, False, got))
    assert not got["fail"] and got["cycles"] == 4 + 10 * 512
    check_rules(dut)


@cocotb.test(skip=not PDK)
async def test_start_rules(dut):
    """A start with a macro number of 5 to 7 does nothing, a start while busy is ignored,
    done falls at a start; byte 11 reads 0x4D."""
    await setup(dut)
    for mac in (5, 6, 7):
        await FallingEdge(dut.clk)
        dut.cfg.value = mac
        dut.start.value = 1
        await FallingEdge(dut.clk)
        dut.start.value = 0
        assert int(dut.busy.value) == 0, f"start with macro {mac} was taken"
    await FallingEdge(dut.clk)
    dut.cfg.value = 1
    dut.start.value = 1
    await FallingEdge(dut.clk)
    dut.cfg.value = (1 << 4) | 3  # March SS on macro 3, while busy
    await ClockCycles(dut.clk, 5)
    dut.start.value = 0
    await RisingEdge(dut.done)
    await FallingEdge(dut.clk)
    r = await read_result(dut)
    assert r["mac"] == 1 and r["alg"] == 0 and r["cycles"] == 4 + 10 * 512, r
    assert r["id"] == 0x4D
    await FallingEdge(dut.clk)
    dut.cfg.value = 2
    dut.start.value = 1
    await FallingEdge(dut.clk)
    dut.start.value = 0
    assert int(dut.done.value) == 0 and int(dut.busy.value) == 1
    await RisingEdge(dut.done)
    check_rules(dut)


# ------------------------------------------------------------------ fault model

F = mm.Fault
TABLE = [
    # name, macro, fault, alg, allbg
    ("none", 0, F(mm.NONE), 1, True),
    ("SAF0 last word bit 15", 0, F(mm.SAF, 1023, 15, v=0), 0, False),
    ("SAF1 word 0 bit 0", 2, F(mm.SAF, 0, 0, v=1), 0, False),
    ("TF cannot rise", 1, F(mm.TF, 200, 7, v=1), 0, False),
    ("TF cannot fall", 3, F(mm.TF, 777, 3, v=0), 0, False),
    ("AF no cell", 4, F(mm.AF_NA, 300), 0, False),
    ("AF word 5 -> cell 1000", 0, F(mm.AF_MAP, 5, a2=1000), 0, False),
    ("AF word 100 also cell 101", 1, F(mm.AF_MULTI, 100, a2=101), 0, False),
    ("AF address bit 9 at 0", 3, F(mm.AF_BIT, 0, 9, v=0), 0, False),
    ("AF address bit 0 at 1", 2, F(mm.AF_BIT, 0, 0, v=1), 0, False),
    ("CFin inter", 0, F(mm.CFIN, 10, 3, 500, 3, v=1), 0, False),
    ("CFid inter, aggressor above", 1, F(mm.CFID, 10, 10, 5, 1, v=0), 0, False),
    ("CFid inter, aggressor below", 2, F(mm.CFID, 0, 9, 10, 11, v=1), 0, False),
    ("CFst inter", 4, F(mm.CFST, 50, 2, 60, 9, v=2), 0, False),
    ("CFid intra, 1 bg", 4, F(mm.CFID, 261, 11, 261, 13, v=0), 0, False),
    ("CFid intra, 5 bg", 4, F(mm.CFID, 261, 11, 261, 13, v=0), 0, True),
    ("CFst intra, 1 bg", 1, F(mm.CFST, 476, 7, 476, 11, v=0), 0, False),
    ("CFst intra, 5 bg", 1, F(mm.CFST, 476, 7, 476, 11, v=0), 0, True),
    ("DRDF, March C-", 0, F(mm.DRDF, 512, 8), 0, True),
    ("DRDF, March SS", 0, F(mm.DRDF, 512, 8), 1, False),
    ("RDF", 3, F(mm.RDF, 3, 12), 0, False),
    ("WDF, March C-", 2, F(mm.WDF, 41, 0), 0, False),
    ("WDF, March SS", 2, F(mm.WDF, 41, 0), 1, False),
    ("IRF", 1, F(mm.IRF, 511, 15), 0, False),
    ("IO bit 6 stuck 1", 4, F(mm.IO, 0, 6, v=1), 0, False),
]


@cocotb.test(skip=PDK)
async def test_fault_table(dut):
    """Every row: the RTL's result bytes equal the model's prediction (pass, or first
    failing element, op, address, syndrome, bit, background, failure count, clocks)."""
    await setup(dut)
    for name, mac, f, alg, allbg in TABLE:
        await fault_case(dut, name, mac, f, alg, allbg)


# One test per step of the algorithms; test/controls_mbist.sh removes that step from a copy
# of src/pe_mbist.v and the test must then fail (the copy misses the fault).

@cocotb.test(skip=PDK)
async def test_step_down_order(dut):
    """CFid with the aggressor above the victim: only a down element sees it with one background."""
    await setup(dut)
    got = await fault_case(dut, "down order", 1, F(mm.CFID, 10, 10, 5, 1, v=0), 0, False)
    assert got["fail"]


@cocotb.test(skip=PDK)
async def test_step_final_read(dut):
    """CFid set by a falling aggressor below the victim during down(r1,w0): only the last up(r0) reads it."""
    await setup(dut)
    got = await fault_case(dut, "final read", 2, F(mm.CFID, 0, 9, 10, 11, v=1), 0, False)
    assert got["fail"] and got["el"] == 5


@cocotb.test(skip=PDK)
async def test_step_double_read(dut):
    """DRDF: March SS's second read sees the cell the first read flipped; March C- cannot."""
    await setup(dut)
    got = await fault_case(dut, "double read", 0, F(mm.DRDF, 512, 8), 1, False)
    assert got["fail"] and got["op"] == 1
    got = await fault_case(dut, "double read, March C-", 0, F(mm.DRDF, 512, 8), 0, False)
    assert not got["fail"]


@cocotb.test(skip=PDK)
async def test_step_backgrounds(dut):
    """CFid between two bits of one word: found with five backgrounds, not with the solid one."""
    await setup(dut)
    got = await fault_case(dut, "backgrounds", 4, F(mm.CFID, 261, 11, 261, 13, v=0), 0, True)
    assert got["fail"] and got["bg"] == 2


@cocotb.test(skip=PDK)
async def test_step_final_read_top_word(dut):
    """The same coupling one word below the top word of a 512-word macro: only the last
    read of the final up(r0) sees it, and that read is compared after the sequencer has
    wrapped to element 0 (and, with five backgrounds, to the next background). The report
    must still name element 5, the top word and the background of the read (mutation
    campaign MUT6, docs/mutation.md: the wrap of the compare stage was not reached)."""
    await setup(dut)
    for allbg in (False, True):
        got = await fault_case(dut, "final read, top word", 2, F(mm.CFID, 510, 9, 511, 11, v=1), 0, allbg)
        assert got["fail"] and got["el"] == 5 and got["addr"] == 511 and got["bg"] == 0, got


@cocotb.test(skip=PDK)
async def test_step_background_0f0f(dut):
    """CFid from bit 3 to bit 7 of one word: of the five backgrounds only 0x0F0F gives the two
    bits different values (bit numbers 3 and 7 differ only in their bit 2), so the solid
    background passes and five backgrounds fail in background 3 (mutation campaign MUT6:
    the background 0x0F0F changed to 0x0F10 went unseen)."""
    await setup(dut)
    got = await fault_case(dut, "bits 3 and 7, 1 bg", 1, F(mm.CFID, 261, 3, 261, 7, v=0), 0, False)
    assert not got["fail"], got
    got = await fault_case(dut, "bits 3 and 7, 5 bg", 1, F(mm.CFID, 261, 3, 261, 7, v=0), 0, True)
    assert got["fail"] and got["bg"] == 3, got


@cocotb.test(skip=PDK)
async def test_step_upper_half(dut):
    """SAF at word 900 of a 1024-word macro: the address range follows the macro size."""
    await setup(dut)
    got = await fault_case(dut, "upper half", 3, F(mm.SAF, 900, 5, v=1), 0, False)
    assert got["fail"] and got["addr"] == 900


@cocotb.test(skip=PDK)
async def test_fault_free_all(dut):
    """The fault model without a fault passes on every macro (March C-, one background)."""
    await setup(dut)
    for mac in range(5):
        await fault_case(dut, "fault free", mac, F(mm.NONE), 0, False)
