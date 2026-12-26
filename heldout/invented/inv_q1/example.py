#!/usr/bin/env python3
# spec.md 의 두 예제를 본문 규칙대로 계산해 출력하고 --put 이면 spec.md 에 넣는 스크립트
import os
import sys


def table_order(p):
    """4-column table: written by rows, sent by columns."""
    return [p[i] for col in range(4) for i in range(col, len(p), 4)]


def table_undo(wire):
    idx = table_order(list(range(len(wire))))
    out = [None] * len(wire)
    for i, b in zip(idx, wire):
        out[i] = b
    return out


def parity(b):
    return bin(b).count("1") & 1


def frame(header, payload):
    check = header
    for b in payload:
        check ^= b
    return [header] + table_order(payload) + [check]


def pulses(b):
    return [(b >> s) & 3 for s in (0, 2, 4, 6)] + [parity(b)]


def hx(bs):
    return " ".join("%02X" % b for b in bs) if bs else "(none)"


def show(title, data, bad=None):
    """bad: index of a byte whose parity pulse is damaged."""
    out = ["**%s**, bytes on the wires: `%s`" % (title, hx(data)), "",
           "| byte | bits 7..0 | pulses, in time order |", "|---|---|---|"]
    for n, b in enumerate(data):
        w = pulses(b)
        note = ""
        if n == bad:
            w[4] ^= 1
            note = " (parity pulse wrong)"
        out.append("| %02X | %s | %s%s |" % (b, format(b, "08b"), " ".join("D%d" % k for k in w), note))
    return out + [""]


def checkline(header, payload):
    d = frame(header, payload)
    return "Check byte: %s = %02X." % (" xor ".join("%02X" % b for b in [header] + payload), d[-1])


def examples():
    o = []

    # example 1: clean exchange
    load, req = [0x10, 0x20, 0x30, 0x40, 0x50, 0x60], [0x41, 0x42, 0x43, 0x44, 0x45]
    o += ["### Example 1: a clean exchange", "",
          "From the computer, more than 1 ms before the request: `%s`." % hx([1, len(load)] + load), ""]
    o += show("Request, s = 0", frame(0x00, req))
    o += [checkline(0x00, req), ""]
    o += ["To the computer, before the reply: `%s`." % hx([0x81, len(req)] + table_undo(frame(0, req)[1:-1])), ""]
    o += show("Reply, 150 to 600 us after t0 of the request", frame(0x02, load))
    o += [checkline(0x02, load), ""]
    o += show("Acknowledge, 150 to 1000 us after t0 of the reply", frame(0x04, []))
    o += ["To the computer: `%s`." % hx([0x82, 1]), ""]

    # example 2: damaged request, then unacknowledged reply
    load, req = [0x5A], [0x01, 0x02, 0x03, 0x04, 0x05, 0x06]
    o += ["### Example 2: a damaged request and a lost acknowledge", "",
          "From the computer, more than 1 ms before the first request: `%s`." % hx([1, len(load)] + load), ""]
    o += show("Request, s = 1, damaged", frame(0x01, req), bad=2)
    o += ["To the computer: `%s`. The node does not answer." % hx([0x84, 1]), ""]
    o += show("Same request, 1000 to 1500 us after t0 of the damaged one", frame(0x01, req))
    o += [checkline(0x01, req), ""]
    o += ["To the computer: `%s`." % hx([0x81, len(req)] + table_undo(frame(1, req)[1:-1])), ""]
    o += show("Reply, 150 to 600 us after t0 of the request", frame(0x03, load))
    o += [checkline(0x03, load), "",
          "The partner sends nothing. 2.8 to 3.3 ms after t0 of the reply the node sends the same reply again.", ""]
    o += show("Reply, second send", frame(0x03, load))
    o += show("Acknowledge, 150 to 1000 us after t0 of the second reply", frame(0x05, []))
    o += ["To the computer: `%s`." % hx([0x82, 2])]
    return "\n".join(o) + "\n"


if __name__ == "__main__":
    text = examples()
    # self test of the table order for every length
    for n in range(65):
        assert table_undo(table_order(list(range(n)))) == list(range(n))
    assert table_order(list(range(6))) == [0, 4, 1, 5, 2, 3]
    if "--put" in sys.argv:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "spec.md")
        head, rest = open(path).read().split("## 10. Examples")
        mark = "\n## Changes after"
        tail = mark + rest.split(mark)[1] if mark in rest else ""
        open(path, "w").write(head + "## 10. Examples\n\n" + text + tail)
        print("words without examples:", len(head.split()))
    else:
        print(text, end="")
