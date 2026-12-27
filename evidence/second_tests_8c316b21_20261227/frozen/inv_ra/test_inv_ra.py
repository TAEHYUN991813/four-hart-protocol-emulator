# 지어낸 버스 inv_ra 의 칩 시험: 노드 펌웨어가 규격의 문장대로 답하는지 상대 모형으로 검사
"""Pins, in the order in which the text names the wires:
  P0 REQ, P1 ACK, P2 D0, P3 D1, P4 D2, P5 D3

Every test makes its own reset. The partner model compares each symbol, time and report with the text and names the broken
statement; the tests only choose the frames. Without further words a frame starts at the first moment that the text allows
(200 us after the end mark) and runs at the shortest distances. All contents come from fixed seeds; more than twenty
frames have random contents (payloads, S of the wrong frames, the 256 symbols too many)."""
import cocotb

import partner_inv_ra
from node import end_node, start_node
from partner_inv_ra import ACKF, DATA, IDLE, NAK, POLL, Partner, frame

assert (partner_inv_ra.REQ, partner_inv_ra.ACK, partner_inv_ra.D) == (0, 1, (2, 3, 4, 5))


async def begin(dut, seed):
    bench, pc = await start_node(dut)
    return bench, pc, Partner(bench, pc, seed)


async def over(bench, pc, p):
    await p.finish()
    await end_node(bench, pc)


def table(digits):
    """The symbols of a table of section 10, top to bottom, as hexadecimal digits."""
    return [int(c, 16) for c in digits]


def payload(rng, n, rest):
    """n random bytes whose sum modulo 255 is `rest`."""
    data = [rng.randrange(256) for _ in range(n - 1)]
    return bytes(data + [(rest - sum(data)) % 255])


@cocotb.test()
async def example_1(dut):
    """Example 1 symbol by symbol: R1, R2, R3, R11, R12. Then a DATA frame with N=0: 42 02 (R7), and the NAK has E=0 (R8):
    the delivery of the node's payload does not touch X."""
    bench, pc, p = await begin(dut, 1)
    p.send(0x53, 0x03, 0x11, 0x22, 0xF0)
    await p.push(table("200092200"), "POLL S=0")
    await p.fetch("DATA S=0 E=0 N=3", table=table("103046911220F42"))
    await p.push(table("3000F5D00"), "ACK S=0")                  # 4B
    await p.push(frame(DATA, 0), "DATA with N=0")
    await p.fetch("NAK S=0 E=0")
    await over(bench, pc, p)


def wrong_frames(rng):
    """Section 6 in WAIT, tests 1 to 4 and 6: too few and too many symbols, a wrong CRC, unknown TYPES, H0 bits 5, 6, 7, a
    wrong N, every TYPE that is not allowed. S, payloads and the order are random. A right POLL stands in their middle."""
    def some(n):
        return bytes(rng.randrange(256) for _ in range(n))
    out = [(frame(t, rng.randrange(2), some(rng.randrange(3))), f"unknown TYPE {t}") for t in (0, 6, 10, 15)]
    out += [(frame(POLL, rng.randrange(2), bits=1 << b), f"POLL with H0 bit {b}") for b in (5, 6, 7)]
    out += [(frame(t, 1), f"TYPE {t} in WAIT") for t in (ACKF, IDLE, NAK)]
    out += [(frame(POLL, 1)[:n], f"POLL cut after {n} symbols") for n in (1, 8)] + [(frame(POLL, 1) + [0], "POLL, 10 symbols")]
    out += [(frame(POLL, 1, some(1)), "POLL with N=1"), (frame(POLL, 1, crc=1), "POLL, CRC bit 0")]
    rng.shuffle(out)
    return out[:7] + [(frame(POLL, 0), "POLL S=0")] + out[7:]


@cocotb.test()
async def example_2(dut):
    """Example 2 symbol by symbol: R5, R17, R6. The 10 ms between its two DATA frames are filled with wrong frames that are
    no DATA (R7, R8): they must not change X. Every third has one pause of 40 us at a random symbol, all other pauses are
    2 us; their NAKs are fetched whole with such a pause, or in part, or with one REQ change too many (R4). A right POLL
    among them gets an IDLE with E=1 (R10). Frame 2 is fetched at the last moment, with the longest pauses."""
    bench, pc, p = await begin(dut, 2)
    p.send(0x46, 0x01)
    await p.push(table("10209935AA500"), "DATA S=0")             # 52 02 A5 5A
    await p.fetch("ACK S=0 E=1", table=table("32005AA10"), at=1800, pace="slow")     # 46 01
    for i, (sym, why) in enumerate(wrong_frames(p.rng)):
        await p.push(sym, why, pace={p.rng.randrange(2, 9): 40} if i % 3 == 0 else "fast")
        whole = {"pace": {p.rng.randrange(2, 10): 40}}
        await p.fetch("IDLE S=0 E=1" if why == "POLL S=0" else "NAK S=0 E=1",
                      **({"upto": 1}, {"extra": 2}, whole, {"upto": 2}, {"extra": 40})[i % 5])
    await p.push(table("10209935AA500"), "DATA S=0 again")       # no report
    await p.fetch("ACK S=0 E=1", table=table("32005AA00"))
    await over(bench, pc, p)


@cocotb.test()
async def two_new_data(dut):
    """Two new DATA frames, S=0 and S=1 (R5): E has to go to 1 and back to 0. The computer pauses while the 52 of the first
    one and a 42 wait for it; the ACK changes stay in time, and the wrong frame does not touch the bytes that wait (R1, R2,
    section 8). Then the four sends of one payload fail: partial fetch and no closing frame, fault 01 and a POLL as closing
    frame, a slow closing frame at the last moment with the other S, one REQ change too many and no closing frame (R4, R7,
    R9, R13, R15, R17). A second 53 waits for the 58 (R20). The second DATA frame has 64 bytes: they reach the computer
    within 2 ms although frames go on (R5, section 8), one of them 265 symbols long. That one begins like a POLL, but must
    not pass for one of 9 symbols (R7, R8). The fetch of the ACK stops before the fault 02 shows, which uses it up (R18). At
    the end commands, two bad ones first (R21), arrive just before and during the closing frame: no ACK change may wait for
    them (R1, section 8)."""
    bench, pc, p = await begin(dut, 3)
    p.send(0x53, 3, *payload(p.rng, 3, 0x2F))
    await p.push(frame(DATA, 0, payload(p.rng, 14, 0xFE)))       # 52
    await p.desk.pause()                                         # before the 52 is due
    await p.fetch("ACK S=0 E=1")
    await p.push(frame(ACKF, 1, payload(p.rng, 14, 0x35)), "ACK with N=14")  # 42 02; the 52 before it still waits
    await p.fetch("NAK S=0 E=1", upto=1)
    p.desk.resume()
    await p.poll(0)
    await p.fetch("DATA S=0 E=1 N=3", upto=10)                   # send 1
    p.skip_closing()
    await p.ended()
    p.send(0x46, 0x01)
    await p.poll(0)
    await p.fetch("DATA S=0 E=1 N=3 with fault 01")              # send 2: 46 01
    await p.push(frame(POLL, 0), "POLL")                         # 42 04
    await p.poll(0)
    await p.fetch("DATA S=0 E=1 N=3")                            # send 3
    await p.close(1, at=1800, pace="slow")                       # 42 04
    await p.poll(0)
    await p.fetch("DATA S=0 E=1 N=3", extra=40)                  # send 4
    p.skip_closing()                                             # 58
    await p.ended()
    p.send(0x46, 0x02, 0x53, 1, 0xFF)
    await p.push(frame(DATA, 1, payload(p.rng, 64, 0)), pace={8: 40, 71: 40, 137: 40})                      # 52
    await p.fetch("ACK S=1 E=0 N=0 with fault 02", upto=4)       # 46 02 all the same
    await p.push(frame(POLL, 1) + [p.rng.randrange(16) for _ in range(256)], "POLL and 256 symbols more")     # 42 02
    await p.fetch("NAK S=0 E=0")
    await p.poll(1)
    await p.fetch("DATA S=1 E=0 N=1")
    await p.ended()
    p.send(0x00, 0x46, 0x09, 0x46, 0x02, 0x46, 0x01, 0x46, 0x03, 0x46)                                      # 45 01, 45 03
    await p.close(1)                                             # 4B
    await over(bench, pc, p)


@cocotb.test()
async def unfetched_answer(dut):
    """An answer that is not fetched is no send and leaves the fault armed, the newer of two (R16). Fault 02 cuts a DATA
    frame after 7 + 2N symbols (R18); the REQ change without ACK is its end mark (R3). Three sends fail (R7, R9, R13). A
    wrong POLL with the other S changes nothing (R7, R8), a right one proves the delivery (R14). A bad second 53 is reported
    only after that 4B (R20, R21). The good 53 behind it counts from 2 ms on: DATA with the other S at once (R11), and the
    count of the failed sends starts anew (R15). Commands arrive during the last frame: no ACK change may wait for them (R1,
    section 8)."""
    bench, pc, p = await begin(dut, 4)
    p.send(0x53, 2, *payload(p.rng, 2, 0), 0x46, 0x01, 0x46, 0x02, 0x53, 0x00, 0x53, 0x01, 0xFF)
    await p.poll(0)
    p.skip_fetch()
    await p.poll(0)
    await p.fetch("DATA S=0 E=0 N=2 with fault 02", pace={12: 40})   # send 1: 46 02
    await p.push(frame(DATA, 0, b"\x5A"), "DATA")                # 42 04, no 52
    await p.poll(0)
    await p.fetch("DATA S=0 E=0 N=2")                            # send 2
    await p.push(frame(ACKF, 0)[:6], "6 symbols")                # 42 02
    await p.poll(0)
    await p.fetch("DATA S=0 E=0 N=2")                            # send 3
    await p.push(frame(ACKF, 0, total=0xFF), "ACK, SUM FF")      # 42 03
    await p.push(frame(POLL, 1, total=0x10), "POLL S=1 with SUM 10")                 # 42 03, no 4B, no 58
    await p.fetch("NAK S=0 E=0", upto=2)
    await p.poll(1)                                              # 4B, 45 02
    await p.fetch("IDLE S=1 E=0")
    for sym, why in ((frame(9, 0, b"\x11", crc=0x100)[:7], "unknown TYPE, 7 symbols, CRC wrong"),        # 42 01
                     (frame(ACKF, 1, b"\x22\x33", total=1), "ACK with N=2 and a wrong SUM"),             # 42 02
                     (frame(ACKF, 1, total=0xFF), "ACK in WAIT, SUM FF for 00")):                        # 42 03, not 04
        await p.push(sym, why)
        await p.fetch("NAK S=0 E=0", upto=1)
    await p.poll(1)
    await p.fetch("DATA S=1 E=0 N=1")                            # send 1 of the second payload
    await p.ended()
    p.send(*(0x46, 0x01, 0x46, 0x02, 0x46, 0x03) * 2)            # a newer fault replaces the older one: no report
    await p.push(frame(ACKF, 1, e=1), "ACK with E=1", pace="random")     # 42 02 and no 58
    await over(bench, pc, p)


@cocotb.test()
async def bad_commands(dut):
    """R21: unknown first bytes and bad k. The k is dropped even if it looks like a command."""
    bench, pc, p = await begin(dut, 5)
    p.send(0x00, 0x46, 0x00, 0x52, 0x46, 0x04, 0x54, 0x46, 0xFF, 0xFF, 0x46, 0x53, 0x01, 0x45)
    await over(bench, pc, p)


@cocotb.test()
async def bad_lengths(dut):
    """R21: 53 with N = 0 and above 64. No payload byte follows: the next byte is a new command."""
    bench, pc, p = await begin(dut, 9)
    p.send(0x53, 0x00, 0x53, 0x41, 0x53, 0x80, 0x53, 0xFF, 0x53, 0x53, 0x53, 0x46, 0x46, 0x00)
    await over(bench, pc, p)


@cocotb.test()
async def wrong_data(dut):
    """A DATA frame with a wrong SUM: 42 03, no 52, NAK, and X stays as it was (R7, R8). Then IDLE with E=0: nothing was
    ever held or taken (R10)."""
    bench, pc, p = await begin(dut, 6)
    await p.push(frame(DATA, 0, payload(p.rng, 3, 0x35), total=0x40), "DATA with a wrong SUM")               # 42 03
    await p.fetch("NAK S=0 E=0")
    await p.poll(0)
    await p.fetch("IDLE S=0 E=0")
    await over(bench, pc, p)


@cocotb.test()
async def largest_payload(dut):
    """64 bytes from the node (R11). Fault 03 in the first send, read to its end (R19). Closing frames of the TYPES IDLE and
    NAK, a DATA with N=65, a wrong CRC: 42 04, 42 04, 42 02, 42 01, and after the last one 58 (R7, R13, R15). A second 53 and
    a fault behind it wait for the 58 (R20). The POLL that follows at once gets an IDLE without fault: both were free for
    less than 2 ms, so they count only later (R15, section 8)."""
    bench, pc, p = await begin(dut, 8)
    p.send(0x53, 64, *payload(p.rng, 64, 0), 0x46, 0x03, 0x53, 1, 0xFF, 0x46, 0x01)
    await p.poll(0)
    await p.fetch("DATA S=0 E=0 N=64 with fault 03", pace={6: 40, 71: 40, 137: 40})         # send 1: 46 03
    await p.push(frame(IDLE, 0), "IDLE")
    await p.poll(0)
    await p.fetch("DATA S=0 E=0 N=64", upto=1)                   # send 2
    await p.push(frame(NAK, 0), "NAK")
    await p.poll(0)
    await p.fetch("DATA S=0 E=0 N=64", upto=2)                   # send 3
    await p.push(frame(DATA, 0, payload(p.rng, 65, 0x7F)), "DATA with N=65")
    await p.poll(0)
    await p.fetch("DATA S=0 E=0 N=64", upto=9)                   # send 4
    await p.push(frame(ACKF, 0, crc=0x800), "ACK, CRC bit 11")   # 42 01, 58
    await p.poll(0, soon=True)
    await p.fetch("IDLE S=0 E=0 N=0")
    await over(bench, pc, p)
