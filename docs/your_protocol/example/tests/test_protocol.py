# 예제 Ternwire 의 시험: 칩의 노드와 상대 장치 모형을 여덟 핀에서 만나게 하고, 컴퓨터가 받은 보고를 확인
"""The tests of Ternwire. Pins: W on P0. The partner checks the wire, the tests check the bytes and the reports."""
import random

import cocotb
from cocotb.triggers import Timer
from node import end_node, start_node
from partner import Partner, now

RIGHT, WRONG, NONE = 0x4B, 0x45, 0x54


async def exchange(pc, partner, data, plan=()):
    """The computer sends all bytes at once. Checks the frames and the reports, their order and their latest times."""
    frames, reports, sent = len(partner.frames), len(pc.got), now()
    partner.plan += plan
    pc.out += data
    for i in range(len(data)):              # one after the other, so that a node that does nothing fails soon
        await pc.wait_got(reports + i + 1, 600)
    assert [f[0] for f in partner.frames[frames:]] == list(data), "R4, R10: the bytes on the wire are not those of the computer"
    for i, byte in enumerate(data):
        _, _, start, end = partner.frames[frames + i]
        digit, delay, _ = plan[i] if i < len(plan) else (None, 5000, 0)
        check = sum(byte // weight % 3 for weight in (243, 81, 27, 9, 3, 1)) % 3
        wanted = NONE if delay is None else RIGHT if digit in (None, check) else WRONG
        assert pc.got[reports + i] == wanted, f"R6 to R8: report {pc.got[reports + i]:02X} instead of {wanted:02X} for byte {byte:02X}, answer {digit} after {delay} ns"
        # the computer looks at the chip every 33 us at most and sends one byte each time
        ready = max(sent + 33_000 * i, partner.frames[frames + i - 1][3] if i else 0)
        assert start <= ready + 260_000, f"R9: the frame of byte {byte:02X} begins {(start - ready) / 1000} us after its byte or the last frame"
        came = 1000 * pc.got.at[reports + i]
        assert end <= came <= end + 260_000, f"R10: the report came {(came - end) / 1000} us after the frame"


@cocotb.test()
async def test_examples(dut):
    """R2 to R4, R6, R7: both examples of the text, pulse by pulse."""
    bench, pc = await start_node(dut)
    partner = Partner(bench)
    await exchange(pc, partner, [0x64])
    await exchange(pc, partner, [0xFF], [(1, 5000, 0)])
    assert [f[1] for f in partner.frames] == [[1, 2, 1, 3, 1, 2], [2, 1, 1, 2, 2, 1]], partner.frames
    await end_node(bench, pc)


@cocotb.test()
async def test_bytes(dut):
    """R1 to R6, R9 to R11: every digit at every place and eight random bytes; the computer sends them all early."""
    bench, pc = await start_node(dut)
    partner = Partner(bench)
    chance = random.Random(1)
    await exchange(pc, partner, [0, 1, 2, 3, 6, 9, 18, 27, 54, 81, 162, 243, 255] + [chance.randrange(256) for _ in range(8)])
    await end_node(bench, pc)


@cocotb.test()
async def test_answers(dut):
    """R6 to R8: each check digit against each answer, with the earliest and the latest, the shortest and the longest answer."""
    bench, pc = await start_node(dut)
    partner = Partner(bench)
    for delay, longer in ((3000, -100), (10000, 100)):
        await exchange(pc, partner, [0, 0, 0, 1, 1, 1, 2, 2, 2], [(digit, delay, longer) for digit in (0, 1, 2)] * 3)
    await end_node(bench, pc)


@cocotb.test()
async def test_no_answer(dut):
    """R8, R9: a missing answer is reported, not before its time, and the next frame is a good one."""
    bench, pc = await start_node(dut)
    partner = Partner(bench)
    await exchange(pc, partner, [0x64, 0x64, 0xFF, 0xC8], [(None, None, 0), (None, 5000, 0), (None, None, 0), (None, 5000, 0)])
    await end_node(bench, pc)


@cocotb.test()
async def test_slow_computer(dut):
    """R11: the computer takes nothing for a millisecond while frames run. No byte and no report is lost."""
    bench, pc = await start_node(dut)
    partner = Partner(bench)
    data = [0x10, 0x32, 0x54, 0x76, 0x98, 0xBA, 0xDC, 0xFE]
    pc.out += data
    await pc.wait_got(1, 500)
    async with pc.lock:
        await Timer(1, "ms")
    for i in range(len(data)):
        await pc.wait_got(i + 1, 600)
    assert [f[0] for f in partner.frames] == data and pc.got == [RIGHT] * len(data), (partner.frames, pc.got)
    await end_node(bench, pc)
