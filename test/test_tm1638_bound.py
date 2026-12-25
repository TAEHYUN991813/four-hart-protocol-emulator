# tm1638 펌웨어의 인자 경계(주소+길이 16, 넘침, 17 바이트, 모르는 명령)와 24 키 전부 누름을 test_tm1638 의 장치 모형으로 판정하는 경계 시험
# SPDX-License-Identifier: Apache-2.0
"""Boundary tests of firmware/tm1638.pe (blind-3 task 6), with the device model, bench and
host contract of test_tm1638.py (TM1638_FW selects another firmware file)."""
import cocotb
from late_check import no_late_at_end
from test_tm1638 import E_ARG, OK, ask, start
from tm1638_model import key_bytes


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_tm1638_bound_args(dut):
    """5.2: addr + n = 16 is the last legal write (14 + 2, 15 + 1); n = 17 at 00H, an
    addr + n that passes 255, and an unknown request byte are E1h with no transfer, and the
    parser stays in step (a legal request after them works)."""
    b, d = await start(dut)
    assert await ask(b, [0x57, 14, 2, 0x11, 0x22], 1) == [OK]
    assert await ask(b, [0x57, 15, 1, 0x33], 1) == [OK]
    assert d.state.display[14:] == [0x11, 0x33], d.state.display
    n0 = len(d.transfers)
    assert await ask(b, [0x57, 0, 17] + list(range(1, 18)), 1) == [E_ARG]
    assert await ask(b, [0x57, 0xFF, 2, 1, 2], 1) == [E_ARG]
    assert await ask(b, [0x00], 1) == [E_ARG]
    assert len(d.transfers) == n0, d.transfers[n0:]
    assert await ask(b, [0x46, 0x0F, 0x44], 1) == [OK]
    assert d.state.display[15] == 0x44 and d.state.fixed
    assert await ask(b, [0x57, 0, 16] + list(range(0xF0, 0x100)), 1) == [OK]
    assert d.state.display == list(range(0xF0, 0x100)), d.state.display
    d.judge()


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_tm1638_bound_all_keys(dut):
    """VIII: all 24 keys pressed (every defined bit 1: 77h in each byte) and then none, at
    the slowest device output (tPLZ 300 ns)."""
    b, d = await start(dut, tplz=300)
    allk = {(k, ks) for k in (1, 2, 3) for ks in range(1, 9)}
    d.pressed = allk
    assert await ask(b, [0x4B], 5) == [OK] + key_bytes(allk) == [OK, 0x77, 0x77, 0x77, 0x77]
    d.pressed = set()
    assert await ask(b, [0x4B], 5) == [OK, 0, 0, 0, 0]
    d.judge()
