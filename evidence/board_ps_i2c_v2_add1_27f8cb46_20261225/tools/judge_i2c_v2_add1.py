# ps_hosts I2C v2 ADD1 판정기(judge_i2c_v2.py 의 새 이름 사본): v2 기준에 자료 검사(서로 다른 값 100 개 이상, 주소 비트 고정·반전·한 page 밀림이 모두 다른 그림)와 C1 의 "뒤 8 byte 가 앞 8 byte 를 덮어씀"을 더해 PASS/FAIL 을 내는 도구
"""usage: judge_i2c_v2_add1.py <03_logs dir> | --pattern | --selftest
Per speed (100k seed 1, 400k seed 2): the v2 criteria (I2C_DETECT 50..57; READ1, READ2, CHIP 'equal'; WRITE present)
plus: the I2C_PATTERN fill and written lines are i2c_pattern.fill(seed) and fill(seed + 1000), and both pass
i2c_pattern.pattern_problems (>= 100 distinct values; each address bit stuck 0 / stuck 1 / inverted and a one-page
shift give a different image). C1: the v2 rule plus I2C_PG16_ROLL yes. C2: the v2 rule.
--pattern: the pattern check alone on every seed this run uses (the runner's PRECHECK).
Last line: I2C_ADD1_JUDGE PASS | FAIL <reasons>."""
import os, re, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "board"))
import i2c_pattern as pat  # noqa: E402

SEEDS = {"100k": 1, "400k": 2}


def speed(text, tag):
    why = []
    det = re.search(r"I2C_DETECT (50:.*)", text)
    if not det or any(("%02x" % a) not in det.group(1).split() for a in range(0x50, 0x58)):
        why.append("%s detect row %s" % (tag, det.group(1) if det else "missing"))
    for k in ("I2C_READ1", "I2C_READ2", "I2C_CHIP"):
        m = re.search(k + r" .*: (equal|DIFFERENT.*)", text)
        if not m or m.group(1) != "equal":
            why.append("%s %s %s" % (tag, k, m.group(1) if m else "missing"))
    if not re.search(r"I2C_WRITE 256 bytes", text):
        why.append(tag + " write missing")
    seed = SEEDS[tag]
    for kind, s in (("fill", seed), ("written", seed + 1000)):
        m = re.search(r"I2C_PATTERN %s seed (\d+) ([0-9a-f]+)" % kind, text)
        if not m:
            why.append("%s pattern %s missing" % (tag, kind))
            continue
        data = list(bytes.fromhex(m.group(2)))
        if int(m.group(1)) != s or data != pat.fill(s):
            why.append("%s pattern %s is not i2c_pattern.fill(%d)" % (tag, kind, s))
        p = pat.pattern_problems(data)
        if p:
            why.append("%s pattern %s: %s" % (tag, kind, p[0]))
    return why


def judge(d):
    rd = lambda f: open(os.path.join(d, f), errors="replace").read() if os.path.exists(os.path.join(d, f)) else ""
    why = speed(rd("i2c_100k.txt"), "100k") + speed(rd("i2c_400k.txt"), "400k")
    c1t = rd("c1.txt")
    c1 = re.search(r"I2C_PG16 .*prediction: ([A-Za-z]+).*roll-over: ([A-Za-z]+)", c1t)
    if not c1 or c1.group(1) != "equal" or c1.group(2) == "equal":
        why.append("C1 %s" % (str(c1.groups()) if c1 else "missing"))
    r = re.search(r"I2C_PG16_ROLL the last 8 bytes overwrote the first 8 at 0x10..0x17: (\S+)", c1t)
    if not r or r.group(1) != "yes":
        why.append("C1 roll %s" % (r.group(1) if r else "missing"))
    c2 = re.search(r"I2C_HOLD SDA held low: detect (50:.*?); (.*)", rd("c2.txt"))
    if not c2 or any(("%02x" % a) in c2.group(1).split() for a in range(0x50, 0x58)) or "read failed" not in c2.group(2):
        why.append("C2 %s" % (str(c2.groups()) if c2 else "missing"))
    return "I2C_ADD1_JUDGE " + ("PASS" if not why else "FAIL " + "; ".join(why))


def pattern_precheck():
    bad = []
    for s in (1, 1001, 2, 1002, 3):
        p = pat.pattern_problems(pat.fill(s))
        print(pat.check_line("fill(%d)" % s, pat.fill(s)))
        bad += p
    b = pat.fill(3 + 2000)[:16]
    ok16 = len(set(b)) == 16 and all(x != y for x, y in zip(b[:8], b[8:]))
    print("PATTERN_CHECK C1 block fill(2003)[:16] %s (16 distinct and block[0:8] differs from block[8:16] at every byte)" % ("OK" if ok16 else "FAIL"))
    return not bad and ok16


if __name__ == "__main__":
    if sys.argv[1:] == ["--pattern"]:
        sys.exit(0 if pattern_precheck() else 1)
    if sys.argv[1:] == ["--selftest"]:
        import tempfile
        def sp(seed):
            return ("I2C_PATTERN fill seed %d %s\nI2C_PATTERN written seed %d %s\n" % (seed, bytes(pat.fill(seed)).hex(), seed + 1000, bytes(pat.fill(seed + 1000)).hex())
                    + "I2C_DETECT 50: 50 51 52 53 54 55 56 57\nI2C_READ1 256 bytes vs fill: equal\nI2C_WRITE 256 bytes in 0.2 s (32 pages; NACKed polls 60)\n"
                    "I2C_READ2 256 bytes vs written: equal\nI2C_CHIP array vs written: equal\n")
        good = {"i2c_100k.txt": sp(1), "i2c_400k.txt": sp(2),
                "c1.txt": "I2C_PG16 chip array vs the 8-byte page roll-over prediction: equal; vs a 16-byte write without roll-over: DIFFERENT at 16 bytes, first 0x10\n"
                          "I2C_PG16_ROLL the last 8 bytes overwrote the first 8 at 0x10..0x17: yes (0x10..0x17 x, block[0:8] y, block[8:16] x; 0x18..0x1F unchanged)\n",
                "c2.txt": "I2C_HOLD SDA held low: detect 50: -- (BM_TIMEOUT); read failed: BM_DEAD\n"}
        old100 = bytes(pat.old_fill(1)).hex()
        res = []
        for name, mut in (("good", None),
                          ("old generator pattern", ("i2c_100k.txt", bytes(pat.fill(1)).hex(), old100)),
                          ("read2 differs", ("i2c_400k.txt", "vs written: equal", "vs written: DIFFERENT at 1 bytes, first 0x05")),
                          ("pattern missing", ("i2c_400k.txt", "I2C_PATTERN written", "XX")),
                          ("c1 no roll", ("c1.txt", "0x10..0x17: yes", "0x10..0x17: NO")),
                          ("c2 answers", ("c2.txt", "50: --", "50: 50"))):
            d = tempfile.mkdtemp()
            for f, t in good.items():
                if mut and f == mut[0]:
                    t = t.replace(mut[1], mut[2], 1)
                open(os.path.join(d, f), "w").write(t)
            res.append((name, judge(d)))
        # the pattern check alone must reject the old generator's fill for every seed of this run
        oldfail = all(pat.pattern_problems(pat.old_fill(s)) for s in (1, 1001, 2, 1002, 3))
        ok = res[0][1] == "I2C_ADD1_JUDGE PASS" and all(r.startswith("I2C_ADD1_JUDGE FAIL") for _, r in res[1:]) and oldfail
        print("I2C_ADD1_SELFTEST %s %s" % ("PASS" if ok else "FAIL", res if not ok else "%d cases, old generator rejected %s" % (len(res), oldfail)))
        sys.exit(0 if ok else 1)
    print(judge(sys.argv[1]))
