# 코어 공유 SRAM(pe_shm)의 영채움, host 선읽기와 steal 표시, 두 hart 의 연속 ld/st 아래 RMII 100 Mbit/s 송수신을 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Shared SRAM of the core (src/pe_shm.v, branch int5, docs/architecture.md "Shared SRAM").

- test_shm_zero_fill: after reset the data memory and the frame buffer read 0 over the
  host link (DATA_R, CAP_R), as the flip-flops did; the SRAM itself starts unknown.
- test_shm_host_read_ahead: a hart that loads in every one of its ticks (200 ld/st in a
  row) leaves the other hart's edges free, so DATA_R is served from the read-ahead word
  and no hart waits (STATUS byte 6 bit 5 stays 0); with both harts doing that there is no
  free edge for most bytes, the host takes the edge it needs (the steal flag rises) and
  the bytes are still right; soft reset clears the flag.
- test_shm_dummy_read_same_data: DATA_RD (0x18, 0x1C) and CAP_RD (0x36), v3 draft
  (docs/host_read_steal.md), return what DATA_R and CAP_R return, one dummy byte later.
- test_shm_dummy_read_no_steal: all four harts run the longest ld/st run of the
  repository's firmware in a loop; 1,000 reads with the new commands at SCK = clk/8 leave
  the steal flag at 0 and return the right bytes. Controls, the same load: DATA_R and CAP_R
  each set the flag.
- test_shm_dummy_read_limits: what the dummy byte does not cover, the flag set and the bytes
  right in each case: both harts loading in every tick, and a read of a word that the
  harts' loops keep storing to (a store drops the word read ahead).
- test_shm_rmii100_stress: both harts run back-to-back ld/st loops (the port is asked for
  on 16 of every 18 edges) while the Protocol Block with firmware/rmii_pb.pe sends and
  receives 128-byte frames as RMII at 100 Mbit/s (one buffer word every 8 clocks). The frame
  on TXD and the received buffer must be exact, and the harts' own stores must land.
  Hart 1 sets the unit up with rmii_pb.pe and, instead of its last halt (only a soft reset
  ends a halt), stores a mark at 0x0F (data memory: 0x20 to 0x9F of a hart's st is the frame buffer) and goes on with its loop; the host then writes the
  line settings and starts hart 0. The PB pins and PHY model are those of test_su_lmod.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from eth_frame import build_frame  # noqa: E402
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_eth_rx import read_buffer, rx_status  # noqa: E402
from test_rmii import (RX_ARM, MAC, PEER, check_tx, fcs, host_send, wait_not_busy)  # noqa: E402
from test_su_lmod import PhyPB, line_settings, pb_fw  # noqa: E402

DATA_W, DATA_R, STATUS = 0x12, 0x13, 0x03
CAP_R, FRAME_W = 0x32, 0x40
DATA_RD, DATA_RD1, CAP_RD = 0x18, 0x1C, 0x36    # with a dummy byte (v3 draft)
RUN = 9     # longest run of ld/st/ldx/stx in a row in firmware/ (assembled words, 157 files)


async def steal_flag(b):
    st = (await b.xfer([STATUS] + [0] * 7))[1:]
    return st[6] >> 5 & 1


def hammer(base, n=8):
    """A loop of n loads and stores in a row, then the jump back: the hart asks for the
    SRAM in n of every n + 1 ticks."""
    body = []
    for k in range(n):
        j = k % 8
        body.append(f"ld r{j % 6}, {base + j:#x}" if j % 3 != 2 else f"st r{(j - 1) % 6}, {base + 8 + j:#x}")
    return body


def program(harts, n=8):
    h0 = ["loop0:"] + ["  " + x for x in hammer(0x10, n)] + ["  jmp loop0"]
    h1 = ["hart1:"] + ["  " + x for x in hammer(0x00, n)] + ["  jmp hart1"]
    return "\n".join(h0 + (h1 if harts == 3 else [])) + "\n"


async def xfer8(b, data, gap=8):
    """Bench.xfer at SCK = clk/8, the fastest: a byte is 64 clocks, the shortest read-ahead
    window the link allows. CS_N stays high for gap clocks after it."""
    async def put(ui, clocks):
        b.ui = ui
        b.dut.ui_in.value = ui
        await ClockCycles(b.dut.clk, clocks)
    rx = []
    await put(b.ui & ~3, 4)
    for byte in data:
        value = 0
        for bit in range(7, -1, -1):
            await put((b.ui & ~5) | (byte >> bit & 1) << 2, 4)
            value = value << 1 | int(b.dut.uo_out.value) & 1
            await put(b.ui | 1, 4)
        rx.append(value)
    await put(b.ui & ~1, 4)
    await put(b.ui | 2, gap)
    return rx


async def fill(b, rng):
    """Random bytes in the data memories of both cores and in the frame buffer, all harts
    stopped. Returns them as the host reads them: two maps by ld/st address, the 128 bytes."""
    await b.xfer([0x01, 0])
    dm = []
    for cmd in (DATA_W, 0x16):
        lo, hi = [[rng.randrange(256) for _ in range(n)] for n in (0x20, 0x60)]
        await b.xfer([cmd, 0x00] + lo)
        await b.xfer([cmd, 0xA0] + hi)
        dm.append(lo + [0] * 0x80 + hi)
    fb = [rng.randrange(256) for _ in range(128)]
    await b.xfer([FRAME_W, 0] + fb)
    return dm[0], dm[1], fb


async def run_all(b, n):
    """Both harts of both cores run loops of n ld/st from a soft reset, the steal flag 0."""
    words, labels = assemble(program(3, n))
    h3 = labels["hart1"]
    await b.xfer([0x01, 0])
    await b.xfer([0x14, 0] + [x for w in words for x in (w >> 8, w & 0xFF)])
    await b.xfer([0x04, h3 >> 8, h3 & 0xFF])
    await b.run_program(text=program(3, n), harts=0)
    await restart(b)


async def restart(b):
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 0x1B])
    await ClockCycles(b.dut.clk, 50)
    assert await steal_flag(b) == 0, "soft reset clears the flag"


async def until_steal(b, reads, rng):
    """(command bytes, expected bytes) pairs read in turn until the steal flag is set, at most
    100 of them. Returns the number of reads it took, None if the flag stayed 0."""
    for k in range(100):
        cmd, want = reads[k % len(reads)]
        got = (await xfer8(b, cmd + [0] * len(want), rng.randrange(8, 48)))[len(cmd):]
        assert got == want, (cmd, got, want)
        if await steal_flag(b):
            return k + 1
    return None


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_shm_zero_fill(dut):
    b = Bench(dut)
    await b.start()
    d0 = (await b.xfer([DATA_R, 0x00] + [0] * 32))[2:]
    d1 = (await b.xfer([DATA_R, 0xA0] + [0] * 96))[2:]
    fb = await read_buffer(b, 128)
    assert d0 == [0] * 32 and d1 == [0] * 96, (d0, d1)
    assert fb == bytes(128), fb.hex()


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_shm_host_read_ahead(dut):
    b = Bench(dut)
    await b.start()
    pattern = [0x33, 0x5A, 0xC3, 0x0F, 0x81, 0x7E]
    await b.xfer([DATA_W, 0xC0] + pattern)
    # One hart loading in every tick: the other hart's edges are free.
    await b.run_program(text=program(1, 200), harts=1)
    await ClockCycles(dut.clk, 50)
    assert await steal_flag(b) == 0
    for _ in range(5):
        got = (await b.xfer([DATA_R, 0xC0] + [0] * 6))[2:]
        assert got == pattern, got
        await ClockCycles(dut.clk, 37)
    one = await steal_flag(b)
    # Both harts loading in every tick: no free edge, the host steals one.
    await b.run_program(text=program(3, 200), harts=3)
    await ClockCycles(dut.clk, 50)
    assert await steal_flag(b) == 0, "soft reset clears the flag"
    for _ in range(5):
        got = (await b.xfer([DATA_R, 0xC0] + [0] * 6))[2:]
        assert got == pattern, got
        await ClockCycles(dut.clk, 37)
    both = await steal_flag(b)
    dut._log.info(f"steal flag: one hart loading {one}, both harts loading {both}")
    assert one == 0, "the read-ahead found free edges: no hart may have waited"
    assert both == 1, "no free edge: the host must have taken a hart's edge"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_shm_dummy_read_same_data(dut):
    b = Bench(dut)
    await b.start()
    dm0, dm1, fb = await fill(b, random.Random(1))
    for old, new, dm in ((DATA_R, DATA_RD, dm0), (0x17, DATA_RD1, dm1)):
        for addr in (0x00, 0x1D, 0xA1):                 # 0x20 to 0x9F read 0; 0xFF wraps to 0x00
            want = [dm[(addr + k) & 0xFF] for k in range(100)]
            assert (await b.xfer([old, addr] + [0] * 100))[2:] == want, (old, addr)
            assert (await b.xfer([new, addr] + [0] * 101))[2:] == [0] + want, (new, addr)
    for word in (0, 37):                                # word 63 wraps to 0
        want = [fb[(2 * word + k) % 128] for k in range(60)]
        assert (await b.xfer([CAP_R, word] + [0] * 60))[2:] == want, word
        assert (await b.xfer([CAP_RD, word] + [0] * 61))[2:] == [0] + want, word
    # Capture entries: the default view in words 0 to 31, then the deep memory.
    for deep, addr in ((0x00, [0]), (0x10, [0x80, 0])):
        await b.xfer([0x30, 0xFF, deep])
        await b.xfer([0x31])
        for k in range(6):
            b.drive(3, k & 1)
            await ClockCycles(dut.clk, 20 + 7 * k)
        await b.xfer([0x33])
        old = (await b.xfer([CAP_R] + addr + [0] * 8))[1 + len(addr):]
        assert old != fb[:8] and any(old), "entries, not the frame buffer"
        assert (await b.xfer([CAP_RD] + addr + [0] * 9))[1 + len(addr):] == [0] + old, (deep, old)


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_shm_dummy_read_no_steal(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(2)
    dm0, dm1, fb = await fill(b, rng)
    await run_all(b, RUN)
    # The loops store to 0x0A, 0x0D, 0x1A and 0x1D only: the bytes read are not theirs.
    still = list(range(0x00, 0x08)) + list(range(0x10, 0x18)) + list(range(0xA0, 0xF8))
    count = {DATA_RD: 0, DATA_RD1: 0, CAP_RD: 0}
    for k in range(1000):
        cmd, n = (DATA_RD, DATA_RD1, CAP_RD)[k % 3], rng.randrange(1, 4)
        if cmd == CAP_RD:
            a = rng.randrange(64)
            want = [fb[(2 * a + j) % 128] for j in range(n)]
        else:
            a = rng.choice([x for x in still if x + n - 1 in still])
            want = (dm0 if cmd == DATA_RD else dm1)[a:a + n]
        got = (await xfer8(b, [cmd, a, 0] + [0] * n, rng.randrange(8, 48)))[2:]
        assert got == [0] + want, (k, cmd, a, got, want)
        count[cmd] += 1
        if k % 100 == 99:
            assert await steal_flag(b) == 0, f"a hart waited in reads {k - 99} to {k}"
    dut._log.info(f"no steal in {count} reads at clk/8 (DATA_RD, DATA_RD of core 1, CAP_RD)")
    # Controls: the same load, the commands without the dummy byte.
    for name, cmd in (("DATA_R", [DATA_R, 0xC0]), ("DATA_R of core 1", [0x17, 0xC0]), ("CAP_R", [CAP_R, 5])):
        await restart(b)
        want = {DATA_R: dm0[0xC0:0xC2], 0x17: dm1[0xC0:0xC2], CAP_R: fb[10:12]}[cmd[0]]
        took = await until_steal(b, [(cmd, want)], rng)
        dut._log.info(f"control {name}: steal flag after {took} reads")
        assert took, f"{name} did not steal: the load does not test the read-ahead window"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_shm_dummy_read_limits(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(3)
    dm0, dm1, fb = await fill(b, rng)
    # Both harts loading in every tick for longer than the dummy byte.
    await run_all(b, 100)
    for name, cmd, want in (("DATA_RD", [DATA_RD, 0xC0, 0], dm0[0xC0:0xC2]),
                            ("DATA_RD of core 1", [DATA_RD1, 0xC0, 0], dm1[0xC0:0xC2]),
                            ("CAP_RD", [CAP_RD, 5, 0], fb[10:12])):
        await restart(b)
        took = await until_steal(b, [(cmd, want)], rng)
        dut._log.info(f"every tick ld/st, {name}: steal flag after {took} reads")
        assert took, f"{name}: no free edge, the host must have taken a hart's"
    # The loops of the no-steal test, reading the bytes they store (copies of 0x11, 0x14).
    await run_all(b, RUN)
    took = await until_steal(b, [([DATA_RD, 0x1A, 0], [dm0[0x11]]), ([DATA_RD, 0x1D, 0], [dm0[0x14]])], rng)
    dut._log.info(f"word stored by the loops, DATA_RD: steal flag after {took} reads")
    assert took, "a store just before the access drops the word read ahead"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_shm_rmii100_stress(dut):
    b = Bench(dut)
    await b.start()
    phy = PhyPB(b, fast=True)
    fw = pb_fw().split("\n")
    h0 = [i for i, ln in enumerate(fw) if ln.strip().startswith("halt") and "hart 0" in ln]
    last = max(i for i, ln in enumerate(fw) if ln.strip().startswith("halt"))
    assert len(h0) == 1 and last > h0[0], "rmii_pb.pe layout"
    fw[last] = "\n".join(["        ldi r0, 0xA5", "        st r0, 0x0F", "h1loop:"]
                         + ["        " + x for x in hammer(0x00)] + ["        jmp h1loop"])
    fw[h0[0]] = "\n".join(["loop0:"] + ["        " + x for x in hammer(0x10)] + ["        jmp loop0"])
    await b.xfer([DATA_W, 0x18, 0x04] + [0] * 6)          # rmii_pb.pe CFG: bit 2 100 Mbit/s, no filter
    await b.xfer([DATA_W, 0x10] + list(range(1, 9)))
    await b.xfer([DATA_W, 0x00] + list(range(0x21, 0x29)))
    await b.xfer([DATA_W, 0x0F, 0])
    await b.xfer([0x46, 1])                               # SU_OWN: hart 1 sets the unit up
    await b.run_program(text="\n".join(fw) + "\n", harts=2)
    for _ in range(100):
        if (await b.xfer([DATA_R, 0x0F, 0]))[2] == 0xA5:
            break
        await ClockCycles(dut.clk, 200)
    else:
        raise AssertionError("hart 1 did not finish rmii_pb.pe")
    for t in line_settings(True):                         # CRC-32 appended (the old FCS_ON)
        await b.xfer(t)
    await b.xfer([0x01, 3])                               # hart 0 too, no soft reset
    rng = random.Random(5)
    # Send: two 128-byte frames, written with FRAME_W while the harts run.
    since = phy.cycle
    sent = []
    for _ in range(2):
        body = bytes(rng.randrange(256) for _ in range(128))
        await host_send(b, body)
        sent.append(body)
        await wait_not_busy(b, 400)
        await ClockCycles(dut.clk, 4)
    frames, idle_bad = phy.frames(since)
    assert not idle_bad and len(frames) == 2, (len(frames), idle_bad[:4])
    for f, body in zip(frames, sent):
        check_tx(f, 1, body + fcs(body))
    # Receive: a 140-byte frame; the first 128 bytes land in the buffer.
    frame = build_frame(MAC, PEER, 0x88B5, bytes(rng.randrange(256) for _ in range(112)))
    frame = frame + fcs(frame)
    await b.xfer([RX_ARM, 1])
    await phy.send(frame, rng=rng)
    await ClockCycles(dut.clk, 40)
    st = await rx_status(b)
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": len(frame)}, st
    got = await read_buffer(b, 128)
    assert got == frame[:128], (got.hex(), frame[:128].hex())
    # The harts' stores went on: st r?, base + 8 + k copies of what they loaded.
    d = (await b.xfer([DATA_R, 0x18] + [0] * 8))[2:]
    e = (await b.xfer([DATA_R, 0x08] + [0] * 8))[2:]
    dut._log.info(f"hart stores {d} {e}, steal flag {await steal_flag(b)}")
    assert d[2] == 2 and d[5] == 5 and e[2] == 0x22 and e[5] == 0x25, (d, e)
