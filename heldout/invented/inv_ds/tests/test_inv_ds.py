# inv_ds 의 칩 시험: 본문의 번호 붙은 문장을 옳은 교환, 틀린 답, 버려지는 명령, 느린 컴퓨터로 하나씩 확인함
"""The tests of inv_ds on the chip, made from the text (spec.md) alone.

Pins, in the order in which section 1 names the wires:

    P0 = ND   data, node to partner      the chip drives it
    P1 = NS   strobe, node to partner    the chip drives it
    P2 = PD   data, partner to node      the test drives it
    P3 = PS   strobe, partner to node    the test drives it

A test is a list of steps: a command, the request that it asks for, what the partner does with it, and the report. In every
step partner_inv_ds.py checks all that holds always: who drives the wires (R1), the changes of every request and their times
(R2 to R5), its 16 bytes (R6 to R10), when it starts (R14, R15 and the rest of 5.1), that no other frame and no other byte
comes (5.1, 6.2), and the bytes and times of every report (R23, R24). So each test names only what it adds to that."""
import random

import cocotb
from cocotb.triggers import First, RisingEdge, Timer

from node import end_node, start_node
from partner_inv_ds import ND, NS, PD, PS, US, Answer, Partner, Step, Talk, coded, error, exchange, frame, now, octets
from wires import driven

B7 = 0xB7


async def power_up(dut):
    """R1 and 5.1 from the reset on: PD and PS rest low. The chip never drives ND or NS high before the first frame, not even
    for a clock, and does not let them go once it has driven them."""
    await RisingEdge(dut.rst_n)
    dut.ext_out.value = 0
    dut.ext_oe.value = 1 << PD | 1 << PS
    before = [None, None]
    while True:
        for pin in (ND, NS):
            level = driven(dut.uio_oe, dut.uio_out, pin)
            assert level == 0 or level is before[pin] is None, \
                f"R1, 5.1: before the first frame the node {'releases' if level is None else 'drives high'} {('ND', 'NS')[pin]}"
            before[pin] = level
        await First(dut.uio_oe.value_change, dut.uio_out.value_change)
        await Timer(1, "ns")                                                    # now both of them have their new value


async def begin(dut):
    watch = cocotb.start_soon(power_up(dut))
    bench, pc = await start_node(dut)
    partner = Partner(bench, start=now() - 50 * US)                             # BENCH.md: so long the program runs already
    await partner.ready()
    watch.cancel()
    talk = Talk(partner, pc, bench.xfer)
    talk.bench = bench
    return talk


async def finish(talk, us=150):
    await talk.end(us)
    await end_node(talk.bench, talk.pc)


@cocotb.test()
async def test_examples(dut):
    """Section 7, both examples byte by byte and at their times."""
    talk = await begin(dut)
    await talk.run([
        Step("51 21 0A 01 02 05 05 05 05 05 B7 C0 C0",
             "21 0A 01 02 B7 05 05 B7 01 B7 C0 C0 00 00 00 E1",
             Answer("A1 05 B7 14 00 3C 3C 00 00 00 00 00 00 00 00 EA", wait=25),
             "06 21 16 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 3C 3C"),
        Step("51 00 00",
             "00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00",
             Answer("80 03 B7 40 FF 00 00 00 00 00 00 00 00 00 00 7C", wait=12),
             "15 07")])
    await finish(talk)


@cocotb.test()
async def test_request_coding(dut):
    """R6 to R10: the bit order, the check, H1 with the fill, and the coding of runs."""
    talk = await begin(dut)
    steps = []
    for code, payload, field in (
            # the field is full, and no byte is its own mirror image
            (0x01, "01 02 04 08 10 20 40 80 03 0B 2C C5 F3", "01 02 04 08 10 20 40 80 03 0B 2C C5 F3"),
            # one byte behind the full field: the rest is 00 again
            (0x40, "80", "80"),
            # runs of 1, 2, 3 and 4 bytes; a value that comes again later is a new run; 00 is a value as every other
            (0x2C, "11 22 22 33 33 33 22 00 00 00 00 11 11 44", "11 22 22 B7 03 33 22 B7 04 00 11 11 44"),
            # B7 once, twice and three times
            (0x53, "B7 01 B7 B7 02 B7 B7 B7", "B7 01 B7 01 B7 02 B7 02 B7 03 B7"),
            # the longest run, and the longest one that leaves room for another
            (0x7E, 64 * "00", "B7 40 00"),
            (0x35, 63 * "5A" + "B7", "B7 3F 5A B7 01 B7"),
            # bytes 0 to 14 add to 255: the check is 00 and never FF
            (0x7F, "7F", "7F")):
        assert coded(octets(payload)) == octets(field)
        steps.append(exchange(code, octets(payload), [0x7E - code % 64] if code % 2 else []))
        steps[-1].request = frame(code, octets(field))
    await talk.run(steps)
    await finish(talk)


@cocotb.test()
async def test_too_long(dut):
    """R11: 14 coded bytes and more give 15 03 after the last byte and no frame; 13 are sent."""
    talk = await begin(dut)
    await talk.run([Step([0x51, 0x11, len(p), *p], report=error(3), slow=slow) for p, slow in (
        (list(range(1, 15)), {16: 300}),                                        # 14 single bytes; the last one comes late
        ([1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 6], None),                     # 14: four triples and two bytes
        ([1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5], None),                  # 15: from 12 at once
        ([B7, 1, B7, 2, B7, 3, 4, 5], None),                                    # 14 out of 8 bytes
        (list(range(0x40, 0x80)), None),                                        # 64
        ([B7, 1] * 32, None))]                                                  # 128, the longest that there is
        + [exchange(0x12, [1] * 3 + [2] * 6 + [3] * 7 + [4] * 8 + [5], [6])])
    await finish(talk)


@cocotb.test()
async def test_dropped_commands(dut):
    """R12, R13: a wrong start byte, a CODE above 7F and a LEN above 40 are dropped with one report and without a frame."""
    talk = await begin(dut)
    # the start byte with one wrong bit in each place, and some others
    await talk.run([Step([b], report=error(1)) for b in (
        0x50, 0x53, 0x55, 0x59, 0x41, 0x71, 0x11, 0xD1, 0x00, 0xFF, 0x15, 0x06, B7)] + [
        # the next command is there, but its request has to wait until the computer has taken this report (5.1)
        Step([0xAE], report=error(1), hold=300),
        # 51 is a start only where a command starts, and a wrong byte is one also behind an exchange
        exchange(0x51, [0x51], [0x51]),
        Step([0x52], report=error(1)),
        Step("51 80 00", report=error(2)),
        Step([0x51, 0x80, 14, *range(14)], report=error(2)),                    # not 03, although 14 coded bytes are too many
        Step("51 FF 02 51 00", report=error(2), slow={4: 300}),                 # not before the last byte
        # the dropped payload is full of commands: one byte too few or too many, and the next command is another one
        Step([0x51, 0x00, 0x41] + 21 * [0x51, 0, 0] + [0x51, 0], report=error(2)),
        Step([0x51, 0x80, 0x41] + 21 * [0x51, 0, 0] + [0x51, 0], report=error(2)),
        Step([0x51, 0x7F, 0xFF] + 85 * [0x51, 0, 0], report=error(2)),
        # the largest CODE and the largest LEN that are right
        exchange(0x7F, 16 * [1] + 16 * [2] + 16 * [B7] + 15 * [4] + [5], [9])])
    await finish(talk)


@cocotb.test()
async def test_answer_in_time(dut):
    """R16 (and 5.4, 4, 2): all that the partner may do is received: the first and the last start, each bit up to 100 ns off,
    gaps of 1400 and 1800 ns, any right coding, any fill; changes behind bit 127 do not count, nor in the next answer."""
    talk = await begin(dut)
    await talk.run([
        # runs that are not coded as the node would do it; both frames leave their pair high
        exchange(0x12, data=frame(0x92, [0x10, 0x10, 0x10, B7, 1, 0x22, B7, 2, 0x22, B7, 1, B7]), wait=10, slip=lambda k: 100,
                 report=[6, 0x12, 7, 0x10, 0x10, 0x10, 0x22, 0x22, 0x22, B7], rule="R16"),
        exchange(0x00, data=frame(0x80, [B7, 64, B7], fill=[B7, 65, 2, 0x51, 0xFF]), wait=50, slip=lambda k: -100,
                 report=[6, 0x00, 64] + 64 * [B7], rule="R16"),
        exchange(0x34, [], [1, 2, 3], more=4, rule="R16"),
        # 64 bytes out of seven pieces
        exchange(0x7F, data=frame(0xFF, [B7, 57, 0, B7, 1, B7, B7, 2, 0xFF, 1, 2, 3, 4]), wait=10,
                 slip=lambda k: 100 if k % 2 else -100, report=[6, 0x7F, 64] + 57 * [0] + [B7, 0xFF, 0xFF, 1, 2, 3, 4], rule="R16"),
        # bytes 0 to 14 add to 255: the check is 00
        exchange(0x2A, [], [0x54], wait=50, slip=lambda k: -100 if k % 2 else 100, rule="R16")])
    await finish(talk)


@cocotb.test()
async def test_no_answer(dut):
    """R17: no change up to Z + 52 us gives 15 04. A change after that is no answer, and the request is not sent again. (Z is
    bit 127, also when the two last changes of a high pair follow it, as they do here.)"""
    talk = await begin(dut)
    right = frame(0xC5, [1, 2, 4])
    await talk.run([exchange(0x45, data=right, wait=52.1, report=error(4)),     # the next request has to wait for its end (R14)
                    exchange(0x45, data=right, wait=120, report=error(4)),
                    exchange(0x45, [], [1, 2, 4], alone=True),
                    exchange(0x45, data=None, report=error(4))])
    await finish(talk, 1150)


@cocotb.test()
async def test_early_answer(dut):
    """R18: any change after Z and before Z + 9 us gives 15 05, whatever comes behind it. Dropped commands do not wait until the
    rest of such a frame is over (R24), but the next request does (R14)."""
    talk = await begin(dut)
    right = frame(0x99, [7, 8])
    await talk.run([exchange(0x19, data=right, wait=0.2, report=error(5)),
                    exchange(0x19, data=right, wait=8.9, more=128, report=error(5)),
                    Step([0x50], report=error(1)),
                    # the computer takes this report only when the wires have been quiet for long: the request waits for both
                    Step([0x51, 0x18, 8, B7, 1, B7, 2, B7, 3, 4, 5], report=error(3), hold=550),
                    # one change of PS alone; it goes back when an answer would be in time
                    exchange(0x19, data=frame(0x19), wait=0.2, stop=1, down=20, report=error(5)),
                    # a pulse on one wire, and then a right answer in time
                    exchange(0x19, data=right, pulse=[(2, PS, 1), (8, PS, 0)], wait=25, report=error(5)),
                    exchange(0x19, data=right, pulse=[(2, PD, 1), (8, PD, 0)], wait=25, report=error(5)),
                    exchange(0x19, [], [7, 8])])
    await finish(talk)


@cocotb.test()
async def test_short_answer(dut):
    """R19: 4 us without a change before bit 127 give 15 06, also if the changes that come later would make the frame whole."""
    talk = await begin(dut)
    right = frame(0xE7, [6])
    assert right[15] & 7 == 0b110           # so the wires that go low after 126 or 127 bits look like the bits that are missing
    await talk.run([exchange(0x67, data=right, stop=1, report=error(6)),
                    exchange(0x67, data=right, stop=126, report=error(6)),
                    exchange(0x67, data=right, stop=127, report=error(6)),
                    exchange(0x67, data=right, stop=64, report=error(6)),       # both wires are low: nothing moves after it
                    # both wires are high, and the last change comes 20 us after the last bit: from there on the 100 us count
                    exchange(0x67, data=right, stop=16, down=19.8, report=error(6)),
                    exchange(0x67, data=right, pause=(8, 4.1), report=error(6)),
                    exchange(0x67, data=right, pause=(127, 4.1), report=error(6)),
                    exchange(0x67, [], [6])])
    await finish(talk)


@cocotb.test()
async def test_wrong_check(dut):
    """R20: a wrong check gives 15 07, whatever else is wrong."""
    talk = await begin(dut)
    await talk.run([exchange(code, data=data, report=error(7)) for code, data in (
        (0x05, frame(0x85, [1, 2], check=0x8A ^ 1)),                            # only the last bit is wrong
        (0x2A, frame(0xAA, [0x54], check=0xFF)),                                # the right one is 00; FF is never right
        (0x7F, frame(0xFF, [0x40], check=0x40)),                                # the sum modulo 256; the right one is 41
        (0x05, frame(0x05, [1, 2], check=0x00)),                                # H0 is wrong too
        (0x05, frame(0x85, [1, 2], n=14, check=0x00)),                          # H1 is wrong too
        (0x05, frame(0x85, [B7, 0, 2], check=0x00)))]                           # the coding is wrong too
        + [exchange(0x05, [], [1, 2])])
    await finish(talk)


@cocotb.test()
async def test_wrong_header(dut):
    """R21: a wrong H0 or an H1 above 0D gives 15 08, also if the coding is wrong too."""
    talk = await begin(dut)
    await talk.run([exchange(0x35, data=data, report=error(8)) for data in (
        frame(0x35, [1]),                                                       # without the 80
        frame(0xB4, [1]),                                                       # the answer to another code
        frame(0xB5, [1], n=0x0E),
        frame(0xB5, [1], n=0x8D),
        frame(0xB5, [1], n=0x71),
        frame(0xB4, [B7, 0, 1]))])
    await finish(talk)


@cocotb.test()
async def test_wrong_coding(dut):
    """R22: a triple that does not fit into N bytes, a count of 00 or above 40, or more than 64 bytes give 15 09."""
    talk = await begin(dut)
    await talk.run([exchange(0x48, data=frame(0xC8, field), report=error(9)) for field in (
        [B7, 64, 1, B7, 64, 2, B7, 64, 3, B7, 64, 4],                           # 256 bytes
        [B7],                                                                   # count and value are missing
        [B7, 3],                                                                # the value is missing; the fill follows
        [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, B7, 2],                             # the value is missing; the check follows
        [5, B7, 0, 6],                                                          # count 00
        [B7, 65, 6],                                                            # count 41
        [B7, 0x81, 6],                                                          # count 81
        [B7, 255, 6],                                                           # count FF
        [B7, 64, 6, 7])])                                                       # 65 bytes
    await finish(talk)


@cocotb.test()
async def test_quiet_wires(dut):
    """R14, R15: a request waits until neither PD nor PS has changed for 100 us, and then it comes within 1000 us."""
    talk = await begin(dut)
    t = now() + 5 * US
    # each of the two wires alone, never 100 us of quiet; two of the pulses are as short as one bit can be
    changes = [(0, PD, 1), (99, PD, 0), (197, PS, 1), (198.4, PS, 0), (294.7, PD, 1), (296.1, PD, 0)]
    cocotb.start_soon(talk.partner.play([(t + round(us * US), pin, level) for us, pin, level in changes]))
    # the first answer leaves its pair high: the 100 us count from the last change behind bit 127
    await talk.run([exchange(0x21, [], []), exchange(0x22, [], [1])])
    await finish(talk)


@cocotb.test()
async def test_slow_computer(dut):
    """5.1, 6.1, R24: long pauses inside a command, and a computer that takes no byte behind a dropped command, during a whole
    exchange and in the middle of a report."""
    talk = await begin(dut)
    requests, pc = talk.partner.requests, talk.pc
    await talk.run([exchange(0x5C, [1, 1, 1], [2], slow={1: 1100, 2: 600, 3: 600, 5: 1100})])

    async def sleep():
        """From the first half of the request until 400 us after the answer. The report fits into the queue of the chip, and the
        next command is there already: its request may not start before the computer has read the report."""
        while len(requests) < 2 or now() < requests[1].t0 + 90 * US or pc.out:
            await Timer(1, "us")
        await talk.hold(740)
        while len(pc.got) < talk.judged + 20:
            await Timer(1, "us")
        await talk.hold(400)
    cocotb.start_soon(sleep())
    await talk.run([Step("51 80 00", report=error(2), hold=300),
                    exchange(0x5D, [], [3]), exchange(0x5E, [], 20 * [1] + 19 * [2] + 18 * [B7] + [4, 5, 6, 7])])
    await finish(talk)


@cocotb.test()
async def test_random(dut):
    """All of it with random codes, payloads, times and shifts of the bits: 12 requests and 12 answers from a fixed seed. Every
    command waits in the queue, or before it, while the exchange before it still runs."""
    rng = random.Random("inv_ds")

    def some(most):
        while True:
            payload = []
            for _ in range(rng.randint(0, 7)):
                value = rng.choice([B7, 0x00, 0xFF, rng.randrange(256), rng.randrange(256), rng.randrange(256)])
                payload += [value] * rng.choice([1, 1, 1, 2, 3, 4, rng.randint(5, 30)])
            if len(payload) <= most and len(coded(payload)) <= 13:
                return payload
    talk = await begin(dut)
    steps = []
    for _ in range(12):
        shift = [rng.randint(-100, 100) for _ in range(130)]
        steps.append(exchange(rng.randrange(128), some(20), some(64), wait=rng.randint(10_000, 50_000) / 1000,
                              slip=shift.__getitem__))
        steps[-1].rush = False
    await talk.run(steps)
    await finish(talk)
