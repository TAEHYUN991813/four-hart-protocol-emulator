# 공유 SRAM 의 차례(호스트, 줄 단위, hart)와 양보 표시(steal), 받은 길이를 칩 핀에서 보는 새 시험
"""New tests for undecided mutants around the shared SRAM (docs/architecture.md, "Host interface" and the
notes on `ld`/`st`; docs/host_read_steal.md): when a hart has to wait for the SRAM port, the sticky
steal flag that records it, `rxbytes` above 127."""
import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

from test import Bench, assemble  # noqa: E402
from test_core1 import load0, load1  # noqa: E402
from test_open_line import SEND, pin_rows, stretches  # noqa: E402
from test_su_chip import mem, start_fw, wait_halt  # noqa: E402
from test_su_linemode import LINE_W, RX_DATA, RX_FW, bits_of, eth_w, send_nrz  # noqa: E402

DATA_R, DATA_R1, DATA_RD, DATA_RD1 = 0x13, 0x17, 0x18, 0x1C
LOAD = "\n".join(f"        ld r{k % 6}, {0x10 + k % 8:#x}" for k in range(200))
CORE = """
start:
{one}
        jmp start
hart1:
{two}
        jmp hart1
"""


async def steal(b):
    """The steal flag in STATUS and in STATUS2 (one flag for both cores)."""
    a = [(await b.xfer([c] + [0] * 7))[7] >> 5 & 1 for c in (0x03, 0x05)]
    assert a[0] == a[1], a
    return a[0]


async def four_harts(b, two):
    """Harts 0 and 2 load in every tick, harts 1 and 3 run `two`; the steal flag is 0 after the start."""
    w, lab = assemble(CORE.format(one=LOAD, two=two))
    await b.xfer([0x01, 0])
    await load0(b, w)
    await load1(b, w)
    h = lab["hart1"]
    await b.xfer([0x02, h >> 8, h & 0xFF])                     # START1 and START3
    await b.xfer([0x04, h >> 8, h & 0xFF])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 0x1B])
    await ClockCycles(b.dut.clk, 50)
    assert await steal(b) == 0


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_host_reads_beside_one_loading_hart(dut):
    """In each core one hart loads in every tick and the other runs code without `ld` or `st`: its edges
    are free, so host reads of both cores are read ahead and no hart waits (steal flag 0). Commands
    that read no SRAM never ask for the port. The reads start at both phases of the harts' clocks.
    (only: pe_core, pe_hostif, project, pe_shm)"""
    b = Bench(dut)
    await b.start()
    pat = [0x33, 0x5A, 0xC3, 0x0F, 0x01, 0x7E]
    await b.xfer([0x12, 0xC0] + pat)                           # DATA_W, core 0 and core 1
    await b.xfer([0x16, 0xC0] + pat[::-1])
    await four_harts(b, "        addi r0, 1\n        add r1, r0\n        mov r2, r1\n")
    for k in range(6):
        for cmd, dummy, want in ((DATA_R, 0, pat), (DATA_R1, 0, pat[::-1]), (DATA_RD, 1, pat), (DATA_RD1, 1, pat[::-1])):
            got = (await b.xfer([cmd, 0xC0] + [0] * (dummy + 6)))[2 + dummy:]
            assert got == want, (k, hex(cmd), got)
        await b.xfer([0x21, 0, 0])                             # FIFO_R of the empty FIFO
        assert await steal(b) == 0, f"a hart waited in round {k}"
        await ClockCycles(dut.clk, 37)


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_steal_flag_rises_and_stays(dut):
    """All four harts load in every tick: a host read of either core takes an edge from a hart, the flag
    rises, stays while nothing more is read, and only a soft reset clears it.
    (only: pe_core, pe_hostif, project)"""
    b = Bench(dut)
    await b.start()
    for cmd in (DATA_R, DATA_R1):
        await four_harts(b, LOAD)
        await b.xfer([cmd, 0xC0] + [0] * 6)
        assert await steal(b) == 1, hex(cmd)
        await ClockCycles(dut.clk, 1001)
        assert await steal(b) == 1, "the flag is sticky"
        await b.xfer([0x01, 4])
        assert await steal(b) == 0, "a soft reset clears the flag"


BURST = """
start:  ldi r5, 100
q:      djnz r5, q
{loads}
        halt
"""


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_word_in_the_buffer_needs_no_slot(dut):
    """docs/host_read_steal.md: "a host read of a word held in that buffer needs no access", and the
    buffer changes only when the next word is asked for, from the 7th bit of the address byte on. The
    buffer holds the word after a first host read; then both harts of the core load in every tick for
    a while that starts before, in and after the second read: its steal flag stays 0 in every place.
    (only: project, pe_hostif, pe_shm)"""
    b = Bench(dut)
    await b.start()
    pat = [0x33, 0x5A, 0xC3, 0x0F, 0x01, 0x7E]
    w, _ = assemble(BURST.format(loads="        ld r0, 0x10\n" * 60))
    await load0(b, w)
    await load1(b, w)
    await b.xfer([0x12, 0xC0] + pat)
    await b.xfer([0x16, 0xC0] + pat[::-1])
    for cmd, run, want in ((DATA_R1, 0x18, pat[::-1]), (DATA_R, 0x03, pat)):
        for wait in range(20, 260, 10):
            await b.xfer([0x01, 4])
            assert (await b.xfer([cmd, 0xC2, 0]))[2] == want[2]    # reads one word ahead: 0xC4
            await b.xfer([0x01, run])
            await ClockCycles(dut.clk, wait)
            assert (await b.xfer([cmd, 0xC4, 0]))[2] == want[4], (hex(cmd), wait)
            assert await steal(b) == 0, f"a hart waited: {cmd:#x}, start {wait} clocks after the harts"


CHAIN = """
start:  ldi r1, 0xC0
        ldi r5, 7
a:
{loads}
        djnz r5, a
        st r1, 0x10
        halt
hart1:  ldi r1, 0xC4
        ldi r5, 7
b:
{loads}
        djnz r5, b
        st r1, 0x11
        halt
"""


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_load_that_waits_keeps_its_address(dut):
    """Both harts of a core follow a ring of eight pointers, `ld r1, [r1]` in every tick, while the host
    reads the same memory. A load that finds the port taken waits a tick and is done again (the steal
    flag shows that it happened); its register still holds the address then, so both harts end at the
    right pointer. Both cores.
    (only: project, pe_core, pe_shm)"""
    b = Bench(dut)
    await b.start()
    n = 201
    w, lab = assemble(CHAIN.format(loads="        ld r1, [r1]\n" * n))
    h = lab["hart1"]
    await load0(b, w)
    await load1(b, w)
    for cmd in (0x02, 0x04):                                   # START1 and START3
        await b.xfer([cmd, h >> 8, h & 0xFF])
    ring = [0xC1, 0xC2, 0xC3, 0xC4, 0xC5, 0xC6, 0xC7, 0xC0]
    for wr, rd, run in ((0x12, DATA_R, 0x03), (0x16, DATA_R1, 0x18)):
        await b.xfer([wr, 0x00] + [0] * 0x12)
        await b.xfer([wr, 0xC0] + ring)
        await b.xfer([0x01, 4])
        await b.xfer([0x01, run])
        for k in range(8):
            assert (await b.xfer([rd, 0xC0 + k, 0]))[2] == ring[k]
        assert await steal(b) == 1, "no load had to wait"
        await ClockCycles(dut.clk, 5000)
        got = (await b.xfer([rd, 0x10, 0, 0]))[2:]
        assert got == [0xC0 + 7 * n % 8, 0xC0 + (4 + 7 * n) % 8], (hex(rd), [hex(x) for x in got])


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_sending_beside_one_busy_hart(dut):
    """The Protocol Block reads a frame of 40 bytes at the edges that the busy hart, one `ld` or `stx`
    in nearly every tick, leaves free (those of the other hart): after the first words of the empty cache
    the busy hart never waits. Its P0 pulses are 17 and 18 ticks long as long as it does not wait. The
    busy hart is hart 1, then hart 0 after its `txframe`; the `stx` writes one word of page 1.
    (only: pe_shm, pe_core, project)"""
    b = Bench(dut)
    await b.start()
    data = [(37 * k + 11) & 0xFF for k in range(40)]
    for hart in (1, 0):
        for op in ("ld r0, 0x10", "stx r0, 1:[r2]"):
            x16 = f"        {op}\n" * 16
            busy = "        ldi r2, 0xF0\nbusy:   high 0\n" + x16 + "        low 0\n" + x16 + "        jmp busy\n"
            fw = SEND.format(pins=0xCE, ctrl="0xA4", n=len(data))
            send = "        txframe r1\n        txframe r1"
            assert send in fw
            if hart:
                fw = fw.replace(send, "        txframe r1\n        nop") + "hart1:\n" + busy
            else:
                fw = fw.replace(send, "        txframe r1\n" + busy)
            w, lab = assemble(fw)
            await b.xfer([0x01, 0])
            await b.load(w)
            await b.xfer([0x02, lab.get("hart1", 0)])
            await b.xfer([0x01, 4])
            await eth_w(b, data)
            await b.xfer([LINE_W, 0, 0x80])
            t = cocotb.start_soon(pin_rows(b, (4, 0), 2600))
            await b.xfer([0x01, 1 | hart << 1])
            rows = await t
            await Timer(1, "ns")
            fr = stretches(rows)
            assert len(fr) == 1 and [x[0] for x in fr[0][1][3::4]] == bits_of(data), fr
            p0 = [r[1][1] for r in rows]
            at = [k for k in range(1, len(p0)) if p0[k] != p0[k - 1]]
            a, z = fr[0][0], fr[0][0] + len(fr[0][1])
            pulses = [(k - a, n - k, 34 if p0[k] else 36) for k, n in zip(at, at[1:]) if n > a - 40 and k < z]
            waits = [(k, (d - w) // 2) for k, d, w in pulses if d != w]
            dut._log.info(f"OPEN MEM hart {hart}, {op}: {len(pulses)} pulses beside the frame, waits (clocks from the "
                          f"first bit, ticks) {waits}, steal {await steal(b)}")
            assert len(pulses) > 30 and sum(n for _, n in waits) <= 3 and all(n > 0 and k < 100 for k, n in waits), (hart, op, waits)


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_rxbytes_above_127(dut):
    """`rxbytes` reads the received length up to 255 and 255 for a longer frame."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    fw = RX_FW.replace("        halt\n", "        rxb r0\n        ldi r4, 0xC0\n        ldi r3, 4\nn:      rxarm\n        high 0\n        rxwait\n        low 0\n"
                       "        rxbytes r1\n        st r1, [r4]\n        addi r4, 1\n        djnz r3, n\n        halt\n")
    await start_fw(b, fw)
    await b.xfer([LINE_W, 0, 0x40])
    await b.xfer([0x20, 0])                                    # FIFO_W: go
    sizes = (127, 128, 200, 260)
    for n in sizes:
        while not int(dut.uio_out.value) & 1:
            await ClockCycles(dut.clk, 1)
        await ClockCycles(dut.clk, 20)
        await send_nrz(b, (RX_DATA * 60)[:n])
    await wait_halt(b)
    assert await mem(b, 0xC0, 4) == [min(n, 255) for n in sizes]
