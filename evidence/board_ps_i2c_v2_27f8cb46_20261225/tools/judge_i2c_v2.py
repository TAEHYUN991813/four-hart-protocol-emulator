# ps_hosts I2C v2 판정기(judge_i2c.py 의 새 이름 사본): 업체 드라이버판 기록(i2c_100k.txt, i2c_400k.txt, c1.txt, c2.txt)의 I2C_* 줄을 등록 기준으로 읽어 PASS/FAIL 을 내는 도구
"""usage: judge_i2c.py <03_logs dir> | --selftest
Per speed (100k, 400k): I2C_DETECT row has 50..57 answering (one-byte reads; no Linux driver holds 0x50);
READ1, READ2 and CHIP 'equal'; WRITE present. C1 (page 16): the chip array equals the 8-byte
page roll-over prediction and differs from a plain 16-byte write. C2 (SDA held low): none of 50..57
answering and the read failed. Last line: I2C_JUDGE PASS | FAIL <reasons>."""
import os, re, sys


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
    return why


def judge(d):
    rd = lambda f: open(os.path.join(d, f), errors="replace").read() if os.path.exists(os.path.join(d, f)) else ""
    why = speed(rd("i2c_100k.txt"), "100k") + speed(rd("i2c_400k.txt"), "400k")
    c1 = re.search(r"I2C_PG16 .*prediction: ([A-Za-z]+).*roll-over: ([A-Za-z]+)", rd("c1.txt"))
    if not c1 or c1.group(1) != "equal" or c1.group(2) == "equal":
        why.append("C1 %s" % (str(c1.groups()) if c1 else "missing"))
    c2 = re.search(r"I2C_HOLD SDA held low: detect (50:.*?); (.*)", rd("c2.txt"))
    if not c2 or any(("%02x" % a) in c2.group(1).split() for a in range(0x50, 0x58)) or "read failed" not in c2.group(2):
        why.append("C2 %s" % (str(c2.groups()) if c2 else "missing"))
    return "I2C_JUDGE " + ("PASS" if not why else "FAIL " + "; ".join(why))


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        import tempfile
        good = {"i2c_100k.txt": "I2C_DETECT 50: 50 51 52 53 54 55 56 57\nI2C_READ1 256 bytes vs fill: equal\nI2C_WRITE 256 bytes in 0.2 s (32 pages; NACKed polls 60)\nI2C_READ2 256 bytes vs written: equal\nI2C_CHIP array vs written: equal\n",
                "c1.txt": "I2C_PG16 chip array vs the 8-byte page roll-over prediction: equal; vs a 16-byte write without roll-over: DIFFERENT at 8 bytes, first 0x10\n",
                "c2.txt": "I2C_HOLD SDA held low: detect 50: -- -- -- -- -- -- -- --; read failed: read 0x00: no ACK in 25 ms\n"}
        good["i2c_400k.txt"] = good["i2c_100k.txt"]
        res = []
        for name, mut in (("good", None), ("read2 differs", ("i2c_400k.txt", "vs written: equal", "vs written: DIFFERENT at 1 bytes, first 0x05")),
                          ("c1 no roll", ("c1.txt", "prediction: equal", "prediction: DIFFERENT")), ("c2 answers", ("c2.txt", "50: --", "50: 50"))):
            d = tempfile.mkdtemp()
            for f, t in good.items():
                if mut and f == mut[0]:
                    t = t.replace(mut[1], mut[2], 1)
                open(os.path.join(d, f), "w").write(t)
            res.append((name, judge(d)))
        ok = res[0][1] == "I2C_JUDGE PASS" and all(r.startswith("I2C_JUDGE FAIL") for _, r in res[1:])
        print("I2C_SELFTEST %s %s" % ("PASS" if ok else "FAIL", res if not ok else len(res)))
        sys.exit(0 if ok else 1)
    print(judge(sys.argv[1]))
