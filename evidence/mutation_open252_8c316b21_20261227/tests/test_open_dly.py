# 지연선이 켜지는 조건(높은 출력, 쉬지 않는 입력)과 fine 비트, 설정 순서를 칩 핀의 edge 시각에서 보는 새 시험
"""New tests for undecided mutants of the delay lines (docs/dly.md): when a line that is switched on
begins to delay ("takes effect once the line's input has been still for three clocks", "an input line
that changes at least every three clocks is never still"), and bit 6 of register 0 (fine edges)."""
import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench  # noqa: E402
from test_su_chip import FINE_SET, fine_fw, start_fw, wait_halt  # noqa: E402

TAP = 770                        # one tap of the simulation model in ps (docs/dly.md, typical corner)

HIGH_FW = """
        ldi r0, 0x1F
        wrp r0                  ; P0 to P4 high
        woe r0
        ldi r1, 20
w:      djnz r1, w
        ldi r2, 0x94            ; on, tap 20
        dlyw 0, r2
        dlyw 1, r2
        dlyw 2, r2
        dlyw 3, r2
        ldi r1, 20
x:      djnz r1, x
        ldi r2, 0
        wrp r2                  ; all five fall in one clock
        ldi r1, 20
y:      djnz r1, y
        wrp r0                  ; and rise
        ldi r1, 20
z:      djnz r1, z
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_line_of_a_high_output_turns_on(dut):
    """Output lines written on while their pins are driven high and still: the next edges, falling and
    rising, come 20 taps after those of P4, which has no line."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, 140)                            # two calibration rounds
    log = {p: [] for p in range(5)}

    async def watch(p):
        while True:
            await Edge(b.line(p))
            log[p].append((round(get_sim_time("ps")), b.level(p)))
    tasks = [cocotb.start_soon(watch(p)) for p in range(5)]
    await start_fw(b, HIGH_FW)
    await wait_halt(b)
    for t in tasks:
        t.cancel()
    last = {p: log[p][-2:] for p in log}                       # the fall and the rise
    late = {p: [(t - r, v) for (t, v), (r, _) in zip(last[p], last[4])] for p in range(4)}
    dut._log.info(f"OPEN DLY high output: ps after P4 {late}")
    assert [v for _, v in last[4]] == [0, 1], last
    assert all(late[p] == [(20 * TAP, 0), (20 * TAP, 1)] for p in range(4)), late


BUSY_FW = """
.equ LINE, {line}
start:  rxb r0
        dlyw LINE, r0           ; while the pin changes every three clocks
        nop
        nop
        nop
        nop
        capon
        rxb r0
        capoff
        halt
"""


async def cap_entries(b):
    """[(pins, clocks since the entry before)] of the default capture; an entry holds the clocks less 1."""
    n = (await b.status())[4] & 0x3F
    r = (await b.xfer([0x32, 0] + [0] * (2 * n)))[2:]          # CAP_R
    return [(p, d + 1) for p, d in zip(r[::2], r[1::2])]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_busy_input_line_stays_off(dut):
    """An input line (P0 to P3) written on while its pin changes every three clocks is never still, so it
    does not begin to delay: the capture sees it change in the same clock as P5, which has no line and
    gets the same waveform. After a pause the line delays: with tap 40 (30.8 ns) two clocks later than P5."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, 140)
    for pin in range(4):
        b.drive(pin, 0)
        b.drive(5, 0)
        await b.xfer([0x01, 0])
        await b.xfer([0x30, 1 << pin | 0x20, 0, 0])            # CAP_CFG: these two pins, every clock
        await start_fw(b, BUSY_FW.format(line=4 + pin))
        run = {"on": True, "v": 0}

        async def toggle(n):
            while run["on"]:
                await ClockCycles(dut.clk, n)
                await FallingEdge(dut.clk)
                run["v"] ^= 1
                b.drive(pin, run["v"])
                b.drive(5, run["v"])
        t = cocotb.start_soon(toggle(3))
        await b.xfer([0x20, 0xA8])                             # FIFO_W: on, tap 40; the firmware arms the capture
        await ClockCycles(dut.clk, 300)
        run["on"] = False
        await t
        busy = await cap_entries(b)
        await b.xfer([0x20, 0])                                # capoff and halt
        await wait_halt(b)
        await b.xfer([0x31])                                   # CAP_ARM
        await ClockCycles(dut.clk, 20)
        run["on"] = True
        t = cocotb.start_soon(toggle(8))
        await ClockCycles(dut.clk, 400)
        run["on"] = False
        await t
        still = await cap_entries(b)
        await b.xfer([0x33])                                   # CAP_STOP
        both = 1 << pin | 0x20
        dut._log.info(f"OPEN DLY busy input P{pin}: {busy[:6]} then {still[:6]}")
        assert len(busy) == 32 and all(p & both in (0, both) and (k == 0 or d == 3) for k, (p, d) in enumerate(busy)), (pin, busy)
        assert len(still) == 32 and [d for _, d in still[1:]] == [2, 6] * 15 + [2], (pin, still)
        assert all((p >> 5 & 1) != (p >> pin & 1) for p, _ in still[::2]), (pin, still)
        b.drive(pin, None)
        b.drive(5, None)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_fine_bit_and_order_of_the_settings(dut):
    """The data changes of test_su_chip.test_su_chip_fine_edges (units of 25/3 half clocks) are on the
    166.667 ns grid within 1 ns only with bit 6 of register 0, also when the delay line registers are
    written after the Protocol Block's fine setting. With bit 6 clear they are up to 6.67 ns off."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, 140)
    fw = fine_fw(0x03)
    go = "        ldi r0, 0x84\n        pbwrite CTRL, r0\n"
    assert fw.startswith(FINE_SET) and fw.count(go) == 1
    cases = {"lines last": fw[len(FINE_SET):].replace(go, FINE_SET + go),
             "bit 6 clear": fw.replace("ldi r1, 0xC0", "ldi r1, 0x80")}
    assert cases["bit 6 clear"] != fw
    bit, spread = 500000 / 3, {}
    for key, text in cases.items():
        ts = []

        async def watch():
            while True:
                await Edge(b.line(0))
                ts.append(get_sim_time("ps"))
        w = cocotb.start_soon(watch())
        await start_fw(b, text)
        await wait_halt(b)
        w.cancel()
        e = [t for p, t in zip(ts, ts[1:]) if 150000 <= t - p <= 180000]
        ph = sorted((t - e[0]) % bit for t in e)
        gap = max([y - x for x, y in zip(ph, ph[1:])] + [ph[0] + bit - ph[-1]])
        spread[key] = (len(e), round(bit - gap))
    dut._log.info(f"OPEN DLY fine: (changes, spread in ps against the grid) {spread}")
    assert all(n >= 20 for n, _ in spread.values()) and spread["lines last"][1] <= 1000, spread
    assert spread["bit 6 clear"][1] >= 6000, spread
