# 값을 아는 칸만 읽히게 하고 프레임 송신과 자가 시험 중의 메모리 읽기가 맞는 값을 내는지 확인하는 시험
# SPDX-License-Identifier: Apache-2.0
"""Two reads in which every memory word that a wrong read could give holds a known value, so a wrong read shows as a wrong
value on a pin and not as an unknown one (docs/architecture.md, Host SPI: FRAME_TX sends the frame buffer, DATA_R "reads at
any time").

Written for mutants of the fifth campaign (v4) that no test had caught when it stopped. Pins and host link only.
Run: make COCOTB_TEST_MODULES=test_open_known_state"""
import cocotb
from late_check import no_late_at_end

from test import Bench
from test_open_frame import capture_after
from test_open_mbist import DATA_R, DATA_W, MBIST, result
from test_su_chip import start_fw, wait_halt
from test_su_linemode import LINE_W, TX_FW, eth_w


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_hundred_bytes_of_a_full_buffer(dut):
    """The host fills all 128 bytes of the frame buffer with different values and sends the first 100: the line unit reads
    a few words ahead of what it sends, and these are known as well."""
    b = Bench(dut)
    await b.start()
    data = [(37 * i + 10) & 0xFF for i in range(128)]        # the first bit is 0, see test_open_frame.py
    await start_fw(b, TX_FW.format(pins=0xC6))
    await wait_halt(b)
    await eth_w(b, data)
    await b.xfer([LINE_W, 0, 0x80])                          # lcfg: fb_tx
    await b.xfer([LINE_W, 10, 0])
    bits = await capture_after(b, 100, 4000)
    got = [sum(x << i for i, x in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8)]
    assert got == data[:100], [(i, hex(x), hex(y)) for i, (x, y) in enumerate(zip(got, data)) if x != y]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_data_memory_is_read_during_another_self_test(dut):
    """While the program memory of core 0 is under test, the host reads the data memory of core 0 and gets the bytes of the
    address it asks for. (It has read another address before, so the read register of the memory holds known bytes.)"""
    b = Bench(dut)
    await b.start()
    first, second = [0x11, 0x22, 0x33, 0x44], [0x99, 0xAA, 0xBB, 0xCC]
    await b.xfer([DATA_W, 0x18] + first)
    await b.xfer([DATA_W, 0x08] + second)
    assert (await b.xfer([DATA_R, 0x08] + [0] * 4))[2:] == second
    await b.xfer([MBIST, 0x00])                              # macro 0: 10,244 clocks
    got = (await b.xfer([DATA_R, 0x18] + [0] * 4))[2:]
    assert (await result(b))[0] == 0x80, "the self test is over"
    assert got == first, [hex(x) for x in got]
