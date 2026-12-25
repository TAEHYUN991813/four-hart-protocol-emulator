# 칩 안의 서명 분석기(hart 0 자극, hart 1 분석)를 HP 서명 분석 방식(16단 레지스터, x^16+x^12+x^9+x^7+1, START/STOP 문)으로 쓴 모델과 견주고 sigrok 기대값을 남기는 시험
"""sigrok row signature (heldout/sigrok_list, batch A).

Model: Hewlett-Packard signature analysis (HP Journal, May 1977, "Signature Analysis: A
New Digital Field Service Method"; HP 5004A): a 16-stage register, stage 1 takes DATA xor
stages 7, 9, 12 and 16 at each selected CLOCK edge (falling here) while the gate is open;
START and STOP are sampled on the same edges, the gate opens at the edge where START has
risen (that bit counts) and closes at the edge where STOP has risen (that bit does not).
The 16 bits are shown as four characters of 0123456789ACFHPU, each from four stages,
stage 16 first (the grouping of stages into characters is not in the documents at hand:
it is chosen as stages 16..13 for the first character, most significant first).
The test computes the signature twice, from the host's bits and from the recorded pins,
and the chip's analyzer hart must give the same 16 bits. Written from that description,
not from the decoder."""
import json
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load  # noqa: E402
from test import Bench  # noqa: E402

START, STOP, CLK, DATA = 0, 1, 2, 3
CLK_NS = 20
CHARS = "0123456789ACFHPU"
FRAMES = [[0x00] * 3, [0xFF] * 2, [0x5A], list(b"HP5004A"),
          [random.Random(5004).randrange(256) for _ in range(20)], [0x80]]


class Register:
    """Stages q[1]..q[16] of the signature register."""

    def __init__(self):
        self.q = [0] * 17

    def clock(self, d):
        fb = d ^ self.q[7] ^ self.q[9] ^ self.q[12] ^ self.q[16]
        self.q = [0, fb] + self.q[1:16]

    def value(self):
        """As the chip sends it: bit 15 = stage 1, bit 0 = stage 16."""
        return sum(self.q[j] << (16 - j) for j in range(1, 17))

    def text(self):
        return "".join(CHARS[8 * self.q[16 - 4 * k] + 4 * self.q[15 - 4 * k]
                             + 2 * self.q[14 - 4 * k] + self.q[13 - 4 * k]] for k in range(4))


def from_bits(bits):
    r = Register()
    for d in bits:
        r.clock(d)
    return r


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_signature(dut):
    b = Bench(dut)
    await b.start()
    lines = [Edges(b, p) for p in range(4)]
    with open(os.environ["ROW_FW"], encoding="utf8") as f:
        await load(b, f.read(), 3)
    host = Host(b)
    for fr in FRAMES:
        host.out += [len(fr) & 0xFF] + fr
    await host.wait_got(2 * len(FRAMES), timeout_us=20_000)
    await Timer(20, unit="us")
    await host.stop()
    assert (await late(b)) == (0, 0)
    chip = [host.got[i] << 8 | host.got[i + 1] for i in range(0, len(host.got), 2)]

    # from the host's bits
    want = [from_bits([(x >> (7 - i)) & 1 for x in fr for i in range(8)]) for fr in FRAMES]
    # from the pins: HP gate on the falling CLOCK edges
    st, sp, clk, dat = lines
    pins = []
    prev_s = prev_p = 0
    gate, reg, spans, sig0 = False, None, [], None
    for c, v in clk.ev:
        if v != 0:
            continue
        for e, n in ((st, "START"), (sp, "STOP"), (dat, "DATA")):
            assert all(abs(x - c) > 2 for x, _ in e.ev), f"{n} moves at the CLOCK edge {c}"
        s, p, d = st.level_at(c), sp.level_at(c), dat.level_at(c)
        if not gate:
            if s and not prev_s:
                gate, reg, sig0 = True, Register(), c
        elif p and not prev_p:
            gate = False
            pins.append(reg)
            spans.append((sig0, c))
        if gate:
            reg.clock(d)
        prev_s, prev_p = s, p
    assert [r.value() for r in pins] == [r.value() for r in want], "pins differ from the host's bits"
    assert chip == [r.value() for r in want], (
        "chip " + " ".join(f"{x:04X}" for x in chip) + " model " + " ".join(f"{r.value():04X}" for r in want))
    dut._log.info("signatures: " + " ".join(r.text() for r in want))

    # sigrok signature decoder: one Sig annotation per frame
    fc = [c for c, v in clk.ev if v == 0 and spans[0][0] <= c < spans[0][1]]
    out = os.environ["ROW_OUT"]
    with open(os.path.join(out, "expect.json"), "w") as f:
        json.dump({"pd": "signature:start=p0:stop=p1:clk=p2:data=p3", "ann": "signature=sig",
                   "expect": [r.text() for r in want],
                   # DATA of the third bit of the first frame (all zeros: 0000 then not)
                   "flip": {"ch": "p3", "t_ns": fc[2] * CLK_NS - 100, "dur_ns": 200},
                   "speed": "규격"}, f, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
