# POCSAG 복호기(호출기) 펌웨어를 ITU-R M.584-2 부속서 1 로 쓴 송신 모형으로 판정하는 cocotb 시험: 제 frame 만 보기, 숫자·영숫자·호출음 전용, 묶음 넘김, 판독 불가 codeword, 도중 수신, 비트율 차이
# SPDX-License-Identifier: Apache-2.0
"""Tests of the POCSAG decoder of the pocsag firmware (blind round 3, pick 1): the chip as a
pager. Run from a private run directory with COCOTB_TEST_MODULES=test_pocsag_rx; POCSAG_FW
selects another firmware file. CONFIG, SEND and the line conventions are in
test_pocsag_tx.py; the transmissions here are built by pocsag_model.py from Recommendation
ITU-R M.584-2 Annex 1.

Host contract of the decoder:

  LISTEN  03 I2 I1 I0 C   the chip is a pager of the 21-bit identity I. It reads line P1
                          at the CONFIG bit period, synchronizes on the SC of each batch
                          and looks for address codewords of I only in frame I & 7 (1.2),
                          in either codeword of the frame. For every call to I (any
                          function bits) it sends one report when the message has ended
                          (an address or idle codeword, 1.2, 2.5.1); after C reports
                          (C = 1..255) it answers A0 and takes the next command.
  report  S F L X1 .. XL  F the function bits; L characters: for F = 0, 5 per message
                          codeword (fill spaces included, codes 0..15, Table 3); for F = 3,
                          every complete 7-bit character of the message codewords (fill
                          included, a partial character at the end dropped, 2.2); for F = 1
                          and 2 the tests send no message, L = 0. S = A1: every message
                          codeword decipherable. S = E5: one or more message codewords were
                          indecipherable, never two in a row; their characters are reported in
                          their places with whatever value (the tests do not compare them).
                          S = E6: the message ended at two successive indecipherable message
                          codewords (2.5.1); only the characters of the codewords before them.
"Indecipherable" in the tests is a codeword with three bits inverted: the code (BCH(31,21)
with an even parity bit, minimum distance 6) detects it whether or not a decoder corrects one
or two errors, so a firmware may correct errors or not. An address codeword with three bits
inverted is not the pager's address.

Line P1: driven by the test, low when idle, high for a 1. The source gives no bit rate; the
tests send at the CONFIG period of 500 clocks, and test_pocsag_rx_rate at 0.5 % slower
and faster (that tolerance is the tests' choice, not the source's). Preambles are 64 bits
(the source asks the sender for 576; a receiver that needs fewer is not wrong), and
test_pocsag_rx_late_start sends none (2.3).
"""
import os
import sys

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Host, load  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402
import pocsag_model as pm  # noqa: E402

FW = os.environ.get("POCSAG_FW", os.path.join(HERE, "..", "firmware", "pocsag.pe"))
RX = 1
PERIOD = 500
OK = 0xA0
REP_OK, REP_ONE_BAD, REP_TWO_BAD = 0xA1, 0xE5, 0xE6
ME = 0x0B6B5           # the pager of these tests: frame 5
PRE = 64


def config_cmd(period, n):
    return [0x01, (period >> 16) & 0xFF, (period >> 8) & 0xFF, period & 0xFF, n]


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


async def setup(dut):
    b = Bench(dut)
    await b.start()
    b.drive(RX, 0)
    await load(b, fw(), 1)
    await b.send(config_cmd(PERIOD, 2))
    assert await b.recv(1, timeout_ms=2) == [OK]
    return b, Host(b)


async def drive(b, bits, rate=1.0):
    """Send bits on P1 at PERIOD x rate clocks per bit, edges at absolute times (no drift
    from rounding), then leave the line low."""
    per_ps = PERIOD * CLK_PS * rate
    t0 = get_sim_time("ps")
    lv = None
    for k, bit in enumerate(bits + [0]):
        if bit != lv:
            target = t0 + round(k * per_ps)
            now = get_sim_time("ps")
            if target > now:
                await Timer(target - now, unit="ps")
            b.drive(RX, bit)
            lv = bit
    await Timer(round(4 * per_ps), unit="ps")


async def listen(h, ident, count):
    h.out += [0x03, (ident >> 16) & 0xFF, (ident >> 8) & 0xFF, ident & 0xFF, count]
    await h.wait_sent(2000)


async def reports(h, count, timeout_us=20000):
    """count reports and the final A0; returns [(S, F, chars)]."""
    out, pos = [], 0
    for _ in range(count):
        await h.wait_got(pos + 3, timeout_us)
        s, f, n = h.got[pos:pos + 3]
        await h.wait_got(pos + 3 + n, timeout_us)
        out.append((s, f, h.got[pos + 3:pos + 3 + n]))
        pos += 3 + n
    await h.wait_got(pos + 1, timeout_us)
    assert h.got[pos] == OK, f"after {count} reports: {h.got[pos:]}"
    del h.got[:pos + 1]
    return out


def expect(func, chars):
    """The characters a pager reports for a clean message (fill included)."""
    if not pm.msg_len(chars, func):
        return []
    return pm.unpack(pm.pack(chars, func), func)[0]


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_rx_calls(dut):
    """One transmission with five calls: a numeric call to a pager of frame 2, a call without
    message to another pager of frame 5, then three to this pager (numeric 8 characters,
    alphanumeric 9, function 10 without message). The pager reports its three calls, in
    order, with the fill characters; the other two are not reported."""
    b, h = await setup(dut)
    mine = [(ME, 0, [3, 1, 4, 1, 5, 9, 2, 6]), (ME, 3, list(b"CALL ME! ")), (ME, 2, [])]
    calls = [(0x00002, 0, [1]), (ME ^ 0x100, 1, [])] + mine
    await listen(h, ME, 3)
    await drive(b, pm.bits_of(pm.build(calls), PRE))
    got = await reports(h, 3)
    want = [(REP_OK, f, expect(f, c)) for _, f, c in mine]
    assert got == want, (got, want)
    await h.stop()
    dut._log.info(f"POCSAG rx: three calls of this pager among five: {got}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_rx_frame_rule(dut):
    """1.2: an address codeword with this pager's 18 address bits in frame 4 (identity
    ME ^ 1) and in frame 7 is another pager's and is not reported; the call in frame 5 that
    follows is, also when its address is in the second codeword of the frame."""
    b, h = await setup(dut)
    rows = []
    for half in (False, True):
        calls = [(ME ^ 1, 0, [1, 1]), (ME ^ 2, 1, []), (ME, 0, [2, 0, 2, 6])]
        await listen(h, ME, 1)
        await drive(b, pm.bits_of(pm.build(calls, second_half=half), PRE))
        got = await reports(h, 1)
        assert got == [(REP_OK, 0, expect(0, [2, 0, 2, 6]))], (half, got)
        rows.append(got)
    await h.stop()
    dut._log.info(f"POCSAG rx frame rule: {rows}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_rx_long_message(dut):
    """An alphanumeric message of 40 characters, 14 message codewords, from frame 5 into the
    next batch: the pager skips the SC inside the message (1.2) and reports all 40."""
    b, h = await setup(dut)
    text = list(b"THE SC IS NOT DISPLACED BY MESSAGES (1.2)")[:40]
    calls = [(ME, 3, text)]
    assert pm.batches_in_order(calls) == 2
    await listen(h, ME, 1)
    await drive(b, pm.bits_of(pm.build(calls), PRE))
    got = await reports(h, 1)
    assert got == [(REP_OK, 3, expect(3, text))], got
    assert len(got[0][2]) == 40
    await h.stop()
    dut._log.info(f"POCSAG rx long message: {bytes(got[0][2])}")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_rx_errors(dut):
    """Indecipherable codewords (three bits inverted). A numeric message of 4 codewords with
    the 2nd bad: E5, the characters of codewords 1, 3 and 4 right. A message of 4 with the
    2nd and 3rd bad: E6 with the 5 characters of codeword 1 (2.5.1). A call whose address
    codeword is bad: not reported; the good call after it is."""
    b, h = await setup(dut)
    digits = [1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0]
    rows = []
    for bad, status, n_chars in (([2], REP_ONE_BAD, 20), ([2, 3], REP_TWO_BAD, 5)):
        cws = pm.build([(ME, 0, digits)])
        p = cws.index(pm.address_cw(ME, 0))
        for k in bad:
            cws[p + k] = pm.corrupt(cws[p + k], (3, 11, 27))
        await listen(h, ME, 1)
        await drive(b, pm.bits_of(cws, PRE))
        got = await reports(h, 1)
        (s, f, chars), = got
        assert (s, f, len(chars)) == (status, 0, n_chars), got
        for k in range(n_chars // 5):
            if k + 1 not in bad:
                assert chars[5 * k:5 * k + 5] == digits[5 * k:5 * k + 5], (k, got)
        rows.append(got)
    calls = [(ME, 0, [8, 8]), (ME ^ 0x40, 1, []), (ME, 0, [6])]
    cws = pm.build(calls)
    p = cws.index(pm.address_cw(ME, 0))
    cws[p] = pm.corrupt(cws[p], (5, 13, 30))
    await listen(h, ME, 1)
    await drive(b, pm.bits_of(cws, PRE))
    got = await reports(h, 1)
    assert got == [(REP_OK, 0, expect(0, [6]))], got
    rows.append(got)
    await h.stop()
    dut._log.info(f"POCSAG rx errors: {rows}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_rx_late_start(dut):
    """2.3: the pager starts listening after the preamble: the line carries the last 300 bits
    of a batch of idle codewords (starting inside a codeword), then a batch with the call.
    The pager finds bit and batch synchronization and reports the call."""
    b, h = await setup(dut)
    calls = [(ME, 0, [5, 8, 4])]
    bits = pm.bits_of([pm.IDLE] * 16, 0)[-300:] + pm.bits_of(pm.build(calls), 0)
    await listen(h, ME, 1)
    await drive(b, bits)
    got = await reports(h, 1)
    assert got == [(REP_OK, 0, expect(0, [5, 8, 4]))], got
    await h.stop()
    dut._log.info(f"POCSAG rx without preamble: {got}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_rx_rate(dut):
    """The sender's bit period 0.5 % longer and 0.5 % shorter than the CONFIG period (the
    tests' tolerance, not the source's): a numeric call is reported each time."""
    b, h = await setup(dut)
    rows = []
    for rate in (1.005, 0.995):
        calls = [(ME, 0, [1, 0, 0, 5])]
        await listen(h, ME, 1)
        await drive(b, pm.bits_of(pm.build(calls), PRE), rate=rate)
        got = await reports(h, 1)
        assert got == [(REP_OK, 0, expect(0, [1, 0, 0, 5]))], (rate, got)
        rows.append((rate, got))
    await h.stop()
    dut._log.info(f"POCSAG rx rate: {rows}")
