# 규격서 spec.md 의 규칙만으로 두 예제(데이터 교환, 생존 신호)를 계산해 출력하는 스크립트
# Prints sections 11 and 12 of spec.md exactly as they stand there. S5 means section 5 of the text.


def mix(payload, start):  # S5: payload on the wire, output of the shift register
    stage = [None] + [start >> i & 1 for i in range(15)]  # stage 1 holds bit 0, stage 15 holds bit 14
    output = []
    for _ in payload:
        byte = 0
        for _ in range(8):  # the first output bit meets bit 7 of the payload byte
            byte = byte << 1 | stage[15]
            new = stage[15] ^ stage[3]
            stage = [None, new] + stage[1:15]
        output.append(byte)
    return [p ^ o for p, o in zip(payload, output)], output


def check(covered):  # S6: register C after each covered byte; the last value is the check
    c, steps = 0xFF, []
    for byte in covered:
        for i in range(8):  # bit 0 first
            f = (c >> 7) ^ (byte >> i & 1)
            c = (c << 1) & 0xFF
            if f:
                c ^= 0xB5
        steps.append(c)
    return steps


def frame(flag, start, payload):  # S4: header, mixed payload, check
    wire, output = mix(payload, start)
    covered = [flag << 7 | start >> 8, start & 0xFF] + wire
    steps = check(covered)
    return covered + steps[-1:], output, steps


def report(got):  # S7 to S9: the bytes that a partner frame gives to the computer
    n = len(got) - 3
    if check(got[:-1])[-1] != got[-1]:
        return [0xE1] if n else []  # a missing sign of life is only counted here
    data = [n] + mix(got[2:-1], (got[0] & 0x7F) << 8 | got[1])[0] if n else []
    return [0xE3] * (got[0] >> 7) + data


def h(data):
    return " ".join("%02X" % b for b in data)


def ending(n, tell):  # S3 and S9: the times at the end of an exchange, and the report
    print("SEL falls at 0 ns and rises at %d ns. CK falls for the last time at %d ns." % (180 + 960 * (n + 2), 180 + 960 * (n + 3)))
    print("DN is high from %d ns on. The partner releases DP 75 to 85 ns after the last fall of CK." % (240 + 960 * (n + 3)))
    print("To the computer:      %s, 0 to %d us after the last fall of CK" % (h(tell), 200 + 10 * len(tell)))
    print("```")


# the numbers that sections 6, 8 and 10 of the text give
assert check([0x12, 0x34]) == [0xC0, 0x20] and check(range(0x31, 0x3A))[-1] == 0xF4
assert frame(0, 0, [])[0] == [0x00, 0x00, 0x3C]
assert [n for n in range(30) if check([0xFF] * (n + 2))[-1] == 0xFF] == [29]

command = [0x03, 0x2A, 0x5C, 0x48, 0x69, 0x21]
flag, start, payload = 0, 0x51C3, [0x52, 0x75, 0x6E]
n = command[0]
dn, out_n, steps_n = frame(0, command[1] << 8 | command[2], command[3:])
dp, out_p, steps_p = frame(flag, start, payload)
print("## 11. Example 1: data exchange with n = 3\n\n```")
print("From the computer:    " + h(command))
print("SEL falls at most %d us after the last of these bytes if nothing else goes on." % (200 + 10 * (n + 3)))
print("The partner chooses:  loss flag %d, start value 0x%04X, payload %s\n" % (flag, start, h(payload)))
print("%-24s%-18s%s" % ("", "node", "partner"))
print("%-24s%-18s%s" % ("payload", h(command[3:]), h(payload)))
print("%-24s%-18s%s" % ("output of the register", h(out_n), h(out_p)))
print("%-24s%-18s%s" % ("payload on the wire", h(dn[2:-1]), h(dp[2:-1])))
print("%-24s%-18s%s\n" % ("C after each byte", h(steps_n), h(steps_p)))
print("The frame, bits in the order of the wire from left to right:\n")
print("byte  field    k          CK rises first at  SEL then  DN             DP")
for i, (a, b) in enumerate(zip(dn, dp)):
    field = "header" if i < 2 else "payload" if i < n + 2 else "check"
    print("%-5d %-8s %-10s %7d ns         %-8s  %02X  %s   %02X  %s" % (
        i + 1, field, "%d to %d" % (8 * i, 8 * i + 7), 240 + 960 * i,
        "low" if i < n + 2 else "high", a, format(a, "08b"), b, format(b, "08b")))
print()
ending(n, report(dp))

flag, start = 1, 0x1234
dn, _, steps_n = frame(0, 0, [])
dp, _, steps_p = frame(flag, start, [])
print("\n## 12. Example 2: sign of life after a silence of the node\n\n```")
print("The node starts and drives CK low. The partner has already been on for 10000 us.")
print("From the computer:    nothing. So SEL falls 1000 to 1100 us after this fall of CK.")
print("The partner chooses:  start value 0x%04X. Its loss flag is %d: more than 3000 us without a node frame.\n" % (start, flag))
print("%-24s%-18s%s" % ("", "node", "partner"))
print("%-24s%-18s%s" % ("frame", h(dn), h(dp)))
print("%-24s%-18s%s\n" % ("C after each byte", h(steps_n), h(steps_p)))
print(" k  field   CK rises  CK falls  SEL at the rise  DN  DP")
for k in range(24):
    print("%2d  %-6s %6d ns %6d ns  %-15s   %d   %d" % (
        k, "header" if k < 16 else "check", 240 + 120 * k, 300 + 120 * k,
        "low" if k < 16 else "high", dn[k // 8] >> (7 - k % 8) & 1, dp[k // 8] >> (7 - k % 8) & 1))
print()
ending(0, report(dp))
