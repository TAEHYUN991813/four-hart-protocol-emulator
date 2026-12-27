# line mode 의 끝 단위(TAIL, TAIL2)를 1 에서 32 단위까지 핀에서 재고, 초기값 0 인 CRC 를 쓰는 수신의 crc ok 를 좋은 프레임과 깨진 프레임으로 판정하는 시험
# SPDX-License-Identifier: Apache-2.0
"""docs/pblock.md, "Line mode in the chip".

- test_linemode_tail_units: "TAIL {on, raw entry bits 6..0}: after the frame's last entry the feeder
  pushes one raw entry (lane values held for 1 to 32 units)" and "TAIL2 adds a second raw entry
  after the tail". For u = 1 to 32 a one-byte frame ends with TAIL (u units, high) and TAIL2
  (33 - u units, low): P4 must hold each level for exactly that many units and then be released.
- test_linemode_rx_crc_init0: LCFG crc_rx with crc_init1 0. Two CRCs that start from 0, from their
  published definitions: CRC-16/ARC (polynomial 0x8005, no final XOR, residue 0) and
  CRC-16/MAXIM-DOW (the same with the final XOR 0xFFFF, residue 0xB001; the CRC of 1-Wire
  devices). RX_STATUS must say crc ok for a good frame and not for a frame with one bit wrong.
Run: make COCOTB_TEST_MODULES=test_sv_linemode"""
import random

import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge
from late_check import no_late_at_end

from test import Bench
from test_su_chip import GL, start_fw, wait_halt
from test_su_linemode import LINE_W, RX_FW, TX_FW, bits_of, eth_w, send_nrz
from test_usb_fs import CAP_R, FRAME_TX, RX_ARM, RX_STATUS

UNIT = 4                                # DIVI of TX_FW: clocks a unit (one unit a bit)
TAIL_FW = TX_FW.format(pins=0xC6).replace("        halt\n", """
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
lp:     rxb r0                  ; the next TAIL2 value from the host
        pbwrite 28, r0          ; TAIL2
        jmp lp
""")


def raw(units, level):
    """TAIL, TAIL2: {on, units - 1, lane 1, lane 0}"""
    return 0x80 | (units - 1) << 2 | level


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_linemode_tail_units(dut):
    b = Bench(dut)
    await b.start()
    await start_fw(b, TAIL_FW)
    byte = 0x96
    await eth_w(b, [byte])
    await b.xfer([LINE_W, 0, 0x80])             # lcfg: fb_tx
    await b.xfer([LINE_W, 10, 0])               # the frame starts at buffer word 0
    bad = []
    for u in range(1, 33):
        await b.xfer([LINE_W, 14, raw(u, 1)])   # TAIL
        await b.send([raw(33 - u, 0)])          # TAIL2, written by the firmware
        rows = []

        async def watch():
            """P4 while it is driven: its level in every clock."""
            while True:
                await RisingEdge(dut.clk)
                await ReadOnly()
                if int(dut.uio_oe.value) >> 4 & 1:
                    rows.append(int(dut.uio_out.value) >> 4 & 1)
                elif rows:
                    return
        t = cocotb.start_soon(watch())
        await b.xfer([FRAME_TX, 1])
        await ClockCycles(dut.clk, (8 + 33) * UNIT + 40)
        assert t.done(), "P4 is still driven"
        want = [v for v in bits_of([byte]) for _ in range(UNIT)] + [1] * (u * UNIT) + [0] * ((33 - u) * UNIT)
        if rows != want:
            tail = rows[8 * UNIT:]
            hi = next((k for k, v in enumerate(tail) if v == 0), len(tail))
            bad.append((u, 33 - u, hi / UNIT, (len(tail) - hi) / UNIT))
    dut._log.info(f"SV LINE tail: 32 frames, (units high, units low) as set in {32 - len(bad)}; "
                  f"wrong (set high, set low, measured high, measured low): {bad[:4]}")
    assert not bad, f"tail units (set high, low, measured high, low): {bad}"


def crc16(data, xorout):
    """Polynomial 0x8005, bits in line order (LSB first), start value 0."""
    c = 0
    for bit in bits_of(data):
        c = (c >> 1) ^ (0xA001 if (c ^ bit) & 1 else 0)
    return c ^ xorout


def short_runs(data):
    """Runs of at most 4 bits, also with the start pattern of send_nrz: the quiet gap that ends a
    frame is 5 bits."""
    seq = [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(data)
    run = 1
    for x, y in zip(seq, seq[1:]):
        run = run + 1 if x == y else 1
        if run > 4:
            return False
    return True


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_linemode_rx_crc_init0(dut):
    assert crc16(b"123456789", 0) == 0xBB3D and crc16(b"123456789", 0xFFFF) == 0x44C2, "the bench's own CRC"
    rnd = random.Random(20261227)
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    await start_fw(b, RX_FW)
    await wait_halt(b)
    res = []
    for name, xorout, residue in (("CRC-16/ARC", 0, 0), ("CRC-16/MAXIM-DOW", 0xFFFF, 0xB001)):
        while True:
            data = bytes(rnd.randrange(256) for _ in range(6))
            good = data + crc16(data, xorout).to_bytes(2, "little")
            k = rnd.randrange(64)
            wrong = bytes(x ^ ((1 << k % 8) if i == k // 8 else 0) for i, x in enumerate(good))
            if short_runs(good) and short_runs(wrong):
                break
        await b.xfer([LINE_W, 1, 15, 0x01, 0xA0, 0, 0] + list(residue.to_bytes(4, "little")))
        await b.xfer([LINE_W, 0, 0x50])         # lcfg: fb_rx, crc_rx; crc_init1 0
        for kind, frame, ok in (("good", good, 1), (f"bit {k} wrong", wrong, 0)):
            await b.xfer([RX_ARM, 1])
            await send_nrz(b, list(frame))
            hi, lo = (await b.xfer([RX_STATUS, 0, 0]))[1:3]
            buf = bytes((await b.xfer([CAP_R, 0] + [0] * len(frame)))[2:])
            res.append((name, kind, hi >> 6 & 1, lo, buf == frame, hi >> 5 & 1, ok))
    for r in res:
        dut._log.info("SV LINE rx crc: %s, %s: done %d, length %d, bytes right %s, crc ok %d (expected %d)" % r)
    for name, kind, done, ln, same, got, ok in res:
        assert done == 1 and ln == 8 and same, (name, kind, done, ln, same)
        assert got == ok, f"{name}, frame {kind}: crc ok {got}, expected {ok}"
