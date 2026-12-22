# host 핀 일부만 배선한 host(NUCLEO-G474RE + FPGA 비트)를 cocotb 핀 계층에 흉내 내어 bring-up 이 배선된 선은 검사하고 나머지는 SKIP 으로 내는지, 대조군은 FAIL 하는지 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The bring-up on the RTL through a pin layer that has only the wires of the NUCLEO-G474RE
setup (docs/bringup.md): SCK, CS_N, MOSI, gpi0 in; MISO, data ready, gpo0 out. The other
general inputs reach the chip as 0 whatever the library writes, the other general outputs
read 0, and in the nine-wire setup the protocol lines can be neither read nor driven
(pehost.pins.PartialPins around host_cocotb.CocotbPins). The protocol lines are pulled up,
as the FPGA build pulls them, not down as on the demo board.

  test_partial_j55_only             nine wires: uio_in is SKIP, gpio and uio_out pass on
                                    what is wired and list what they left out
  test_partial_with_uio             with the eight protocol lines wired as well
  test_control_partial_not_declared the same missing wires without telling the library:
                                    gpio, uio_out and uio_in fail
  test_control_partial_wired_faults a stuck wired line still fails its step; a stuck line
                                    that has no wire cannot be seen
"""
import cocotb
from late_check import no_late_at_end

from host_cocotb import CocotbPins, in_thread
from pehost.bringup import FAIL, PASS, SKIP, STEPS
from pehost.pins import FaultPins, PartialPins
from test_host_bringup import bringup, statuses

J55_ONLY = dict(ui=0x0F, uo=0x07, uio=0x00)
J55_J87 = dict(ui=0x0F, uo=0x07, uio=0xFF)


def partial(dut, wires, declare=True):
    return PartialPins(CocotbPins(dut, pulldown=0), declare=declare, **wires)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_partial_j55_only(dut):
    b = await in_thread(bringup, dut, partial(dut, J55_ONLY), STEPS)
    got = statuses(b)
    want = {s: PASS for s in STEPS}
    want["board"] = want["uio_in"] = SKIP
    assert got == want, {s: got[s] for s in got if got[s] != want[s]}
    assert sorted(s for s, _ in b.skipped) == ["gpio", "gpio", "uio_out"], b.skipped


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_partial_with_uio(dut):
    steps = ("id", "gpio", "uio_out", "uio_in", "i2c")
    b = await in_thread(bringup, dut, partial(dut, J55_J87), steps)
    got = statuses(b)
    assert got == {s: PASS for s in steps}, got
    assert sorted(s for s, _ in b.skipped) == ["gpio", "gpio"], b.skipped


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_control_partial_not_declared(dut):
    steps = ("id", "fifo", "gpio", "uio_out", "uio_in", "uart")
    b = await in_thread(bringup, dut, partial(dut, J55_ONLY, declare=False), steps)
    got = statuses(b)
    dut._log.info(f"CONTROL not_declared: {got}")
    assert got == {"id": PASS, "fifo": PASS, "gpio": FAIL, "uio_out": FAIL, "uio_in": FAIL, "uart": PASS}, got
    assert not b.skipped


WIRED_FAULTS = (
    ("gpi0_stuck_high", dict(stuck_ui=(0x08, 0x08)), FAIL),
    ("gpo0_stuck_low", dict(stuck_uo=(0x04, 0x00)), FAIL),
    ("gpi2_no_wire_stuck_high", dict(stuck_ui=(0x20, 0x20)), PASS),
    ("gpo5_no_wire_stuck_low", dict(stuck_uo=(0x80, 0x00)), PASS),
)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_control_partial_wired_faults(dut):
    for name, fault, want in WIRED_FAULTS:
        b = await in_thread(bringup, dut, FaultPins(partial(dut, J55_ONLY), **fault), ("id", "gpio"))
        got = statuses(b)
        dut._log.info(f"CONTROL {name}: {got}")
        assert got == {"id": PASS, "gpio": want}, f"{name}: {got}"
