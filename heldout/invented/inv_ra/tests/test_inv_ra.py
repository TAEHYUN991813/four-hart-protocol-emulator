# 지어낸 프로토콜 inv_ra 의 칩 시험: 본문의 두 예시, 순서·반복·고장 명령·틀린 프레임·느린 컴퓨터·허용 범위의 끝
"""The tests of protocol inv_ra on the chip. The partner (partner_inv_ra.py) measures every change of the node, compares
every answer and report with the text and names the broken statement, so a line like  await p.poll("DATA")  checks R1 to R4,
the whole frame and all report times. The first argument is the answer that the test expects. The literal lists at the
end of the tests do not depend on the rules that the partner keeps.

The text wants 10 ms between two pushed DATA and 2 ms before a command counts. To stay below 60 ms in all, the tests use
these waits for frames that the text allows there. Random contents: 20 wrong frames in test_example_2 and the DATA of
the other tests, 27 frames in all, always the same."""
import random

import cocotb
from node import end_node, start_node
from partner_inv_ra import Partner, body, frame, judge

REQ, ACK, D0, D1, D2, D3 = 0, 1, 2, 3, 4, 5             # P0 to P5, in the order in which the text names the wires
PINS = (REQ, ACK, D0, D1, D2, D3)

SLOW = dict(gap=40, release=40, skew=0.02)              # the partner at its upper limits; D0..D3 are set 1 us before REQ
EARLY = dict(gap=11, setup=9.9, release=1)              # D0..D3 are set 1 us after ACK, longer before REQ than an ACK takes


def bits(rows):
    """Symbols from the D3 D2 D1 D0 columns of the text."""
    return [int(r, 2) for r in rows.split()]


def some(rng, n):
    return [rng.randrange(256) for _ in range(n)]


@cocotb.test()
async def test_example_1(dut):
    """Example 1 symbol by symbol (R1, R2, R3, R11, R12). Its frames 1 and 2 come twice: the first time the partner pushes a
    DATA instead of frame 3, which gives 42 04 and no answer (R7, R9), so the payload is sent again (R13). After the example
    a POLL with S=1 gets IDLE (R10). The partner fetches it as late and as slowly as it may; in the meantime the closing time
    of frame 2 runs out, which must not give a 58. 40 us after the last symbol comes one more REQ change, which must get no
    ACK (R4) and moves the end mark, from which the release of D0..D3 counts (R3)."""
    bench, pc = await start_node(dut)
    p, rng = Partner(bench, pc, PINS), random.Random(1)
    poll = bits("0010 0000 0000 0000 1001 0010 0010 0000 0000")
    data = bits("0001 0000 0011 0000 0100 0110 1001 0001 0001 0010 0010 0000 1111 0100 0010")
    await p.tell([0x53, 0x03, 0x11, 0x22, 0xF0])
    await p.push(poll)
    assert await p.answer("DATA", lost=True) == data
    await p.push(frame("DATA", 0, some(rng, 1)))
    await p.push(poll)                                          # frame 1
    assert await p.answer("DATA") == data                       # frame 2
    await p.push(bits("0011 0000 0000 0000 1111 0101 1101 0000 0000"))      # frame 3
    sym = await p.poll("IDLE", start=1800, gap=40, more=40)
    assert sym[:4] == [4, 1, 0, 0] and sym[7:] == [0, 0], f"R10: IDLE with S=1 and E=0 is due, not {sym}"
    await p.finish()
    assert pc.got == [0x42, 4, 0x4B], f"R7, R12: the computer got {pc.got}"
    await end_node(bench, pc)


def wrong_frames(rng):
    """Wrong frames for WAIT with random contents, and their codes. Only the first failing test of section 6 counts: most of
    them have a second error (in brackets), for which a node that tests in another order reports another code."""
    def f(kinds, **how):
        return frame(rng.choice(kinds.split()), rng.randrange(2), **how)
    def bit():
        return 1 << rng.randrange(4)
    def both():
        return 0x11 * rng.randrange(1, 15)                      # a wrong SUM, in both symbols
    every, others = "POLL ACK IDLE NAK", "ACK IDLE NAK"
    s, load = rng.randrange(2) << 4, some(rng, rng.randrange(1, 5))
    return [
        (f(every)[:1], 2), (f(every)[:6], 2),                                       # 1. too short
        (f("POLL", h0=s | 6, crc=bit()), 1),                                        # 2. CRC, first symbol (TYPE)
        (f(others, total=both(), crc=bit() << 4), 1),                               #    second (SUM, not allowed in WAIT)
        (f("POLL", n=0x80, crc=bit() << 8), 1),                                     #    third (N, number of symbols)
        (f("POLL", h0=s, total=both()), 2),                                         # 3. unknown TYPE 0 (SUM)
        (f("POLL", h0=s | 6), 2), (f("POLL", h0=s | 10), 2),                        #    6 and 10
        (f("POLL", h0=s | 0x22), 2), (f("POLL", h0=s | 0x82), 2),                   #    H0 bits 5 and 7
        (f("POLL", h0=s | 0x42, total=both()), 2),                                  #    and 6 (SUM)
        (f("POLL", payload=load, total=sum(load) % 255 ^ 0x11), 2),                 #    N not 0 (SUM)
        (f("POLL", n=0x30), 2),                                                     #    N not 0, 9 symbols all the same
        (f(others, add=-1), 2),                                                     # 4. 8 symbols (not allowed in WAIT)
        (f("POLL", add=1, total=both()), 2),                                        #    10 symbols (SUM)
        (f("POLL", total=bit()), 3), (f(others, total=bit() << 4), 3),              # 5. SUM, each symbol (not allowed)
        (f("ACK"), 4), (f("IDLE"), 4), (f("NAK"), 4)]                               # 6. not allowed in WAIT


@cocotb.test()
async def test_example_2(dut):
    """Example 2 symbol by symbol (R5, R17, R6). The partner fills the 10 ms before the repeat with wrong frames (R7, R8),
    which must not change anything: the repeat is still a repeat. More of them follow, the last one with 256 symbols too many,
    which must all get an ACK (R1). A report of the repeat, which may take 2 ms, would come between theirs (R6)."""
    bench, pc = await start_node(dut)
    p, rng = Partner(bench, pc, PINS), random.Random(20261226)
    await p.tell([0x46, 0x01])
    data = bits("0001 0000 0010 0000 1001 1001 0011 0101 1010 1010 0101 0000 0000")
    await p.push(data)
    assert await p.answer("ACK") == bits("0011 0010 0000 0000 0101 1010 1010 0001 0000")
    want = [0x52, 0x02, 0xA5, 0x5A, 0x46, 0x01]
    bad = wrong_frames(rng)
    rng.shuffle(bad)
    for sym, code in bad[:18] + [(data, 0)] + bad[18:] + [(frame("POLL", 0, add=256), 2)]:
        assert judge(sym) == code
        await p.push(sym, gap=rng.choice([2, 2.02, 3.7]) if len(sym) < 20 else 2)
        if sym == data:
            assert await p.answer("ACK") == bits("0011 0010 0000 0000 0101 1010 1010 0000 0000")
        else:
            await p.answer("NAK", gap=rng.choice([2, 2.02, 3.7]))
            want += [0x42, code]
    await p.finish()
    assert pc.got == want, f"R5, R6, R7: the computer got {pc.got}"
    await end_node(bench, pc)


@cocotb.test()
async def test_four_failed_sends(dut):
    """Two payloads that never get through (R13, R15).
    The first: only the first symbol fetched, which is a send and uses up fault 1 (sections 5 and 7), and a closing ACK with
    the wrong S; a closing ACK with a wrong SUM, as late as it may come; a DATA that is not fetched and does not count (R16)
    and leaves the fault armed; a faulty DATA (R17) and a POLL instead of the closing ACK; a DATA that is not closed: 58 when
    the time has run out. The next POLL gets IDLE, with fault 2 (R18), because the second payload, whose 53 waited for 58
    (R20), still lacks its bytes.
    The second: fault 2 in a DATA (R18); four more wrong closing frames, so 42 comes before 58. Behind the payload waits a
    wrong 53, whose 45 02 comes only after that 58 (R20, R21). No closing frame is answered (R7, R9); some have a second
    error, which a later test of section 6 would report with another code. New DATA come between the sends, with S=0 and with
    S=1 (R5); they do not touch the payload and its number of sends."""
    bench, pc = await start_node(dut)
    p, rng = Partner(bench, pc, PINS), random.Random(2)
    first, last = some(rng, 3), some(rng, 3)
    await p.tell([0x53, 1, 0xFF], [0x46, 3], [0x46, 1])         # its SUM is 00; the newer fault replaces the older one
    await p.poll("DATA", count=1)
    await p.push(frame("ACK", 1))                               # 42 04
    sym = await p.data(first)
    assert sym[:2] == [3, 0b0010], f"R5: ACK with S=0 and E=1 is due, not {sym[:2]}"
    await p.poll("DATA", lost=True)
    await p.tell([0x46, 1])
    await p.push(frame("ACK", 1, total=0x80), start=1800)       # 42 03, though S is wrong, too
    await p.push(frame("POLL", 0))
    await p.silent()                                            # not fetched
    await p.poll("DATA")                                        # the third send, with fault 1
    await p.push(frame("POLL", 0))                              # 42 04
    await p.poll("DATA", lost=True)
    await p.tell([0x46, 2], [0x53, 2])
    await p.silent()                                            # not closed: 58
    await p.poll("IDLE")
    await p.tell([0xB0, 0xB1], [0x46, 2], [0x53, 0])
    for bad, code in ((frame("ACK", 1, crc=0x010), 1), (frame("ACK", 1, add=1), 2), (frame("IDLE", 0), 4), (frame("NAK", 0), 4)):
        await p.poll("DATA", lost=True)                         # the first one with fault 2
        assert judge(bad, 0) == code
        await p.push(bad)
        if code == 2:
            sym = await p.data(last)
            assert sym[:2] == [3, 0b0001], f"R5: ACK with S=1 and E=0 is due, not {sym[:2]}"
    await p.finish()
    assert pc.got == [0x46, 1, 0x42, 4, 0x52, 3, *first, 0x42, 3, 0x46, 1, 0x42, 4, 0x58, 0x46, 2, 0x46, 2, 0x42, 1, 0x42, 2,
                      0x52, 3, *last, 0x42, 4, 0x42, 4, 0x58, 0x45, 2], f"R5, R7, R15, R20: the computer got {pc.got}"
    await end_node(bench, pc)


@cocotb.test()
async def test_slow_computer(dut):
    """64 bytes lie in the node for the partner. An unknown command behind them gives 45 01 at once (R21), but the next
    payload and the fault behind it have to wait (R20). The computer takes nothing while 64 more bytes come in, are
    acknowledged and a wrong frame follows: the wires go on in time, and all reports come later in their order (R1, R5, R7).
    The held bytes are untouched (R11). Their closing ACK breaks off after five symbols (42 02); the next POLL has the other S
    and proves the delivery (R14). It sets the fault free, too late for its own IDLE (section 8). The second payload is sent
    with fault 3 (R19); a REQ change too many comes behind it (R4). The partner takes it all the same and closes it with S=1
    (R12)."""
    bench, pc = await start_node(dut)
    p, rng = Partner(bench, pc, PINS), random.Random(3)
    held, new = some(rng, 64), some(rng, 64)
    await p.tell([0x53, 64] + held, [0x99], [0x53, 1, 0xFE], [0x46, 3])
    await p.hold()
    await p.data(new)
    await p.push(frame("POLL", 0, total=0xFF))                  # the sum of nothing is 00, not FF
    await p.answer("NAK")
    await p.let_go()
    sym = await p.poll("DATA")
    assert body(sym) == held, f"R11: the node sends other bytes than the computer gave: {body(sym)}"
    await p.push(frame("ACK", 0)[:5])
    await p.poll("IDLE")
    sym = await p.poll("DATA", more=10)                         # the SUM is FE, the highest one
    assert sym[:4] + sym[7:] == bits("0001 0011 0001 0000 1110 1111 1110 1111"), f"R11, R20: {sym}"
    await p.close()
    await p.finish()
    assert pc.got == [0x45, 1, 0x52, 64, *new, 0x42, 3, 0x42, 2, 0x4B, 0x46, 3, 0x4B], f"R5, R7, R12, R14, R19 to R21: {pc.got}"
    await end_node(bench, pc)


@cocotb.test()
async def test_slow_partner(dut):
    """The longest pauses and holds of a pushed frame (R1), a DATA with the SUM FF instead of 00 (R7, R8). 2 us after the last
    symbol of the NAK comes one more REQ change, which must get no ACK (R4)."""
    bench, pc = await start_node(dut)
    p, rng = Partner(bench, pc, PINS), random.Random(4)
    a = rng.randrange(1, 255)
    await p.push(frame("DATA", 0, [a, 255 - a], total=0xFF), **SLOW)
    sym = await p.answer("NAK", more=2)
    assert sym[:4] == [5, 0, 0, 0] and sym[7:] == [0, 0], f"R8: NAK with S=0 and E=0 is due, not {sym}"
    await p.finish()
    assert pc.got == [0x42, 3], f"R7: the computer got {pc.got}"
    await end_node(bench, pc)


@cocotb.test()
async def test_empty_data(dut):
    """A DATA without payload bytes is wrong (R7, R8). D0..D3 change 1 us after each ACK and long before REQ, but only REQ
    asks for an ACK (R1)."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, PINS)
    await p.push(frame("DATA", 0), **EARLY)
    await p.answer("NAK")
    await p.finish()
    assert pc.got == [0x42, 2], f"R7: the computer got {pc.got}"
    await end_node(bench, pc)


@cocotb.test()
async def test_bad_commands(dut):
    """Every kind of wrong command, one right behind the other (R21): what the node drops and what is a new command. 1 ms
    after power-up the wires are at rest (section 1)."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, PINS)
    await p.tell([0x00], [0x53, 0], [0x46, 0], [0x53, 65], [0x46, 4], [0x52], [0x53, 0xFF], [0x46, 0xFF], [0xFF])
    await p.finish()
    assert pc.got == [0x45, 1, 0x45, 2, 0x45, 3, 0x45, 2, 0x45, 3, 0x45, 1, 0x45, 2, 0x45, 3, 0x45, 1], f"R21: {pc.got}"
    await end_node(bench, pc)


@cocotb.test()
async def test_too_long_data(dut):
    """A DATA with 65 bytes, right in all the rest: every symbol gets its ACK (R1), then 42 02 (R7) and a NAK (R8)."""
    bench, pc = await start_node(dut)
    p, rng = Partner(bench, pc, PINS), random.Random(5)
    await p.push(frame("DATA", 0, some(rng, 65)))
    sym = await p.answer("NAK")
    assert sym[:2] == [5, 0], f"R8: NAK with S=0 and E=0 is due, not {sym[:2]}"
    await p.finish()
    assert pc.got == [0x42, 2], f"R7: the computer got {pc.got}"
    await end_node(bench, pc)
