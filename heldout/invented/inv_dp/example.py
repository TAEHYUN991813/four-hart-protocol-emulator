# inv_dp 명세의 두 예제를 명세 본문 규칙대로 계산하는 스크립트
WRITE, ASK, ACK, DATA, NONE = 1, 2, 3, 4, 5


def header(kind, n):
    return (kind << 7) | n


def crc(head, payload):
    r = 0
    bits = [(head >> i) & 1 for i in range(12)]
    bits += [(b >> i) & 1 for b in payload for i in range(8)]
    for b in bits:
        fb = ((r >> 11) & 1) ^ b
        r = (r << 1) & 0xFFF
        if fb:
            r ^= 0xE09
    return r


def char(value, msb_first=False):
    order = range(11, -1, -1) if msb_first else range(12)
    return "0 " + "".join(str((value >> i) & 1) for i in order) + " 1"


def frame(kind, payload, urgent=None):
    """urgent = (payload index before which it stands, byte)"""
    head = header(kind, len(payload))
    rows = [("low gap (A=0, B=0), 2 bit times", "--"),
            ("mark", "1"),
            ("preamble", "01010101"),
            ("header 0x%03X (MSB first)" % head, char(head, True))]
    for i, b in enumerate(payload):
        if urgent and urgent[0] == i:
            rows.append(("urgent 0x%02X: value 0x%03X" % (urgent[1], 0xF00 | urgent[1]), char(0xF00 | urgent[1])))
        rows.append(("byte %d 0x%02X: value 0x%03X" % (i + 1, b, b), char(b)))
    c = crc(head, payload)
    rows.append(("check 0x%03X" % c, char(c)))
    return "\n".join("    %-34s %s" % r for r in rows)


def hx(seq):
    return " ".join("%02X" % b for b in seq) if seq else "(none)"


def rep(*c):
    return [ord(x) if isinstance(x, str) else x for x in c]


print("""Each line shows the levels in the order in which they are sent: `1` is A=1, B=0; `0` is A=0, B=1; `-` is both low. A character is shown as start bit, 12 data bits, stop bit.

### Example 1: a write with an urgent byte from the partner

Partner bit time 23.0 us. Bytes from the computer: %s

Partner frame (WRITE, payload 31 A5, urgent 7E before byte 2):

%s

Node frame (ACK), 26 us per bit:

%s

Bytes to the computer: %s
(`W 2`, `D 31`, `U 7E`, `D A5`, `G`)

### Example 2: a question, answered with data and an urgent byte from the node

Partner bit time 29.0 us. Bytes from the computer, all of them more than 1 ms before the partner's frame: %s

Partner frame (ASK):

%s

Node frame (DATA, payload 10 20 30, urgent C4 before byte 1), 26 us per bit:

%s

Bytes to the computer: %s
(`K`, `A`, `V`, `S`)""" % (
    hx([]),
    frame(WRITE, [0x31, 0xA5], (1, 0x7E)),
    frame(ACK, []),
    hx(rep("W", 2, "D", 0x31, "U", 0x7E, "D", 0xA5, "G")),
    hx(rep("L", 3, 0x10, 0x20, 0x30, "U", 0xC4)),
    frame(ASK, []),
    frame(DATA, [0x10, 0x20, 0x30], (0, 0xC4)),
    hx(rep("K", "A", "V", "S")),
))
