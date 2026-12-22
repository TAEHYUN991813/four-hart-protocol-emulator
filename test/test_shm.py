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
from test import Bench  # noqa: E402
from test_eth_rx import read_buffer, rx_status  # noqa: E402
from test_rmii import (RX_ARM, MAC, PEER, check_tx, fcs, host_send, wait_not_busy)  # noqa: E402
from test_su_lmod import PhyPB, line_settings, pb_fw  # noqa: E402

DATA_W, DATA_R, STATUS = 0x12, 0x13, 0x03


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
