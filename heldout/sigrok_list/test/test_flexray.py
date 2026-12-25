# 칩이 FlexRay 노드(송신)일 때, FlexRay 규격의 프레임 형식·부호화(TSS, FSS, BSS, FES)·헤더 CRC·프레임 CRC 로 쓴 수신 모델로 판정하고 sigrok 기대값을 남기는 시험
"""sigrok row flexray (heldout/sigrok_list, batch D).

Model (FlexRay Protocol Specification 2.1 Rev A, 3.2.1.1 frame encoding, 4 frame format,
4.5 CRC; see notes/flexray.md): on TxD, idle
is HIGH; a frame is TSS (LOW for gdTSSTransmitter bits, 3 to 5 at 2.5 Mbit/s), FSS (one HIGH bit), every
byte as BSS (HIGH, LOW) and 8 bits MSB first, FES (LOW, HIGH), then HIGH. Header: reserved
bit, payload preamble indicator, null frame indicator, sync frame indicator, startup frame
indicator, frame ID (11), payload length (7, number of 2-byte words), header CRC (11),
cycle count (6). The header CRC is given by the host (the spec forbids the transmitting
controller to compute it), so the test computes it offline and checks it on the line. Header CRC: generator x^11+x^9+x^8+x^7+x^2+1, initial 0x01A, over sync,
startup, frame ID and payload length. Frame CRC: generator x^24+x^22+x^20+x^19+x^18+x^16+
x^14+x^13+x^11+x^10+x^8+x^7+x^6+x^3+x+1, initial 0xFEDCBA (channel A), over header and
payload. Both CRCs are computed here bit by bit from the generator polynomials. Bit time
gdBit = 400 ns at 2.5 Mbit/s; every edge must fall on that grid (the transmitter is
clocked, so no tolerance is allowed here)."""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late, load  # noqa: E402
from test import Bench  # noqa: E402

CLK_NS = 20
BIT_CLK = 20                 # 400 ns
PPI, NF, SYNC, STARTUP = 0, 1, 1, 1
FID, CYCLE = 348, 37
PAYLOAD = [0x12, 0x34, 0xA5, 0x5A, 0xFF, 0x01]


def poly_bits(exps):
    return sum(1 << e for e in exps)


HCRC_G = poly_bits([11, 9, 8, 7, 2, 0])
FCRC_G = poly_bits([24, 22, 20, 19, 18, 16, 14, 13, 11, 10, 8, 7, 6, 3, 1, 0])


def crc(bits, gen, width, init):
    reg = init
    for b in bits:
        fb = ((reg >> (width - 1)) & 1) ^ b
        reg = (reg << 1) & ((1 << width) - 1)
        if fb:
            reg ^= gen & ((1 << width) - 1)
    return reg


def tobits(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_flexray(dut):
    b = Bench(dut)
    await b.start()
    tx = Edges(b, 0)
    plen = len(PAYLOAD) // 2
    hc0 = crc([SYNC, STARTUP] + tobits(FID, 11) + tobits(plen, 7), HCRC_G, 11, 0x01A)   # offline, by the host (4.2.8)
    data = {0: plen, 1: CYCLE, 2: (hc0 << 5) >> 8, 3: (hc0 << 5) & 0xFF, 8: (PPI << 6) | (NF << 5) | (SYNC << 4) | (STARTUP << 3) | (FID >> 8), 9: FID & 0xFF}
    for i, x in enumerate(PAYLOAD):
        data[13 + i] = x
    with open(os.environ["ROW_FW"], encoding="utf8") as f:
        await load(b, f.read(), 1, data=data)
    await Timer(150, unit="us")
    assert (await late(b))[0] == 0

    ev = [(c, v) for c, v in tx.ev]
    t0 = next(c for c, v in ev if v == 0)          # TSS starts
    for c, _ in ev:
        if c >= t0:
            assert (c - t0) % BIT_CLK == 0, f"edge off the bit grid at {c}"
    lvl = lambda k: tx.level_at(t0 + k * BIT_CLK + BIT_CLK // 2)  # noqa: E731
    k = 0
    while lvl(k) == 0:
        k += 1
    assert 3 <= k <= 5, f"TSS {k} bits (gdTSSTransmitter 3..5 at 2.5 Mbit/s, Appendix B)"
    assert lvl(k) == 1, "FSS"
    k += 1
    nbytes = 5 + 2 * plen + 3
    raw, bitpos = [], []
    for _ in range(nbytes):
        assert (lvl(k), lvl(k + 1)) == (1, 0), f"BSS at bit {k}"
        k += 2
        for _ in range(8):
            raw.append(lvl(k))
            bitpos.append(t0 + k * BIT_CLK)
            k += 1
    assert (lvl(k), lvl(k + 1)) == (0, 1), "FES"
    k += 2
    assert all(c < t0 + (k - 1) * BIT_CLK + 1 for c, _ in ev if c > t0), "edges after FES"
    hdr = raw[:40]
    f = lambda a, n: int("".join(map(str, hdr[a:a + n])), 2)  # noqa: E731
    assert hdr[0] == 0 and hdr[1] == PPI and hdr[2] == NF and hdr[3] == SYNC and hdr[4] == STARTUP
    fid, ln, hc, cyc = f(5, 11), f(16, 7), f(23, 11), f(34, 6)
    assert (fid, ln, cyc) == (FID, plen, CYCLE), (fid, ln, cyc)
    want_hc = crc(hdr[3:23], HCRC_G, 11, 0x01A)
    assert hc == want_hc, f"header CRC {hc:#x}, spec {want_hc:#x}"
    pay = [int("".join(map(str, raw[40 + 8 * i:48 + 8 * i])), 2) for i in range(2 * plen)]
    assert pay == PAYLOAD, pay
    fc = int("".join(map(str, raw[-24:])), 2)
    want_fc = crc(raw[:-24], FCRC_G, 24, 0xFEDCBA)
    assert fc == want_fc, f"frame CRC {fc:#x}, spec {want_fc:#x}"
    dut._log.info(f"flexray: frame, ID {fid}, length {ln}, header CRC {hc:#x}, cycle {cyc}, "
                  f"payload {[hex(x) for x in pay]}, frame CRC {fc:#x}")

    expect = [f"Frame ID: {fid}", f"Payload length: {ln}", "Header CRC: 0x%X (OK)" % hc, f"Cycle: {cyc}"]
    expect += ["Data byte %d: 0x%02x" % (i, x) for i, x in enumerate(pay)]
    expect.append("Frame CRC: 0x%X (OK)" % fc)
    p = bitpos[40]                                  # MSB of payload byte 0
    out = os.environ["ROW_OUT"]
    with open(os.path.join(out, "expect.json"), "w") as fo:
        json.dump({"pd": "flexray:channel=p0:channel_type=A:bitrate=2500000",
                   "ann": "flexray=id:length:header-crc:cycle:data-byte:frame-crc",
                   "expect": expect,
                   "flip": {"ch": "p0", "t_ns": p * CLK_NS + 100, "dur_ns": 200},
                   "speed": "느리게 (규격 10 Mbit/s)"}, fo, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
