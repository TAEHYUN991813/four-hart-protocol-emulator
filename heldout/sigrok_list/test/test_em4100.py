# EM4100 태그 펌웨어(fw/em4100.pe)의 변조 핀을 EM4100 64 비트 프레임 규칙(머리·행/열 짝수 패리티·정지 비트, RF/64 Manchester)으로 판정하고 expect.json 을 쓰는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The model is written from the EM4100 frame description (64 bits: 9 header ones, 10 rows
of 4 data bits each with an even parity bit, 4 even column parity bits, stop bit 0;
Manchester with a transition in the middle of every bit; RF/64 = 64 field periods of
8 us), not from the firmware or the sigrok decoder. Pin convention: the pin is the
modulator switch; logic 1 = modulator on (pin high) in the first half of the bit.
Every edge must be on the 12800-clock half-bit grid, every bit must have its middle
transition."""
import json
import os
import sys

import cocotb
from cocotb.triggers import Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ["ROW_FW"]
MOD = 0
BIT = 64 * 400          # clocks: 64 field periods of 8 us
ID = 0x1A2B3C4D5E
NFR = 1         # frames after the 5-bit lead-in (the run is about 35 ms of chip time)
LEAD = 5


def frame_bits(idv):
    """The 64 bits of the EM4100 memory map for a 40-bit ID."""
    out, cols = [1] * 9, [0] * 4
    for r in range(10):
        nib = [(idv >> (39 - 4 * r - k)) & 1 for k in range(4)]
        out += nib + [sum(nib) & 1]
        cols = [c ^ x for c, x in zip(cols, nib)]
    return out + cols + [0]


def parse_frame(bits):
    """ID from 64 received bits, with every check of the frame format."""
    assert bits[:9] == [1] * 9, f"header {bits[:9]}"
    idv, cols = 0, [0] * 4
    for r in range(10):
        row = bits[9 + 5 * r: 14 + 5 * r]
        assert sum(row) % 2 == 0, f"row {r} parity: {row}"
        for k in range(4):
            idv = idv << 1 | row[k]
            cols[k] ^= row[k]
    assert bits[59:63] == cols, f"column parity {bits[59:63]}, want {cols}"
    assert bits[63] == 0, "stop bit"
    return idv


def bits_from(ev, level_at, t0, n):
    """n Manchester bits from t0 (first-half level), each checked for its middle transition."""
    out = []
    for k in range(n):
        a, z = level_at(t0 + k * BIT + BIT // 4), level_at(t0 + k * BIT + 3 * BIT // 4)
        assert a != z, f"bit {k}: no transition in the middle"
        out.append(a)
    return out


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_em4100_tag(dut):
    """ID 1A2B3C4D5E: the last 5 bits of the frame as a lead-in (the tag was already sending),
    then one whole frame: every edge on the half-bit grid, every bit with its middle
    transition, the frame passes the header, row, column and stop checks and carries the ID;
    MOD low afterwards; late flag 0. The bits are judged every 2 ms while the run goes on."""
    b = Bench(dut)
    await b.start()
    mod = Edges(b, MOD)
    await load(b, open(FW, encoding="utf8").read(), 1)
    host = Host(b)
    host.out += [NFR] + list(ID.to_bytes(5, "big"))
    await host.wait_sent(timeout_us=5_000)
    await host.stop()
    want = frame_bits(ID)[64 - LEAD:] + frame_bits(ID) * NFR
    n = len(want)

    def start(ev):
        i = next(i for i, (c, v) in enumerate(ev) if v == 1)
        return ev[i][0] if want[0] == 1 else ev[i][0] - BIT // 2

    t, total_ns = 0, (n + 2) * BIT * 20 + 1_000_000
    while t < total_ns:
        await Timer(2_000_000, unit="ns")
        t += 2_000_000
        ev = mod.ev
        if not any(v for _, v in ev):
            continue
        t0 = start(ev)
        done = max(0, min(n, (ev[-1][0] - t0) // BIT))
        got = bits_from(ev, mod.level_at, t0, done)
        assert got == want[:done], (got, want[:done])
    ev = mod.ev
    t0 = start(ev)
    for (c0, _), (c1, _) in zip(ev[1:], ev[2:]):
        assert (c1 - c0) % (BIT // 2) == 0, f"edge {c1 - c0} clocks after the one before: not on the half-bit grid"
    bits = bits_from(ev, mod.level_at, t0, n)
    assert bits == want
    got = [parse_frame(bits[LEAD + 64 * f: LEAD + 64 * f + 64]) for f in range(NFR)]
    assert got == [ID] * NFR, got
    assert bits[:LEAD] == frame_bits(ID)[64 - LEAD:], "lead-in is not the end of the frame"
    assert ev[-1][1] == 0 and ev[-1][0] <= t0 + n * BIT + 4, "MOD not low at the end of the last frame"
    assert (await late(b))[0] == 0
    expect = ["Tag: %010X" % ID] * NFR
    k = LEAD + 9 + 5 * 3        # first data bit of row 3 in the frame
    flip = {"ch": "p0", "t_ns": (t0 + k * BIT) * 20, "dur_ns": BIT * 20}
    out = os.environ.get("ROW_OUT")
    if out:
        json.dump({"pd": "em4100:data=p0", "ann": "em4100=tag", "expect": expect, "flip": flip, "speed": "규격"},
                  open(os.path.join(out, "expect.json"), "w"), ensure_ascii=False, indent=1)
    dut._log.info(f"em4100: lead-in {LEAD} bits + {NFR} frame(s), ID {got[0]:010X}, edges {len(ev)}")
