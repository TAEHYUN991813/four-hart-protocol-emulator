# G474 배선 판 3(SCL = P0, SDA = P1, 상승 지연 TR_NS): I2C 자체 탐색 펌웨어가 찾은 두 끝을, 읽는 순간을 정해 둔 호스트 모형의 값과 견주는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The chip finds when an I2C host reads SDA. The host is the controller model of test/test_i2c_pelwin.py:
it reads SDA at one instant, the SCL rise + t_read, which the test chooses and the firmware does not know.

One case = LOW, HIGH and t_read in ns. The host does 48 rounds of (write register address 0, repeated
START, read 8 bytes) and (write the 8 bytes read to register 0), then reads 16 result registers.
Expected ends, in clocks from the predicted SCL fall (20 ns a clock):
  hi: the bit still arrives before the read of its own clock: (LOW + t_read) / 20
  lo: it does not arrive before the read of the clock before: -(HIGH - t_read) / 20
PAUSE_NS: SCL stays low this long before the repeated START, as with the vendor's driver of the Zynq's
I2C controller on the board (about 79 us): the launcher then learns the period again in every read.
CASES of the environment: "low,high,t_read;..." in ns.
"""
import os
import sys

import cocotb
from cocotb.triggers import Timer

HERE = os.path.dirname(os.path.abspath(__file__))
TEST = os.environ["PE_TEST_DIR"]
sys.path.insert(0, TEST)
sys.path.insert(0, os.path.join(TEST, "..", "tools"))
from test import Bench  # noqa: E402
from test_i2c import Bus  # noqa: E402
from test_i2c_pelwin import HostSda, ReadAt, boot_text  # noqa: E402

ADDR, SCL, SDA = 0x42, 0, 1
TR_NS = float(os.environ.get("TR_NS", "0"))          # rise delay of the lines
CTL_RISE = TR_NS * float(os.environ.get("DCTL", "0.6"))   # the host sees a rise of SCL or SDA this late; the chip's pad (tb.v) 0.5 * TR_NS
CASES = [tuple(float(x) for x in c.split(",")) for c in os.environ.get("CASES", "1400,1167,668").split(";")]
ID, PATTERN = [0x50, 0x45, 0x4C, 0x32], [0xA5, 0x5A, 0xC3, 0x3C]


PAUSE_NS = int(os.environ.get("PAUSE_NS", "79000"))


class Host(ReadAt):
    async def _scl_high(self):
        await super()._scl_high()
        if CTL_RISE:
            await Timer(CTL_RISE, unit="ns")                # the host counts its HIGH from the rise as it sees it

    async def restart(self):
        await Timer(PAUSE_NS, unit="ns")
        await super().restart()


def s8(v):
    return v - 256 if v > 127 else v


async def search(c, gap_ns):
    got = []
    for k in range(48):
        acks, r = await c.read(ADDR, 8, ptr=0)
        assert all(acks) and r[:4] == ID, (k, acks, r)
        await Timer(gap_ns, unit="ns")
        a = await c.write(ADDR, [0] + r)
        assert all(a), (k, a)
        await Timer(gap_ns, unit="ns")
        got.append(r)
    acks, res = await c.read(ADDR, 16, ptr=0)
    assert all(acks), acks
    return got, res


@cocotb.test()
async def test_i2c_pel_auto(dut):
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCL, SDA)
    with open(os.path.join(HERE, os.environ.get("FW", "i2c_target_pel_auto.pe")), encoding="utf8") as f:
        words = await boot_text(b, f.read(), {})
    await Timer(30000, unit="ns")                           # the firmware clears its memory first
    bad = 0
    for i, (low, high, tr) in enumerate(CASES):
        c = Host(bus, HostSda(bus, CTL_RISE), tr, low_ns=low, high_ns=high, hold_ns=300, name=f"host{i}")
        if i:
            assert all(await c.write(ADDR, [0xFF, 0]))        # restart
            await Timer(30000, unit="ns")
        got, res = await search(c, 30000)
        bm = int.from_bytes(bytes(res[10:]), "little")
        lo, hi, off = s8(res[4]), s8(res[5]), s8(res[6])
        per = res[7] + res[8] / 256 + 256 * res[9]
        seen = [k for k in range(48) if got[k][4:] == PATTERN]
        assert seen == [k for k in range(48) if bm >> k & 1], "bitmap differs from what the host read"
        elo, ehi = -(high - tr) / 20, (low + tr) / 20
        ok = abs(lo - elo) <= 1.5 and (abs(hi - ehi) <= 1.5 if ehi < 126 else hi == 127) and abs(per - (low + high + CTL_RISE) / 20) < 0.5
        bad += not ok
        for _ in range(3):
            assert (await c.read(ADDR, 16, ptr=0))[1] == res, "result read differs"
        dut._log.info(f"I2C AUTO {words} words, LOW {low} HIGH {high} t_read {tr} ns: bitmap {bm:012x} lo {lo} (true {elo:.1f}) "
                      f"hi {hi} (true {ehi:.1f}) offset {off} period {per:.2f} (true {(low + high + CTL_RISE) / 20:.2f}) tr {TR_NS:.0f} {'OK' if ok else 'WRONG'}")
        await Timer(30000, unit="ns")
    assert not bad, f"{bad} of {len(CASES)} cases wrong"
