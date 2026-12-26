# can_gen_join.pe: 중간 휴지의 셋째 비트에서 상대가 시작하면 함께 중재하는지 보는 시험(저장소 시험 test_can_gen_sof_third_bit 의 기대 상태만 바꾼 사본)
"""The repository's test of can_gen.pe expects status 0x01 there, because that program gives way and receives."""
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from test_can_gen import (CanBench, GAP_RATES, RATES, check_record, fields_of, frame_bits, model_rx, model_tx, request)


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_can_join_sof_third_bit(dut):
    """A node SOF in the third intermission bit is a SOF (Bosch CAN 2.0 Part A 9.1, as
    docs/can.md 'Spec references' records it): the model sends frame B
    2.5 bits after the EOF of its frame A, once with the bus otherwise idle and once with a
    request of the chip held; the chip ACKs B and records it: status 0x01 on the idle bus, 0x21
    (lost arbitration) with a request held, because can_gen_join.pe sends its own frame against
    B; the held request goes out after B. At 125, 250 and 500 kbit/s."""
    b = CanBench(dut)
    await b.start()
    for kb in GAP_RATES:
        await b.load(RATES[kb])
        T = b.T
        for held in (False, True):
            n0 = len(b.records())
            fa = fields_of(dict(ident=0x101, data=[0x11]))
            fb = fields_of(dict(ident=0x102, data=[0x22, 0x33]))
            ba, _, _ = frame_bits(fa)
            bb, crc_b, _ = frame_bits(fb)
            if held:
                b.send(request(0x7A0, [0x44]))
            acked, t_slot, _, lost = await model_tx(b, ba)
            assert acked and lost is None
            await Timer(int(round(t_slot + 11.5 * T - get_sim_time("ps"))), unit="ps")
            acked_b, _, _, lost_b = await model_tx(b, bb)
            rx = cocotb.start_soon(model_rx(b)) if held else None  # before the chip's SOF
            recs = await b.wait_records(n0 + 2)
            if held:
                f = await rx
                assert f["id"] == 0x7A0 and f["crc_ok"]
                recs = await b.wait_records(n0 + 3)
            dut._log.info(f"CANG third bit {kb} kbit/s, request held {held}: B ACK {acked_b}, "
                          f"lost {lost_b}, records " + " ".join(f"{r[2]:#04x}" for r in recs[n0:]))
            assert acked_b and lost_b is None, f"B: ACK {acked_b}, lost {lost_b}"
            check_record(recs[n0 + 1], 0x21 if held else 0x01, fb, crc_b)
            await b.idle_bits(20)
