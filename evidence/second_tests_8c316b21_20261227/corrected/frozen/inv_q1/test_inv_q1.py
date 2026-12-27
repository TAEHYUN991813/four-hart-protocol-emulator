# FourDrop 노드(칩) 시험: 글의 예 두 개, 시간 끝값, 잘못된 프레임, 선 고장, 되풀이, 느린 컴퓨터, 무작위 프레임
"""Tests of the FourDrop node on the chip, from the text of the protocol alone.

The wires, in the order in which the text names them:
    D0 = P0, D1 = P1, D2 = P2, D3 = P3, A = P4          (P5 to P7 are not used)

The partner (partner_inv_q1.py) checks every step of every pulse against section 2 and watches all wires all the time; the
tests below decide what it sends and when. A failure names the broken statement (R1 to R22), what the text demands and what
was seen, with the times in us of simulation time."""
import random

import cocotb
from cocotb.triggers import First
from node import end_node, start_node
from partner_inv_q1 import A, D, NAME, Talk, byte_pulses, frame, now, pulses_of, request
from wires import driven

assert D == (0, 1, 2, 3) and A == 4


async def begin(dut):
    """Reset, load the program, start it; 50 us later the test goes on."""
    bench, pc = await start_node(dut)
    k = Talk(bench, pc)
    k.t0 = k.p.high_since = now() - 50  # nobody has driven a wire since the program started
    return k


async def finish(k, us=130):
    """All owed reports have come, and nothing more comes until so long after the last frame; then the check of the chip's flags."""
    await k.end(us)
    await end_node(k.p.b, k.pc)


def table(rows):
    """The rows of a table of section 10: byte and pulses. Returns the bytes and the wire numbers of the pulses."""
    data, pulses = [], []
    for row in rows.strip().splitlines():
        byte, wires = row.split("|")
        data.append(int(byte, 16))
        pulses += [int(w[1]) for w in wires.split()]
    return data, pulses


# ---------------------------------------------------------------- section 10

REQUEST_1 = """00 | D0 D0 D0 D0 D0
41 | D1 D0 D0 D1 D0
45 | D1 D1 D0 D1 D1
42 | D2 D0 D0 D1 D0
43 | D3 D0 D0 D1 D1
44 | D0 D1 D0 D1 D0
41 | D1 D0 D0 D1 D0"""
REPLY_1 = """02 | D2 D0 D0 D0 D1
10 | D0 D0 D1 D0 D1
50 | D0 D0 D1 D1 D0
20 | D0 D0 D2 D0 D1
60 | D0 D0 D2 D1 D0
30 | D0 D0 D3 D0 D0
40 | D0 D0 D0 D1 D1
72 | D2 D0 D3 D1 D0"""
ACK_1 = """04 | D0 D1 D0 D0 D1
04 | D0 D1 D0 D0 D1"""


@cocotb.test()
async def t01_example_1(dut):
    """Example 1 byte by byte (R1 to R4, R6 to R10, R18)."""
    k = await begin(dut)
    await k.tell([0x01, 0x06, 0x10, 0x20, 0x30, 0x40, 0x50, 0x60])
    data, pulses = table(REQUEST_1)
    assert data == [0x00, 0x41, 0x45, 0x42, 0x43, 0x44, 0x41]
    t0 = await k.p.send(pulses, start=max(k.ready, k.earliest()), gap=2, hold=1, name="the request of example 1")
    data, pulses = table(REPLY_1)
    assert pulses == pulses_of(data)
    t1 = await k.p.receive(t0, 150, 600, data, why="the reply of example 1 begins", d2=1, d4=1)
    start = k.p.start
    t2 = await k.p.send(table(ACK_1)[1], start=t1 + 400, gap=2, hold=1, name="the acknowledge of example 1")
    k.p.quiet = "R18: a good acknowledge closes the exchange, no further reply (example 1)"
    await k.r.new(t0, [0x41, 0x42, 0x43, 0x44, 0x45], start)
    await k.r.over(t2, 1)
    await finish(k)


BAD_REQUEST_2 = """01 | D1 D0 D0 D0 D1
01 | D1 D0 D0 D0 D1
05 | D1 D1 D0 D0 D1
02 | D2 D0 D0 D0 D1
06 | D2 D1 D0 D0 D0
03 | D3 D0 D0 D0 D0
04 | D0 D1 D0 D0 D1
06 | D2 D1 D0 D0 D0"""
REQUEST_2 = """01 | D1 D0 D0 D0 D1
01 | D1 D0 D0 D0 D1
05 | D1 D1 D0 D0 D0
02 | D2 D0 D0 D0 D1
06 | D2 D1 D0 D0 D0
03 | D3 D0 D0 D0 D0
04 | D0 D1 D0 D0 D1
06 | D2 D1 D0 D0 D0"""
REPLY_2 = """03 | D3 D0 D0 D0 D0
5A | D2 D2 D1 D1 D0
59 | D1 D2 D1 D1 D0"""
ACK_2 = """05 | D1 D1 D0 D0 D0
05 | D1 D1 D0 D0 D0"""


@cocotb.test()
async def t02_example_2(dut):
    """Example 2 byte by byte: a damaged request and a lost acknowledge (R11, R10, R9, R16, R18)."""
    k = await begin(dut)
    await k.tell([0x01, 0x01, 0x5A])
    k.p.quiet = "R11: a request with a wrong parity bit gets no reply (example 2)"
    bad = await k.p.send(table(BAD_REQUEST_2)[1], start=max(k.ready, k.earliest()), gap=2, hold=1, name="the damaged request of example 2")
    await k.r.bad(bad, 1, what="the damaged request of example 2")
    t0 = await k.p.send(table(REQUEST_2)[1], start=bad + 1000, gap=2, hold=1, name="the second request of example 2")
    data, pulses = table(REPLY_2)
    assert data == [0x03, 0x5A, 0x59] and pulses == pulses_of(data)
    t1 = await k.p.receive(t0, 150, 600, data, why="the reply of example 2 begins", d2=1, d4=1)
    start = k.p.start
    await k.r.new(t0, [1, 2, 3, 4, 5, 6], start)
    t1 = await k.p.receive(t1, 2800, 3300, data, "R16", "the partner sent no acknowledge: the same reply begins again", "R16", d2=1, d4=1)
    t2 = await k.p.send(table(ACK_2)[1], start=t1 + 200, gap=2, hold=1, name="the acknowledge of example 2")
    k.p.quiet = "R18: a good acknowledge closes the exchange, no further reply (example 2)"
    await k.r.over(t2, 2)
    await finish(k)


# ---------------------------------------------------------------- sections 2 and 4: the ends of the pulse times

@cocotb.test()
async def t03_pulse_time_ends(dut):
    """R2 to R4: the slowest partner, some of whose steps come only after 44.9 us (section 4 accepts them within 45), and right
    after it the fastest one; then a second D wire that goes low after the reading, for all twelve pairs of wires."""
    k = await begin(dut)
    k.new(await k.request(1, [], gap=20, hold=lambda i: 44.9 if i in (0, 4, 9) else 10), [])
    await k.answer(1, [], pstmt="R20", d2=lambda i: 44.9 if i in (0, 4, 9) else 10, d4=lambda i: 44.9 if i in (1, 5, 9) else 10)
    k.over(await k.ack(1, hold=lambda i: 44.9 if i == 9 else 0.5), 1)
    # the pulses of E4 E4 E4 are D0 D1 D2 D3 and the parity D0; the second wire goes low after step 2 and is no fault
    pairs = {5: 1, 6: 0, 7: 0, 8: 0, 10: 2, 11: 2, 12: 1, 13: 1, 15: 3, 16: 3, 17: 3, 18: 2}
    t0 = await k.request(0, [0xE4] * 3, hold=2, late=pairs, quiet="R10: the reply begins 150 to 600 us after t0 of the request")
    k.new(t0, [0xE4] * 3)
    await k.answer(0, [], pstmt="R20")
    k.over(await k.ack(0), 1)
    await finish(k)


# ---------------------------------------------------------------- section 3: pauses

NO_REPLY = "a reply begins only after the end of a frame, and a pause under 90 us is inside the frame"
CANCELS = "section 5: a D wire that goes low before the reply has begun cancels the planned send"
GETS_NONE = {1: "R11: a frame with a wrong parity bit gets no reply", 2: "R12: a frame with a wrong check byte gets no reply",
             3: "R13: a frame of wrong shape gets no reply"}


def with_parity(data, wrong):
    """The pulses of the bytes; wrong: {byte number: wire of its parity pulse}."""
    return [k for i, b in enumerate(data) for k in byte_pulses(b, wrong.get(i))]


def turned(data, i):
    """For with_parity: the parity pulse of byte i on the other one of D0 and D1."""
    return {i: 1 - byte_pulses(data[i])[4]}


@cocotb.test()
async def t04_pauses(dut):
    """R5: pauses of 89 us stay in the frame, at every kind of place, also after a frame that broke off, and in a bad frame that
    comes while the node has a reply planned; the shortest distance between two frames, 150 us, ends every one."""
    k = await begin(dut)
    data = [0x90, 0x5E, 0x07, 0x00, 0xA3]
    # after a pulse, after a byte, inside a byte and before the last pulse; two of them right after a hold of 44.9 us
    t0 = await k.request(1, data, pause={1: 89, 5: 89, 13: 89, 34: 89}, hold=lambda i: 44.9 if i in (4, 12) else 0.5,
                         quiet="R5: " + NO_REPLY)
    k.new(t0, data, "R5/R9")
    await k.answer(1, [], stmt="R5/R10", pstmt="R20")
    k.over(await k.ack(1, pause={3: 89, 9: 89}), 1, "R5/R18")
    t0 = await k.frame(None, pulses=pulses_of(request(0, [0x2B]))[:7], name="a request that breaks off after 7 pulses", quiet=GETS_NONE[3])
    k.bad(t0, 3, "7 pulses, then all wires high for 150 us")
    data = [0x3C, 0xD2]
    t0 = await k.request(0, data, pause={2: 89, 12: 89}, quiet="R5: " + NO_REPLY)
    k.new(t0, data, "R5/R9")
    # 150 us after t0 a bad repeat begins: the planned reply is cancelled, also in the pauses, and the bad frame gets no answer.
    # A node that begins its reply at the same moment is first; then the partner gives way
    bad = with_parity(request(0, data), turned(request(0, data), 1))
    t1 = await k.frame(None, pulses=bad, race=True, pause={1: 89, 7: 89, 19: 89}, name="a repeat with a wrong parity pulse, 150 us "
                       "after the request", quiet="R11/" + CANCELS + "; " + NO_REPLY)
    if t1 is None:
        await k.answer(0, [], stmt="R5/R10", pstmt="R20")
    else:
        k.bad(t1, 1, "a repeat with a wrong parity pulse, 150 us after the request")
        await k.p.sleep(620)
        await k.request(0, [0x77], name="a repeat after the bad one")
        await k.answer(0, [], stmt="R15", pstmt="R15/R20")
    k.over(await k.ack(0), 1, "R18/section 5 (a cancelled send is not counted)")
    await finish(k)


# ---------------------------------------------------------------- section 6: wrong frames

def flipped(data, i, bit):
    """The pulses of the bytes with one bit of byte i turned over on the way and its parity pulse as it was sent."""
    return with_parity(data[:i] + [data[i] ^ 1 << bit] + data[i + 1:], {i: byte_pulses(data[i])[4]})


def wrong_frames(rng):
    """(what is wrong, pulses, code): one thing at a time, then two things at once (section 6: the first code that applies)."""
    def some(n):
        return [rng.randrange(256) for _ in range(n)]

    out, good = [], pulses_of(request(0))
    out += [("a single pulse", good[:1], 3), ("5 pulses, a header alone", good[:5], 3)]
    out.append(("11 pulses: a good request and 1 more", good + [0], 3))
    for i, wire in ((0, 2), (1, 3)):
        out.append((f"the parity pulse of byte {i} of 3 on D{wire}", with_parity(request(i & 1, some(1)), {i: wire}), 3))
    for i, h in enumerate((0x02, 0x06, 0x08, 0x80)):
        out.append((f"header {h:02X}", pulses_of(frame(h, some(i % 2))), 3))
    out.append(("an acknowledge 04 with 1 payload byte", pulses_of(frame(0x04, some(1))), 3))
    data = request(1, some(1))
    out.append(("only the parity pulse of the header turned over", with_parity(data, turned(data, 0)), 1))
    out.append(("bit 6 of byte 1 of 3 turned over, so parity and check byte are wrong", flipped(request(0, some(1)), 1, 6), 1))
    b = some(1)
    out.append(("a check byte that leaves out the header 01", pulses_of([0x01] + b + b), 2))
    out.append(("the acknowledge 04 with check byte 05", pulses_of([4, 5]), 2))
    data = request(0, some(2))
    out.append(("parity of byte 1 turned over and parity pulse of byte 2 on D2", with_parity(data, {**turned(data, 1), 2: 2}), 3))
    data = [0x40] + b + [0x43 ^ b[0]]
    out.append(("header 40, a wrong parity pulse of byte 1 and a wrong check byte", with_parity(data, turned(data, 1)), 3))
    return out


@cocotb.test()
async def t05_wrong_frames(dut):
    """R11 to R13: every kind of wrong frame, 150 us apart, while the computer sends a payload of 64 bytes. They change nothing:
    then a request with 64 bytes gets the 64 loaded ones (R8 to R10)."""
    rng = random.Random(0x4D05)
    k = await begin(dut)
    loaded, sent = [rng.randrange(256) for _ in range(64)], [rng.randrange(256) for _ in range(64)]
    k.pc.out += [0x01, 0x40] + loaded                               # goes on while the frames come
    for what, pulses, code in wrong_frames(rng):
        if not k.pc.out and not k.ready:
            k.ready = now() + 1000
        t0 = await k.frame(None, pulses=pulses, name=f"a wrong frame ({what})", quiet=GETS_NONE[code])
        k.bad(t0, code, what)
    if not k.ready:
        await k.sent()
    await k.exchange(1, sent, loaded, "R8/R21")
    await finish(k)


# ---------------------------------------------------------------- section 8, and section 4: wire faults, the node receives

NO_EXCHANGE = "R18/section 5: an acknowledge that arrives when no exchange is open is ignored without report, and gets no reply"


async def from_reset(dut, seen):
    """Everything that the chip drives on the five wires from the reset on."""
    while True:
        for p in range(5):
            if driven(dut.uio_oe, dut.uio_out, p) is not None:
                seen.append(f"{NAME[p]} driven {driven(dut.uio_oe, dut.uio_out, p)} at {now():.2f} us")
        await First(dut.uio_oe.value_change, dut.uio_out.value_change)


@cocotb.test()
async def t06_power_up_and_faults_receiving(dut):
    """Section 8: released wires from the reset on, and the wires are ignored until all five have been high for 100 us; then an
    acknowledge without an exchange is ignored. R14 as the receiver: a D wire that stays low in the first and in the last pulse;
    two and four D wires low at the reading, every pair and at several places; the code 04 before all others; the wires
    are ignored for 100 us again, and 150 us after a fault a good request is answered (R20)."""
    seen = []
    watch = cocotb.start_soon(from_reset(dut, seen))
    k = await begin(dut)
    watch.cancel()
    if seen:
        k.p.fail("R1/section 8", "after power-up all wires are released", "; ".join(seen[:4]))
    why = ("R1/section 8: after power-up the node ignores the wires until all five have been high for 100 us, counted from the start "
           "of its program")
    await k.p.poke(D[1], 12, why)       # 50 us after the start of the program
    await k.p.sleep(60)
    await k.p.poke(A, 5, why)           # A is one of the five wires
    await k.p.sleep(88)
    await k.p.poke(D[0], 12, why)       # D0 to D3 have been high for 153 us, A only for 88 us
    await k.ack(0, quiet=NO_EXCHANGE)

    data = pulses_of(request(1, [0x27]))
    none = "R14: a frame with a wire fault gets no reply"

    async def broken(what, pulses, i, how, us):
        await k.frame(None, pulses=pulses, name=f"a request ({what})", fault=(i, how, us), quiet=none)
        k.fault(what)

    await broken("D1 stays low in the first pulse", data, 0, "stuck", 130)      # low for longer than 100 us after the fault
    await k.p.sleep(85)
    await k.p.poke(D[2], 12)            # only 85 us after all became high: ignored
    for n, w in enumerate(((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3), (0, 1, 2, 3))):
        i = (0, 4, 7, 14)[n % 4]
        await broken(" and ".join(NAME[p] for p in w) + f" low together in pulse {i % 5 + 1} of byte {i // 5}", data, i, w, 12)
    wrong = with_parity(request(1, [0x27]), {0: 2, 1: 1})
    await broken("two parity pulses wrong, then D0 and D1 low together in the last pulse", wrong, 14, (0, 1), 70)
    await broken("D1 stays low in the last pulse of a good request", data[:14] + [1], 14, "stuck", 20)
    await k.exchange(1, [0x27], [], "R20")
    await finish(k)


# ---------------------------------------------------------------- section 4: wire faults, the node sends

@cocotb.test()
async def t07_faults_sending(dut):
    """R14 as the sender: step 2 does not come at the first pulse, step 4 not at the last one; each of these replies counts as a
    send (R15, R18: the third is good, 82 03). A low on A after a request that ends early enough is no fault (section 4,
    R10). One that lasts until 1180 us after t0 is a fault: 84 04 does not wait for the wire, the reply that could not begin is
    no send, and the timer runs from the moment all wires became high (R16, 82 01)."""
    k = await begin(dut)
    sent = [0x71]
    k.new(await k.request(1, sent), sent)
    for n, fault in enumerate((("step2", 0), ("step4", 9, 60), None)):
        if n:
            await k.request(1, sent, name="the same request again, because the reply had a wire fault",
                            quiet="R14: the side that sees a fault releases all its wires and drops the frame")
        await k.answer(1, [], stmt="R15" if n else "R10", pstmt="R15/R20" if n else "R20", fault=fault)
        if fault:
            what = "no A for the first pulse" if n == 0 else "A stayed low for 60 us after step 3 of the last pulse"
            k.fault(f"{what} of the reply")
            if n == 0:
                await k.p.sleep(85)
                await k.p.poke(D[2], 12)    # only 85 us after all became high: ignored
    k.over(await k.ack(1), 3, "R18/section 4 (a dropped reply counts as a send if its first pulse had begun)")

    # A goes low 115 us after t0, when the frame has ended for every receiver
    t0 = await k.request(1, sent)
    k.new(t0, sent)
    await k.p.hold_a(t0 + 115, t0 + 430, "R14/section 3: a side begins a new frame only after all five wires have been high for at "
                     "least 150 us, and A is low")
    await k.answer(1, [], pstmt="R20", why="A was low until 430 us after t0 of the request, early enough: the reply begins")
    k.over(await k.ack(1), 1)
    t0 = await k.request(0, [0x3A, 0xC4])
    k.new(t0, [0x3A, 0xC4])
    k.fault("A low from 115 us after t0 of the request on, so the reply cannot begin at most 600 us after t0", (t0, t0 + 600))
    k.t0 = await k.p.hold_a(t0 + 115, t0 + 1180, "R14: A is low until 1180 us after t0 of the request, so the reply cannot begin at most "
                            "600 us after t0: a wire fault, no reply (section 4)")
    await k.again(0, [], stmt="R14/R16", why="t0 of a reply that could not begin is the moment all five wires became high; from there "
                  "the timer runs, and the reply begins", pstmt="R20")
    k.over(await k.ack(0), 1, "R18/section 4 (a reply that could not begin is no send)")
    await finish(k)


# ---------------------------------------------------------------- section 5: repeats and giving up

@cocotb.test()
async def t08_repeats_and_giving_up(dut):
    """R13: a frame of 67 bytes comes while a loaded payload waits, and changes nothing. R15 and R17: repeats with other payloads
    get the identical reply and no report, up to four sends. The fifth request gets nothing for 620 us, and the acknowledge with
    the wrong s after it is ignored, but the timer runs from its t0: 83 comes 2.8 to 3.8 ms after it. The payload is discarded,
    and a request with the same s is new."""
    rng = random.Random(0x4D08)
    k = await begin(dut)
    loaded, sent = [0x00, 0xFF, 0x36, 0xC9, 0x81], [0x82, 0x83, 0x84]
    await k.load(loaded)
    long = frame(0x00, [rng.randrange(256) for _ in range(65)])
    k.bad(await k.frame(long, name="a frame of 67 bytes", quiet=GETS_NONE[3]), 3, "67 bytes, all else right")
    k.new(await k.request(0, sent), sent)
    await k.answer(0, loaded)
    for other in ([], sent[::-1], list(range(0xA0, 0xA9))):
        await k.request(0, other, name=f"a repeat with {len(other)} payload bytes")
        await k.answer(0, loaded, stmt="R15", why="a repeat gets the same reply, which begins", pstmt="R15")
    await k.request(0, sent, name="a repeat after four sends", quiet="R17: the node sends a reply at most four times")
    k.given_up(await k.ack(1, rest=620, quiet="R17: the node sends a reply at most four times"))
    await k.settle()
    k.new(await k.request(0, sent), sent, "R9/R17 (the exchange is closed, so the same s is a new request)")
    await k.answer(0, [], pstmt="R17/R20 (giving up discards the payload)")
    k.over(await k.ack(0), 1)
    await finish(k)


# ---------------------------------------------------------------- section 5: a new request in an open exchange, races

@cocotb.test()
async def t09_new_request_in_open_exchange(dut):
    """R19: a request with the other s closes the open exchange: 82, then 81, and 82 00 if the reply had not begun. If both sides
    begin together, the partner gives way and the reply goes on. R11, R16: a damaged acknowledge changes nothing but the timer,
    the reply begins again 2.8 to 3.3 ms after its t0. A second acknowledge behind the good one is ignored."""
    k = await begin(dut)
    a, b = [0xB7], [0x0C, 0xF1]
    k.new(await k.request(0, a), a)
    await k.answer(0, [], pstmt="R20")
    t0 = await k.request(1, b)                                      # no acknowledge at all, 150 us after the reply
    k.over(t0, 1, "R19")
    k.new(t0, b, "R19/R9")
    await k.answer(1, [], pstmt="R20")
    t0 = await k.request(0, a)
    k.over(t0, 1, "R19")
    k.new(t0, a, "R19/R9")
    # the next request comes before the reply: with the other s it closes the exchange, whose reply had not begun
    t1 = await k.request(1, b, race=True, quiet="R19/" + CANCELS)
    if t1 is None:                                                  # the node was first: its reply counts
        await k.answer(0, [], pstmt="R20")
        t1 = await k.request(1, b)
        k.over(t1, 1, "R19")
    else:
        k.over(t1, 0, "R19/section 5 (a cancelled send is not counted)")
    k.new(t1, b, "R19/R9")
    # both begin together: the wire of the partner goes low with the first pulse of the reply
    await k.answer(1, [], pstmt="R20", bump=(0, 0.6), d2=1.5)
    delay = k.p.start - t1
    k.over(await k.ack(1), 1)
    # a repeat that begins just before the reply is due. When that is, nobody can know: each reply begins at any time from 150 to
    # 600 us after t0, whatever the delays before it were. So the shortest delay seen is only a guess. If the node is first, its
    # reply counts, and another exchange gives another try, the third one 150 us after t0, before which no reply may begin. If
    # the pulse of the partner is first, the planned send is cancelled and not counted, and the reply follows the repeat
    for last in (False, False, True):
        t0 = await k.request(1, a + a)
        k.new(t0, a + a)
        t1 = await k.request(1, a, race=True, start=t0 + (150 if last else max(150, delay - 0.3)),
                             name="a repeat before the reply has begun", quiet=CANCELS)
        await k.answer(1, [], stmt="R10/R15", pstmt="R20")
        if t1 is not None or last:
            break
        k.over(await k.ack(1), 1)
        delay = min(delay, k.p.start - t0)
    t0 = await k.frame(None, pulses=with_parity([5, 5], {1: 1}), name="a damaged acknowledge", quiet="R11/R16: a bad frame gets no "
                       "answer, and the reply is sent again 2.8 ms after t0 of the last frame on the wires, not earlier")
    k.bad(t0, 1, "an acknowledge with a wrong parity pulse")
    await k.again(1, [], why="the timer runs again from t0 of the damaged acknowledge: the reply begins", pstmt="R20")
    k.over(await k.ack(1), 2, "R18/section 5 (a cancelled send is not counted)")
    await k.ack(1, name="the same acknowledge again", quiet=NO_EXCHANGE)
    await finish(k)


# ---------------------------------------------------------------- section 7: commands

async def wrong_command(k, data, what, over=0):
    """The computer sends a bad command and waits for its 85, due 500 us after the last of these bytes, or 500 us after the time
    over, at which the last exchange is over at the latest."""
    t = now()
    await k.tell(data, whole=False)
    k.command(t, max(now(), over) + 500, what)
    await k.settle()


@cocotb.test()
async def t10_commands(dut):
    """R22, R18, R21: after a clean exchange nothing happens on the wires for 3.4 ms, while wrong command bytes, 01 00 and 01 41 give
    one 85 each and the 65 bytes after 01 41 are discarded. Of the two good commands right behind them the first is in the next
    reply: the node does not take the second while the first payload waits."""
    rng = random.Random(0x4D10)
    k = await begin(dut)
    await k.exchange(0, [0x60], [], "R20")
    t0 = k.t0
    k.p.quiet = ("R18/R22: after a good acknowledge the reply is not sent again (its timer would be due 2.8 to 3.3 ms after the last "
                 "frame), and a bad command puts nothing on the wires")
    for b in (0x00, 0x02, 0x81, 0xFF):
        await wrong_command(k, [b], f"the command byte {b:02X}", t0 + 500)
    await wrong_command(k, [0x01, 0x00], "01 00")
    await wrong_command(k, [0x01, 0x41], "01 41, N above 40")
    k.pc.out += [0x01, 0x01, 0x5C, 0x01, 0x00, 0x55] + [rng.randrange(256) for _ in range(59)]        # 65 bytes to discard
    k.pc.out += [0x01, 0x03, 0x11, 0x22, 0x33] + [0x01, 0x03, 0x44, 0x55, 0x66]
    await k.sent(left=5, stmt="R22/section 7 (the 65 bytes after 01 41 are discarded)")
    await k.p.until(t0 + 3400)
    k.new(await k.request(0, [0x01]), [0x01])
    await k.answer(0, [0x11, 0x22, 0x33], pstmt="R21/R22 (01 03 11 22 33 came right after the 65 bytes to discard, and 01 03 44 55 66 "
                   "after it)")
    k.over(await k.ack(0), 1)
    await finish(k)


# ---------------------------------------------------------------- section 7: a slow computer

@cocotb.test()
async def t11_slow_computer(dut):
    """Section 7, R9, R10, R20, R15, R21: the computer stops in the middle of a command and takes nothing. The wires go on in time
    with empty replies, and 16 report bytes wait in the node; they come in order within 500 us after the computer takes again.
    The rest of the command comes in the open exchange: the repeated reply is still the empty one, and the payload is in the
    reply of the next exchange. At last the largest wrong N, 01 FF (R22)."""
    k = await begin(dut)
    await k.tell([0x01, 0x03, 0xAA], whole=False)
    waiting = []

    async def wrong(what, pulses, code):
        waiting.append((k.r.bad, await k.frame(None, pulses=pulses, name=f"a wrong frame ({what})", quiet=GETS_NONE[code]), code))

    async with k.pc.lock:
        for s, sent in ((0, [0x81, 0x01, 0x85]), (1, [0x82])):
            t0 = await k.request(s, sent)
            waiting.append((k.r.new, t0, sent))
            await k.answer(s, [], pstmt="R20 (no payload is complete)", why="the wires do not wait for the computer: the reply begins")
            if s == 0:
                waiting.append((k.r.over, await k.ack(0), 1))
                await wrong("9 pulses", pulses_of([0, 0])[:9], 3)
            else:
                await wrong("a wrong parity pulse", with_parity([0, 0], {1: 1}), 1)
                await wrong("a wrong check byte", pulses_of([0, 0xFF]), 2)
        await k.p.until(k.t0 + 500)                                 # by then its report waits in the node, too
        free = now()
    k.r.note = (f"; the computer took nothing from before this frame until {free:.1f} us, and the node keeps at least 16 report bytes "
                "and hands them over within 500 us after that (section 7)")
    for check, t0, value in waiting:                                # 5 + 2 + 2 + 3 + 2 + 2 = 16 bytes
        await check(t0, value, hi=max(t0, free) + 500)
    k.r.note = ""
    await k.tell([0xBB, 0xCC], whole=False)
    await k.request(1, [0x82], name="a repeat, after the rest of the command has come")
    await k.answer(1, [], stmt="R15", pstmt="R15/R21 (a repeated reply is identical, whatever has been loaded since)")
    k.over(await k.ack(1), 2)
    await k.settle()
    k.ready = now() + 1000                                          # the exchange is over for the computer
    await k.exchange(1, [0x5A], [0xAA, 0xBB, 0xCC], "R21/section 7 (01 03 AA and BB CC came in two pieces)")
    await wrong_command(k, [0x01, 0xFF], "01 FF, N above 40", k.t0 + 500)
    await finish(k)


# ---------------------------------------------------------------- everything together, with random contents

@cocotb.test()
async def t12_random_frames(dut):
    """Random contents, lengths and pulse times from a fixed seed (with t05 more than twenty such frames), while the computer
    sends 65 bytes to discard: good requests, some closed by an acknowledge and some by the next request, wrong frames between
    them; then a bad byte and a command come in an open exchange: 85 follows its 82, and the payload is in the next reply, and
    only there (R2 to R13, R18 to R22)."""
    rng = random.Random(0x4D12)
    k = await begin(dut)

    def some(n):
        return [rng.randrange(256) for _ in range(n)]

    def style(n):
        """Pulse times anywhere in the limits of section 2 for short frames, near the lower ends for long ones."""
        top = (10, 20) if n < 2 else (1.2, 1.2)
        hold, gap = [[rng.uniform(0.5, t) for _ in range(5 * n + 10)] for t in top]
        return {"hold": hold.__getitem__, "gap": gap.__getitem__, "pause": {rng.randrange(1, 5 * n + 10): 89} if n % 2 else None}

    async def wrong():
        what, pulses, code = rng.choice(wrong_frames(rng))
        t0 = await k.frame(None, pulses=pulses, name=f"a wrong frame ({what})", quiet=GETS_NONE[code])
        k.bad(t0, code, what)

    await wrong_command(k, [0x01, 0x41], "01 41, N above 40")
    k.pc.out += some(65)
    s, is_open, answer = rng.randrange(2), False, []
    for n, length in enumerate((17, 6, 11, 3)):
        s = 1 - s if is_open else rng.randrange(2)
        sent = some(length)
        t0 = await k.request(s, sent, **style(length))
        if is_open:
            k.over(t0, 1, "R19")
        k.new(t0, sent, "R19/R9" if is_open else "R9")
        d2, d4 = [[rng.uniform(0.5, 4) for _ in range(64)] for _ in range(2)]
        await k.answer(s, answer, d2=lambda i: d2[i % 64], d4=lambda i: d4[i % 64], pstmt="R8/R21" if answer else "R20/R21")
        answer, is_open = [], n in (0, 2)
        if n == 1:                                  # a bad byte and a whole command in the open exchange: taken after it
            answer = some(7)
            k.pc.out += [0x07, 0x01, len(answer)] + answer
            await k.p.sleep(150)
            await k.request(s, some(4), name="a repeat")
            await k.answer(s, [], stmt="R15", pstmt="R15/R20")
        if not is_open:
            t0 = await k.ack(s, **style(0))
            k.over(t0, 2 if n == 1 else 1)
        if n == 0:
            await wrong()
        if n == 1:
            await k.sent(left=2 + len(answer))                      # the node may take the 65 bytes only now, and 07 after them
            k.command(t0, max(t0 + 500, now()) + 500, "07 in an open exchange, reported after its 82")
            await k.settle()                                        # for the computer the exchange is over with its 82
            await k.sent()
            for _ in range(3):
                await wrong()
    await finish(k)
