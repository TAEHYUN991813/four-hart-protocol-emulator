# ISO 14443 A 리더 펌웨어(fw/miller.pe)의 포락선 핀을 ISO/IEC 14443-2 수정 밀러 규칙과 14443-3 프레임(짧은 프레임, 홀수 패리티)으로 판정하고 expect.json 을 쓰는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The model is written from ISO/IEC 14443-2 Type A (PCD to PICC at 106 kbit/s) and
ISO/IEC 14443-3 (frames, CRC_A), not from the firmware or the sigrok decoder:
bit duration 128 / fc; X = pause in the middle of the bit, Y = no pause, Z = pause at the
start; logic 1 = X, logic 0 = Y except Z after a 0 and for the first bit; start of
communication = Z, end = logic 0 followed by Y; pause t1 between 28 / fc and 40.5 / fc;
short frame 7 bits LSB first without parity, standard frame bytes LSB first each with an
odd parity bit; CRC_A (ISO/IEC 14443-3 annex B: x^16 + x^12 + x^5 + 1, initial 0x6363,
LSB first). The 14443 documents were not at hand while writing: the values are those of the
standard as remembered, and the notes say so."""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ["ROW_FW"]
RF = 0
FC_MHZ = 13.56
BIT = 128 / FC_MHZ * 1000 / 20          # clocks: 471.976
P_MIN, P_MAX = 28 / FC_MHZ * 50, 40.5 / FC_MHZ * 50   # pause t1 in clocks


def crc_a(data):
    crc = 0x6363
    for d in data:
        d ^= crc & 0xFF
        d = (d ^ (d << 4)) & 0xFF
        crc = (crc >> 8) ^ (d << 8) ^ (d << 3) ^ (d >> 4)
    return [crc & 0xFF, crc >> 8]


UID = [0x5A, 0x3C, 0x96, 0x0F]
SEL = [0x93, 0x70] + UID + [UID[0] ^ UID[1] ^ UID[2] ^ UID[3]]
# (host bytes, frame bits): REQA short frame, ANTICOLLISION, SELECT with CRC_A
FRAMES = [("short", 7, [0x26]), ("std", 0, [0x93, 0x20]), ("std", 0, SEL + crc_a(SEL))]


def frame_bits(kind, n, data):
    if kind == "short":
        return [(data[0] >> i) & 1 for i in range(n)]
    out = []
    for d in data:
        b = [(d >> i) & 1 for i in range(8)]
        out += b + [1 - (sum(b) & 1)]
    return out


def host_bytes(kind, n, data):
    return [0x80 | n, data[0]] if kind == "short" else [len(data)] + data


def decode(ev):
    """Frames (bit lists without start and end) from the envelope by ISO 14443-2."""
    pauses = []
    for (c0, v0), (c1, _) in zip(ev, ev[1:]):
        if v0 == 0:
            assert P_MIN <= c1 - c0 <= P_MAX, f"pause of {c1 - c0} clocks at {c0}: outside 28/fc..40.5/fc"
            pauses.append(c0)
    frames, cur = [], []
    for p in pauses:
        if cur and p - cur[-1] > 4 * BIT:
            frames.append(cur)
            cur = []
        cur.append(p)
    if cur:
        frames.append(cur)
    out = []
    for fr in frames:
        t0 = fr[0]                     # Z: start of communication
        slots = {}
        for p in fr[1:]:
            h = (p - t0) / (BIT / 2)
            assert abs(h - round(h)) * BIT / 2 <= 2, f"pause at {p}: {h:.3f} half bits after the start, not on the grid"
            slots.setdefault(round(h) // 2, set()).add("Z" if round(h) % 2 == 0 else "X")
        bits, prev, k = [], 0, 1
        while True:
            s = slots.get(k, set())
            assert len(s) <= 1, f"bit {k}: two pauses"
            sym = s.pop() if s else "Y"
            if sym == "X":
                b = 1
            elif sym == "Z":
                assert prev == 0, f"bit {k}: Z after a 1"
                b = 0
            else:
                if prev == 0:          # logic 0 followed by Y: end of communication
                    break
                b = 0
            bits.append(b)
            prev = b
            k += 1
        assert bits and bits[-1] == 0, "no end of communication (logic 0)"
        assert max(slots) < k, "pause after the end of communication"
        out.append(bits[:-1])
    return out


def bitstring(bits):
    """sigrok miller's 'bitstring' text: the bits as decoded, a space after every fourth."""
    return "".join(str(b) + (" " if (i + 1) % 4 == 0 else "") for i, b in enumerate(bits))


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_miller_pcd(dut):
    """REQA (short frame 26), ANTICOLLISION 93 20 and a SELECT with UID, BCC and CRC_A:
    pauses inside t1, on the half-bit grid of 128 / fc, the sequences and the end of
    communication as ISO 14443-2 orders them, bits and parity as ISO 14443-3; late flag 0."""
    b = Bench(dut)
    await b.start()
    rf = Edges(b, RF)
    await load(b, open(FW, encoding="utf8").read(), 1)
    host = Host(b)
    for fr in FRAMES:
        host.out += host_bytes(*fr)
        await host.wait_sent(timeout_us=2_000)
        await Timer(len(frame_bits(*fr)) * 10 + 150, unit="us")
    await host.stop()
    await ClockCycles(dut.clk, 2000)
    got = decode(rf.ev)
    want = [frame_bits(*fr) for fr in FRAMES]
    assert got == want, (got, want)
    for kind, n, data in FRAMES:      # parity of standard frames, read back from the bits
        if kind == "std":
            bits = frame_bits(kind, n, data)
            for i in range(len(data)):
                assert sum(bits[9 * i: 9 * i + 9]) % 2 == 1, f"byte {i}: parity not odd"
    assert (await late(b))[0] == 0
    expect = [bitstring([0] + bits + [0]) for bits in want]
    # flip: the slot of data bit 3 of the SELECT frame
    pauses = [c for c, v in rf.ev if v == 0]
    t0 = [p for p in pauses if p > pauses[0] + 0][0]
    starts = [pauses[0]] + [p for q, p in zip(pauses, pauses[1:]) if p - q > 4 * BIT]
    t_sel = starts[2]
    flip = {"ch": "p0", "t_ns": round((t_sel + 4 * BIT) * 20), "dur_ns": round(BIT * 20)}
    out = os.environ.get("ROW_OUT")
    if out:
        json.dump({"pd": "miller:data=p0", "ann": "miller=bitstring", "expect": expect, "flip": flip, "speed": "규격"},
                  open(os.path.join(out, "expect.json"), "w"), ensure_ascii=False, indent=1)
    dut._log.info(f"miller: frames {[len(x) for x in got]} bits, expect {expect}")
