# Philips RC-MM 적외선 부호를 SB-Projects 해설에서 쓴 시험 모형: 메시지의 마크/스페이스 열 생성, 반송파 버스트 판정, 포락선 해독, selftest
# SPDX-License-Identifier: Apache-2.0
"""Test model of the third blind round's pick `rcmm` (heldout/record.json, pick 8).

Source (docs/sources.tsv, pick rcmm): SB-Projects, "Philips RC-MM Protocol" (San Bergmans,
www.sbprojects.net/knowledge/ir/rcmm.php, updated 17 July 2025). No manufacturer document
is public; the candidate table names published descriptions. What the source gives:
- "Carrier frequency of 36kHz"; "The recommended duty cycle of the pulses is 1:3 or 1:4".
- Header: a pulse of 416.7 us (15 carrier periods), then a space of 277.8 us (10).
- Data: "By changing the distance between the pulses two bits of data are encoded per
  pulse": a mark of 166.7 us (6 periods) and a space of 277.8 (10), 444.4 (16), 611.1
  (22) or 777.8 us (28) for 00, 01, 10, 11. "All data is sent with MSB first."
- 12 bits or 24 bits per message; "The message time is the total time of a message,
  counting from the beginning of the first pulse until the end of the last pulse",
  3.5 to 6.5 ms for 12 bits. Pulse distance coding needs a pulse after the last space;
  with it a 12-bit message is 694.4 + 6 x 444.4 + 166.7 = 3527.8 us at the least and
  6527.8 us at the most, the source's 3.5 to 6.5 ms, so the model ends each message with
  a 6-period mark.
- Signal free time: "I would recommend always to use a signal free time of 3.36 ms";
  repetition time 27.778 ms, "only a recommendation".
- Mode bits (12-bit: 2 mode bits 00 extended, 01 mouse, 10 keyboard, 11 game pad, then 2
  address bits and 8 data bits; 24-bit: 4 mode bits, OEM mode 000011 + 6 customer bits +
  12 payload bits). The transport does not depend on them; the tests use both.

Choices of the model where the source gives no number (the test file repeats them):
- The sender's carrier: period 27.78 us +- 1 % (36 kHz), duty 18 % to 35 % (1:4 is 20 %,
  1:3 is 25 %, measured with the sampling of the chip's clock); each burst holds exactly
  the source's number of carrier periods (15 or 6), and the start of each burst is at
  the source's number of periods after the start of the one before (25, then 16, 22, 28
  or 34) +- 0.5 period.
- The receiver input is a receiver module's output: low during a burst (as test_ir2.py).
  The receiver must decode marks of 100 to 250 us (data), 330 to 500 us (header), and
  spaces within +- 55 us (2 carrier periods) of the source's, half the 166.7 us step;
  a message ends when the line stays high 1.2 ms after a mark (more than the longest
  space). A message with another number of symbols than 6 or 12, a first mark that is
  not a header, or a space out of every window is not a message.
"""
import sys

T_CARRIER = 1e6 / 36_000              # us, 27.78
HEADER_MARK, HEADER_SPACE = 15, 10    # carrier periods [source: Modulation]
DATA_MARK = 6
SPACES = (10, 16, 22, 28)             # 00, 01, 10, 11
FREE_US = 3_360
END_US = 1_200
RX_MARK_US = (100, 250)
RX_HEADER_US = (330, 500)
RX_SPACE_TOL_US = 55


class ModelError(AssertionError):
    """A rule of the source is broken; the message names it."""


def symbols(value, nbits):
    """Two-bit symbols of a message, MSB first."""
    assert nbits in (12, 24) and 0 <= value < 1 << nbits
    return [(value >> s) & 3 for s in range(nbits - 2, -1, -2)]


def runs(value, nbits):
    """The message as (mark?, periods) runs: header, then per symbol a mark and its
    space, then the closing mark."""
    out = [(1, HEADER_MARK), (0, HEADER_SPACE)]
    for s in symbols(value, nbits):
        out += [(1, DATA_MARK), (0, SPACES[s])]
    return out + [(1, DATA_MARK)]


def message_us(value, nbits):
    return sum(n for _, n in runs(value, nbits)) * T_CARRIER


def decode_marks(marks):
    """Receiver side: marks = [(start us, end us)] of one message (the module output low).
    Returns (nbits, value) or raises ModelError naming the rule."""
    if not marks:
        raise ModelError("no mark")
    w = marks[0][1] - marks[0][0]
    if not RX_HEADER_US[0] <= w <= RX_HEADER_US[1]:
        raise ModelError(f"header mark {w:.1f} us, want 416.7 (330..500)")
    sp = marks[1][0] - marks[0][1] if len(marks) > 1 else None
    if sp is None or abs(sp - HEADER_SPACE * T_CARRIER) > RX_SPACE_TOL_US:
        raise ModelError(f"header space {sp} us, want 277.8")
    n_sym = len(marks) - 2
    if n_sym not in (6, 12):
        raise ModelError(f"{n_sym} symbols, want 6 or 12")
    value = 0
    for k in range(1, len(marks) - 1):
        w = marks[k][1] - marks[k][0]
        if not RX_MARK_US[0] <= w <= RX_MARK_US[1]:
            raise ModelError(f"mark {k} {w:.1f} us, want 166.7")
        sp = marks[k + 1][0] - marks[k][1]
        d = [abs(sp - n * T_CARRIER) for n in SPACES]
        s = d.index(min(d))
        if d[s] > RX_SPACE_TOL_US:
            raise ModelError(f"space {k} {sp:.1f} us is no symbol")
        value = value << 2 | s
    w = marks[-1][1] - marks[-1][0]
    if not RX_MARK_US[0] <= w <= RX_MARK_US[1]:
        raise ModelError(f"closing mark {w:.1f} us, want 166.7")
    return 2 * n_sym, value


def bursts(edges):
    """Sender side: edges = [(t us, level)] of the LED line (1 = on). Groups the carrier
    pulses into bursts (a gap of more than 1.5 periods ends one) and checks the carrier
    of each pulse; returns [(first rise, last fall, pulses)]."""
    pulses, up = [], None
    for t, v in edges:
        if v and up is None:
            up = t
        elif not v and up is not None:
            pulses.append((up, t))
            up = None
    if up is not None:
        raise ModelError(f"LED still on at the end (since {up:.2f} us)")
    out = []
    for p in pulses:
        if out and p[0] - out[-1][-1][0] <= 1.5 * T_CARRIER:
            out[-1].append(p)
        else:
            out.append([p])
    res = []
    for b in out:
        for (r0, _), (r1, _) in zip(b, b[1:]):
            per = r1 - r0
            if abs(per - T_CARRIER) > 0.01 * T_CARRIER:
                raise ModelError(f"carrier period {per:.3f} us at {r0:.1f} us, want 27.78 +- 1 %")
        for r, f in b:
            duty = (f - r) / T_CARRIER
            if not 0.18 <= duty <= 0.35:
                raise ModelError(f"carrier duty {duty * 100:.1f} % at {r:.1f} us, want 1:3 or 1:4 (18..35 %)")
        res.append((b[0][0], b[-1][1], len(b)))
    return res


def check_sender(bs):
    """Messages in the bursts of `bursts`: burst sizes, start-to-start distances, closing
    mark, signal free time. Returns [(nbits, value, start us, end us)]."""
    msgs, i = [], 0
    while i < len(bs):
        if bs[i][2] != HEADER_MARK:
            raise ModelError(f"burst at {bs[i][0]:.1f} us: {bs[i][2]} periods, want a 15-period header")
        j, value, prev = i + 1, 0, HEADER_MARK + HEADER_SPACE
        n_sym = 0
        while j < len(bs):
            d = (bs[j][0] - bs[j - 1][0]) / T_CARRIER
            if bs[j][2] != DATA_MARK:
                raise ModelError(f"burst at {bs[j][0]:.1f} us: {bs[j][2]} periods, want 6")
            if abs(d - prev) > 0.5:
                raise ModelError(f"burst at {bs[j][0]:.1f} us: {d:.2f} periods after the one before, want {prev}")
            if j + 1 < len(bs) and bs[j + 1][2] == DATA_MARK:
                nd = (bs[j + 1][0] - bs[j][0]) / T_CARRIER
                ok = [abs(nd - DATA_MARK - n) <= 0.5 for n in SPACES]
                if any(ok):
                    s = ok.index(True)
                    value, n_sym, prev = value << 2 | s, n_sym + 1, DATA_MARK + SPACES[s]
                    j += 1
                    continue
            break
        if n_sym not in (6, 12):
            raise ModelError(f"message at {bs[i][0]:.1f} us: {n_sym} symbols, want 6 or 12")
        msgs.append((2 * n_sym, value, bs[i][0], bs[j][1]))
        i = j + 1
    for a, b in zip(msgs, msgs[1:]):
        if b[2] - a[3] < FREE_US:
            raise ModelError(f"{b[2] - a[3]:.0f} us between messages, want a signal free time >= 3360 us")
    return msgs


def carrier_edges(rs, t0=0.0, duty=0.25, period=T_CARRIER):
    """LED edges of runs from `runs` (for the selftest)."""
    e, t = [], t0
    for mark, n in rs:
        if mark:
            for k in range(n):
                e += [(t + k * period, 1), (t + k * period + duty * period, 0)]
        t += n * period
    return e, t


def marks_of(rs, t0=0.0, mark_k=1.0, space_k=1.0):
    """Receiver marks of runs, mark and space lengths scaled (for the selftest)."""
    out, t = [], t0
    for mark, n in rs:
        d = n * T_CARRIER * (mark_k if mark else space_k)
        if mark:
            out.append((t, t + d))
        t += d
    return out


def selftest():
    assert symbols(0b10_01_00000011, 12) == [2, 1, 0, 0, 0, 3]
    assert abs(message_us(0, 12) - 3527.8) < 0.1 and abs(message_us(0xFFF, 12) - 6527.8) < 0.1
    cases = [(0b10_01_01000001, 12), (0b0000_11_100000_000000000101, 24), (0, 12), (0xFFFFFF, 24)]
    e, t = [], 0.0
    for v, n in cases:
        ee, t = carrier_edges(runs(v, n), t)
        e += ee
        t += FREE_US + 1
    got = check_sender(bursts(e))
    assert [(g[0], g[1]) for g in got] == [(n, v) for v, n in cases], got
    for v, n in cases:
        assert decode_marks(marks_of(runs(v, n))) == (n, v)
        assert decode_marks(marks_of(runs(v, n), mark_k=1.15, space_k=1.0)) == (n, v)
    rs = runs(0x5A5, 12)
    bad_tx = {
        "40 kHz": carrier_edges(rs, period=25.0)[0],
        "duty 50 %": carrier_edges(rs, duty=0.5)[0],
        "header of 14 periods": carrier_edges([(1, 14), (0, 11)] + rs[2:])[0],
        "mark of 7 periods": carrier_edges(rs[:4] + [(1, 7), (0, rs[4 + 1][1] - 1)] + rs[6:])[0],
        "space one period long": carrier_edges(rs[:3] + [(0, rs[3][1] + 1)] + rs[4:])[0],
        "no closing mark": carrier_edges(rs[:-1])[0],
        "LSB first": carrier_edges(runs(int(f"{0x5A5:012b}"[::-1], 2), 12))[0],
    }
    for name, ee in bad_tx.items():
        try:
            got = check_sender(bursts(ee))
        except ModelError:
            continue
        if got and got[0][1] != 0x5A5:
            continue
        raise AssertionError(f"model accepted: {name}")
    e1, t1 = carrier_edges(rs)
    e2, _ = carrier_edges(rs, t0=t1 + 3_000)
    try:
        check_sender(bursts(e1 + e2))
        raise AssertionError("model accepted 3.0 ms free time")
    except ModelError:
        pass
    bad_rx = {"no header": marks_of(rs[2:]), "9 symbols": marks_of(runs(0x5A5, 12)[:-2] + rs[2:8]),
              "spaces 25 % long": marks_of(rs, space_k=1.25), "marks 60 % long": marks_of(rs, mark_k=1.6)}
    for name, m in bad_rx.items():
        try:
            got = decode_marks(m)
        except ModelError:
            continue
        if got != (12, 0x5A5):
            continue
        raise AssertionError(f"model accepted: {name}")
    return "RCMM_MODEL SELFTEST PASS"


if __name__ == "__main__":
    print(selftest())
    sys.exit(0)
