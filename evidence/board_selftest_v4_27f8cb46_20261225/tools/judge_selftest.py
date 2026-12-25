# v4 비트 보드 자가 시험의 판정기: 세 회의 mbist 와 bringup 출력이 등록한 예상과 같은지 봄
"""Judge of the board self test of the v4 bit (PREREG_selftest_v4.md).

  judge_selftest.py <folder with mbist_1..3.txt and bringup_1..3.txt>
  judge_selftest.py --selftest <a v1 transcript folder with mbist.txt and bringup.txt>
"""
import os, re, sys

ROUNDS = 3
MACROS = [("core 0 program", 1024), ("core 0 shared", 512), ("capture", 512), ("core 1 program", 1024), ("core 1 shared", 512)]
OPS = {"March C-": 10, "March SS": 22}
STEPS = "id ctrl progmem core1 datamem framebuf fifo gpio uio_out uio_in capture capmem uart spi i2c".split()
REV = "0x10"
SUMMARY = "bring-up: 15 PASS, 0 FAIL, 1 SKIP; 1 check(s) inside other steps skipped (lines not wired)"


def mbist(text):
    bad = []
    got = re.findall(r"^MBIST (.+?)\s+(March C-|March SS) (PASS|FAIL): (\d+) clocks \(want (\d+)\), result ((?:[0-9a-f]{2} ?)+)$", text, re.M)
    want = [(n, a, w) for n, w in MACROS for a in ("March C-", "March SS")]
    if [(g[0].strip(), g[1]) for g in got] != [(n, a) for n, a, _ in want]:
        return ["the ten MBIST lines are not the expected ones: %d lines" % len(got)]
    for g, (n, a, w) in zip(got, want):
        clocks = 4 + OPS[a] * w * 5
        mac = [m[0] for m in MACROS].index(n)
        cfg = ((0 if a == "March C-" else 1) << 4) | 8 | mac
        r = [int(x, 16) for x in g[5].split()]
        exp = [0x40 | cfg, 0, 0, 0, 0, 0, 0, 0, clocks >> 16, clocks >> 8 & 0xFF, clocks & 0xFF, 0x4D]
        if g[2] != "PASS" or int(g[3]) != clocks or r != exp:
            bad.append("%s %s: %s %s clocks, bytes %s" % (n, a, g[2], g[3], g[5]))
    if not re.search(r"^RESULT mbist PASS$", text, re.M):
        bad.append("no RESULT mbist PASS")
    return bad


def bringup(text):
    bad = []
    lines = dict((m[1], m[0]) for m in re.findall(r"^\[(PASS|FAIL|SKIP)\] (\w+)", text, re.M))
    if lines.get("board") != "SKIP":
        bad.append("board is %s, not SKIP" % lines.get("board"))
    for s in STEPS:
        if lines.get(s) != "PASS":
            bad.append("%s is %s" % (s, lines.get(s)))
    if set(lines) != set(STEPS) | {"board"}:
        bad.append("steps differ: %s" % " ".join(sorted(set(lines) ^ (set(STEPS) | {"board"}))))
    if "(RTL revision %s)" % REV not in text:
        m = re.search(r"\(RTL revision (0x\w+)\)", text)
        bad.append("RTL revision is %s, not %s" % (m.group(1) if m else "not printed", REV))
    if not re.search("^" + re.escape(SUMMARY) + "$", text, re.M):
        bad.append("the summary line is not the predicted one")
    if not re.search(r"^RESULT bring-up PASS$", text, re.M):
        bad.append("no RESULT bring-up PASS")
    return bad


def rd(p):
    return open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""


def judge(folder):
    n = 0
    for r in range(1, ROUNDS + 1):
        a = mbist(rd("%s/mbist_%d.txt" % (folder, r))); b = bringup(rd("%s/bringup_%d.txt" % (folder, r)))
        n += not a and not b
        print("ROUND %d mbist %s, bring-up %s" % (r, "10 of 10" if not a else "FAIL: " + "; ".join(a), "15 PASS 0 FAIL 1 SKIP, revision " + REV if not b else "FAIL: " + "; ".join(b)))
    print("SELFTEST_JUDGE %s %d of %d rounds" % ("PASS" if n == ROUNDS else "NOT_PASS", n, ROUNDS))
    return n == ROUNDS


def selftest(v1):
    m, b = rd(v1 + "/mbist.txt"), rd(v1 + "/bringup.txt")
    good = b.replace("RTL revision 0x0d", "RTL revision 0x10")
    checks = [("v1 mbist text passes", not mbist(m)),
              ("v1 bring-up text fails, only for its revision", bringup(b) == ["RTL revision is 0x0d, not 0x10"]),
              ("the same text with revision 0x10 passes", not bringup(good)),
              ("one MBIST FAIL is seen", bool(mbist(m.replace("PASS: 51204", "FAIL: 51204", 1)))),
              ("one wrong clock count is seen", bool(mbist(m.replace("PASS: 25604", "PASS: 25603", 1)))),
              ("one wrong result byte is seen", bool(mbist(m.replace("result 4a 00", "result 4a 01", 1)))),
              ("a missing MBIST line is seen", bool(mbist("\n".join(m.split("\n")[:4] + m.split("\n")[5:])))),
              ("one failed bring-up step is seen", bool(bringup(good.replace("[PASS] fifo", "[FAIL] fifo")))),
              ("a skipped bring-up step is seen", bool(bringup(good.replace("[PASS] capmem", "[SKIP] capmem")))),
              ("empty output is seen", bool(mbist("")) and bool(bringup("")))]
    for t, ok in checks:
        print("  %s %s" % ("ok " if ok else "BAD", t))
    print("JUDGE_SELFTEST %s %d of %d" % ("PASS" if all(c[1] for c in checks) else "FAIL", sum(c[1] for c in checks), len(checks)))
    return all(c[1] for c in checks)


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(0 if (selftest(a[1]) if a[:1] == ["--selftest"] else judge(a[0])) else 1)
