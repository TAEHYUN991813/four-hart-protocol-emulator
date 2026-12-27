# 시연용 PS/2 keyboard 의 시험: PC 가 byte 를 하나 받을 때마다 CLK 를 잠시 low 로 잡고 있는 동안에도 key A 의 code 가 모두 가는지 확인
# SPDX-License-Identifier: Apache-2.0
"""firmware/ps2_device.pe against the PC model of test/test_ps2.py. A PC holds CLK low while it takes a byte. The
decoder of sigrok needs that: it closes a frame only at the next falling edge of CLK."""
import cocotb

from test_ps2 import DEV_FW, Host, late, start, wait_us


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_ps2_hold(dut):
    """AA after the start, then the key A: down (1C) and up (F0 1C). CLK is held low for 110 us after every byte."""
    b, clk, dat, _, _ = await start(dut, DEV_FW, ([0], [1]))
    host = Host(clk, dat)
    keys = [0x1C, 0xF0, 0x1C]
    await b.send(keys)
    for _ in range(4):
        await host.wait_fall(11)
        await wait_us(50)                                      # CLK is high again since 10 us
        await host.inhibit()
    assert [f["byte"] for f in host.frames] == [0xAA] + keys, host.frames
    assert all(f["start"] and f["parity"] and f["stop"] for f in host.frames) and not host.errors and not host.cut
    assert await late(b) == (0, 0)
