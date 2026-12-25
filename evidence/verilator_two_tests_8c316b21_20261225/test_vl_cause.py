# Verilator 에서만 떨어지는 두 시험의 원인 실험: 1553 버스의 edge 를 clock edge 에서 OFF ns 비켜 보내기, 리셋 뒤 첫 clock 에 u_core.ins 가 받는 값 읽기
import os
import cocotb
from cocotb.triggers import Timer
import test_mil1553 as T
import test_reset_release as R

OFF = int(os.environ.get("OFF_NS", "0"))
_send = T.Bus.send


async def send(self, *a, **k):
    if OFF:
        await Timer(OFF, unit="ns")
    return await _send(self, *a, **k)


T.Bus.send = send
_x = T.test_1553_rt_mode_codes
test_1553_shifted = _x


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_ins_after_reset(dut):
    steps, regs = await R.exposure(dut, 0b00000010, None)
    for n in ("u_core.ins", "u_core1.ins"):
        dut._log.info(f"INS {n} after the first edges: {regs[n].value} ; moved: {[n in s for s in steps]}")
