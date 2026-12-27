# inv_ds 5.1 의 규칙 하나만 보는 시험: 컴퓨터가 보고의 끝을 오래 두고 읽지 않아도 다음 요청이 그보다 먼저 나오지 않는지 확인함
"""One rule of inv_ds and nothing else. spec.md, section 5.1:

    A request's first change waits until all of these are true:
    - the whole command has arrived at the node;
    - the last byte of the previous report, if any, has reached the computer;        <-- this one
    - PD and PS have not changed for at least 100 us.
    It sends that change no later than 1000 us after the last of these became true. It may start up to 15 us before a
    tester sees that last report byte arrive.

In both tests the next command lies in the chip already, while the computer leaves the end of a report unread. The judge is
the one of the round (Talk in partner_inv_ds.py): the request may come neither before the report nor more than 1000 us after.

The board has one wire more than the bench of the round: from uo[1] ("data ready", high while a byte waits for the computer)
to ui[3], a general input that the protocol does not use. No program can keep the rule without it (test_inv_ds_limit.py).
WIRE=0 leaves the wire out."""
import os

import cocotb
from cocotb.triggers import Timer

from partner_inv_ds import US, Step, error, exchange, now
from test_inv_ds import begin, finish

WIRE = os.environ.get("WIRE", "1") != "0"


async def wire(dut, bench):
    """ui[3] follows uo[1]. bench.ui is what the bench drives on ui[7:0]; the SPI lines in it stay as they are."""
    while True:
        if (bench.ui >> 3 & 1) != (int(dut.uo_out.value) >> 1 & 1):
            bench.ui ^= 1 << 3
            dut.ui_in.value = bench.ui
        await dut.uo_out.value_change


async def start(dut):
    talk = await begin(dut)
    if WIRE:
        cocotb.start_soon(wire(dut, talk.bench))
    return talk


async def leave(talk, count, left, us):
    """The computer during one exchange. When the next command is in the chip, it takes the bytes of the report, count of
    them, as soon as each is there, but not the last ones: it leaves these for so many us. Then it works as always."""
    asked, pc = len(talk.partner.requests), talk.pc
    while len(talk.partner.requests) == asked or pc.out:
        await Timer(1, "us")
    async with pc.lock:
        talk.held = True
        for n in range(count - left + 1):
            while not (await talk.xfer([0x03, 0, 0, 0, 0]))[4] & 7:         # so many bytes wait in the chip
                await Timer(1, "us")
            if n < count - left:
                pc.got += (await talk.xfer([0x21, 0]))[1:]
                talk.free = now()
        await Timer(us, "us")
        talk.held, talk.free = False, now()


async def pair(dut, talk, first, second, what):
    """Two steps. Says when the request of the second one starts, seen from the last byte of the report of the first."""
    last = len(talk.pc.got) + len(first.report) - 1
    try:
        await talk.run([first, second])
    except AssertionError as e:
        raise AssertionError(f"{what}: {e}") from None
    late = talk.partner.requests[-1].t0 / US - talk.pc.got.at[last]
    dut._log.info(f"RULE {what}: the next request starts {late:.1f} us after the computer has the report")


@cocotb.test()
async def test_report_left(dut):
    """The computer leaves a whole report of two bytes, 15 01. The times lie around the edge of the rule: a node that gives
    every computer the same time can wait 1000 us and no longer, because the computer may have read the report at once."""
    talk = await start(dut)
    for i, us in enumerate([800, 850, 900, 930, 940, 950, 1000, 1500, 4000]):
        await pair(dut, talk, Step([0x50], report=error(1), hold=us), exchange(0x11 + i, [], []), f"15 01, left for {us} us")
    await finish(talk)


@cocotb.test()
async def test_last_bytes_left(dut):
    """The computer takes a report byte by byte and leaves the last one, or the last three, for about 1 ms and for more."""
    talk = await start(dut)
    cases = [(None, 1, 900), (None, 1, 960), ([], 1, 1000), ([], 3, 1200), ([1], 1, 1200), ([1], 3, 1200), ([*range(9)], 2, 2500)]
    for i, (reply, left, us) in enumerate(cases):
        first = exchange(0x31 + i, [], reply) if reply is not None else exchange(0x31 + i, data=None, report=error(4))
        cocotb.start_soon(leave(talk, len(first.report), left, us))
        await pair(dut, talk, first, exchange(0x41 + i, [], []), f"{left} of {len(first.report)} bytes left for {us} us")
    await finish(talk)
