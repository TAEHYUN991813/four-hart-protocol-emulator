# SlotCall 명세의 확인값 예제와 두 통신 예제를 계산해 출력하는 스크립트
"""Usage: python3 example.py  (prints the CHECK block, a marker line, then the EXAMPLES block)"""


def check(data):
    reg = 0xFFF
    for byte in data:
        for i in range(8):  # bit 0 first
            t = ((reg >> 11) ^ (byte >> i)) & 1
            reg = (reg << 1) & 0xFFF
            if t:
                reg ^= 0x86D
    return reg


def frame(seq, reset, miss, payload):
    body = [seq << 7 | reset << 6 | miss << 5, len(payload)] + list(payload)
    c = check(body)
    return body + [c >> 8, c & 0xFF]


def hx(data):
    return " ".join("%02X" % b for b in data)


def table(title, wire, data):
    n = len(data) - 4
    names = ["CTL", "LEN"] + ["data %d" % i for i in range(n)] + ["CHK high", "CHK low"]
    out = ["%s, on %s, %d slots:" % (title, wire, len(data)), "", "```",
           "slot  field     hex  bits (first sent at left)"]
    for i, (name, b) in enumerate(zip(names, data)):
        out.append("%-5d %-9s %02X   %s" % (i, name, b, " ".join(format(b, "08b"))))
    out += ["```", ""]
    return out


def main():
    sample = [0x00, 0x02, 0x48, 0x69]
    c = check(sample)
    print("Worked example: the bytes %s give the value 0x%03X, sent as %02X %02X."
          % (hx(sample), c, c >> 8, c & 0xFF))
    print("=====")

    out = ["### Example 1: first command after power-up", "",
           "Computer to node: `%s`. The node is not in step, so it resets first." % hx([0x53, 2] + list(b"Hi")), ""]
    out += table("Reset request", "DO", frame(0, 1, 0, b""))
    out += ["The partner calls. The node pulls FRM low and clocks:", ""]
    out += table("Reset response", "DI", frame(0, 1, 0, b""))
    out += ["The node is now in step with S = 0 and, 100 to 300 later, sends:", ""]
    out += table("Data request", "DO", frame(0, 0, 0, b"Hi"))
    out += ["The partner hands `48 69` to its application, which answers `4F 4B`. It calls:", ""]
    out += table("Data response", "DI", frame(0, 0, 0, b"OK"))
    out += ["Node to computer: `%s`. S becomes 1." % hx([0x52, 2] + list(b"OK")), "",
            "### Example 2: a damaged response, and a missed sign", "",
            "This follows example 1. The partner has noted that the node's sign was missing. "
            "Computer to node: `%s`." % hx([0x53, 1, 0xA5]), ""]
    req = frame(1, 0, 0, [0xA5])
    good = frame(1, 0, 1, [0x3C])
    bad = list(good)
    bad[2] ^= 0x04
    assert check(bad[:-2]) != (bad[-2] << 8 | bad[-1])
    out += table("Request", "DO", req)
    out += ["The partner calls and sends its response, but noise changes one bit of slot 2 "
            "(`%02X` arrives as `%02X`). What the node reads:" % (good[2], bad[2]), ""]
    out += table("Damaged response", "DI", bad)
    out += ["The check over `%s` is 0x%03X, not 0x%03X, so this is cause 02. 100 to 200 after "
            "that FRM rise the node sends the same request again:"
            % (hx(bad[:-2]), check(bad[:-2]), bad[-2] << 8 | bad[-1]), ""]
    out += table("Repeated request", "DO", req)
    out += ["The partner sees S = 1 again: it hands nothing on, calls, and repeats its stored response:", ""]
    out += table("Response", "DI", good)
    out += ["Node to computer: `4D`, then `%s`. S becomes 0." % hx([0x52, 1, 0x3C])]
    print("\n".join(out))


if __name__ == "__main__":
    main()
