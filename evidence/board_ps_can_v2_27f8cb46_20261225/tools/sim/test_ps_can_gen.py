# PS CAN0(EMIO, preset 9)의 두 노드 버스에서 칩의 can_gen.pe(현재 가지 끝 판)와 규격 모형 노드가 양방향·표준/확장 ID 로 주고받는 연결 시뮬레이션(보드 CAN 시험의 예측용)
"""Connection simulation of the PS-host CAN test (ps_hosts, sub2 2026-12-25), on tb_ps.v.

The bus is the one of ps_emio_glue.v in preset 9: the wired AND of the chip's TXD (P0) and
the PS controller's emio_can0_phy_tx, read by the chip on P1 and by the PS on
emio_can0_phy_rx, with no transceiver and no delay. The PS controller is stood in for by
the model node of test_can_gen.py (written from Bosch CAN 2.0 / ISO 11898-1, not from the
firmware and not a model of the Xilinx CAN IP): it decodes the chip's frames with its own
CRC and destuffing and drives the ACK slot, and it sends frames the chip must ACK.
At 250 and 500 kbit/s: the chip sends a standard and an extended 8-byte frame (record 0x81,
the model's CRC right), the model sends the same two (chip record 0x01, ACKed).
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, FallingEdge, with_timeout
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
os.environ.setdefault("CAN_GEN_FW", os.path.join(HERE, "can_gen.pe"))
import test_can_gen as cg  # noqa: E402
from test import Bench  # noqa: E402

FRAMES = (dict(ident=0x0F0, data=[0x0F, 0xF0, 0x83, 0xE0, 0x7C, 0x1F, 0x00, 0xFF]),
          dict(ident=0x1ABCDEF5, ide=1, data=[0x55, 0xAA, 0x00, 0xFF, 0x12, 0x34, 0x56, 0x78]))


class PsCanBench(cg.CanBench):
    """CanBench with the model node on the PS EMIO pins of tb_ps (preset 9)."""

    async def start(self):
        await Bench.start(self)
        self.dut.ps_preset.value = 9
        self.dut.can_phy_tx.value = 1
        cocotb.start_soon(self._edges())

    async def _edges(self):                 # chip TXD edges, kept for the helpers that read them
        while True:
            await Edge(self.dut.p0)
            self.p0_edges.append((get_sim_time("ps"), int(self.dut.p0.value)))

    def update(self):
        self.dut.can_phy_tx.value = self.node

    def bus(self):
        return int(self.dut.can_phy_rx.value)

    async def fall(self):
        await FallingEdge(self.dut.can_phy_rx)


async def both_ways(dut, kb):
    b = PsCanBench(dut)
    await b.start()
    await b.load(cg.RATES[kb])
    for kw in FRAMES:                        # chip -> PS
        fl = cg.fields_of(kw)
        _, crc, _ = cg.frame_bits(fl)
        f, rec = await with_timeout(cg.chip_tx(b, kw), 5, "ms")
        cg.check_record(rec, 0x81, fl, crc)
        assert f["crc_ok"]
        dut._log.info(f"PS CAN {kb} kbit/s chip->PS id {f['id']:#x} ide {f['ide']} data {bytes(f['data']).hex()} "
                      f"crc ok {f['crc_ok']} record status {rec[2]:#04x}")
        await b.idle_bits(4)
    for kw in FRAMES:                        # PS -> chip
        fl = cg.fields_of(kw)
        bits, crc, _ = cg.frame_bits(fl)
        n0 = len(b.records())
        acked, t_slot, T, lost = await with_timeout(cg.model_tx(b, bits), 5, "ms")
        rec = (await b.wait_records(n0 + 1, timeout_us=2000))[n0]
        cg.check_record(rec, 0x01, fl, crc)
        assert acked and lost is None, (acked, lost)
        dut._log.info(f"PS CAN {kb} kbit/s PS->chip id {kw['ident']:#x} ide {kw.get('ide', 0)} ACKed {acked} "
                      f"record status {rec[2]:#04x}")
        await b.idle_bits(4)
    assert not await b.late()


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_ps_can_gen_250k(dut):
    await both_ways(dut, 250)


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_ps_can_gen_500k(dut):
    await both_ways(dut, 500)


@cocotb.test(timeout_time=120, timeout_unit="ms")
async def test_ps_can_gen_125k(dut):
    """125 kbit/s (added 12-25 08:1x: the board's can0_ref 46.875 MHz cannot make 500 kbit/s within 0.5 %)."""
    await both_ways(dut, 125)
