# POCSAG 펌웨어의 경계 시험: 허용 최대 identity·문자·길이와 두 호출 최장 배치(4 묶음), 거절 바로 옆 값, 수신 비트율 +-2 %·+-3 %
# SPDX-License-Identifier: Apache-2.0
"""Boundary tests of firmware/pocsag.pe (blind round 3, pick 1), judged by the same model
(pocsag_model.py, ITU-R M.584-2 Annex 1) and helpers as test_pocsag_tx.py and
test_pocsag_rx.py. Written by the firmware session; the judge is unchanged.

- tx_max: both sides of the limits of the host contract: identity 2^21 - 1, function 3,
  40 characters of code 127 (accepted and sent), and two such calls in frames 7 and 6, the longest
  placement (4 batches, 64 codewords); 41 characters / code 128 refused (E1) right next to it.
- rx_rate_2 / rx_rate_3: the decoder at the sender's period 2 % and 3 % off the CONFIG period (the
  prediction of heldout/prereg_pocsag.md: at least +-2 %).
"""
import cocotb
from late_check import no_late_at_end

import test_pocsag_tx as tx
import test_pocsag_rx as rx
import pocsag_model as pm


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_bound_tx_max(dut):
    b = await tx.setup(dut)
    for cmd in (tx.send_cmd([(0x1FFFFF, 3, [127] * 41)]), tx.send_cmd([(0x1FFFFF, 3, [127] * 39 + [128])]),
                tx.send_cmd([(0x1FFFFF, 0, [15] * 39 + [16])])):
        await b.send(cmd)
        assert await b.recv(1, timeout_ms=2) == [tx.E_ARG], cmd[:8]
    rows = [await tx.transmit(b, [(0x1FFFFF, 0, [15] * 40)])]
    calls = [(0x1FFFFF, 3, [127] * 40), (0x00000E, 3, list(range(88, 128)))]
    assert pm.batches_in_order(calls) == 4
    rows.append(await tx.transmit(b, calls))
    assert rows[-1]["batches"] == 4, rows
    dut._log.info(f"POCSAG bound tx: {rows}")


async def rate_case(dut, rates):
    b, h = await rx.setup(dut)
    rows = []
    text = list(b"RATE")
    for rate in rates:
        calls = [(rx.ME, 0, [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]), (rx.ME, 3, text)]
        await rx.listen(h, rx.ME, 2)
        await rx.drive(b, pm.bits_of(pm.build(calls), rx.PRE), rate=rate)
        got = await rx.reports(h, 2)
        want = [(rx.REP_OK, f, rx.expect(f, c)) for _, f, c in calls]
        assert got == want, (rate, got, want)
        rows.append(rate)
    await h.stop()
    dut._log.info(f"POCSAG bound rx rate: {rows} reported right")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_bound_rx_rate_2(dut):
    """Sender 2 % slower and faster: two calls (numeric, alphanumeric) reported each time."""
    await rate_case(dut, (1.02, 0.98))


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_bound_rx_rate_3(dut):
    """Sender 3 % slower and faster (beyond the prediction; measured, not required)."""
    await rate_case(dut, (1.03, 0.97))
