# inv_ds 명세 본문만 보고 두 예제를 계산해 spec.md 에 넣는 스크립트
import os
import re

MARK, FIELD = 0xB7, 13


def encode(data):
    out, i = [], 0
    while i < len(data):
        j = i
        while j < len(data) and data[j] == data[i]:
            j += 1
        n, v = j - i, data[i]
        out += [MARK, n, v] if n >= 3 or v == MARK else [v] * n
        i = j
    return out


def decode(code):
    out, i = [], 0
    while i < len(code):
        if code[i] == MARK:
            assert i + 2 < len(code) and 1 <= code[i + 1] <= 64
            out += [code[i + 2]] * code[i + 1]
            i += 3
        else:
            out.append(code[i])
            i += 1
    assert len(out) <= 64
    return out


def frame(h0, data):
    code = encode(data)
    assert len(code) <= FIELD
    body = [h0, len(code)] + code + [0] * (FIELD - len(code))
    return body + [sum(body) % 255]


def hx(b):
    return " ".join("%02X" % x for x in b)


def wire(f):
    """바이트별 송신 비트열과 변하는 선, 끝 레벨"""
    d = s = 0
    rows = []
    for k, b in enumerate(f):
        bits = format(b, "08b")
        if 2 <= k <= 14:
            bits = bits[::-1]
        names = ""
        for c in bits:
            if int(c) != d:
                d ^= 1
                names += "D"
            else:
                s ^= 1
                names += "S"
        label = "H0" if k == 0 else "H1" if k == 1 else "check" if k == 15 else "field"
        rows.append("%2d %-5s %02X  %s  %s" % (k, label, b, bits, names))
    assert d == s
    end = ("Both wires are high after bit 127: strobe falls at 204800 ns, data at 205600 ns."
           if d else "Both wires are low after bit 127: no further change.")
    return "\n".join(rows) + "\n" + end


def example(title, code, data, ans, ans_start_us, spoil):
    cmd = [0x51, code, len(data)] + data
    req = frame(code, data)
    a = frame(code | 0x80, ans)
    note = ""
    if spoil:
        good = a[15]
        a[15] = (good + 1) % 255
        note = " The partner makes a fault: the right check is %02X, it sends %02X." % (good, a[15])
        report = [0x15, 0x07]
    else:
        dec = decode(a[2:2 + a[1]])
        assert dec == ans
        report = [0x06, code, len(dec)] + dec
    assert decode(req[2:2 + req[1]]) == data
    t = ["### " + title, "",
         "Bytes from the computer (%d): `%s`" % (len(cmd), hx(cmd)), "",
         "Request frame: `%s`" % hx(req),
         "Sum of bytes 0 to 14 = %d; modulo 255 = %d = %02X." % (sum(req[:15]), req[15], req[15]),
         "", "```", wire(req), "```", "",
         "The answer's first change comes at Z + %d us, and its payload is %d bytes.%s" % (ans_start_us, len(ans), note),
         "", "Answer frame: `%s`" % hx(a),
         "Sum of bytes 0 to 14 = %d; modulo 255 = %d = %02X." % (sum(a[:15]), sum(a[:15]) % 255, sum(a[:15]) % 255),
         "", "```", wire(a), "```", "",
         "Bytes to the computer (%d): `%s`" % (len(report), hx(report)), ""]
    return "\n".join(t)


text = "\n".join([
    example("Example 1: a good exchange", 0x21,
            [1, 2, 5, 5, 5, 5, 5, MARK, 0xC0, 0xC0], [0] * 20 + [0x3C, 0x3C], 25, False),
    example("Example 2: empty request, answer with a wrong check", 0x00, [], [0xFF] * 64, 12, True),
])
print(text)

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "spec.md")
spec = open(path).read()
block = "<!--EXAMPLES-->\n" + text + "<!--END-->"
if "<!--END-->" in spec:
    spec = re.sub(r"<!--EXAMPLES-->.*<!--END-->", lambda m: block, spec, flags=re.S)
else:
    spec = spec.replace("<!--EXAMPLES-->", block)
open(path, "w").write(spec)
rest = re.sub(r"<!--EXAMPLES-->.*<!--END-->", "", spec, flags=re.S)
print("words without examples:", len(rest.split()))
