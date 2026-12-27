# TWINSTROKE 상대 장치 모형과 노드 모형을 칩 없이 맞붙여 두 모형을 서로 확인하는 시험
"""The two models talk on tb_wires.v. The last tests let the node do something wrong on purpose: the partner must notice it
and name the statement."""
import cocotb

import wires
from node_inv_fm import Node
from partner_inv_fm import US, Answer, Judge, Partner, cut, flip, hexa, late, now, silent, zeros


async def talk(dut, style="plain", bug="", born=None, seed=1):
    a, b = wires.start(dut)
    pc = wires.Computer()
    await pc.stop()                                       # the judge moves the bytes itself, on the same link
    p = Partner(a, wake=dut.b_oe, log=dut._log, seed=seed, born=born)
    j = Judge(p, pc.raw, seed)
    t = now()
    Node(b, pc, style, bug)
    await p.rest(t)
    return p, j


def got(j):
    return hexa(b for b, _ in j.all_reports)


@cocotb.test()
async def example_1(dut):
    p, j = await talk(dut)
    c = j.command([0x48, 0x69, 0x21], 0x2A5C, Answer(0x51C3, [0x52, 0x75, 0x6E], 0))
    await j.finish()
    assert hexa(c.x.node) == "2A 5C 1C D0 BB 7F" and hexa(c.x.partner) == "51 C3 F1 F2 DF 9C", str(c.x)
    assert got(j) == "03 52 75 6E", got(j)


@cocotb.test()
async def example_2(dut):
    p, j = await talk(dut, born=now() - 10000 * US)
    j.signs(Answer(0x1234))
    await j.signs_made(1)
    x = j.last_x
    await j.signs_made(1)                                 # the second one is right, too, and gives no report
    await j.finish()
    assert hexa(x.node) == "00 00 3C" and hexa(x.partner) == "92 34 3F" and got(j) == "E3", (str(x), got(j))


def each(cases, body):
    """One test for each case: two pairs of models must not talk on the same wires."""
    for case in cases:
        async def run(dut, case=case):
            await body(dut, case)
        run.__name__ = run.__qualname__ = f"{body.__name__}_{case}"
        run.__doc__ = body.__doc__
        globals()[run.__name__] = cocotb.test()(run)


async def random_frames(dut, style):
    p, j = await talk(dut, style, seed=10)
    for n in (1, 24, 2, 23, 7, 1):
        j.random_command(n, Answer(loss=j.rng.randrange(2)))
    await j.finish()


async def wrong_frames(dut, style):
    """Wrong data exchanges, each followed by a right one."""
    p, j = await talk(dut, style, seed=20)
    for a in (silent(), flip(0), flip(9), flip(17), flip(39, loss=1), zeros(), late(1), late(8), cut(20)):
        j.random_command(2, a)
        j.random_command(1)
    await j.finish()
    assert [b for b, _ in j.all_reports].count(0xE1) >= 9 and all(not c.x.right for c in j.commands[::2])


async def missing_signs(dut, style):
    """Missing signs of life with a wrong and a right data exchange in between."""
    p, j = await talk(dut, style, seed=30)
    j.signs(silent(), flip(3), late(1), silent(), silent(), zeros(), silent())
    await j.signs_made(2)
    j.random_command(1, silent())
    await j.signs_made(2)
    j.random_command(1)
    await j.signs_made(3)
    await j.finish()
    reports = [b for b, _ in j.all_reports]
    assert reports[:2] == [0xE1, 0xE2] and reports[-1] == 0xE2 and len(reports) == 5, reports


async def slow_computer(dut, style):
    p, j = await talk(dut, style, seed=40)
    j.random_command(24, Answer(loss=1))
    await j.until(lambda: j.at == 1)
    j.signs(Answer(loss=1), Answer(loss=1))
    await j.hold(2300)
    await j.finish()


each(("plain", "fast", "slow", "skew", "patient"), random_frames)
each(("plain", "fast", "slow", "skew", "patient"), wrong_frames)
each(("plain", "slow"), missing_signs)
each(("plain", "slow", "patient"), slow_computer)


BUGS = {                                                  # name of the error in node_inv_fm.py: the statement it breaks
    "gap": "R5", "ck_slow": "R2", "sel_late": "R4", "dn_stays": "R3", "free_dn": "Section 2", "crc_carry": "R8",
    "unmix_own": "R11", "e3_wrong": "R12 (R26)", "repeat": "R12"}


async def notices(dut, bug):
    """The node does one thing wrong on purpose; the partner must name the statement."""
    p, j = await talk(dut, bug=bug, seed=50)
    try:
        for a in (None, flip(20, loss=1), None, silent(), None):
            j.random_command(3, a)
        j.random_command(18)
        j.random_command(1, ready={3: j.behind(5)})       # its last byte comes 5 us after the end of the exchange before
        await j.finish()
    except AssertionError as e:
        dut._log.info(f"{bug}: {e}")
        assert any(line.strip().startswith(BUGS[bug]) for line in str(e).split("\n")), f"{bug}: {BUGS[bug]} is not named in: {e}"
    else:
        raise AssertionError(f"the partner did not notice the error {bug} ({BUGS[bug]})")


each(BUGS, notices)
