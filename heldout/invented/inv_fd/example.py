# inv_fd 명세의 두 예제를 본문 규칙대로 계산해 spec.md 에 넣는 스크립트
import pathlib
import re


def check(b):
    return sum(b) % 255


def frame(addr, payload):
    b = [addr] + list(payload)
    assert len(b) == 7
    return b + [check(b)]


def bits(v):
    return "".join(str((v >> i) & 1) for i in range(8))


def hx(b):
    return " ".join("%02X" % v for v in b)


def kind(x, a, g, m):
    if x == 0x00:
        return None
    if x == 0xFF:
        return 3
    if x == a:
        return 1
    if m != 0 and (x & m) == (g & m):
        return 2
    return None


def table(pd, nd):
    names = ["address"] + ["payload %d" % i for i in range(6)] + ["check"]
    rows = ["| Byte | Field | CK pulses | PD hex | PD bits | ND hex | ND bits |",
            "|---|---|---|---|---|---|---|"]
    for i, n in enumerate(names):
        v = 0xFF if nd is None else nd[i]
        rows.append("| %d | %s | %d-%d | %02X | %s | %s | %s |" % (
            i, n, 8 * i + 1, 8 * i + 8, pd[i], bits(pd[i]),
            "released" if nd is None else "%02X" % v, bits(v)))
    return "\n".join(rows)


def report(x, f):
    return [0x90, x, f[0]] + f[1:7]


assert check([0x23, 0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x02]) == 0x61
assert sum([0x23, 0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x02]) == 0x35E

out = []

# 예제 1: 자기 주소 요청과 다음 전송의 응답
a, g, m = 0x23, 0x40, 0xF0
ans = [0x10, 0x32, 0x54, 0x76, 0x98, 0xBA]
req = frame(0x23, [0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x02])
idle = frame(0x00, [0] * 6)
reply = frame(a, ans)
k = kind(req[0], a, g, m)
assert k == 1 and kind(idle[0], a, g, m) is None
out += ["### Example 1: own request and its answer", "",
        "Computer to node: `%s`, then `%s`. Node to computer: `81`, `82`." % (hx([1, a, g, m]), hx([2] + ans)), "",
        "Transfer 1. Request `%s`; ND stays released." % hx(req), "",
        table(req, None), "",
        "Node to computer: `%s`. ND is pulled low 6 to 40 us after SEL rise." % hx(report(k, req)), "",
        "Transfer 2, SEL falling 50 to 900 us after that rise. The partner sends the idle frame `%s`; the node answers `%s`." % (hx(idle), hx(reply)), "",
        table(idle, reply), "",
        "Node to computer: `A0`. ND is released 3 to 4.5 us after SEL rise.", ""]

# 예제 2: 그룹 요청, 응답 없음
a, g, m = 0x23, 0x40, 0xF0
req = frame(0x4A, [0x00, 0xFF, 0x80, 0x01, 0x55, 0xAA])
k = kind(req[0], a, g, m)
assert k == 2
out += ["### Example 2: group request, no answer", "",
        "Computer to node: `%s`. Node to computer: `81`." % hx([1, a, g, m]), "",
        "Address 4A is not %02X, and (4A AND %02X) = %02X = (%02X AND %02X): group. Request `%s`." % (a, m, 0x4A & m, g, m, hx(req)), "",
        table(req, None), "",
        "Node to computer: `%s`. No mark: ND stays released." % hx(report(k, req))]

text = "\n".join(out)
p = pathlib.Path(__file__).with_name("spec.md")
s = p.read_text()
if "@@EXAMPLES@@" in s:
    s = s.replace("@@EXAMPLES@@", text)
else:
    s = re.sub(r"(?s)### Example 1.*?(?=\n\n## 9\.)", lambda _: text, s)
p.write_text(s)
print(text)
body = s.replace(text, "")
print("words without examples:", len(body.split()))
