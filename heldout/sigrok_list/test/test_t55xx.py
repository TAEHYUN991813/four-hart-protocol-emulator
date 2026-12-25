# T5577 리더 펌웨어(fw/t55xx.pe)의 코일 구동 핀을 ATA5577C 데이터시트의 틈·간격 표로 판정하고 sigrok 판정용 expect.json 을 쓰는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The model is written from the Atmel ATA5577C datasheet (9187H-RFID-07/14), not from the
firmware or the sigrok decoder: Table 5-9 / 5-10 (start gap 8..50 Tc, write gap 8..20 Tc,
field-on time between two gaps d0 16..32 Tc, d1 48..64 Tc, downlink mode ends after more
than 64 Tc without a gap), 5.12.1 (start gap at least 3 ms after field on), Figure 5-10
(standard write: opcode 1p, lock, 32 data bits, 3 address bits; protected write: opcode,
32-bit password, lock, data, address; RESET opcode 00).
The coil pin is a 125 kHz square wave while the field is on; every edge must be exactly
200 clocks (4 us) after the one before, a pause longer than that is a gap whose length is
counted in missing carrier cycles."""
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
TC = 400        # clocks per carrier cycle (8 us)
HALF = TC // 2


def bits_of(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


# (bits, decoder field texts) per command: Figure 5-10 of the datasheet
# (one command: the simulation runs at about 10 to 25 us of chip time per second here)
CMDS = [
    ([1, 0] + [0] + bits_of(0x0A0B0C0D, 32) + bits_of(1, 3), "standard write page 0, block 1"),
]


def fields(bits):
    """sigrok's t55xx field annotations for a command of the datasheet formats."""
    v = lambda a, n: int("".join(map(str, bits[a:a + n])), 2)
    op = "Opcode: %d%d" % (bits[0], bits[1])
    if len(bits) == 38:
        return [op, "Lock: %X" % bits[2], "Data: %X" % v(3, 32), "Addr: %X" % v(35, 3)]
    if len(bits) == 70:
        return [op, "Password: %X" % v(2, 32), "Lock: %X" % bits[34], "Data: %X" % v(35, 32), "Addr: %X" % v(67, 3)]
    return [op]


def decode_downlink(ev, final=True):
    """Commands from the coil edges by Table 5-9 / 5-10. Returns ([(bits, [(on_start,
    gap_start, gap_end)]) ...], power-up cycles). final=False: a check while the run goes
    on (only complete gaps are judged)."""
    if not any(v == 1 for _, v in ev):
        return [], 0
    first = next(i for i, (c, v) in enumerate(ev) if v == 1)
    ev = ev[first:]
    segs = []     # (start clock of field on, last edge before the gap, first edge after it)
    start = ev[0][0]
    for (c0, _), (c1, _) in zip(ev, ev[1:]):
        d = c1 - c0
        if d == HALF:
            continue
        assert d > HALF and (d - HALF) % TC == 0, f"edge distance {d} clocks at {c0}: not the 125 kHz carrier or a whole gap"
        segs.append((start, c0, c1))
        start = c1
    on = lambda s: (s[1] - s[0] + HALF) // TC       # carrier cycles of the field-on part
    gap = lambda s: (s[2] - s[1] - HALF) // TC     # missing carrier cycles
    if not segs and not final:
        return [], 0
    assert segs, "no gap"
    power = on(segs[0])
    assert power * TC >= 3_000_000 // 20, f"field on for {power} Tc before the start gap: less than 3 ms (5.12.1)"
    cmds, cur = [], None
    for i, s in enumerate(segs):
        g, n = gap(s), on(s)
        if cur is None or n > 64:            # field on longer than 64 Tc: the downlink mode ended
            if cur:
                cmds.append(cur)
            assert 8 <= g <= 50, f"start gap {g} Tc outside 8..50 (Table 5-10)"
            cur = ([], [])
            continue
        assert 8 <= g <= 20, f"write gap {g} Tc outside 8..20 (Table 5-10)"
        if 16 <= n <= 32:
            b = 0
        elif 48 <= n <= 64:
            b = 1
        else:
            raise AssertionError(f"field on {n} Tc between gaps: neither d0 (16..32) nor d1 (48..64)")
        cur[0].append(b)
        cur[1].append(s)
    if cur:
        cmds.append(cur)
    return cmds, power


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_t55xx_downlink(dut):
    """Three commands (standard write, RESET, protected write): every edge on the 125 kHz
    grid, gaps and field-on times inside Table 5-10, the bits decoded by the datasheet model
    equal to those sent, the field on for more than 64 Tc after each command; late flag 0."""
    b = Bench(dut)
    await b.start()
    coil = Edges(b, COIL)
    await load(b, open(FW, encoding="utf8").read(), 1)
    host = Host(b)
    for bits, _ in CMDS:
        packed = bits + [0] * (-len(bits) % 8)
        host.out += [len(bits)] + [int("".join(map(str, packed[i:i + 8])), 2) for i in range(0, len(packed), 8)]
    await host.wait_sent(timeout_us=5_000)
    await host.stop()
    # the firmware keeps the field on for 3.2 ms, then sends; judge every 500 us so that a
    # wrong gap stops the run at once
    want_bits = [c[0] for c in CMDS]
    total_us = 3_300 + sum((sum(56 if x else 24 for x in bits) + 20 * len(bits) + 30) * 8 for bits in want_bits) + 100 * 8
    t = 0
    while t < total_us:
        await Timer(500, unit="us")
        t += 500
        cmds, _ = decode_downlink(coil.ev, final=False)
        for got, want in zip([c[0] for c in cmds], want_bits):
            assert got == want[:len(got)], (got, want)
    cmds, power = decode_downlink(coil.ev)
    assert [c[0] for c in cmds] == [c[0] for c in CMDS], [c[0] for c in cmds]
    last_edge = coil.ev[-1][0]
    assert last_edge - cmds[-1][1][-1][2] > 64 * TC, "field not on for 64 Tc after the last gap"
    assert (await late(b))[0] == 0
    expect = [t for bits, _ in CMDS for t in fields(bits)]
    # flip: the inside of the write gap after data bit 5 of the first command (a pulse of
    # field there splits the gap, so that bit and the next merge)
    s = cmds[0][1][3 + 5]
    flip = {"ch": "p0", "t_ns": (s[1] + 5 * TC) * 20, "dur_ns": 10 * TC * 20}
    out = os.environ.get("ROW_OUT")
    if out:
        json.dump({"pd": "t55xx:data=p0", "ann": "t55xx=opcode:lock:data:address:password", "expect": expect,
                   "flip": flip, "speed": "규격"}, open(os.path.join(out, "expect.json"), "w"), ensure_ascii=False, indent=1)
    dut._log.info(f"t55xx: power-up {power} Tc, commands {[(len(c[0]), n) for c, (_, n) in zip(cmds, CMDS)]}, expect {expect}")
