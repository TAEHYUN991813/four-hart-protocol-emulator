# Slowtail 규격의 두 예제를 규격 문장대로 계산하고 변화 시각에서 되읽어 확인하는 스크립트
import pathlib


def rol(b, n):
    n %= 8
    return ((b << n) | (b >> (8 - n))) & 0xFF


def check(body):
    c = 0
    for i, b in enumerate(body):
        c ^= rol(b, i)
    return c


def frame(kind, count, payload):
    body = [kind, count & 0xFF, count >> 8] + list(payload)
    return body + [check(body)]


def changes(data):
    """(time, new level) list; time 0 is the start change."""
    out, level, t = [], 1, -400
    cells = [(0, 800)]
    for i, b in enumerate(data):
        cells += [((b >> k) & 1, 800 if i < 3 else 1600) for k in range(8)]
    for bit, length in cells:
        for when, new in ((t, 1 - bit), (t + length // 2, bit)):
            if new != level:
                out.append((when, new))
                level = new
        t += length
    if level == 0:
        out.append((t, 1))
    return out


def decode(ch):
    mid, bits = ch[0][0], []
    assert ch[0] == (0, 0)
    for when, level in ch[1:]:
        n = len(bits)
        limit = 600 if n < 24 else (800 if n == 24 else 1200)
        if when - mid >= limit:
            bits.append(level)
            mid = when
    assert len(bits) % 8 == 0 and ch[-1][1] == 1
    return [sum(bits[i + k] << k for k in range(8)) for i in range(0, len(bits), 8)]


def hexs(b):
    return " ".join("%02X" % x for x in b)


def table(data):
    ch = changes(data)
    assert decode(ch) == data
    assert all(b[0] - a[0] >= 200 for a, b in zip(ch, ch[1:]))
    names = ["kind", "count low", "count high"]
    names += ["payload %d" % i for i in range(len(data) - 4)] + ["check"]
    rows = ["| Field | Byte | Bits | Cell (ns) | First cell begins |", "|---|---|---|---|---|",
            "| start bit | - | 0 | 800 | -400 |"]
    t = 400
    for i, (name, b) in enumerate(zip(names, data)):
        cell = 800 if i < 3 else 1600
        bits = "".join(str((b >> k) & 1) for k in range(8))
        rows.append("| %s | %02X | %s | %d | %d |" % (name, b, bits, cell, t))
        t += 8 * cell
    last, ret = ch[-1][0], ch[-1][0] == t
    rows.append("")
    rows.append("Bytes: %s. Changes: %d. Last change at %d (%s). First five changes: %s." % (
        hexs(data), len(ch), last, "return" if ret else "middle change, no return",
        ", ".join("%d %s" % (w, "rise" if v else "fall") for w, v in ch[:5])))
    return "\n".join(rows), last


def example(title, story, command, loaded, kind, pcount, ncount, payload):
    req = frame(kind, pcount, payload)
    ans = frame(0x81, ncount, loaded)
    rt, rlast = table(req)
    at, _ = table(ans)
    load_report = [0x81, len(loaded)]
    good = [0x90, kind, pcount & 0xFF, pcount >> 8, ncount & 0xFF, ncount >> 8, 1,
            len(payload)] + list(payload)
    return "\n".join([
        "### " + title, "", story, "",
        "Computer to node: %s" % hexs(command), "",
        "Node to computer: %s" % hexs(load_report), "",
        "Request on P2N:", "", rt, "",
        "Answer on N2P (its start change comes %d to %d on the request's time scale):" % (
            rlast + 8000, rlast + 20000), "", at, "",
        "Node to computer: %s" % hexs(good), ""])


e1 = example("Example 1: first reset request",
             "The node has just started. The computer loads two bytes. The partner, with no zero point, sends kind 0x01 with three bytes.",
             [0x01, 0x02, 0x5A, 0xC3], [0x5A, 0xC3], 0x01, 0xFFFF, 0xFFFF, [0x10, 0x20, 0x30])
e2 = example("Example 2: ordinary request 12.34 ms later",
             "This request starts 12.34 ms after the start change of Example 1, so both counts are 123 (0x007B). The computer has loaded empty data.",
             [0x01, 0x00], [], 0x00, 123, 123, [0xA7])

here = pathlib.Path(__file__).resolve().parent
spec = here / "spec.md"
head = spec.read_text().split("The first data cell begins at 400.\n")[0]
mark = "\n## Changes after the first version"
tail = mark + spec.read_text().split(mark)[1] if mark in spec.read_text() else ""
spec.write_text(head + "The first data cell begins at 400.\n\n" + e1 + "\n" + e2 + tail)
assert check([0x01, 0xFF, 0xFF, 0x10]) == 0x81, hex(check([0x01, 0xFF, 0xFF, 0x10]))
print(e1)
print(e2)
words = sum(1 for w in (head + tail).split() if any(c.isalnum() for c in w))
print("words without examples:", words)
