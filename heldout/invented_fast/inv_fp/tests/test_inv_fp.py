# Tiltpair(inv_fp) 노드 칩 시험: 본문 예제 두 개와 R1~R29 를 요청 쪽 모형으로 판정하는 cocotb 시험 아홉 개
"""The tests of the node of Tiltpair on the chip.

Pins: the text does not name them. In these tests   wire P is on pin P0   and   wire N is on pin P1.

  examples                       examples 1 and 2 bit by bit, the copy 600 us after the lost answer            R1 to R14
  copies_loads_restart           four copies, short lows, loads in order, a part, a late one, long rests  R10 to R15, R25 to R27
  slow_computer_and_restarts     a computer that takes nothing for 320 us, restarts of 10 us and 100 us  R2, R12, R25, R26, R28
  wrong_header_check             each of the five zeros and a bit of the check, several faults            R16, R22, R23, R5 to R9
  wrong_kind                     each single wrong bit but the lowest one, the kinds of the two answers   R17, R23, R9
  wrong_payload_check            0xFF in place of 0x00, a wrong bit, a missing end, too; sums 255 and 510 R18, R22, R23, R9
  eight_equal_bits_missing_end   ones, zeros and at the very end; P or N low after the last bit           R19, R21, R23, R6
  equal_wires                    a frame that stops, both wires high or low for one bit, a rest too short R20, R23, section 8
  wrong_start_word               none, seven bits of one, wrong ones, and transmissions that do not end   R24, R23, R12

R1 to R10, R13 and R28 are checked at every event, R1 from the reset to the end of each test. Parts of loads in the node and
bytes in its queue wait through repeats, short lows, restarts, wrong frames and wrong start words (R12, R23, R26). Every request
and load that is not written out here has random contents from the fixed seed of its test: more than 20 good frames and as many
wrong ones.

Each event begins as early as the text allows it: 500 us after the event before it, a request also 500 us after the last byte of
its load, and everything later by the time that the slow computer has taken. Only three come later on purpose: the copy after
600 us, and two new requests 1.5 and 2.85 ms after the event before them. The bit times are 149.7 to 150.3 ns (R29), and the
changes of the partner are up to 5 ns off.

The 40 ms of simulated time for all tests together are meant for the node model in node_inv_fp.py at the pace of the examples.
The run that judges the chip has no such limit. On that model the tests take 46.5 ms, 7 ms of them for what the review asked for.

Not tested:
  section 9   a load whose last byte comes between 500 us before the start and the end of a request must not get lost
  section 8   a rest of more than 1.5 us and less than 2 us inside a broken frame
  section 8   both wires low for 10 us or more, without rest before, are a part of the wrong frame and no restart
  R20         both wires low in the place of a stuffed zero
  R16         single wrong bits of the header check other than the five zeros, 0x0100 and 0x0001
  R18         single wrong bits of the payload check other than 0x10 and 0x20
  R24         a start word in which only the bit 0x20, 0x08, 0x04 or 0x02 is wrong
  R28         the 300 us exactly: up to 370 us pass at the computer, because a byte needs some 60 us on its way there
  R28         a slow computer with a report of one byte or with the report of a full answer
  R25         a restart as the first event after power-on or right after a wrong frame
  section 6   what the partner takes as an acknowledgement (a rule for the partner)
  section 4   that the node may miss the first eight bits of the run (a permission)"""
import cocotb
from cocotb.triggers import Timer
from node import end_node, start_node
from wires import driven

from partner_inv_fp import RUN, US, Frame, Partner, Record, Source, early, late, now, put

EXAMPLE_1 = dict(
    load="5A FF 00 FF 00 00 00 00 80",
    request="01010101010101010101010100100111111100000001111100000001010101101010000000110010001101000101011001111000100110101011"
            "110011011110111111000011",
    answer="010101010101010101010101001001111010000001011010000001110001101011111110100000001011111110100000001000000010000000"
           "1000000010000100000001100000001",
    report="61 3C 01 23 45 67 89 AB CD EF")
EXAMPLE_2 = dict(
    request="01010101010101010101010100100111111100001001111010000010101111000000100000010000000111000001000000011010000000101111"
            "000000010000000100000001000",
    answer="010101010101010101010101001001110101000100000001000000101000100000001000000010000000100000001000000010000000100000"
           "001000000010000000100000001000000",
    report="60 3D 10 20 30 40 50 0F 00 00")

LONGEST = Frame(0xF0, 0x13, bytes.fromhex("F03F0007E07E07E0"))          # 16 stuffed bits: 152 bits
SHORTEST = Frame(0xF1, 0x03, bytes.fromhex("249BDCD7C7124520"))         # 137 bits: each request has a stuffed bit in its kind
LONGEST_ANSWER = bytes.fromhex("30 180FC0FC0FC0FC0F")                   # 151 bits with sequence bit 0
SHORTEST_ANSWER = bytes.fromhex("02 2A97DCD7C7124520")                  # 136 bits with sequence bit 1, none of them stuffed


async def begin(dut, seed):
    """Starts the chip; what it drives on the wires is watched from the reset on."""
    record = []

    async def watch():
        await Timer(60, "ns")                       # the reset is on: what the test before this one has left is gone
        record.append(Record(lambda pin: getattr(dut, f"p{pin}"), lambda pin: driven(dut.uio_oe, dut.uio_out, pin),
                             wake=(dut.uio_oe, dut.uio_out)))

    cocotb.start_soon(watch())
    bench, pc = await start_node(dut)
    power_on = now() - 50 * US                      # start_node gives the program 50 us to set up
    return bench, pc, Partner(bench, pc, xfer=bench.xfer, on=power_on, record=record[0]), Source(seed)


async def end(bench, pc, partner):
    await partner.finish()
    await end_node(bench, pc)


def stuffed_ones(frame):
    """The places of the stuffed bits in the payload that follow seven zeros."""
    return [k for k in frame.stuffed if frame.place[5] <= k < frame.place[13] and frame.bits[k] == "1"]


def ends_stuffed(frame):
    """Seven equal bits end the payload check, so that a stuffed bit is the last one."""
    return len(frame.bits) - 1 in frame.stuffed


def ends_in_zeros(frame):
    """The same with seven zeros."""
    return ends_stuffed(frame) and frame.bits[-1] == "1"


@cocotb.test()
async def examples(dut):
    bench, pc, p, _ = await begin(dut, 1)
    first = Frame(0xF0, 0x3C, bytes.fromhex("01 23 45 67 89 AB CD EF"))
    second = Frame(0xF1, 0x3D, bytes.fromhex("10 20 30 40 50 0F 00 00"))
    assert (first.bits, second.bits) == (EXAMPLE_1["request"], EXAMPLE_2["request"]), "script: not the requests of the text"
    load = p.give(bytes.fromhex(EXAMPLE_1["load"]))
    await p.new(first, load)
    assert p.before == EXAMPLE_1["answer"], f"example 1: the answer is {p.before}"
    await p.new(second)
    assert p.before == EXAMPLE_2["answer"], f"example 2: the answer is {p.before}"
    await p.repeat(second, more=100)                # as late as the partner may send a copy
    await p.finish()
    assert bytes(pc.got) == bytes.fromhex(EXAMPLE_1["report"] + EXAMPLE_2["report"]), f"the reports are {bytes(pc.got).hex(' ')}"
    await end(bench, pc, p)


@cocotb.test()
async def copies_loads_restart(dut):
    bench, pc, p, source = await begin(dut, 2)
    first, second, third = p.give(source.load()), p.give(source.load()), source.load()
    part = p.give(third[:8])                        # waits behind the second load until that is used
    request = source.request(0)
    await p.new(request, first, **source.way())     # the older load; the other one comes to the node after this copy
    for low in (5, 1, 0.2):                         # three repeats, before each one a low that is no restart
        await p.low(low)
        await p.repeat(request, **source.way())
    await p.restart(20)                             # no copy was acknowledged: the partner gives up
    await p.new(source.request(0), second, **source.way())
    # a new request has no latest time, so a part of a load waits for 1.5 ms here, and the whole load for 2.85 ms at the end
    await p.new(source.request(1), last=third[8], more=1000, **source.way())    # the ninth byte comes right after the request
    await p.repeat(source.request(1), **source.way())                   # a repeat, whatever else it holds
    await p.new(source.request(0), part, more=2350, **source.way())
    await end(bench, pc, p)


@cocotb.test()
async def slow_computer_and_restarts(dut):
    bench, pc, p, source = await begin(dut, 3)
    await p.new(source.request(1), hold=320, **source.way())        # the first request is new, whatever its bit is
    data = source.load()
    p.give(data[:4])                                # a part of a load survives the first restart, the whole load the second
    await p.restart(10)
    load = p.give(data[4:])
    await p.restart(100)                            # long enough to see a report that comes before the end
    await p.new(source.request(1), load, **source.way())
    await end(bench, pc, p)


@cocotb.test()
async def wrong_header_check(dut):
    bench, pc, p, source = await begin(dut, 4)

    def damaged(good, mask, more=0):
        """The same request with some bits of the header check inverted and `more` on top of its payload check."""
        return Frame(good.kind, good.tag, good.payload, header=good.header ^ mask, total=good.total ^ more).bits

    load = p.give(LONGEST_ANSWER)
    p.give(SHORTEST_ANSWER[:4])                     # a part of a load, at first behind the other load
    await p.wrong(damaged(source.request(0), 0x8000), 0xE2, "R16", "leading zero 1 of the header check is a one", **source.way())
    await p.new(LONGEST, load, bit=150_300, shift=late)
    for zero in (2, 3, 4, 5):
        await p.wrong(damaged(source.request(1), 0x8000 >> zero - 1), 0xE2, "R16",
                      f"leading zero {zero} of the header check is a one", **source.way())
    await p.repeat(LONGEST, **source.way())         # these new requests have not touched the last answer
    load = p.give(SHORTEST_ANSWER[4:])
    await p.wrong(damaged(LONGEST, 0x0001), 0xE2, "R16", "a copy with a wrong last bit of the header check", **source.way())
    await p.wrong(damaged(source.request(1), 0x0100, 0x04), 0xE2, "R22", "wrong header check and wrong payload check",
                  **source.way())
    await p.wrong(damaged(source.request(1), 0x0010) + "L", 0xE1, "R22",
                  "wrong header check, and both wires low for one bit time after the last bit", **source.way())
    await p.new(SHORTEST, load, bit=149_700, shift=early)
    await end(bench, pc, p)


@cocotb.test()
async def wrong_kind(dut):
    bench, pc, p, source = await begin(dut, 5)
    load = p.give(b"\xFF" * 9)                      # the largest sum: 2040
    good = Frame(0xF0, 0x00, bytes(8))
    for kind in (0xF2, 0xF4, 0xF8, 0xE0, 0xD0, 0xB0, 0x70, 0xA1, 0x50):     # one wrong bit each, and the kinds of the answers
        frame = source.request(0)
        await p.wrong(Frame(kind, frame.tag, frame.payload).bits, 0xE2, "R17", f"kind 0x{kind:02X}, all else is right",
                      **source.way())
        if kind == 0xF8:
            await p.new(good, load, **source.way())
    await p.repeat(good, **source.way())
    await end(bench, pc, p)


@cocotb.test()
async def wrong_payload_check(dut):
    bench, pc, p, source = await begin(dut, 6)
    load, later = p.give(source.load(total=510)), source.load(total=255)
    p.give(later[:1])
    good = source.request(0, total=255)
    await p.wrong(Frame(good.kind, good.tag, good.payload, total=0xFF).bits, 0xE3, "R18",
                  "the payload check is 0xFF in place of 0x00", **source.way())
    await p.new(good, load, **source.way())
    await p.wrong(Frame(good.kind, good.tag, good.payload, total=0x10).bits, 0xE3, "R18",
                  "a copy with one wrong bit in the payload check", **source.way())
    load = p.give(later[1:])
    frame = source.request(1)
    await p.wrong(Frame(frame.kind, frame.tag, frame.payload, total=frame.total ^ 0x20).bits, 0xE3, "R18",
                  "a new request with one wrong bit in the payload check", **source.way())
    await p.repeat(good, **source.way())
    frame = source.request(1)
    await p.wrong(Frame(frame.kind, frame.tag, frame.payload, total=frame.total ^ 0x08).bits + "0", 0xE1, "R22",
                  "wrong payload check, and P is low for one bit time after the last bit", **source.way())
    await p.new(source.request(1, total=510), load, **source.way())
    await end(bench, pc, p)


@cocotb.test()
async def eight_equal_bits_missing_end(dut):
    bench, pc, p, source = await begin(dut, 7)
    load = p.give(source.load(like=lambda answer: ends_stuffed(answer) and answer.bits[-1] == "0"))
    later = p.give(source.load())                   # waits until the first load is used
    frame = source.request(0, like=stuffed_ones)
    await p.wrong(put(frame.bits, stuffed_ones(frame)[0], "0"), 0xE1, "R19", "eight zeros in the payload", **source.way())
    good = source.request(0, like=ends_stuffed)     # right after the zeros: a start word begins with zeros, too
    await p.new(good, load, **source.way())
    frame = source.request(1)
    await p.wrong(put(frame.bits, frame.stuffed[0], "1"), 0xE1, "R19", "eight ones, up to the middle of the kind", **source.way())
    await p.wrong(good.bits + "0", 0xE1, "R21", "a copy, but P is low for one bit time after the last bit", **source.way())
    await p.repeat(good, **source.way())
    await p.wrong(source.request(1).bits + "1", 0xE1, "R21", "N is low for one bit time after the last bit", **source.way())
    await p.wrong(source.request(1).bits * 5, 0xE1, "R21", "four more requests follow without a pause", **source.way())
    frame = source.request(1, like=ends_in_zeros)
    await p.wrong(frame.bits[:-1] + "0", 0xE1, "R19", "eight zeros at the end of the frame", **source.way())
    await p.new(source.request(1), later, **source.way())
    await end(bench, pc, p)


@cocotb.test()
async def equal_wires(dut):
    bench, pc, p, source = await begin(dut, 8)
    load, later = p.give(source.load()), source.load()
    await p.wrong(source.request(0).bits[:32], 0xE1, "R20", "the frame stops right after the start word", **source.way())
    frame = source.request(0, like=ends_in_zeros)
    await p.wrong(frame.bits[:-1], 0xE1, "R20", "the stuffed bit after the payload check is missing", **source.way())
    good = source.request(0)
    await p.new(good, load, **source.way())
    p.give(later[:8])
    frame = source.request(1, like=lambda frame: "1" in frame.bits[frame.place[2]:frame.place[3]])
    await p.wrong(put(frame.bits, frame.bits.index("1", frame.place[2]), "L"), 0xE1, "R20",
                  "both wires low for one bit, a one of the tag", **source.way())
    frame = source.request(1, like=stuffed_ones)
    await p.wrong(put(frame.bits, stuffed_ones(frame)[0], "H"), 0xE1, "R20",
                  "both wires high for one bit, a stuffed one in the payload", **source.way())
    await p.repeat(good, **source.way())
    load = p.give(later[8:])
    frame = source.request(1)                       # the wires have to be high for 2 us before the node looks for a new frame
    await p.wrong(frame.bits[:frame.place[8]] + "-" * 10 + frame.bits, 0xE1, "R20",
                  "the frame stops in its payload, and after 1.5 us a whole request follows", **source.way())
    await p.new(source.request(1), load, **source.way())
    await end(bench, pc, p)


@cocotb.test()
async def wrong_start_word(dut):
    bench, pc, p, source = await begin(dut, 9)
    load, later, third = p.give(source.load()), source.load(), source.load()
    p.give(later[:5])
    await p.silent(RUN, "R24", "a run and no start word", **source.way())
    good = source.request(0)
    await p.new(good, load, **source.way())
    await p.silent(source.request(1).bits[:31], "R24", "seven bits of the start word and no more", **source.way())
    await p.low(5)
    await p.repeat(good, **source.way())
    load = p.give(later[5:])
    p.give(third[:2])
    frame = Frame(0xF1, 0x55, b"\x55\x55\x55\x27" + source.payload()[:4], start=0x37)
    await p.silent(frame.bits, "R24", "start word 0x37; a run and 0x27 are in the payload", **source.way())
    await p.silent(put(source.request(1).bits, 26, "H"), "R24", "both wires high in bit 2 of the start word", **source.way())
    await p.silent(put(source.request(1).bits, 29, "L")[:70], "R24",
                   "both wires low in bit 5 of the start word, and the frame stops in its payload", **source.way())
    await p.new(source.request(1), load, **source.way())
    await p.silent("01" * 350, "R24", "a run of 105 us", **source.way())
    await p.new(source.request(0), during=third[2:7], **source.way())       # a part of a load, and more of it comes meanwhile
    rest = source.request(1, like=lambda frame: "0100111" not in frame.bits[32:] + frame.bits[32:40]).bits[32:]
    await p.silent(RUN + "1100111" + rest * 6, "R24",
                   "the first two equal bits are ones, 100111 follows as in the start word, then 100 us of bits", **source.way())
    load = p.give(third[7:])
    await p.new(source.request(1), load, **source.way())
    await end(bench, pc, p)
