#!/usr/bin/env python3
# spec.md 의 규칙(런 부호화, 검사값, 비트 순서)으로 두 예제를 계산하는 스크립트
MARK = 0x7D


def encode(p):
    out, i = [], 0
    while i < len(p):
        n = 1
        while i + n < len(p) and p[i + n] == p[i]:
            n += 1
        if n >= 3 or p[i] == MARK:
            out += [MARK, n, p[i]]
        else:
            out += [p[i]] * n
        i += n
    assert len(p) <= 64 and len(out) <= 14
    return out


def decode(c):
    out, i = [], 0
    while i < len(c):
        if c[i] == MARK:
            n, v = c[i + 1], c[i + 2]
            assert 1 <= n <= 64 and (n >= 3 or v == MARK)
            out += [v] * n
            i += 3
        else:
            out.append(c[i])
            i += 1
    assert len(out) <= 64
    return out


def frame(answer, payload, fault=0):
    c = encode(payload)
    assert decode(c) == payload
    b = [(0x80 if answer else 0) | len(c)] + c + [0] * (14 - len(c))
    total = sum(b)
    check = total % 255
    sent = (check + 1) % 255 if fault == 1 else check
    f = b + [sent]
    return (f[:15] if fault == 2 else f), c, total, check


def hx(x):
    return " ".join("%02X" % v for v in x)


def show(title, f, c, total, check):
    print(title)
    print("  payload coded: %s (LEN = %d)" % (hx(c), len(c)))
    print("  sum of bytes 1..15 = %04X (%d), mod 255 = %02X" % (total, total, check))
    print("  frame bytes: " + hx(f))
    print("  byte  value  bits    DATA in wire order")
    for k, v in enumerate(f):
        order = range(8) if 1 <= k <= 14 else range(7, -1, -1)
        bits = "".join(str(v >> j & 1) for j in order)
        print("  %4d  %02X  %3d-%3d  %s" % (k + 1, v, 8 * k + 1, 8 * k + 8, bits))


def example(name, req, ans, fault):
    print("### " + name)
    print()
    print("```")
    cmd = ([2, fault] if fault else [1]) + [len(ans)] + ans
    print("Computer -> node: " + hx(cmd))
    print("Node releases CLK; the partner sends the request payload: " + hx(req))
    show("Request frame (start mark, then):", *frame(False, req))
    show("Answer frame (5 to 10 us later, start mark, then):", *frame(True, ans, fault))
    print("Node -> computer: " + hx([0x81, len(req)] + req + [0x82, fault]))
    print("```")
    print()


example("Example 1: normal exchange",
        [0x01, 0x42, 0x42],
        [0x10, 0x20, 0x20, 0x20, 0x20, 0x7D, 0x55, 0x55], 0)
example("Example 2: answer with a wrong check (F = 01)",
        [0xA5] * 6 + [0x3C],
        [0x7D, 0x7D, 0x00, 0x00, 0x00, 0xFF], 1)
