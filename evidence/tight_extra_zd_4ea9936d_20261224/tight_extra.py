# test_sdf_tight_hold 의 _tight_run, _tight_more 뒤에 붙여 (v4 ADD4: 끝에 _tight_v4 로 4ea9936d hold_ffs 중 안 움직이던 넷도 움직임) a00336ae hold_ffs 중 안 움직이던 7개(u_sym nx/tsr/tq1, u_shm qd2, u_in_fifo mem1)와 RTL 에서 안 움직이던 u_core.polyB[14] 의 D 를 0/1 로 움직이는 추가 자극
"""_tight_extra(b): called after _tight_run(b, HOLDTIGHT) and _tight_more(b) (test/test_sdf.py).

What moves the D pins of the hold_ffs of a00336ae that the two runs leave still:
  - u_in_fifo.mem1[1]: entry 1 of core 0's host-to-core FIFO (src/pe_fifo.v), written by the
    second FIFO_W (0x20) after the write pointer was 0. A soft reset sets the pointers back to 0
    and keeps the entries, so FIFO_W 0x00, FIFO_W v, soft reset, with v = 0x02 and 0x00 in
    turn, flips bit 1 of mem1 each time (the harts are stopped: nothing pops).
  - u_sym.tq1[0], tq1[6]: the second entry of the symbol layer's transmit queue (src/pe_sym.v),
    written when a TQH write finds one entry queued (or two, with the head loaded in the same
    clock) and cleared when the head is loaded. Core 0's hart 1 keeps the queue full (STAT bit 1)
    with values that have bits 0 and 6 set.
  - u_sym.tsr[8]: the transmit shift register. With no marker, LEN[0] = 10 and parity on, a
    frame is {s[9:0], P}, so tsr[8] is loaded with s[7] and then shifted from tsr[9] (s[8]).
    The queued values have bit 7 set and bit 8 changing.
  - u_sym.nx[0], nx[9]: the second symbol of a two-symbol class H unit (TUL/TUH with more = 1,
    then TUL/TUH with more = 0), copied from hu1 when its first symbol is loaded. The second
    symbols are 0x201 and 0x1FE in turn (bits 0 and 9 set, then clear).
  - u_core.polyB[14]: the CRC polynomial register of u_hartB (pe_hart_regs), whose D is
    exec ? poly_d : polyA: it moves when the two harts of core 0 have different polynomials.
    HOLDLOOP sets 0x1021 on both (bit 14 is 0), so the RTL D of bit 14 never changes there (the
    zero-delay gate level counts changes at that D pin all the same). The symbol firmware of
    hart 1 first runs crcpoly 0x4000 while hart 0's polynomial is 0.
  - u_shm.qd2[15]: the third word of the frame buffer write queue (src/pe_shm.v). It is written
    only when three words are queued. _tight_more's RMII receive pushes one word per 8 clocks,
    which the queue writes within QAGE (7) clocks, so it never holds three. Here the same RMII
    setup runs with SPMH bit 7 (rbw: the receive writer writes every byte, a byte at an even
    position as {byte, 0}), so a word is pushed every 4 clocks while hart 0 stores and hart 1
    loads a frame buffer word on every tick: the queue fills up to four. The payload is random,
    so bit 15 of the queued words changes.
v4 ADD4 (4ea9936d): _tight_v4, called at the end of _tight_extra, moves the four hold_ffs of
4ea9936d that the runs above leave still:
  - u_dly.g_pin[0].u_in.on (on_q[4] of src/pe_dly.v): the input line of P0 is on while
    register 4 has its enable bit, the calibration is in range and P0 has been still (a line
    turns on only then). Hart 0 of core 0 writes dlyw 4 with 0x85 and 0 in turn while the bench
    holds P0 at 0. The calibration counts the taps an edge passes in one clock: with no delays
    (zero-delay gate level) it is NT, out of range, so the line never turns on there; in RTL
    (pe_dly.tap_ps) and with SDF it does.
  - u_pblock1.smpr[3]: SMP of core 1's Protocol Block; hart 2 writes it with 8 and 0 (the
    writes of _tight_more have bit 3 clear).
  - u_pblock1.tq0[3]: the head entry of core 1's transmit queue, written by a push while the
    write pointer is 0. Hart 2 pushes TXD 0x18 and 0 in turn, each followed by a TX flush (CMD
    bit 0), which sets the pointer back to 0. 0x18 has bit 3 set in either bit order.
  - start3[9]: the start PC of hart 3, set by the host's START3 with two bytes ({b1[1:0], b2});
    START3 0x02 0x00 and 0x00 0x00 in turn.
Returns (marker read of the symbol firmware, receive statuses of the RMII frames)."""
import random

import cocotb
from cocotb.triggers import ClockCycles
from cocotb.utils import get_sim_time

from test import assemble

SYM_MARK = 0x0E                  # data memory byte the symbol firmware sets to 0x5A at its end
SYM_DATA = 0xA0                  # data memory: the queue values, then the H units (DATA_W)
SYM_ORG = 200                    # program word of the symbol firmware (hart 1 of core 0)
RMII_ORG = 64                    # program word of the copy of rmii_pb.pe's owner part (hart 1)
H_SECOND = (0x201, 0x1FE)
Q_VALS = [0x3FF, 0x2C1, 0x1C1, 0x3FF, 0x0C1, 0x3FF, 0x1C1, 0x2C1]
H_UNITS = [(0x2AA, 0x201), (0x155, 0x1FE), (0x2AA, 0x201), (0x155, 0x1FE)]
# The programs are written to free words with PROG_W at a start address (below 256), not from
# word 0: a host byte takes about 120 clocks, so a program of hundreds of words would cost
# milliseconds of simulated time (and hours at gate level). The values come from the data
# memory through loops for the same reason.


def _log(what):
    cocotb.log.info(f"TIGHT_EXTRA {what} at {get_sim_time('ns'):.0f} ns")


async def _prog_w(b, at, words):
    """PROG_W of words[at:] from word at (core 0; both harts stopped)."""
    assert at < 256
    data = [0x10, at]
    for w in words[at:]:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)


async def _fifo_mem1(b, rounds=4):
    for n in range(rounds):
        await b.xfer([0x20, 0x00])
        await b.xfer([0x20, 0x02 if n % 2 == 0 else 0x00])
        await b.xfer([0x01, 4])               # soft reset: FIFO pointers to 0, entries kept


def _sym_fw():
    import test_pe_sym as ps
    from test_su_sym import PINS, TABLE, xw
    # no marker, every symbol 10 bits, parity on (a frame is {s[9:0], P}); soft reset has set
    # every other register of the layer to 0
    ctrl = ps.TX_ON | ps.PAR_ON
    stat, tql, tus, tul = (0x80 | a for a in (ps.A_STAT, ps.A_TQL, ps.A_TUS, ps.A_TUL))
    two = "        ld r0, [r4]\n        pbwrite 25, r0\n        addi r4, 1\n" * 2
    # crcpoly 0x4000 first: hart 1's CRC polynomial then differs from hart 0's (0 after the soft
    # reset) in bit 14, and the hart register pair of core 0 swaps them every tick
    return (f".org {SYM_ORG}\nhart1:\n        ldi r1, 0x40\n        ldi r2, 0\n        crcpoly r1, r2\n"
            f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n" + TABLE
            + "        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2\n"
            + xw(ps.A_PSEL, 0x0A) + xw(ps.A_LENA, 0x0A)
            + "        ldi r0, 0x05\n        pbwrite 27, r0          ; SLNK pair_tx, sym_tx\n"
            + "        ldi r0, 0xA4\n        pbwrite CTRL, r0        ; on, table, LSB first\n"
            + xw(ps.A_CTRL, ctrl)
            + f"        ldi r4, {SYM_DATA}\n        ldi r5, {len(Q_VALS)}\n"
            # queue (class N): wait while two entries are queued (STAT bit 1), then TQL, TQH
            + f"q:      ldi r0, {stat}\n        pbwrite 24, r0\n        pbread r1, 25\n"
            + "        ldi r6, 2\n        and r1, r6\n        jnz q\n"
            + f"        ldi r0, {tql}\n        pbwrite 24, r0\n" + two + "        djnz r5, q\n"
            # class H, two-symbol units: wait while H holds a ready unit (TUS bit 5), then the
            # first symbol (TUL, TUH with more = 1) and the second (TUL, TUH with more = 0)
            + f"        ldi r5, {len(H_UNITS)}\n"
            + f"h:      ldi r0, {tus}\n        pbwrite 24, r0\n        pbread r1, 25\n"
            + "        ldi r6, 0x20\n        and r1, r6\n        jnz h\n"
            + f"        ldi r0, {tul}\n        pbwrite 24, r0\n" + two
            + f"        ldi r0, {tul}\n        pbwrite 24, r0\n" + two + "        djnz r5, h\n"
            + "        ldi r3, 250\nsp:     djnz r3, sp\n"
            + f"        ldi r0, 0x5A\n        st r0, {SYM_MARK}\n        halt\n")


def _sym_data():
    d = []
    for v in Q_VALS:
        d += [v & 0xFF, v >> 8]
    for first, second in H_UNITS:
        d += [first & 0xFF, 0x60 | first >> 8, second & 0xFF, 0x40 | second >> 8]
    return d


async def _sym(b):
    from test_su_sym import RXP, TXP
    dut = b.dut
    await b.xfer([0x01, 0])
    for p in range(TXP, RXP + 2):             # P4..P7: the PHY of _tight_more drove P4..P6
        b.drive(p, None)
    b.drive(RXP, 0)
    b.drive(RXP + 1, 0)
    w, lab = assemble(_sym_fw())
    assert lab["hart1"] == SYM_ORG
    await b.xfer([0x12, SYM_MARK, 0])         # DATA_W: clear the end marker
    await b.xfer([0x12, SYM_DATA] + _sym_data())
    await b.xfer([0x46, 1])                   # SU_OWN: hart 1 owns core 0's Protocol Block
    await _prog_w(b, SYM_ORG, w)
    await b.xfer([0x02, SYM_ORG])             # START1
    await b.xfer([0x01, 4])                   # soft reset
    await b.xfer([0x01, 0x02])                # hart 1 of core 0
    mark = 0
    for _ in range(100):
        await ClockCycles(dut.clk, 200)
        mark = (await b.xfer([0x13, SYM_MARK, 0]))[2]
        if mark == 0x5A:
            break
    await b.xfer([0x01, 0])
    b.drive(RXP, None)
    b.drive(RXP + 1, None)
    return mark


async def _rmii_rbw(b, frames=2):
    import test_shm as tsh
    dut = b.dut
    await b.xfer([0x01, 0])
    phy = tsh.PhyPB(b, fast=True)
    fw = tsh.pb_fw().split("\n")
    org = [i for i, ln in enumerate(fw) if ln.split(";")[0].split() == [".org", "512"]]
    last = max(i for i, ln in enumerate(fw) if ln.strip().startswith("halt"))
    spmh = [i for i, ln in enumerate(fw[:-1]) if ln.split(";")[0].split() == ["ldi", "r0,", "0x0F"]
            and fw[i + 1].split(";")[0].split() == ["pbwrite", "27,", "r0"]]
    assert len(org) == 1 and len(spmh) == 1 and last > spmh[0] > org[0], "rmii_pb.pe layout"
    fw[org[0]] = f".org {RMII_ORG}"
    fw[spmh[0]] = "        ldi r0, 0x8F            ; SPMH: rbw (bit 7), SPM[11:8] = 0xF"
    fw[last] = "\n".join(["        ldi r0, 0xA5", "        st r0, 0x0F", "        ldi r2, 0x40", "h1loop:",
                          "        ldx r1, 2:[r2]", "        ldx r3, 2:[r2]", "        ldx r4, 2:[r2]",
                          "        jmp h1loop"])
    w1, lab = assemble("\n".join(fw) + "\n")
    assert lab["hart1"] == RMII_ORG and len(w1) <= SYM_ORG, (lab["hart1"], len(w1))
    w0, _ = assemble("\n".join(["loop0:"] + ["        " + x for x in tsh.hammer(0x10)] + ["        jmp loop0", ""]))
    assert len(w0) <= RMII_ORG
    await b.xfer([0x12, 0x18, 0x04] + [0] * 6)  # rmii_pb.pe CFG: bit 2 100 Mbit/s, no filter
    await b.xfer([0x12, 0x0F, 0])
    await b.xfer([0x46, 1])                   # SU_OWN: hart 1 sets the unit up
    await _prog_w(b, 0, w0)                   # hart 0: loads and stores on every tick
    await _prog_w(b, RMII_ORG, w1)            # hart 1: rmii_pb.pe with rbw, then frame buffer loads
    await b.xfer([0x02, RMII_ORG])            # START1
    await b.xfer([0x01, 4])                   # soft reset
    await b.xfer([0x01, 2])                   # hart 1
    for _ in range(100):
        if (await b.xfer([0x13, 0x0F, 0]))[2] == 0xA5:
            break
        await ClockCycles(dut.clk, 200)
    else:
        raise AssertionError("hart 1 did not finish rmii_pb.pe (rbw)")
    for t in tsh.line_settings(True):
        await b.xfer(t)
    await b.xfer([0x01, 3])                   # hart 0 too, no soft reset
    rng = random.Random(1222)
    rxs = []
    for _ in range(frames):
        frame = tsh.build_frame(tsh.MAC, tsh.PEER, 0x88B5, bytes(rng.randrange(256) for _ in range(112)))
        frame = frame + tsh.fcs(frame)
        await b.xfer([tsh.RX_ARM, 1])
        await phy.send(frame, rng=rng)
        await ClockCycles(dut.clk, 40)
        rxs.append(await tsh.rx_status(b))
    await b.xfer([0x01, 0])
    phy.task.cancel()
    return rxs


async def _tight_extra(b):
    """After _tight_more: FIFO entry 1 flips, symbol layer queue and two-symbol H units, RMII
    receive with every byte written (rbw). Returns (symbol firmware end marker, RMII statuses)."""
    _log("start")
    await _fifo_mem1(b)
    _log("fifo done")
    mark = await _sym(b)
    _log(f"sym done (marker {mark:#04x})")
    rxs = await _rmii_rbw(b)
    _log(f"rmii rbw done {rxs}")
    await _tight_v4(b)
    return mark, rxs


V4_MARK = 0x0D                   # data memory byte core 0's firmware of _tight_v4 sets to 0x5A
V4_FW0 = """
        ldi r5, 3
d:      ldi r0, 0x85            ; register 4: input line of P0, enable, tap 5
        dlyw 4, r0
        ldi r3, 40
w1:     djnz r3, w1
        ldi r0, 0
        dlyw 4, r0
        ldi r3, 40
w2:     djnz r3, w2
        djnz r5, d
        ldi r0, 0x5A
        st r0, 0x0D
        halt
"""
V4_FW1 = """
        ldi r5, 3
s:      ldi r0, 8
        pbwrite SMP, r0
        ldi r0, 0
        pbwrite SMP, r0
        ldi r0, 0x18
        pbwrite TXD, r0
        ldi r0, 1
        pbwrite CMD, r0         ; TX flush: write pointer to 0
        ldi r0, 0
        pbwrite TXD, r0
        ldi r0, 1
        pbwrite CMD, r0
        djnz r5, s
        halt
"""


async def _tight_v4(b):
    """v4 ADD4: the input line of P0 on and off (core 0, dlyw 4), SMP bit 3 and the head of the
    transmit queue of core 1's Protocol Block (hart 2), START3 bit 9 (host)."""
    dut = b.dut
    await b.xfer([0x01, 0])
    b.drive(0, 0)                             # P0 still: the input line may turn on
    w0, _ = assemble(V4_FW0)
    w1, _ = assemble(V4_FW1)
    await b.xfer([0x12, V4_MARK, 0])          # DATA_W: clear the end marker
    await _prog_w(b, 0, w0)                   # core 0 from word 0
    await b.xfer([0x02, 0])                   # START1
    data = [0x14, 0]                          # core 1, PROG_W1
    for w in w1:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)
    await b.xfer([0x04, 0, 0])                # START3
    await b.xfer([0x01, 4])                   # soft reset
    await b.xfer([0x01, 0x09])                # hart 0 of core 0, hart 2 of core 1
    mark = 0
    for _ in range(100):
        await ClockCycles(dut.clk, 200)
        mark = (await b.xfer([0x13, V4_MARK, 0]))[2]
        if mark == 0x5A:
            break
    await ClockCycles(dut.clk, 200)
    await b.xfer([0x01, 0])
    b.drive(0, None)
    for _ in range(3):
        await b.xfer([0x04, 0x02, 0x00])      # start3 = 0x200
        await b.xfer([0x04, 0x00, 0x00])      # start3 = 0
    _log(f"v4 done (marker {mark:#04x})")
    assert mark == 0x5A, f"_tight_v4 firmware did not end: marker {mark:#04x}"
