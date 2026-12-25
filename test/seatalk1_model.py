# SeaTalk 1(Thomas Knauf 기술 참고문 1·2 부)을 옮긴 시험 모형: 11 bit 문자(command bit), datagram 길이 규칙, wired-OR 선 구동, 선 edge 에서 문자 읽기
# SPDX-License-Identifier: Apache-2.0
"""SeaTalk 1 model for test_seatalk1_tx.py and test_seatalk1_rx.py, written from Thomas
Knauf, "SeaTalk Technical Reference" Rev. 3.23 (docs/sources.tsv, pick seatalk1; a secondary
source: Raymarine publishes none), not from any firmware.

Part 1:
- Hardware: one data line, +12 V = idle = mark = 1, 0 V = space = 0, 4800 baud; every
  device has a pull-up, a talker pulls the line down (wired OR). In the bench the line is a
  pin that floats high; a device releases it for a 1 and pulls it low for a 0.
- Serial data: 11 bits per character: a start bit (0), 8 data bits least significant
  first, the command bit (set on the first character of each datagram, otherwise clear),
  a stop bit (1).
- Datagram: 3 to 18 characters: the command (the only character with the command bit), the
  attribute (its low 4 bits n: the datagram has 3 + n characters), then the data.
- Collision management: a device talks once the bus has been idle (high) for at least
  10/4800 s; low priority messages wait longer. A talker listens to its own transmission;
  when it is garbled by a second talker it abandons the remaining characters, waits for the
  bus to be free and sends the whole message again. Listeners cancel a message that is
  shorter than expected.
Part 2 (examples used by the tests): 00 02 YZ XX XX depth; 20 01 XX XX speed through water;
24 02 00 00 XX display units; 30 00 0X lamp intensity; 01 05 .. equipment ID (e.g.
01 05 04 BA 20 28 01 00, ST60 Tridata); 86 X1 YY yy keystroke, yy = YY inverted (Data
Coding: "the sum of both bytes must always be 0xFF"); A4 02 00 00 00 broadcast query.
"""
BAUD = 4800
BIT_PS = 1e12 / BAUD                 # 208,333,333.3 ps
CLK_PS = 20000
BIT_CLK = BIT_PS / CLK_PS            # 10,416.67 clocks of 20 ns
IDLE_BITS = 10                       # "idle (+12V) for at least 10/4800 seconds"

DEPTH = [0x00, 0x02, 0x00, 0x43, 0x01]          # 32.3 ft (0x0143 / 10)
SPEED = [0x20, 0x01, 0x4B, 0x00]                # 7.5 kn
LAMP = [0x30, 0x00, 0x08]                       # L2
EQUIP = [0x01, 0x05, 0x04, 0xBA, 0x20, 0x28, 0x01, 0x00]   # ST60 Tridata
KEY = [0x86, 0x11, 0x28, 0xD7]                  # +10 & -10, 0x28 + 0xD7 = 0xFF
UNITS = [0x24, 0x02, 0x00, 0x00, 0x00]          # display units nm and knots
QUERY = [0xA4, 0x02, 0x00, 0x00, 0x00]          # broadcast query
TRIP = [0x21, 0x02, 0x10, 0x27, 0x00]           # trip 100.00 nm
LONGEST = [0x9A, 0x0F] + list(range(0x30, 0x40))   # the longest length the attribute allows


def datagram_ok(d):
    """3 to 18 characters, length 3 + (attribute & 0x0F)."""
    return 3 <= len(d) <= 18 and len(d) == 3 + (d[1] & 0x0F)


def char_bits(byte, cmd):
    """The 11 bits of one character in the order sent."""
    return [0] + [(byte >> i) & 1 for i in range(8)] + [1 if cmd else 0, 1]


def datagram_chars(d):
    return [(b, i == 0) for i, b in enumerate(d)]


def level_at(ev, init, t):
    lv = init
    for c, v in ev:
        if c > t:
            break
        lv = v
    return lv


def read_chars(ev, init, t_from=0, t_to=None, rate=1.0, edge_tol=None):
    """Characters on the line from the edge list [(clock, level)]: each falling edge while
    idle starts one; the bits are taken at the middle of each bit time. Returns
    [(byte, cmd_bit, start_clock, stop_ok)]. With edge_tol (fraction of a bit), every edge
    inside a character must be that close to a bit boundary counted from its start edge."""
    bit = BIT_CLK * rate
    out = []
    k = 0
    while k < len(ev):
        c, v = ev[k]
        if c < t_from or v != 0 or (t_to is not None and c > t_to):
            k += 1
            continue
        lv = [level_at(ev, init, c + (i + 0.5) * bit) for i in range(11)]
        assert lv[0] == 0, f"start bit at clock {c} is not low at its middle"
        byte = sum(lv[1 + i] << i for i in range(8))
        if edge_tol is not None:
            for c2, _ in ev[k:]:
                if c2 >= c + 10.5 * bit:
                    break
                off = (c2 - c) / bit
                assert abs(off - round(off)) <= edge_tol, \
                    f"edge at {off:.3f} bits into the character of {c}, more than {edge_tol} bit from a boundary"
        out.append((byte, lv[9], c, lv[10] == 1))
        t_mid_stop = c + 10.5 * bit
        while k < len(ev) and ev[k][0] < t_mid_stop:
            k += 1
    return out


def datagrams(chars):
    """Split characters into datagrams by the command bit, as a listener does: a datagram
    shorter than its attribute says, or cut by a new command character, is cancelled.
    Returns (complete datagrams, cancelled fragments)."""
    done, cancelled, cur = [], [], None
    for byte, cmd, _, _ in chars:
        if cmd:
            if cur is not None:
                cancelled.append(cur)
            cur = [byte]
        elif cur is not None:
            cur.append(byte)
        else:
            continue
        if cur is not None and len(cur) >= 2 and len(cur) == 3 + (cur[1] & 0x0F):
            done.append(cur)
            cur = None
    if cur is not None:
        cancelled.append(cur)
    return done, cancelled


async def talk(b, pin, chars, rate=1.0, gaps=None, arbitrate=True):
    """Send characters [(byte, cmd)] as a SeaTalk talker on `pin` of the bench: release the
    line for a 1, pull it low for a 0, at BIT_PS x rate per bit from absolute times; gaps
    {index: idle bits before that character}. With arbitrate, read the line at the middle of
    each bit and, if it is low where this talker sent a 1, release it and stop (Part 1,
    collision management). Returns the number of characters sent whole."""
    from cocotb.triggers import Timer
    from cocotb.utils import get_sim_time
    per = BIT_PS * rate
    t0 = get_sim_time("ps")
    pos = 0.0
    gaps = gaps or {}

    async def until(t):
        now = get_sim_time("ps")
        if t > now:
            await Timer(round(t - now), unit="ps")

    for n, (byte, cmd) in enumerate(chars):
        pos += gaps.get(n, 0)
        for i, bit in enumerate(char_bits(byte, cmd)):
            await until(t0 + (pos + i) * per)
            b.drive(pin, 0 if bit == 0 else None)
            if arbitrate:
                await until(t0 + (pos + i + 0.5) * per)
                if bit == 1 and b.level(pin) == 0:
                    b.drive(pin, None)
                    return n
        pos += 11
    await until(t0 + pos * per)
    b.drive(pin, None)
    return len(chars)


def selftest():
    """Checks of the model against the source alone; run: python3 test/seatalk1_model.py."""
    for d in (DEPTH, SPEED, LAMP, EQUIP, KEY, UNITS, QUERY, TRIP, LONGEST):
        assert datagram_ok(d), d
    assert len(LONGEST) == 18 and KEY[2] + KEY[3] == 0xFF
    assert not datagram_ok([0x00, 0x02, 0x00, 0x43])          # one character short
    # a stream of characters read back from its own edges
    ev, t, lv = [], 100, 1
    stream = datagram_chars(DEPTH) + [(0x55, False)] + datagram_chars(LAMP)
    for byte, cmd in stream:
        for i, b in enumerate(char_bits(byte, cmd)):
            if b != lv:
                ev.append((round(t + i * BIT_CLK), b))
                lv = b
        t += 13 * BIT_CLK
    got = read_chars(ev, 1, edge_tol=0.01)
    assert [(g[0], g[1]) for g in got] == [(b, 1 if c else 0) for b, c in stream]
    done, cancelled = datagrams(got)
    assert done == [DEPTH, LAMP] and cancelled == []
    done, cancelled = datagrams(got[:3] + got[6:])          # depth cut after 3 characters
    assert done == [LAMP] and cancelled == [DEPTH[:3]]
    return "seatalk1_model selftest PASS"


if __name__ == "__main__":
    print(selftest())
