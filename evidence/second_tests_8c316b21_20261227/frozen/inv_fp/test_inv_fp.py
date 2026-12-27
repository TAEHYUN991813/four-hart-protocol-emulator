# Tiltpair(inv_fp) 칩 시험: 노드 칩에 상대 장치와 컴퓨터를 붙여 spec.md 의 R1..R29 를 검사
"""The tests of Tiltpair on the chip. The wires, in the order in which the text names them:

    P = P0        N = P1

Every test ends with all broken statements that it saw, each with its time, what the text demands and what was seen.
Unless a test names them, the bit time of the frames runs through 149.7 and 150.3 ns and their changes through all ways of
being up to 5 ns early or late (R29), every pause is the shortest that the text allows, and tags, payloads and loads are
random numbers from the seed of the test. A wrong frame differs from a right one only in what its message tells."""
import cocotb

from node import end_node, start_node
from partner_inv_fp import *  # noqa: F403

EX1_REQUEST = ("0101010101010101010101010010011111110000000111110000000101010110101000000011001000110100010101100111100010"
               "0110101011110011011110111111000011")
EX1_ANSWER = ("01010101010101010101010100100111101000000101101000000111000110101111111010000000101111111010000000100000"
              "00100000001000000010000100000001100000001")
EX2_REQUEST = ("01010101010101010101010100100111111100001001111010000010101111000000100000010000000111000001000000011010000"
               "000101111000000010000000100000001000")
EX2_ANSWER = ("01010101010101010101010100100111010100010000000100000010100010000000100000001000000010000000100000001000000"
              "0100000001000000010000000100000001000000")
LONG0 = 0x3F, list(bytes.fromhex("F8 1F FF 03 F0 3F 03 F0"))        # request with bit 0: 152 bits, 16 stuffed, one at the end
LONG1 = 0x09, list(bytes.fromhex("07 E0 00 FC 0F C0 FC 0F"))        # request with bit 1: 151 bits, a stuffed one at the end
SHORT0 = 0x4E, list(bytes.fromhex("C2 25 A3 43 92 DC 5F 92"))       # request with bit 0 and one stuffed bit
INNER = list(bytes.fromhex("55 55 55 27 F0 3C 02 B5"))              # a payload that looks like the beginning of a request
LOAD_LONG0 = bytes.fromhex("30 3F 03 F0 3F 03 F3 F8 1F")            # answer with bit 0: 151 bits
LOAD_LONG1 = bytes.fromhex("08 F8 1F FF 03 F0 3F 03 F0")            # answer with bit 1: 149 bits, a stuffed one at the end
LOAD_NONE0 = bytes.fromhex("75 A8 28 63 37 CB E9 8E 34")            # answer with bit 0: no stuffed bit at all


TESTS = []                                                          # the plain functions, for selftalk_inv_fp.py


def on_the_chip(f):
    TESTS.append(f)
    return cocotb.test()(f)


async def watch_from_reset(dut, seen):
    """What the chip drives on P and N before its first test pulse; its program starts 50 us before start_node ends."""
    while hasattr(dut, "uio_oe"):
        await dut.uio_oe.value_change
        await ReadOnly()
        seen += [(now(), pin) for pin in (P, N) if str(dut.uio_oe.value[pin]) == "1"]


async def begin(dut, seed):
    seen = []
    watch = cocotb.start_soon(watch_from_reset(dut, seen))
    bench, pc = await start_node(dut)
    watch.cancel()
    s = Scene(bench, pc, now() - 50 * US, bench.xfer, seed, dut._log, wake=drivers(dut))
    seen = [e for e in seen if e[0] > now() - 51 * US]
    if seen:
        s.note("R1", "after power-on, before any request", "that the node drives the wires only for answers",
               f"it drives {'PN'[seen[0][1]]} at {us(seen[0][0])}")
    async with pc.lock:                                             # how long a byte takes on the link of the computer
        t = now()
        await bench.xfer([0x03, 0, 0, 0, 0])
        s.pace = (now() - t) // 5
    return s


async def finish(s):
    """All broken statements; a program that was late is told as well."""
    try:
        await end_node(s.side, s.pc)
    except AssertionError as e:
        s.notes.append(f"[the bench] {e}")
    await s.finish()


def with_check(s, check):
    """A random payload with this payload check."""
    p = s.bytes(7)
    return p + [(check - sum(p)) % 255]


def request(s, seq, tag=None, payload=None, kind=None):
    """The 13 bytes of a good request with random contents."""
    return body(REQUEST + seq if kind is None else kind, s.rng.randrange(256) if tag is None else tag, payload or s.bytes())


def changed(data, byte, bit):
    """The same bytes with one bit changed; bit 0 is the first one sent."""
    return data[:byte] + [data[byte] ^ 0x80 >> bit] + data[byte + 1:]


@on_the_chip
async def the_two_examples(dut):
    """Both examples, byte by byte (R1 to R15). Then two lows of 5 us end the pause (R27), a load has come, and a restart
    follows (R25) with another short low 3 us after it: the next request has the bit of the last one and is new, and gets
    the load (R26)."""
    s = await begin(dut, 1)
    s.give(bytes.fromhex("5A FF 00 FF 00 00 00 00 80"))
    await s.fed()
    for tag, payload, sent, answer, what in (
            (0x3C, "01 23 45 67 89 AB CD EF", EX1_REQUEST, EX1_ANSWER, "the request of example 1"),
            (0x3D, "10 20 30 40 50 0F 00 00", EX2_REQUEST, EX2_ANSWER, "the request of example 2")):
        payload = list(bytes.fromhex(payload))
        assert frame(body(REQUEST + 1 - s.seq, tag, payload))[0] == sent
        await s.new(tag, payload, what=what, bit=BIT, shake="none")
        if s.said and s.said != answer:
            s.note("R3 to R10", what, f"the answer\n   {answer}", f"\n   {s.said}")
    s.give(LOAD_LONG1)
    await s.copy(what="the second copy of example 2", bit=BIT, shake="none")
    cocotb.start_soon(s.look_at(s.free + 20 * US))                  # the computer looks for bytes just before the restart ends
    await s.partner.until(s.free - 13_600 * NS)
    await s.short(5 * US, (0, 5000), (0, 5000), 500 * NS)
    await s.short(5 * US, (5000, 0), (5000, 0), 3 * US)
    await s.restart(falls=(5000, 0), rises=(0, 5000), dip=3 * US)
    await s.new(*LONG1, seq=1, what="the first request after a restart,", bit=150_300, shake="late")
    await finish(s)


@on_the_chip
async def loads_repeats_and_wrong_start_words(dut):
    """The first request after power-on has bit 1 and is new (section 6, Question 5); the last byte of a load comes just after
    its end and is too late for it and for its repeat (R12, R15). Three repeats of a full answer, one with other contents,
    while the next loads come (R14), then the loads in their order (R11). Between all of them frames with a wrong or an
    unfinished start word (R24): each of them leaves the bit, the answer and the loads as they are (R23)."""
    s = await begin(dut, 2)
    a, b, c = LOAD_LONG0, bytes([0xC3]) + bytes(with_check(s, 0x7F)), bytes([0x00]) + bytes(with_check(s, 0x00))
    s.give(a[:8])
    await s.new(seq=1, what="the first request after power-on (the ninth byte of a load comes 0.1 us after its end),", late=a[8])
    await s.wrong(RUN * 4 + "L" * 134, None, "R24, section 8 (Question 9)",
                  "a run of 96 bits that goes over into 20 us of both wires low, without a start word")
    await s.copy(0x5C, s.bytes(), what="a repeat with other contents")
    await s.fed()
    await s.new(*LONG0, bit=150_300, shake="late")                  # load a
    await s.wrong(put(frame(request(s, 1))[0], 31, "H"), None, "R24", "a frame with both wires high in the last bit of its start word")
    s.give(b + c)                                                   # they are on their way during the next request and answer
    await s.copy(bit=149_700, shake="early")
    await s.wrong(frame(request(s, 1), START ^ 0x01)[0] + "Z" * 10 + frame(request(s, 1))[0], None, "R24, section 8 (Question 2)",
                  "a frame with the start word 26 and, after a rest of 1.5 us, a right frame")
    await s.copy(0xA9, s.bytes(), what="a repeat with other contents")
    await s.wrong(frame(request(s, 1))[0][:28], None, "R24", "a frame that stops after four bits of its start word")
    await s.copy(what="the third repeat")
    await s.wrong(frame(request(s, 1), START ^ 0x08)[0][:75] + "0" * 40 + "L" * 134, None, "R24, section 8 (Questions 2 and 9)",
                  "a frame with the start word 2F that goes over into 40 zeros and then into 20 us of both wires low")
    await s.new(*LONG1, bit=149_700, shake="early")                 # load b
    await s.fed()
    await s.new(*SHORT0)                                            # load c
    await finish(s)


@on_the_chip
async def parts_of_a_load_and_wrong_payload_checks(dut):
    """1, 4 and 8 bytes of a load do not count (R12); they wait for their other bytes through a restart of 10 us (R25) and
    through wrong payload checks (R18, R23), and the last byte just after the end of a request is too late for it (R15)."""
    s = await begin(dut, 3)
    load = bytes([s.rng.randrange(256)]) + bytes(with_check(s, 0x80))
    s.give(load[:1])
    await s.new(0x77, with_check(s, 0x00), what="a request after only 1 byte of a load,")
    await s.wrong(frame(changed(request(s, 0), 12, 7))[0], 0xE3, "R18", "a frame with the last bit of its payload check changed")
    s.give(load[1:4])
    await s.restart(10 * US, falls=(0, 5000), rises=(5000, 10_000))    # both low for 10 us, the least that a restart has
    await s.new(what="the first request after a restart and after 4 bytes of a load,")
    s.give(load[4:8])
    wrong = request(s, 1, payload=[0x11, 0x22, 0x33, 0x44, 0x55, 0, 0, 0])
    await s.wrong(frame(wrong[:12] + [0xFF])[0], 0xE3, "R18", "a frame with the payload check FF in place of 00 (sum 255)")
    await s.copy()
    await s.new(payload=with_check(s, 0x7F), what="a request after only 8 bytes of a load (the ninth comes 0.1 us after its end),", late=load[8])
    wrong = request(s, 0, payload=[0xFF, 0, 0xFE, 1, 0, 0, 0, 0])
    await s.wrong(frame(wrong[:12] + [0xFF])[0], 0xE3, "R18", "a frame with the payload check FF in place of 00 (sum 510)")
    await s.fed()
    await s.new(payload=[0xFF] * 8)
    await finish(s)


@on_the_chip
async def wrong_header_checks_and_kinds(dut):
    """Each of the five leading zeros of the header check changed (R16; its other bits: several_faults_in_one_frame), and two
    kinds that are no request, with right checks (R17). A wrong frame comes first after power-on; the good requests between
    them show that nothing was taken over (R23). The last byte of the second load comes at the end of a request, before its
    last bit: a full and an empty answer are right, and the report has to say the same."""
    s = await begin(dut, 4)
    s.give(s.bytes(9))
    zeros = "a frame with leading zero {} of its header check changed"
    await s.wrong(frame(changed(request(s, 0), 2, 0))[0], 0xE2, "R16", zeros.format(1))
    await s.new()
    s.give(s.bytes(8))
    await s.wrong(frame(changed(request(s, 1), 2, 1))[0], 0xE2, "R16", zeros.format(2), look=True)
    await s.wrong(frame(changed(request(s, 0), 2, 2))[0], 0xE2, "R16", zeros.format(3))
    await s.wrong(frame(changed(request(s, 1), 2, 3))[0], 0xE2, "R16", zeros.format(4))
    await s.wrong(frame(changed(request(s, 1), 2, 4))[0], 0xE2, "R16", zeros.format(5), look=True)
    await s.copy()
    await s.wrong(frame(request(s, 1, kind=0xF3))[0], 0xE2, "R17", "a frame of kind F3 with right checks", look=True)
    await s.wrong(frame(request(s, 1, kind=0xA1))[0], 0xE2, "R17", "a frame of kind A1 (an answer) with right checks")
    cocotb.start_soon(s.give_at(s.free + 16 * US, s.rng.randrange(256)))
    await s.new(payload=INNER, what="a request during which the last byte of a load is given,")
    await finish(s)


def lone_zero(s, seq):
    """A random good request with a zero between two ones in its payload, and the place of this zero."""
    while True:
        bits = frame(request(s, seq))[0]
        k = bits.find("101", 75, 125)
        if k > 0:
            return bits, k + 1


@on_the_chip
async def eight_equal_bits_and_missing_ends(dut):
    """Stuffed bits with the wrong level: in the kind and as the last bit of the frame (R19; in the payload:
    several_faults_in_one_frame); a level that stays for 80 us; a missing end with P low, where the next frame follows
    without a rest and belongs to the wrong one, and with N low for one bit time (R21). Then good requests (R23)."""
    s = await begin(dut, 5)
    s.give([0x00] * 9 + s.bytes(9))                                 # nine zeros are a load, too
    bits, stuffed = frame(request(s, 0))
    await s.wrong(flip(bits, stuffed[0]), 0xE1, "R19", "a frame with eight ones in a row from the start word into the kind", look=True)
    await s.new()
    bits, stuffed = frame(request(s, 0, payload=with_check(s, 0x7F)))
    assert stuffed[-1] == len(bits) - 1
    await s.wrong(flip(bits, stuffed[-1]), 0xE1, "R19", "a frame whose last bit, a stuffed one, is the eighth 1 in a row")
    await s.wrong(frame(request(s, 1))[0][:90] + "0" * 533, 0xE1, "R19", "a frame that stays at zero for 80 us from bit 90 on")
    await s.partner.until(s.free - 8_010 * NS)
    await s.short(rest=3 * US)                                      # R27: the next request starts 3 us after it
    await s.new()
    bits = frame(request(s, 0, payload=with_check(s, 0x7F)))[0]
    await s.wrong(bits + frame(request(s, 0))[0], 0xE1, "R21, section 8 (Question 3)",
                  "a frame that ends with a stuffed zero and, without any rest, a second right frame")
    bits = frame(request(s, 0, payload=with_check(s, 0x36)))[0]
    await s.wrong(bits + "1", 0xE1, "R21", "a frame that ends with a zero and has a one after it")
    await s.new(*LONG0, bit=149_700, shake="early")
    await finish(s)


@on_the_chip
async def equal_wires_and_frames_that_stop(dut):
    """Both wires high in the first bit after the start word, both low in one zero of the payload (P alone looks right in
    both), frames that stop right after the start word and before their last stuffed bit (R20), one that goes over into both
    wires low for 20 us, which is no restart (Question 9), and one that goes on after a rest of 1.5 us with a right request,
    which belongs to it (Question 3). Then good requests and a repeat (R23), the last one after a pause of 0.8 ms."""
    s = await begin(dut, 6)
    s.give([0xFF] * 9 + s.bytes(9))
    bits = frame(request(s, 0))[0]
    await s.wrong(put(bits, 32, "H"), 0xE1, "R20", "a frame with both wires high in the first bit after its start word", look=True)
    await s.new()
    bits, k = lone_zero(s, 1)
    await s.wrong(put(bits, k, "L"), 0xE1, "R20", f"a frame with both wires low in bit {k}, a zero of its payload")
    await s.wrong(frame(request(s, 1))[0][:32], 0xE1, "R20", "a frame that stops right after its start word", dip=3 * US)
    bits, stuffed = frame(request(s, 1, payload=with_check(s, 0x80)))
    assert stuffed[-1] == len(bits) - 1
    await s.wrong(bits[:-1], 0xE1, "R20, R6", "a frame without the stuffed bit after the seven zeros that end its payload check")
    await s.wrong(frame(request(s, 1))[0][:80] + "L" * 134, 0xE1, "R20, section 8 (Question 9)",
                  "a frame that goes over into 20 us of both wires low at bit 80")
    await s.partner.until(s.free - 8_010 * NS)
    await s.short(falls=(5000, 0), rises=(5000, 0), rest=3 * US)    # R27: the next request starts 3 us after it
    await s.copy()
    await s.wrong(frame(request(s, 1))[0][:70] + "Z" * 10 + frame(request(s, 1))[0], 0xE1, "R20, section 8 (Question 3)",
                  "a frame that stops after 70 bits and, after a rest of 1.5 us, a right frame", look=True)
    s.free += 300 * US                                              # section 6.1: a new request has no latest time
    await s.new(what="a new request 0.8 ms after the last frame,")
    await finish(s)


@on_the_chip
async def several_faults_in_one_frame(dut):
    """The topmost fault of the list is reported, once, not the first one in time (R22): a wrong header check and later eight
    equal bits, a wrong kind in a frame that stops early, both checks wrong, a wrong payload check and no end."""
    s = await begin(dut, 7)
    s.give(s.bytes(9))
    bits, stuffed = frame(changed(request(s, 0, payload=[0x35, 0xCA, 0x9A, 0x00, 0x00, 0x3C, 0x5A, 0x66]), 3, 3))
    await s.wrong(flip(bits, next(k for k in stuffed if k > 80)), 0xE1, "R22, R19",
                  "a frame with a wrong header check and eight equal bits in its payload", look=True)
    await s.new(0x00, [0x00] * 8)
    wrong = changed(changed(request(s, 1), 3, 1), 12, 2)
    await s.wrong(frame(wrong)[0], 0xE2, "R22, R16", "a frame with a wrong header check and a wrong payload check", look=True)
    await s.short(falls=(0, 5000), rises=(0, 5000))
    await s.wrong(frame(request(s, 1, kind=0xF9))[0][:110], 0xE1, "R22, R20", "a frame of kind F9 that stops after 110 bits", look=True)
    bits = frame(changed(request(s, 1, payload=with_check(s, 0x35)), 12, 3))[0]
    await s.wrong(bits + "10"[int(bits[-1])], 0xE1, "R22, R21", "a frame with a wrong payload check and one bit too many")
    await s.new(*s.asked, what="a new request with the tag and payload of the last one,")
    await finish(s)


@on_the_chip
async def a_slow_computer_a_long_restart_and_short_lows(dut):
    """Lows of 5 us and less after power-on, the last one 3 us before the first frame (R27). The computer takes nothing
    during a restart of 45 us, a new request and a wrong frame: the answer comes in time (R2), and no byte of the reports is
    lost (R28). The load came before the restart (R26). In the end a low of 5 us lies between a request and its answer: it
    has no effect either (R27, Question 7)."""
    s = await begin(dut, 8)
    s.give(LOAD_NONE0)
    await s.partner.until(s.free - 80 * US)
    await s.sleep()
    await s.partner.until(s.free - 15 * US)
    await s.short(100 * NS, (0, 5000), (5000, 0), US)
    await s.short(5 * US, (5000, 0), (0, 5000), US)
    await s.short(4900 * NS, (0, 5000), (0, 5000), 3 * US)
    await s.restart(45 * US)
    await s.partner.until(s.free - 400 * US)
    await s.wake()
    await s.sleep()
    await s.new(what="a request while the computer takes no byte,")
    await s.partner.until(s.free - 100 * US)
    await s.wake()
    s.give(s.bytes(9))
    await s.sleep()
    await s.wrong(frame(changed(request(s, 1), 7, 4))[0], 0xE3, "R18", "a frame with one bit of its payload changed")
    await s.partner.until(s.free - 400 * US)
    await s.wake()
    await s.fed()
    await s.new(dip=3 * US)
    await finish(s)
