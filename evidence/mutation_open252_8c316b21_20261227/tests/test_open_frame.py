# 프레임 버퍼 명령의 끝값(128바이트 송신, 한 번만 송신, 취소 뒤의 재무장, 128바이트 넘는 수신 길이)을 핀과 호스트 링크로 확인하는 시험
# SPDX-License-Identifier: Apache-2.0
"""Host frame commands at their limits, with the line mode of the Protocol Block (the firmware and
the helpers of test_su_linemode).

Written for mutants of the fifth campaign (v4) that no test had caught when it stopped.
Sources: docs/architecture.md, Host SPI: FRAME_TX ("length in bytes after the SFD (max 128; a
larger value is ignored and nothing is sent), starts sending"), RX_ARM (1 arms for one frame, 0
cancels), RX_STATUS ("{receiving, done, fcs ok, 0, 0, len[10:8]}, len[7:0], repeating").
Run: make COCOTB_TEST_MODULES=test_open_frame"""
import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

from test import Bench
from test_su_chip import start_fw, wait_halt
from test_su_linemode import (CAP_R, FRAME_TX, LINE_W, RX_ARM, RX_DATA, RX_FW, RX_STATUS, TX_FW, capture_bits,
                              eth_w, send_nrz)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_longest_frame_is_sent_once(dut):
    """FRAME_TX 129 sends nothing; FRAME_TX 128 sends the whole buffer, once."""
    b = Bench(dut)
    await b.start()
    # The first bit is 0: a released pin that goes to 1 gets its output bit first and its enable
    # after it (docs/pblock.md, In the chip, Pins), and capture_bits counts from the enable.
    data = [(37 * i + 10) & 0xFF for i in range(128)]
    await start_fw(b, TX_FW.format(pins=0xC6))
    await wait_halt(b)
    await eth_w(b, data)
    await b.xfer([LINE_W, 0, 0x80])                          # lcfg: fb_tx
    await b.xfer([LINE_W, 10, 0])
    assert await capture_after(b, 129, 400) == []
    bits = await capture_after(b, 128, 5000)
    got = [sum(x << i for i, x in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8)]
    assert got == data, [(i, hex(x), hex(y)) for i, (x, y) in enumerate(zip(got, data)) if x != y]
    await ClockCycles(dut.clk, 8)                            # the rest of the last bit
    on = 0
    for _ in range(1500):
        await ClockCycles(dut.clk, 1)
        on += int(dut.uio_oe.value) >> 4 & 1
    assert on == 0, f"the pin was driven in {on} clocks after the frame"


async def capture_after(b, n, clocks):
    t = cocotb.start_soon(capture_bits(b.dut, 4, 8 * n, clocks))
    await b.xfer([FRAME_TX, n])
    bits = await t
    await Timer(1, "ns")                                     # out of the ReadOnly phase
    return bits


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_arm_after_cancel_and_long_length(dut):
    """RX_ARM 0 cancels, the next RX_ARM 1 arms again; a frame of 400 bytes is reported with its
    length in both bytes of RX_STATUS, and the pair repeats."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    await start_fw(b, RX_FW)
    await wait_halt(b)
    data = (RX_DATA * 70)[:400]
    await b.xfer([LINE_W, 0, 0x40])                          # lcfg: fb_rx
    await b.xfer([LINE_W, 10, 0])
    await b.xfer([RX_ARM, 1])
    assert (await b.xfer([RX_STATUS, 0, 0]))[1:] == [0x80, 0], "armed: receiving"
    await b.xfer([RX_ARM, 0])
    assert (await b.xfer([RX_STATUS, 0, 0]))[1:] == [0, 0], "cancelled"
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    await send_nrz(b, data)
    r = (await b.xfer([RX_STATUS] + [0] * 6))[1:]
    hi = [x & ~0x20 for x in r[::2]]                         # without fcs ok: no FCS was set up
    assert (hi, r[1::2]) == ([0x40 | 400 >> 8] * 3, [400 & 0xFF] * 3), r
    buf = (await b.xfer([CAP_R, 0] + [0] * 128))[2:]
    assert list(buf) == data[:128]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_firmware_arm_after_a_host_cancel(dut):
    """RX_ARM 0 cancels once: when the firmware arms the receiver later with `rxarm`, it stays armed
    and takes the next frame."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    assert RX_FW.count("        halt\n") == 1
    await start_fw(b, RX_FW.replace("        halt\n", "        rxb r0\n        rxarm\n        halt\n"))
    await ClockCycles(dut.clk, 400)
    await b.xfer([LINE_W, 0, 0x40])                          # lcfg: fb_rx
    await b.xfer([LINE_W, 10, 0])
    await b.xfer([RX_ARM, 0])
    assert (await b.xfer([RX_STATUS, 0, 0]))[1:] == [0, 0], "nothing armed"
    await b.xfer([0x20, 1])                                  # FIFO_W: the firmware goes on
    await wait_halt(b)
    assert (await b.xfer([RX_STATUS, 0, 0]))[1:] == [0x80, 0], "armed by the firmware"
    await send_nrz(b, RX_DATA)
    r = (await b.xfer([RX_STATUS, 0, 0]))[1:]
    assert (r[0] & 0xC7, r[1]) == (0x40, len(RX_DATA)), r
