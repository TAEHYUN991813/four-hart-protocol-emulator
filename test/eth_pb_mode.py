# 10BASE-T 시험(test_eth, test_eth_rx)을 고치지 않고 Protocol Block 의 eth_pb.pe 로 돌리게 하는 호스트 절차 어댑터 (시험 없음)
# SPDX-License-Identifier: Apache-2.0
"""Import before test_eth and test_eth_rx with ETH_PB=1 (tb.v ETH_PB maps the pins):
    ETH_PB=1 make COCOTB_TEST_MODULES=eth_pb_mode,test_eth,test_eth_rx
LINE_CFG bits 1 and 0 are reserved on the chip since step 4; the tests still write them, and this
adapter alone reads them, as below. The host procedure of the Protocol Block (director decision 1, 2026-11-30): after Bench.start,
after every LINE_CFG write and after every soft reset (which clears the unit and the line
settings) the host runs firmware/eth_pb.pe on hart 1 (SU_OWN 1) and writes the line settings.
LINE_CFG has no effect on the Protocol Block; its bits are carried over to the same Protocol
Block settings: bit 0 fb_tx (off: FRAME_TX reaches no unit and the PB pins stay quiet),
bit 1 link pulses, bit 2 crc_tx, bit 3 the address rule with the RX_MATCH bytes. fb_rx is always on.
The tests' judges are not touched."""
import os

import cocotb
import test
from cocotb.utils import get_sim_time
from test_eth_pb import line_settings, pb_fw
from test_su_chip import start_fw, wait_halt

DATA_W = 0x12

_start, _xfer, _load = test.Bench.start, test.Bench.xfer, test.Bench.load


def _pb_words():
    from peasm import assemble
    return assemble(pb_fw())[0]


async def _pb_boot(b):
    s = b._pb
    s["busy"] = True
    t0 = get_sim_time("us")
    try:
        cfg, mac = s["cfg"], s["mac"]
        flt = bool(cfg & 8 and mac)
        # link pulses only with the pins on (bit 0 and bit 1), as the old unit (post-hoc adapter
        # fix, 2026-11-30 02:46, after the base run: test_eth_disabled_drives_nothing)
        data = [(1 if cfg & 3 == 3 else 0) | (2 if flt else 0)] + list(mac if flt else bytes(6))
        if not s.get("loaded"):
            await start_fw(b, pb_fw(), data=[(0x18, data)], owner=1, harts=2)
            s["loaded"] = True
        else:
            # the program memory is kept by a soft reset: run eth_pb.pe again without loading it
            # (post-hoc adapter fix, 2026-11-30 02:46: a full load took 3.0 ms, 13 of them timed
            # out test_eth_soft_reset_idle_at_any_phase)
            await b.xfer([0x01, 0])
            await b.xfer([DATA_W, 0x18] + data)
            await b.xfer([0x46, 1])
            await b.xfer([0x02, 0x02, 0x00])          # hart 1 at 512
            await b.xfer([0x01, 4])
            await b.xfer([0x01, 2])
        await wait_halt(b, mask=0x80)
        await b.xfer([0x46, 0])        # the unit to hart 0, as it holds it: txframe/rxarm of hart 0 (net.pe)
        seq, lc = line_settings(bool(cfg & 4))
        await b.xfer(seq)
        await b.xfer([lc[0], lc[1], lc[2] & (0xFF if cfg & 1 else 0x7F)])
        s["boots"] += 1
        if os.environ.get("ETH_PB_LOG"):
            cocotb.log.info(f"ETH_PB boot {s['boots']}: cfg {s['cfg']:#04x}, {get_sim_time('us') - t0:.1f} us")
    finally:
        s["busy"] = False


async def start(self, *a, **kw):
    r = await _start(self, *a, **kw)
    self._pb = {"cfg": 1, "mac": None, "busy": False, "boots": 0}
    await _pb_boot(self)
    return r


async def xfer(self, data, *a, **kw):
    r = await _xfer(self, data, *a, **kw)
    s = getattr(self, "_pb", None)
    if s is not None and not s["busy"] and data:
        if data[0] == 0x45:
            s["mac"] = bytes(data[1:7])
        elif data[0] == 0x42 and len(data) > 1:
            s["cfg"] = data[1]
            await _pb_boot(self)
        elif data[0] == 0x01 and len(data) > 1 and data[1] & 4:
            await _pb_boot(self)
    return r


async def load(self, words, *a, **kw):
    """A test's own program (net.pe, a small txframe/rxarm program) with eth_pb.pe at 512 for hart 1:
    the host procedure loads both (docs/ethernet_pb.md). A program that reaches 512 is an error."""
    s = getattr(self, "_pb", None)
    if s is not None and not s["busy"]:
        pb = _pb_words()
        assert len(words) <= 512, f"a program of {len(words)} words reaches eth_pb.pe at 512"
        words = list(words) + [0] * (512 - len(words)) + pb[512:]
    return await _load(self, words, *a, **kw)


test.Bench.start, test.Bench.xfer, test.Bench.load = start, xfer, load
