# EM4305 리더 펌웨어(fw/em4305.pe)의 코일 구동 핀을 EM 4205-4305-DS-01 의 하향 링크 시간(32 주기 비트, MOD_ON 안의 필드 멈춤)과 명령 구조(Table 11·12)로 판정하고 expect.json 을 쓰는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The model is written from EM Microelectronic 4205-4305-DS-01 Version 6.0, not from the
firmware or the sigrok decoder: first field stop (at least ~18 to 20 RF periods, 55
recommended); bits of 32 RF periods counted from the end of the first field stop; logic 1
= no field stop in the bit; logic 0 = a field stop that starts in MOD_ON (16 to 32 periods
into the bit) and lasts 14 to 23 periods (the next bit starts on the 32-period grid);
command = "0", cc0 cc1 cc2 + even parity (Table 11.a, Figure 11), address A0..A3, 0, 0,
even parity (Table 11.b), data 4 rows of 8 + even parity, 8 column parity bits, 0 (Table
12). The coil pin is a 125 kHz square wave while the field is on: every edge 200 clocks
after the one before, a longer pause is a field stop counted in missing periods."""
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
COIL = 0
TC = 400
HALF = TC // 2
CODES = {"Login": 0b001, "Write word": 0b010, "Read word": 0b100}
ADDR, WORD = 5, 0x0BADC0DE


def command_bits(name, addr=None, word=None):
    cc = [(CODES[name] >> (2 - i)) & 1 for i in range(3)]
    bits = [0] + cc + [sum(cc) & 1]
    if addr is not None:
        a = [(addr >> i) & 1 for i in range(4)] + [0, 0]
        bits += a + [sum(a) & 1]
    if word is not None:
        rows = [[(word >> (8 * r + i)) & 1 for i in range(8)] for r in range(4)]
        for r in rows:
            bits += r + [sum(r) & 1]
        bits += [rows[0][i] ^ rows[1][i] ^ rows[2][i] ^ rows[3][i] for i in range(8)] + [0]
    return bits


def sigrok_texts(name, bits):
    """The decoder's opcode / address annotations for a Write Word (57 bits): its names,
    each data row shown with the first-sent bit as the most significant."""
    val = lambda a, n: int("".join(map(str, bits[a:a + n])), 2)
    out = [name, "Row parity OK", "Addr: %d" % sum(bits[5 + i] << i for i in range(4)), "Zero bits", "Row parity OK"]
    for r in range(4):
        out += ["Data: %X" % val(12 + 9 * r, 8), "Row parity OK"]
    return out + ["Column parity OK", "Stop bit"]


def decode(ev, final=True):
    """Commands [(bits, [bit start clocks])] from the coil edges by the datasheet timing."""
    if not any(v for _, v in ev):
        return []
    first = next(i for i, (c, v) in enumerate(ev) if v == 1)
    ev = ev[first:]
    stops = []      # (last edge before the stop, first edge after)
    for (c0, _), (c1, _) in zip(ev, ev[1:]):
        d = c1 - c0
        if d == HALF:
            continue
        assert d > HALF and (d - HALF) % TC == 0, f"edge distance {d} clocks at {c0}"
        stops.append((c0, c1))
    cmds, i = [], 0
    while i < len(stops):
        s0, e0 = stops[i]
        ffs = (e0 - s0 - HALF) // TC
        assert ffs >= 18, f"first field stop {ffs} periods: shorter than 18"
        t0 = e0 - HALF          # the field is back: bit 0 starts here
        bits, starts, i = [], [], i + 1
        while i < len(stops):
            s, e = stops[i]
            k = (s - t0) // (32 * TC)        # the bit whose MOD_ON holds the stop (the field stops at s)
            off = (s - t0) - k * 32 * TC     # clocks from the start of that bit
            if k > len(bits) + 9:   # more than 9 periods of 32 without a stop: a new command
                break
            assert 16 * TC <= off < 32 * TC, f"field stop {off / TC} periods into a bit: not in MOD_ON"
            g = (e - s - HALF) // TC
            assert 14 <= g <= 23, f"field stop of {g} periods: outside 14..23"
            assert off + g * TC == 32 * TC, f"stop ends {off / TC + g} periods into the bit, not on the 32-period grid"
            for j in range(len(bits), k):
                bits.append(1)
                starts.append(t0 + j * 32 * TC)
            bits.append(0)
            starts.append(t0 + k * 32 * TC)
            i += 1
        cmds.append((bits, starts))
    return cmds


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_em4305_write_word(dut):
    """Write Word, address 5, data 0x0BADC0DE: power-up field, first field stop, the 57 bits of
    the datasheet structure on the 32-period grid with every field stop inside MOD_ON and
    14..23 periods long, the field on for 300 periods afterwards; late flag 0."""
    b = Bench(dut)
    await b.start()
    coil = Edges(b, COIL)
    await load(b, open(FW, encoding="utf8").read(), 3)
    host = Host(b)
    host.out += [CODES["Write word"], ADDR] + list(WORD.to_bytes(4, "little"))
    await host.wait_sent(timeout_us=5_000)
    await host.stop()
    want = command_bits("Write word", ADDR, WORD)
    total_us = 3_300 + 55 * 8 + len(want) * 32 * 8 + 320 * 8
    t = 0
    while t < total_us:       # judge every 500 us: a wrong bit stops the run at once
        await Timer(500, unit="us")
        t += 500
        for bits, _ in decode(coil.ev, final=False):
            assert bits == want[:len(bits)], (bits, want)
    cmds = decode(coil.ev)
    assert [c[0] for c in cmds] == [want], [c[0] for c in cmds]
    assert coil.ev[-1][0] - cmds[0][1][-1] > 300 * TC, "field not on long enough after the command"
    assert (await late(b))[0] == 0
    expect = sigrok_texts("Write word", want)
    # flip: inside the field stop of the first 0 in data row 1 (bits 21..28). Inverting the
    # carrier of a bit moves its edges by half a period only; a pulse of field inside the
    # stop (periods 20 to 26 of the bit) splits it into two stops too short to count
    k = next(i for i in range(21, 29) if want[i] == 0)
    flip = {"ch": "p0", "t_ns": (cmds[0][1][k] + 20 * TC) * 20, "dur_ns": 6 * TC * 20}
    out = os.environ.get("ROW_OUT")
    if out:
        json.dump({"pd": "em4305:data=p0", "ann": "em4305=opcode:address", "expect": expect, "flip": flip,
                   "speed": "규격"},
                  open(os.path.join(out, "expect.json"), "w"), ensure_ascii=False, indent=1)
    dut._log.info(f"em4305: {len(want)} bits, expect {expect}")
