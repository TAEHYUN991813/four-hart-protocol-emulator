# Longburst 사양서의 두 예제(검사값, 버스트 길이, 시각 카운트, 보고 바이트)를 계산해 출력
ZERO, ONE, END, WRONG = 12, 24, 48, 18
PERIOD, LOW, GAP, TURN = 1000.0 / 36, 500.0 / 36, 350.0, 1500.0  # us

def rol(b, n):
    n %= 8
    return ((b << n) | (b >> (8 - n))) & 0xFF

def check(body):
    k = 0
    for i, b in enumerate(body):
        k ^= rol(b, i)
    return k

def hx(seq):
    return " ".join("%02X" % b for b in seq)

def frame(c, t, data, fault=0):
    body = [c, t >> 8, t & 0xFF] + data
    k = check(body) ^ (0xFF if fault == 1 else 0)
    by = body + [k]
    bursts = [[ONE if (b >> s) & 1 else ZERO for s in range(7, -1, -1)] for b in by]
    if fault == 3:
        bursts[0][0] = WRONG
    return by, bursts, fault != 2

def last_fall_us(bursts, end):
    """time from the first falling edge of the frame to its last falling edge"""
    seq = [n for b in bursts for n in b] + ([END] if end else [])
    t = 0.0
    for n in seq[:-1]:
        t += (n - 1) * PERIOD + LOW + GAP
    return t + (seq[-1] - 1) * PERIOD

def show(title, by, bursts, end):
    names = ["C", "T high", "T low"] + ["D%d" % (i + 1) for i in range(len(by) - 4)] + ["K"]
    print("%s: bytes %s\n" % (title, hx(by)))
    print("| Byte | Hex | Bits (first to last) | Burst periods |")
    print("|---|---|---|---|")
    for name, b, bu in zip(names, by, bursts):
        print("| %s | %02X | %s | %s |" % (name, b, format(b, "08b"), " ".join(map(str, bu))))
    print("| end | - | - | %s |\n" % (END if end else "none"))

def example(no, head, cmds, c, t_req, data, ans, fault, t_ans):
    print("### Example %d: %s\n" % (no, head))
    print("Computer to node, and the node's replies:\n")
    for cmd, rep in cmds:
        print("- `%s` gives `%s`" % (hx(cmd), hx(rep)))
    print()
    by, bursts, end = frame(c, t_req, data)
    show("Request on REQ", by, bursts, end)
    dur = last_fall_us(bursts, end)
    if t_ans is None:  # 요청 시작 = 기준 시점 + t_req ms, 응답은 요청 끝 1.5 ms 뒤
        t_ans = int((t_req * 1000 + dur + TURN) // 1000)
    print("The request's last falling edge is %.2f ms after its first one (nominal times). "
          "The answer starts %.1f ms after it.\n" % (dur / 1000, TURN / 1000))
    aby, abursts, aend = frame(c, t_ans, ans, fault)
    show("Answer on ANS", aby, abursts, aend)
    print("Node to computer after the request: `%s`, then after the answer: `%s`\n" % (
        hx([0x52, c, t_req >> 8, t_req & 0xFF, len(data)] + data),
        hx([0x53, fault, t_ans >> 8, t_ans & 0xFF])))

assert check([0x80, 0xFF, 0xFF, 0x01, 0x02]) == 0xA8
assert [rol(b, i) for i, b in enumerate([0x80, 0xFF, 0xFF, 0x01, 0x02])] == [0x80, 0xFF, 0xFF, 0x08, 0x20]

example(1, "first request after power on, with reset",
        [([0x41, 2, 0xA5, 0x3C], [0x61, 2])],
        0x80, 0xFFFF, [0x01, 0x02], [0xA5, 0x3C], 0, 1)
print("The partner had no reference event yet, so it sends T = FFFF.\n")
example(2, "a bit of wrong length, 1234 ms after the reference event of example 1",
        [([0x41, 1, 0x7E], [0x61, 1]), ([0x46, 3], [0x66, 3])],
        0x00, 1234, [], [0x7E], 3, None)
print("The request starts 1234.0 ms after the reference event. The partner discards the answer. "
      "The data 7E stays loaded and no fault is armed any more.")
