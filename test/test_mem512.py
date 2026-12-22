# 512 word 프로그램 메모리(SRAM)와 128 B 데이터 메모리(0xA0~0xFF 추가)를 호스트와 두 hart 로 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
from cocotb.triggers import ClockCycles

import cocotb
from late_check import late_on_purpose, no_late_at_end
from test import Bench, assemble


def _image_512():
    """Code that runs straight across word 255 to 256, a djnz from the upper half back
    to the lower, a call into the upper half and its return, and hart 1 above 256."""
    text = "        jmp start\n" + "        nop\n" * 248 + """
start:  ldi r0, 3
loop:   txb r0          ; lower half
        nop
        nop
        nop
        nop
        nop
        nop
        nop             ; the PC carries from 255 to 256 in this run of nops
        nop
        call sub
        djnz r0, loop   ; upper half back to the lower
done:   halt
""" + "        nop\n" * 140 + """
sub:    ldi r1, 0x80
        txb r1
        ret
""" + "        nop\n" * 70 + """
hart1:  ldi r2, 5
h1:     djnz r2, h1
h1end:  halt
"""
    words, labels = assemble(text)
    assert labels["loop"] < 256 < labels["done"] - 2, labels  # straight run of nops crosses 256
    assert labels["sub"] > 400 and labels["hart1"] > 450, labels
    assert len(words) > 470, len(words)
    return text, words, labels


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_program_memory_512_words(dut):
    """Fetch across the 255/256 boundary, branch targets with bit 8 set (call, djnz,
    jmp), the return address above 255, hart 1 starting above 256 (two-byte START1),
    STATUS byte 6 with bit 8 of both PCs, and PROG_R of the whole image from word 0."""
    b = Bench(dut)
    await b.start()
    text, words, labels = _image_512()
    # the branch words carry bit 8 of their target in ins[8]
    assert words[labels["done"] - 2] & 0x100, "call sub encodes target bit 8"
    await b.run_program(text=text, harts=3)
    assert await b.recv(6) == [3, 0x80, 2, 0x80, 1, 0x80]
    await ClockCycles(dut.clk, 50)
    st = (await b.xfer([0x03] + [0] * 7))[1:]
    assert st[0] >> 6 == 3, f"both harts halted: {st}"
    pc0, pc1 = labels["done"], labels["h1end"]
    assert st[1] == pc0 & 0xFF and st[2] == pc1 & 0xFF, st
    assert st[5] == 0x50, f"ID byte {st[5]:#04x}"
    assert st[6] == ((pc1 >> 8) << 1 | (pc0 >> 8)), f"PC bit 8 byte {st[6]:#04x}"
    await b.xfer([0x01, 0])
    rx = (await b.xfer([0x11, 0] + [0] * (2 * len(words))))[2:]
    got = [(rx[2 * i] << 8) | rx[2 * i + 1] for i in range(len(words))]
    bad = [i for i in range(len(words)) if got[i] != words[i]]
    assert not bad, f"PROG_R differs at {bad[:8]}"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_program_r_all_512_words(dut):
    """All 512 words, each different, are written from word 0 with one PROG_W and read
    back with one PROG_R; a second PROG_R starts at 255 and crosses into the upper half.
    Every word differs from its neighbours, so a read one word late shows."""
    b = Bench(dut)
    await b.start()
    words = [(i * 0x9E37 + 0x1234) & 0xFFFF for i in range(512)]
    assert all(words[i] != words[i + 1] for i in range(511))
    await b.xfer([0x01, 0])
    await b.load(words)
    rx = (await b.xfer([0x11, 0] + [0] * 1024))[2:]
    got = [(rx[2 * i] << 8) | rx[2 * i + 1] for i in range(512)]
    bad = [i for i in range(512) if got[i] != words[i]]
    assert not bad, f"PROG_R differs at {bad[:8]}"
    rx = (await b.xfer([0x11, 255] + [0] * 6))[2:]
    assert rx == [words[255] >> 8, words[255] & 0xFF, words[256] >> 8, words[256] & 0xFF,
                  words[257] >> 8, words[257] & 0xFF], rx


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_data_memory_upper_96_bytes(dut):
    """0xA0 to 0xFF are data memory shared by both harts and the host, separate from the
    frame buffer at 0x20 to 0x9F (same low address bits). Hart 1 fills 0xA0 to 0xFF and
    stores into the frame buffer at 0x40; hart 0 sends the 96 bytes. The host reads them,
    reads 0 in the frame buffer range and cannot write there."""
    b = Bench(dut)
    await b.start()
    text = """
        .equ FLAG, 31
        ldi r1, 0xF0
        ld r0, [r1]     ; written by the host before the start
        txb r0
wait:   ld r0, FLAG
        cmpi r0, 1
        jnz wait
        ldi r1, 0xA0
        ldi r2, 96
send:   ld r3, [r1]
        txb r3
        addi r1, 1
        djnz r2, send
        halt
hart1:  ldi r1, 0xA0
        ldi r2, 96
        ldi r4, 0x5A
fill:   mov r3, r1
        xor r3, r4
        st r3, [r1]
        addi r1, 1
        djnz r2, fill
        ldi r1, 0x40
        ldi r3, 0x77
        st r3, [r1]     ; frame buffer byte, not data memory
        ldi r0, 1
        st r0, FLAG
        halt
"""
    words, labels = assemble(text)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, 0xF0, 0x3C])
    await b.xfer([0x02, labels["hart1"]])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    want = [a ^ 0x5A for a in range(0xA0, 0x100)]
    got = await b.recv(97)
    assert got[0] == 0x3C, f"host byte at 0xF0 read by hart 0: {got[0]:#04x}"
    assert got[1:] == want, f"first difference at {next(i for i in range(96) if got[1 + i] != want[i]):#x}"
    await ClockCycles(dut.clk, 50)
    await b.xfer([0x01, 0])
    rx = (await b.xfer([0x13, 0x9E] + [0] * 98))[2:]
    assert rx[:2] == [0, 0], f"0x9E, 0x9F are frame buffer, read 0: {rx[:2]}"
    assert rx[2:] == want, "DATA_R of 0xA0 to 0xFF"
    await b.xfer([0x12, 0x50, 0xEE])  # frame buffer range: dropped
    assert (await b.xfer([0x13, 0xD0, 0]))[2] == want[0x30], "0xD0 (same low bits as 0x50) kept"
    assert (await b.xfer([0x13, 0x50, 0]))[2] == 0
    # the frame buffer got hart 1's store: byte 0x40 is frame byte 0x20, the high byte of word 0x10
    rx = await b.xfer([0x32, 0x10, 0, 0])
    assert rx[2] == 0x77, f"frame buffer word 0x10 hi {rx[2]:#04x}"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_soft_reset_with_run_after_a_run(dut):
    """CTRL 7 (run both and soft reset in one byte) after a run: both harts sit on their
    halt word, which the synchronous memory still holds. The host announces the soft
    reset a cycle ahead, so word 0 (hart 0) and word start1 (hart 1) are read in time
    and neither hart executes the stale halt."""
    b = Bench(dut)
    await b.start()
    await b.run_program(text="""
        ldi r0, 0x11
        txb r0
        halt
""", harts=3)
    assert await b.recv(2) == [0x11, 0x11]
    await ClockCycles(dut.clk, 20)
    assert (await b.status())[0] >> 6 == 3, "both harts halted on word 2"
    await b.xfer([0x01, 7])
    assert await b.recv(2) == [0x11, 0x11], "both harts ran from word 0 again"


@cocotb.test(timeout_time=400, timeout_unit="ms")
# swd_host_gen.pe works between the bits, so its late flag is always set and says nothing (docs/swd.md)
@late_on_purpose
async def test_swd_self_debug_one_chip(dut):
    """The SWD host firmware (hart 0, 173 words) and the SWD target firmware (hart 1, 255
    words) in one 428-word image: the chip debugs itself over its own pins P0 (SWCLK) and
    P1 (SWDIO), which neither 256-word image could hold. The PC orders DP and AP accesses
    through the FIFO; every result is checked against the ADIv5 register model of
    test_swd_gen (written from IHI 0031G, not from the firmware)."""
    import os
    import random
    from test_swd_gen import (CDBGPWRUPREQ, CSYSPWRUPREQ, DATA_W, DP_CTRLSTAT, DP_DPIDR,
                              DP_RDBUFF, DP_SELECT, DRW, FRAME_W, H_HALF, MEM_BYTES, OK, T_IDR, TAR,
                              CSW, DapModel, host_read, host_write, le32, st)
    fw = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware")
    with open(os.path.join(fw, "swd_host_gen.pe"), encoding="utf8") as f:
        host = f.read()
    with open(os.path.join(fw, "swd_target_gen.pe"), encoding="utf8") as f:
        target = f.read()
    words, labels = assemble(host + "\nhart1:\n" + target)
    assert len(words) > 256 and labels["hart1"] == 173, (len(words), labels["hart1"])
    b = Bench(dut)
    await b.start()
    rng = random.Random(512)
    dpidr = 0x2BA01477
    mem = rng.randbytes(MEM_BYTES)
    m = DapModel(dpidr, mem)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([DATA_W, T_IDR] + le32(dpidr))
    # SWCLK 625 kHz (HALF 20 ticks): the target firmware tops out near 1.2 MHz
    # (docs/swd.md), below the host's 1.25 MHz default
    await b.xfer([DATA_W, H_HALF, 20, 0])
    pairs = [mem[k] for k in range(MEM_BYTES)]
    await b.xfer([FRAME_W, 0x20] + pairs)  # target memory model: frame buffer bytes 0x40..
    await b.xfer([0x02, labels["hart1"]])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    await ClockCycles(dut.clk, 200)

    async def rd(apndp, a):
        v, s = await host_read(b, apndp, a)
        ack, want = m.read(apndp, a)
        assert s == st(ack) and v == want, f"read {apndp} {a:#x}: {v:#010x} {s:#x}, model {want} {ack}"
        return v

    async def wr(apndp, a, d):
        s = await host_write(b, apndp, a, d)
        ack = m.write(apndp, a, d)
        assert s == st(ack), f"write {apndp} {a:#x} {d:#x}: status {s:#x}, model {ack}"

    await b.send([0x11])  # JTAG-to-SWD and line reset
    assert await b.recv(1, timeout_ms=60) == [0]
    assert await rd(0, DP_DPIDR) == dpidr
    await wr(0, DP_CTRLSTAT, CSYSPWRUPREQ | CDBGPWRUPREQ)
    await rd(0, DP_CTRLSTAT)
    await wr(0, DP_SELECT, 0)
    await wr(1, CSW, 0x10)  # AddrInc single
    await wr(1, TAR, 0x10)
    data = [rng.getrandbits(32) for _ in range(4)]
    for d in data:
        await wr(1, DRW, d)
    await wr(1, TAR, 0x10)
    await rd(1, DRW)  # posted: the reads return the previous result
    for _ in range(3):
        await rd(1, DRW)
    assert await rd(0, DP_RDBUFF) == data[3]
    await wr(0, DP_SELECT, 0xF0)
    await rd(1, 0xC)  # IDR, posted
    assert await rd(0, DP_RDBUFF) == m.idr
    dut._log.info(f"SWD self debug: {len(words)} words, DPIDR {dpidr:#010x}, 4 words written and read back")
