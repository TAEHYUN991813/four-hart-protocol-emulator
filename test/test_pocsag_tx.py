# POCSAG 부호기 펌웨어를 ITU-R M.584-2 부속서 1 로 쓴 모형(pocsag_model.py)으로 판정하는 cocotb 시험: 숫자·영숫자·호출음 전용, 묶음 넘김, 두 호출 배치, 576 bit preamble, 명령 오류
# SPDX-License-Identifier: Apache-2.0
"""Tests of the POCSAG encoder of the pocsag firmware (blind round 3, pick 1). Run from a
private run directory with COCOTB_TEST_MODULES=test_pocsag_tx; POCSAG_FW selects another
firmware file (controls). The decoder is judged by test_pocsag_rx.py.

The judge is pocsag_model.py, written from Recommendation ITU-R M.584-2 Annex 1 (sections
cited there), not from the firmware.

Host contract (the firmware implements it; bytes through the host FIFO of Bench.send and
Bench.recv; every multi-byte number most significant byte first):

  CONFIG  01 P2 P1 P0 N   bit period P (24 bits, in clocks of 20 ns) and preamble length
                          N x 32 bits; answer A0. P = 0 or N = 0: answer E1, nothing changes.
                          The source gives no bit rate; the tests use P = 500 (100 kbit/s)
                          and P = 1000. M.584 asks for at least 576 bits of preamble (N = 18);
                          the other tests use N = 2 to stay inside the simulation budget of
                          docs/flexibility.md section 4, and test_pocsag_tx_preamble_576 runs
                          N = 18.
  SEND    02 K, then K calls of: I2 I1 I0 F L C1 .. CL
                          K = 1 or 2 calls in one transmission. I = 21-bit identity, F the
                          function bits 0..3, L characters: for F = 0 numeric codes 0..15
                          (Table 3), for F = 3 7-bit characters (IA5), for F = 1 and 2 L = 0
                          (a call without message). The chip reads the whole command (every
                          byte the K and L values announce) before it answers. It sends one
                          transmission (preamble, batches) on P0 and answers A0 when the line
                          is back low after the last bit. Answer E1 and no transmission when
                          K is not 1 or 2 (then only the two bytes 02 K are read), I is 2^21
                          or more, F is more than 3, L is more than 40, L is not 0 for F = 1
                          or 2, a numeric code is more than 15, a character is more than 127,
                          or the address codeword of a call would be the idle codeword
                          (Table 2: "must not be allocated to pagers").
  LISTEN  03 ...          the decoder, see test_pocsag_rx.py.
  other first byte        answer E0.

Line P0 (encoder output): the chip drives it low from the moment it runs, high for a 1
and low for a 0, one bit per period, every edge on a period boundary counted from the first
rising edge (the first preamble bit is a 1); after the last bit the line goes back low.
Line P1 is the decoder input (test_pocsag_rx.py); the encoder does not drive it.

What the judge accepts where the source leaves a choice: the preamble may be longer than
N x 32 bits; an address may be in either codeword of its frame; two calls may be sent in
either order, but the transmission may not have more batches than placing them in the
requested order at the earliest place 1.2 allows; the alphanumeric fill may be NUL, ETX or
EOT, ending in a NUL cut short.
"""
import os
import sys

import cocotb
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, load, now_clk  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402
import pocsag_model as pm  # noqa: E402

FW = os.environ.get("POCSAG_FW", os.path.join(HERE, "..", "firmware", "pocsag.pe"))
TX, RX = 0, 1
OK, E_CMD, E_ARG = 0xA0, 0xE0, 0xE1
PERIOD = 500
PRE_N = 2


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


def config_cmd(period, n):
    return [0x01, (period >> 16) & 0xFF, (period >> 8) & 0xFF, period & 0xFF, n]


def send_cmd(calls):
    cmd = [0x02, len(calls)]
    for ident, func, chars in calls:
        cmd += [(ident >> 16) & 0xFF, (ident >> 8) & 0xFF, ident & 0xFF, func, len(chars)] + list(chars)
    return cmd


async def setup(dut, period=PERIOD, n=PRE_N):
    b = Bench(dut)
    await b.start()
    b.drive(RX, 0)
    await load(b, fw(), 1)
    await b.send(config_cmd(period, n))
    assert await b.recv(1, timeout_ms=2) == [OK]
    assert b.level(TX) == 0, "P0 is not driven low once the firmware runs"
    return b


def bits_from_edges(e, period):
    """The sent bits, from the first rising edge to the last falling edge; every edge must
    be on a period boundary (clock-exact)."""
    ev = e.ev
    assert ev and ev[0][1] == 1, f"no transmission on P0 (edges {ev[:4]})"
    t0 = ev[0][0]
    for c, v in ev:
        assert (c - t0) % period == 0, f"edge to {v} at clock {c - t0} after the first, not a multiple of {period}"
    assert ev[-1][1] == 0, "P0 not low after the transmission"
    n = (ev[-1][0] - t0) // period
    bits, k, lv = [], 0, 0
    for i in range(n):
        mid = t0 + i * period + period // 2
        while k < len(ev) and ev[k][0] <= mid:
            lv = ev[k][1]
            k += 1
        bits.append(lv)
    return bits, t0, ev[-1][0]


async def transmit(b, calls, n=PRE_N, period=PERIOD):
    """SEND, wait for A0, judge the transmission; returns the judge's summary."""
    e = Edges(b, TX)
    assert e.init == 0
    est_bits = 32 * n + 544 * (pm.batches_in_order(calls) + 1)
    await b.send(send_cmd(calls))
    r = await b.recv(1, timeout_ms=est_bits * period * CLK_PS / 1e9 + 3)
    t_ans = now_clk()
    assert r == [OK], r
    bits, _, t1 = bits_from_edges(e, period)
    assert t_ans >= t1, "A0 came before the end of the transmission"
    s = pm.check_transmission(bits, 32 * n, calls)
    s["bits"] = len(bits)
    return s


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_tx_numeric(dut):
    """A numeric call (function 00, 12 characters of Table 3 including U, space, hyphen and
    the two bracket codes, 3 message codewords) in frame 5, then a call without message
    (function 01) in frame 0: preamble, SC, BCH and parity of every codeword, the address in
    its frame, the characters bit 1 first, space fill, idle codewords elsewhere and last."""
    b = await setup(dut)
    rows = []
    for calls in ([(0x0ACE5, 0, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0xB, 0xD])],
                  [(0x15550, 1, [])]):
        rows.append(await transmit(b, calls))
    dut._log.info(f"POCSAG tx numeric: {rows}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_tx_alpha_batches(dut):
    """An alphanumeric call (function 11) of 40 characters, 14 message codewords, in frame 6:
    the message runs into the second batch and the SC stays in its place (1.2, 1.3.3);
    characters split between codewords (2.2)."""
    b = await setup(dut)
    text = list(b"POCSAG M.584 ANNEX 1, 40 CHARACTERS: OK!")
    assert len(text) == 40
    s = await transmit(b, [(0x1F00E, 3, text)])
    assert s["batches"] == 2, s
    dut._log.info(f"POCSAG tx alphanumeric: {s}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_tx_two_calls(dut):
    """Two calls in one transmission, both in frame 3: the second address is displaced by
    the first message and waits for frame 3 of the next batch (1.3.3), with at least one
    idle codeword after the first message (1.2). Then two calls in frames 7 and 1."""
    b = await setup(dut)
    rows = []
    for calls in ([(0x00123, 0, [9, 8, 7, 6, 5, 4, 3]), (0x0FF0B, 0, [1, 2])],
                  [(0x1234F, 3, list(b"AB")), (0x00009, 2, [])]):
        rows.append(await transmit(b, calls))
    assert rows[0]["batches"] == 2, rows
    dut._log.info(f"POCSAG tx two calls: {rows}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_tx_preamble_576(dut):
    """Boundary of 1.1: with N = 18 the preamble is at least 576 bits of reversals, at the
    second bit period of the tests (1000 clocks)."""
    b = await setup(dut, period=1000, n=18)
    s = await transmit(b, [(0x00006, 1, [])], n=18, period=1000)
    assert s["preamble"] >= 576, s
    dut._log.info(f"POCSAG tx preamble: {s}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pocsag_tx_errors(dut):
    """E1 without a transmission for: K = 3; identity 2^21; function 4; 41 characters;
    a message on function 01; numeric code 16; character 128; the identity and function
    of the idle codeword (Table 2); CONFIG with P = 0 and with N = 0. E0 for an unknown
    command. A good call after them is sent and judged (the command parser kept its place)."""
    b = await setup(dut)
    e = Edges(b, TX)
    idle_id = ((pm.IDLE >> 13) & 0x3FFFF) << 3
    idle_f = (pm.IDLE >> 11) & 3
    assert pm.is_idle_identity(idle_id, idle_f)
    bad = [[0x02, 3],
           send_cmd([(1 << 21, 0, [1])]),
           send_cmd([(0x00010, 4, [])]),
           send_cmd([(0x00010, 3, [0x41] * 41)]),
           send_cmd([(0x00010, 1, [1])]),
           send_cmd([(0x00010, 0, [1, 16])]),
           send_cmd([(0x00010, 3, [0x41, 0x80])]),
           send_cmd([(idle_id, idle_f, [])]),
           send_cmd([(idle_id | 5, idle_f, [])]),   # same codeword: the frame is not in it
           config_cmd(0, 2),
           config_cmd(PERIOD, 0)]
    for cmd in bad:
        await b.send(cmd)
        r = await b.recv(1, timeout_ms=2)
        assert r == [E_ARG], (cmd[:8], r)
    await b.send([0x7F])
    assert await b.recv(1, timeout_ms=2) == [E_CMD]
    assert e.ev == [], f"P0 moved during refused commands: {e.ev[:4]}"
    s = await transmit(b, [(0x00010, 0, [4, 2])])
    dut._log.info(f"POCSAG tx errors: {len(bad)} refused with E1, E0, then {s}")
