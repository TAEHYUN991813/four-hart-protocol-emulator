# inv_fs 규격(spec.md)의 두 예제를 규격 문장대로 계산해 12절 본문으로 출력하는 스크립트
# Use: python3 example.py      (standard library only; prints section 12 of spec.md)

BIT, HALF = 340, 170            # ns, section 3
LEAD, TAIL = 5000, 1000         # ns, chosen inside 4 to 10 us and 0.4 to 2 us
ACK_GAP = 650_000               # ns, chosen inside 600 to 700 us
IDLE = 2_000_000                # ns, section 6
REPORT = 400_000                # ns, section 10


def header_check(flags):
    c = flags
    for _ in range(8):
        c = (c >> 1) ^ 0xC4 if c & 1 else c >> 1
    return c


def payload_check(payload):
    return sum(payload) % 255


def to_bits(data):              # least significant bit first
    return [b >> i & 1 for b in data for i in range(8)]


def to_bytes(bits):
    return [sum(v << i for i, v in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8)]


class Side:                     # sections 4, 7 and 9, the same for the partner and the node
    def __init__(self):
        self.a = 1              # S of the last payload taken
        self.seen_a = None      # A in the last good header
        self.own_s = None       # S of the own payload under way

    def frame(self, payload):   # list of (byte, name of the field)
        p, s = 0, 0
        if payload:
            p = 1
            s = self.own_s = 1 - self.seen_a
        flags = 0xB0 + 4 * p + 2 * self.a + s
        out = [(flags, f"flags P={p} A={self.a} S={s}"), (header_check(flags), "header check")]
        if payload:
            out += [(b, "payload") for b in payload] + [(payload_check(payload), "payload check")]
        return out

    def judge(self, bits):      # bytes of the reports
        data = to_bytes(bits)
        flags, rest = data[0], data[2:]
        assert data[1] == header_check(flags) and flags >> 3 == 0b10110
        report = []
        self.seen_a = flags >> 1 & 1
        if self.own_s is not None and self.seen_a == self.own_s:
            report, self.own_s = [0xA1], None
        if flags >> 2 & 1:
            while rest[-1] == 0xFF:
                rest.pop()
            payload = rest[:-1]
            assert payload and rest[-1] == payload_check(payload)
            if flags & 1 != self.a:
                self.a = flags & 1
                report += [0xD1, len(payload)] + payload
        return report


def us(ns):
    return f"{ns // 1000}.{ns % 1000:03d}"


def text(data):
    return " ".join(f"{b:02X}" for b in data)


def exchange(number, title, fall, from_partner=None, from_node=None):
    pd, nd = partner.frame(from_partner), node.frame(from_node)
    size = 19 if from_node else len(pd)
    pd += [(0xFF, "ones")] * (size - len(pd))
    nd += [(0xFF, "ones")] * (size - len(nd))
    first = fall + LEAD
    end = first + (8 * size - 1) * BIT + HALF + TAIL
    print(f"**Exchange {number}: {title}.** SEL falls at {us(fall)}, CLK rises for the first time at "
          f"{us(first)}, {8 * size} bits follow, SEL rises at {us(end)}.\n")
    print("```\nbyte   begins at  PD  bits             field              ND  bits             field")
    k = 0
    while k < size:
        last = size - 1 if pd[k][1] == nd[k][1] == "ones" else k
        name = f"{k + 1}-{last + 1}" if last > k else f"{k + 1}"
        cells = [f"{b:02X}  {' '.join(map(str, to_bits([b])))}  {field:<17}" for b, field in (pd[k], nd[k])]
        print(f"{name:<5}{us(first + 8 * k * BIT):>11}  {cells[0]}  {cells[1]}".rstrip())
        k = last + 1
    print("```\n")
    report = node.judge(to_bits([b for b, _ in pd]))
    partner.judge(to_bits([b for b, _ in nd]))
    if report:
        print(f"To the computer: `{text(report)}`, not before {us(end)} and complete by {us(end + REPORT)}.\n")
    else:
        print("To the computer: nothing.\n")
    return end


partner, node = Side(), Side()

print("## 12. Examples\n")
print("### Example 1: one byte to the node, two bytes back\n")
print("Times are in us after the start. \"Begins at\" is the rising edge of CLK that begins the first bit of the "
      "byte; every next bit begins 0.340 later and is taken 0.170 after it begins. The bits stand in the order of "
      "the wire, the first one on the left. In a row such as 6-19 every byte is the same.\n")

exchange(1, "sign of life", 1_500_000)
end = exchange(2, "the partner sends 3C", 2_200_000, from_partner=[0x3C])
fall = end + ACK_GAP
exchange(3, "the node acknowledges", fall)
command = [0x10, 0xF7]
print(f"From the computer: `{text([len(command)] + command)}`, last byte at 3000.000.\n")
end = exchange(4, "the node sends 10 F7 in the next sign of life", fall + IDLE, from_node=command)
end = exchange(5, "the partner acknowledges", end + ACK_GAP)

print("### Example 2: both sides send at the same time\n")
print("It goes on after example 1, without a new start, and is written in the same way.\n")
command = [0x5A, 0xA5, 0xFF]
print(f"From the computer: `{text([len(command)] + command)}`, last byte at 6000.000.\n")
end = exchange(6, "the partner sends 01 FF, the node sends 5A A5 FF", 7_000_000,
               from_partner=[0x01, 0xFF], from_node=command)
exchange(7, "both acknowledge", end + ACK_GAP)
