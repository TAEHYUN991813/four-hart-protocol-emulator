# 규칙 5.1 을 프로그램만으로는 지킬 수 없음을 보이는 시험: 보고를 바로 읽는 컴퓨터와 늦게 읽는 컴퓨터가 두 코어에 똑같이 보이는지 비교함
"""Why no program on this circuit alone can keep rule 5.1 (its text is in test_inv_ds_rule.py).

After the start the computer sends 50 51 11 00: a wrong byte, which gives the report 15 01, and a good command. All four
bytes go into the chip at once. From then on it is one of two computers:

    A  asks the chip all the time and reads the report at once:   the request has to come within the next 1000 us
    B  does nothing for 2 ms and reads the report then:           the request has to come after that

The test records two things until the request starts, at every change, and compares A with B:

1. All that enters the two cores (every input of both pe_core but the clock). The records are equal. So this program cannot
   know which computer it has. It starts the request at the same moment for both, and one of them gets it at a wrong time.
2. All that the host interface gives to the chip (every output of pe_hostif, the only block at the computer's pins). This is
   for the other programs. Ten lines differ, see HOST: a program could only notice that a byte has left the queue. There it
   can see the flag "four bytes in the queue" and nothing else (limit_cone.ys), and a report of two bytes never sets it.

WIRE=1 is the control: with a wire from uo[1] to ui[3] the cores see a difference, in the input that brings ui[3] and in no
other."""
import os
import re

import cocotb
from cocotb.triggers import First, Timer

from node import start_node
from partner_inv_ds import PD, PS, US, now
from test_inv_ds_rule import wire
from wires import driven

WIRE = os.environ.get("WIRE", "0") != "0"
HERE = os.path.dirname(os.path.abspath(__file__))
# The outputs of the host interface that differ: the line to the computer; the order to take a byte out of the queue; data
# lines and addresses that change nothing in the chip, because no strobe comes with them.
HOST = {"miso", "out_pop",
        "in_data", "prog_wdata", "x_wdata", "frame_wdata", "dbg_addr", "dbg_wdata", "mb_cfg", "mb_idx"}


def ports(file, way):
    """The names of all inputs or outputs of a block, but the clock."""
    head = open(os.path.join(HERE, "..", "src", file), encoding="utf8").read().split("\n);")[0]
    return [name for name in re.findall(way + r"\s+(?:wire|reg)\s*(?:\[[^\]]*\])?\s*(\w+)", head) if name != "clk"]


CORE, OUT = ports("pe_core.v", "input"), ports("pe_hostif.v", "output")


async def follow(handle, name, record, t0):
    record.append((0, name, str(handle.value)))
    while True:
        await handle.value_change
        record.append((now() - t0, name, str(handle.value)))


async def wake(pc, us):
    await Timer(us, "us")
    pc.lock.release()


async def exchange_with(dut, us):
    """The computer sleeps for so many us before it reads. Gives back the record, and when the request starts and when the
    computer has the report, both in us after the last byte of the command."""
    dut.ext_out.value = 0
    dut.ext_oe.value = 1 << PD | 1 << PS
    bench, pc = await start_node(dut)
    bench.drive(PD, 0)
    bench.drive(PS, 0)
    line = cocotb.start_soon(wire(dut, bench)) if WIRE else None
    await pc.lock.acquire()
    for byte in (0x50, 0x51, 0x11, 0x00):
        await bench.xfer([0x20, byte])
    t0, record, tasks = now(), [], []
    for block, names in (("u_core", CORE), ("u_core1", CORE), ("u_host", OUT)):
        for name in names:
            handle = getattr(getattr(dut.user_project, block), name)
            tasks.append(cocotb.start_soon(follow(handle, f"{block}.{name}", record, t0)))
    cocotb.start_soon(wake(pc, us))
    while 1 not in (driven(dut.uio_oe, dut.uio_out, pin) for pin in (0, 1)):    # ND and NS are low until the request
        await First(dut.uio_out.value_change, dut.uio_oe.value_change)
        await Timer(1, "ns")
    start = now() - 1 - t0
    for task in tasks:
        task.cancel()
    await pc.wait_got(2, 10_000)
    assert pc.got[:2] == [0x15, 0x01], pc.got
    await pc.stop()
    if line:
        line.cancel()
    return {change for change in record if change[0] < start}, start / US, pc.got.at[1] - t0 / US


@cocotb.test()
async def test_two_computers(dut):
    await exchange_with(dut, 0.02)                      # leaves the same bytes in the data memory for A as A leaves for B
    a, start_a, has_a = await exchange_with(dut, 0.02)
    b, start_b, has_b = await exchange_with(dut, 2000)
    for name, start, has in (("A", start_a, has_a), ("B", start_b, has_b)):
        dut._log.info(f"LIMIT computer {name} has the report at {has:.0f} us, the request starts at {start:.2f} us")
    other = {name for _, name, _ in a ^ b}
    host = {name[7:] for name in other if name.startswith("u_host.")}
    cores = sorted(name for name in other if not name.startswith("u_host."))
    seen = sum(not name.startswith("u_host.") for _, name, _ in a)
    dut._log.info(f"LIMIT {len(CORE)} inputs of each core, {seen} changes with A; different with B: {cores or 'none'}")
    dut._log.info(f"LIMIT {len(OUT)} outputs of the host interface; different with B: {', '.join(sorted(host))}")
    assert has_a <= start_a <= has_a + 1000 and start_a == start_b < has_b - 15
    assert cores == (["u_core.gpi", "u_core1.gpi"] if WIRE else [])
    assert host == HOST
