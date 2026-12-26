# inv_w1 명세의 두 예제를 계산하고 되풀어 확인하는 스크립트
END, RUN = 0x0F, 0xF0

def rotl(b, n):
    n %= 8
    return ((b << n) | (b >> (8 - n))) & 0xFF

def check(h, data):
    c = 0
    for i, b in enumerate([h] + data):
        c ^= rotl(b, i)
    return c

def chars(h, data):
    out = [("header", 0, h)]
    i = 0
    while i < len(data):
        j = i
        while j < len(data) and data[j] == data[i]:
            j += 1
        if j - i >= 3:
            out += [("RUN mark", 1, RUN), ("count", 0, j - i), ("value", 0, data[i])]
        else:
            out += [("payload", 0, b) for b in data[i:j]]
        i = j
    return out + [("check", 0, check(h, data)), ("END mark", 1, END)]

def bits(name, k, b):
    s = format(b, "08b")
    if name != "header":
        s = s[::-1]
    return "0 %d %s 1" % (k, s)

def unpack(cs):
    h, held, data, i = cs[0][2], None, [], 1
    while i < len(cs):
        _, k, b = cs[i]
        if k and b == END:
            assert held == check(h, data)
            return h, data
        if held is not None:
            data.append(held)
            held = None
        if k:
            assert b == RUN
            data += [cs[i + 2][2]] * cs[i + 1][2]
            i += 3
        else:
            held = b
            i += 1

def hx(v):
    return " ".join("%02X" % b for b in v)

def frame(title, h, data):
    cs = chars(h, data)
    assert unpack(cs) == (h, data)
    print(title)
    for n, (name, k, b) in enumerate(cs, 1):
        print("%2d  %-8s 0x%02X  %s" % (n, name, b, bits(name, k, b)))

def command(h, data):
    return [1, h, len(data)] + data

def report(kind, h, data):
    return [kind, h, len(data)] + data

assert check(0x85, [0x11, 0x42]) == 0xAE
print("### Example 1: a run, then an answer\n")
print("```")
h, d, ah, ad = 0x85, [0x11, 0x42, 0x42, 0x42, 0x42], 0xA5, [0x07]
print("Computer to node: " + hx(command(h, d)))
frame("Node frame (P=2, S=0, T=5):", h, d)
frame("Answer frame, first start edge 100 to 1000 us after E:", ah, ad)
print("Node to computer: " + hx(report(0x10, ah, ad)))
print("```\n")

print("### Example 2: the node loses the start and repeats\n")
print("```")
h, d, ph, pd, ah, ad = 0xC1, [0x80, 0x80], 0x62, [0x5A, 0x5A, 0x5A], 0xE1, []
print("Computer to node: " + hx(command(h, d)))
a, b = bits("header", 0, h).replace(" ", ""), bits("header", 0, ph).replace(" ", "")
lost = next(i for i in range(11) if a[i] == "1" and b[i] == "0")
wire = "".join(min(x if i <= lost else "1", y) for i, (x, y) in enumerate(zip(a, b)))
assert wire == b
print("Joint header character (bits 0 to 10, spaces removed):")
print("  node wants    0x%02X  %s" % (h, a))
print("  partner sends 0x%02X  %s" % (ph, b))
print("  on the wire         %s" % wire)
print("  node loses at bit %d and releases W" % lost)
frame("Partner frame as on the wire (P=1, S=1, T=2):", ph, pd)
print("Node to computer: " + hx(report(0x11, ph, pd)))
frame("Node repeats after 1500 to 1600 us of high wire (P=3, S=0, T=1):", h, d)
frame("Answer frame (no payload):", ah, ad)
print("Node to computer: " + hx(report(0x10, ah, ad)))
print("```")
