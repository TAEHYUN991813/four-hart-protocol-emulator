# Tessel-4 명세(spec.md)의 규칙만으로 두 예제를 계산하는 스크립트
def crc5(data):
    r = 0x1F
    for byte in data:
        for i in range(8):
            f = ((byte >> i) & 1) ^ (r >> 4)
            r = (r << 1) & 0x1F
            if f:
                r ^= 0x1D
    return r


def order(n):
    return [i for c in range(8) for i in range(c, n, 8)]


def hx(data):
    return " ".join("%02X" % b for b in data)


def frame(payload, seq):
    n = len(payload)
    head = [n, seq]
    fields = [("LEN", n), ("SEQ", seq), ("CRC", crc5(head))]
    fields += [("P%d" % i, payload[i]) for i in order(n)]
    fields += [("SUM", sum(payload) % 255)]
    return fields


def table(fields):
    out = ["| Slots | Field | Byte | first slot | second slot |", "|---|---|---|---|---|"]
    for k, (name, b) in enumerate(fields):
        out.append("| %d-%d | %s | %02X | %s | %s |" % (
            2 * k + 1, 2 * k + 2, name, b, format(b & 15, "04b"), format(b >> 4, "04b")))
    return out


def example(number, title, payload, seq, answers):
    n = len(payload)
    fields = frame(payload, seq)
    slots = 2 * n + 8
    assert slots == 2 * len(fields)
    ack = 0x9 if seq else 0x6
    out = ["### Example %d: %s" % (number, title), "",
           "Computer to node: `%s`" % hx([0x01, n] + payload), "",
           "CRC over `%s` = `%02X`. Payload sum = %d, modulo 255 = `%02X`." % (
               hx([n, seq]), crc5([n, seq]), sum(payload), sum(payload) % 255), "",
           "Table order of byte numbers: %s." % " ".join(str(i) for i in order(n)), "",
           "Frame bytes on the wires: `%s`" % hx([b for _, b in fields]), ""]
    out += table(fields)
    out.append("")
    for a, k in enumerate(answers, 1):
        turn = slots + 1
        if k is None:
            out.append("Attempt %d: the %d slots above; slot %d released (1111); window slots %d-%d all 1111. No closing slot; CK stays low. The attempt failed." % (
                a, slots, turn, turn + 1, turn + 20))
        else:
            s = turn + k
            before = "slots %d-%d read 1111; " % (turn + 1, s - 1) if k > 1 else ""
            out.append("Attempt %d: the %d slots above; slot %d released (1111); %sslot %d (W%d) the partner drives %s (0x%X); slot %d closing, 1111 after the release. Then CK stays low." % (
                a, slots, turn, before, s, k, format(ack, "04b"), ack, s + 1))
        out.append("")
    out.append("Node to computer: `%s`" % hx([0x10, len(answers)]))
    out.append("")
    return out


lines = example(1, "19 bytes, acknowledged at once in the third window slot", list(range(0x10, 0x23)), 0, [3])
lines += example(2, "3 bytes, first answer missing", [0xFF, 0x80, 0x7F], 1, [None, 1])
print("\n".join(lines))
