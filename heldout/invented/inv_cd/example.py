#!/usr/bin/env python3
# inv_cd 규격의 두 예제(요청·응답 프레임의 비트열과 보고)를 규격 본문 규칙대로 계산

def mix(data, seed):
    s = [(seed >> i) & 1 for i in range(7)]          # s[0] = stage 1
    out = []
    for byte in data:
        w = 0
        for i in range(8):
            w |= (((byte >> i) & 1) ^ s[6]) << i
            s = [s[6] ^ s[3]] + s[:6]
        out.append(w)
    return out

def parity(b):
    return bin(b).count("1") & 1

def frame(hdr, data, chk_flip=0):
    body = [hdr, len(data)] + mix(data, hdr & 0x7F)
    chk = 0
    for b in body:
        chk ^= b
    return body + [chk ^ chk_flip]

def hx(bs):
    return " ".join("%02X" % b for b in bs)

def table(fr, plain):
    names = ["HDR", "LEN"] + ["PAYLOAD %d" % i for i in range(len(plain))] + ["CHK"]
    print("| Field | Byte on wire | Bits on wire |")
    print("|---|---|---|")
    for n, b in zip(names, fr):
        bits = "".join(str((b >> i) & 1) for i in range(8))
        note = ""
        if n.startswith("PAYLOAD"):
            note = " (data %02X)" % plain[int(n.split()[1])]
        print("| %s | %02X%s | %s %d |" % (n, b, note, bits, parity(b)))
    print()

# worked check of section 3
assert 0x93 ^ 0x01 ^ 0x7C == 0xEE and parity(0xEE) == 0

print("### Example 1: good exchange\n")
data = [0x48, 0x69]
print("Computer to node: `%s`\n" % hx([0x01, 0x5A, len(data)] + data))
req = frame(0x5A, data)
print("Request, %d pulses:\n" % (9 * len(req)))
table(req, data)
ans_data = [0xA5]
ans = frame(0x80 | 0x13, ans_data)
print("The partner gives ready. Answer: one turn pulse (no bit), then these %d pulses (%d in all):\n"
      % (9 * len(ans), 1 + 9 * len(ans)))
table(ans, ans_data)
assert mix(ans[2:-1], 0x13) == ans_data
print("Node to computer: `%s`\n" % hx([0x00, len(ans_data)] + ans_data))

print("### Example 2: request with a wrong check\n")
data = [0x00]
print("Computer to node: `%s`\n" % hx([0x02, 0x01, 0x7F, len(data)] + data))
req = frame(0x7F, data, chk_flip=0x01)
print("Request, %d pulses (the right CHK would be %02X):\n" % (9 * len(req), req[-1] ^ 1))
table(req, data)
print("The partner gives no ready. There is no answer frame.\n")
print("Node to computer: `07`")
