# 칩이 AC'97 컨트롤러(SDATA_OUT 송신)일 때, 시험이 코덱처럼 느린 BIT_CLK 를 주고 LM4550 데이터시트의 AC-link 출력 프레임 규칙으로 쓴 코덱 모델로 판정하며 sigrok 기대값을 남기는 시험
"""sigrok row ac97 (heldout/sigrok_list, batch D).

Model (National Semiconductor LM4550 datasheet, AC Link Serial Interface Protocol and the
AC timing table; an AC '97 rev 2.1 codec; see notes/ac97.md): the codec drives BIT_CLK
(here 1 MHz from this test, 12.288 MHz in the specification); the controller clocks SYNC
and SDATA_OUT on rising BIT_CLK and the codec samples SDATA_OUT on falling BIT_CLK; a frame
starts with a low-to-high SYNC; the first tag bit is the one sampled on the falling edge
after the one where SYNC is first seen high; a frame is 256 bits: tag (16) and twelve
20-bit slots, MSB first; SYNC is high for 16 BIT_CLKs. Tag: bit 15 valid frame, bits
14..3 slot valid, 1..0 codec ID. Slot 1: bit 19 read, 18..12 address, 11..0 zero. Slot 2:
19..4 data, 3..0 zero (all zero for a read). TDSETUP 15 ns, TDHOLD 5 ns around falling
BIT_CLK (SYNC is held to the same here). The delay of the outputs after rising BIT_CLK is
measured and logged; it is far above a 33/12 MHz part's output delay (see notes)."""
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
SYNC, BCLK, SDO = 0, 1, 2
HALF_NS = int(os.environ.get("AC97_HALF_NS", "500"))   # BIT_CLK 1 MHz; the variable is only for the speed probe in notes/ac97.md
# (read, address, data, left, right) per frame; tag from what is valid
FRAMES = [(0, 0x02, 0x0808, 0x1234, 0xFEDC), (1, 0x26, None, 0x0F0F, 0x7001)]


def frame_bytes(f):
    rd, addr, data, l, r = f
    valid = 0b1000 | (0b0100 if data is not None else 0) | 0b0011     # slots 1..4
    tag = 0x8000 | (valid << 11)
    d = data or 0
    return [tag >> 8, tag & 0xFF, (rd << 7) | addr, 0, d >> 8, d & 0xFF, l >> 8, l & 0xFF, r >> 8, r & 0xFF]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_ac97(dut):
    b = Bench(dut)
    await b.start()
    lines = [Edges(b, p) for p in range(3)]
    data, a = {}, 0
    for f in FRAMES:
        for x in frame_bytes(f):
            data[a] = x
            a += 1
    with open(os.environ["ROW_FW"], encoding="utf8") as fh:
        await load(b, fh.read(), 1, data=data)

    async def bitclk():
        while True:
            b.drive(BCLK, 0)
            await Timer(HALF_NS, unit="ns")
            b.drive(BCLK, 1)
            await Timer(HALF_NS, unit="ns")
    task = cocotb.start_soon(bitclk())
    await Timer(600, unit="us")
    task.cancel()
    assert (await late(b))[0] == 0

    sy, ck, sd = lines
    falls = [c for c, v in ck.ev if v == 0]
    rises = [c for c, v in ck.ev if v == 1]
    for c in falls:
        for e in (sy, sd):
            for x, _ in e.ev:
                assert not (c * CLK_NS - 15 < x * CLK_NS < c * CLK_NS + 5 or x == c), f"set-up/hold at BIT_CLK fall {c}"
    delays = []
    for e in (sy, sd):
        for x, _ in e.ev:
            r = max((c for c in rises if c <= x), default=None)
            if r is not None:
                delays.append((x - r) * CLK_NS)
    samples = [(sy.level_at(c), sd.level_at(c), c) for c in falls]
    frames, k = [], 1
    while k < len(samples):
        if samples[k - 1][0] == 0 and samples[k][0] == 1:
            bits = samples[k + 1:k + 257]
            if len(bits) < 256:
                break
            hi = sum(1 for s in samples[k:k + 256] if s[0])   # the last bit may carry the next SYNC
            assert hi == 16 and all(s[0] for s in samples[k:k + 16]), f"SYNC high for {hi} BIT_CLKs"
            frames.append(bits)
            k += 256
        else:
            k += 1
    got = []
    for bits in frames:
        v = [x for _, x, _ in bits]
        num = lambda a, n: int("".join(map(str, v[a:a + n])), 2)  # noqa: E731
        tag = num(0, 16)
        slots = [num(16 + 20 * i, 20) for i in range(12)]
        assert tag >> 15 == 1, "valid frame bit"
        vs = (tag >> 3) & 0xFFF
        assert tag & 0b100 == 0, "tag bit 2"
        rd, addr, low = slots[0] >> 19, (slots[0] >> 12) & 0x7F, slots[0] & 0xFFF
        assert low == 0 and slots[1] & 0xF == 0, "reserved bits of slots 1, 2"
        if rd:
            assert slots[1] == 0, "slot 2 of a read"
        assert all(s == 0 for s in slots[4:]), "slots 5..12"
        got.append((rd, addr, None if rd else slots[1] >> 4, slots[2] >> 4, slots[3] >> 4, vs, tag & 3, bits[0][2], slots))
    assert [g[:5] for g in got] == FRAMES, got
    dut._log.info(f"ac97: frames {[(g[0], hex(g[1]), g[2], hex(g[3]), hex(g[4]), hex(g[5])) for g in got]}, "
                  f"outputs change {min(delays)}..{max(delays)} ns after rising BIT_CLK")

    expect = []
    for rd, addr, d, l, r, vs, cid, _, slots in got:
        expect += ["READY: 1", "VALID: {:3x}".format(vs), "CODEC: {:1x}".format(cid),
                   "READ" if rd else "WRITE", "ADDR: {:2x}".format(addr)]
        if d is not None:
            expect.append("DATA: {:4x}".format(d))
        expect += ["{:05x}".format(slots[2]), "{:05x}".format(slots[3])]
    t = frames[0][16 + 40][2]         # MSB of slot 3 (left PCM) of frame 1
    out = os.environ["ROW_OUT"]
    with open(os.path.join(out, "expect.json"), "w") as fo:
        json.dump({"pd": "ac97:sync=p0:clk=p1:out=p2",
                   "ann": "ac97=slot-out-tag:slot-out-cmd-addr:slot-out-cmd-data:slot-out-03:slot-out-04",
                   "expect": expect,
                   "flip": {"ch": "p2", "t_ns": t * CLK_NS - 100, "dur_ns": 200},
                   "speed": "느리게 (BIT_CLK 1 MHz, 규격 12.288 MHz)"}, fo, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
