# ps_hosts CAN v2 판정기(judge_can.py 의 새 이름 사본, 속도만 125·250): 보드 기록(can_125.txt, can_250.txt, c1.txt, c2.txt)의 CAN_* 줄을 등록 기준으로 읽어 PASS/FAIL 을 내는 도구
"""usage: judge_can.py <03_logs dir> [n] | --selftest
Per rate (125, 250): every CAN_TX and CAN_RX line OK, CAN_SUMMARY n*2 of n*2, state ERROR-ACTIVE,
berr tx 0 rx 0. C1 (chip 125 kbit/s, PS 250): fewer than all frames right, or a non-zero error
counter. C2 (chip stopped): tx error counter above 0 after one frame. Last line: CAN_JUDGE PASS | FAIL."""
import os, re, sys


def rate(text, tag, n):
    why = []
    bad = [l for l in text.splitlines() if l.startswith(("CAN_TX", "CAN_RX")) and not l.endswith("OK")]
    if bad:
        why.append("%s %d frame lines not OK (first: %s)" % (tag, len(bad), bad[0]))
    m = re.search(r"CAN_SUMMARY (\d+)/(\d+) frames right; state (\S+) berr tx (\S+) rx (\S+)", text)
    if not m:
        return why + [tag + " summary missing"]
    ok, tot, st, tx, rx = m.groups()
    if int(tot) != 2 * n or ok != tot:
        why.append("%s %s/%s right" % (tag, ok, tot))
    if st != "ERROR-ACTIVE" or tx != "0" or rx != "0":
        why.append("%s state %s berr %s/%s" % (tag, st, tx, rx))
    return why


def judge(d, n=20):
    rd = lambda f: open(os.path.join(d, f), errors="replace").read() if os.path.exists(os.path.join(d, f)) else ""
    why = rate(rd("can_125.txt"), "125", n) + rate(rd("can_250.txt"), "250", n)
    m = re.search(r"CAN_SUMMARY (\d+)/(\d+) frames right; state (\S+) berr tx (\S+) rx (\S+)", rd("c1.txt"))
    if not m or (m.group(1) == m.group(2) and m.group(4) == "0" and m.group(5) == "0"):
        why.append("C1 did not separate: %s" % (str(m.groups()) if m else "missing"))
    m = re.search(r"after 1 s state (\S+) berr tx (\S+) rx (\S+)", rd("c2.txt"))
    if not m or not m.group(2).isdigit() or int(m.group(2)) == 0:
        why.append("C2 tx error count not above 0: %s" % (str(m.groups()) if m else "missing"))
    return "CAN_JUDGE " + ("PASS" if not why else "FAIL " + "; ".join(why))


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        import tempfile
        ok_rate = "".join("CAN_TX %02d id 1 ide 0 dlc 1 -> PS got, chip status 0x81 OK\n" % k for k in range(2)) + \
                  "".join("CAN_RX %02d id 1 ide 0 dlc 1 -> chip status 0x01 OK\n" % k for k in range(2)) + \
                  "CAN_SUMMARY 4/4 frames right; state ERROR-ACTIVE berr tx 0 rx 0\n"
        good = {"can_125.txt": ok_rate, "can_250.txt": ok_rate,
                "c1.txt": "CAN_SUMMARY 0/4 frames right; state ERROR-PASSIVE berr tx 128 rx 0\n",
                "c2.txt": "CAN_NOACK one PS frame with the chip stopped: before state ERROR-ACTIVE berr tx 0 rx 0; after 1 s state ERROR-PASSIVE berr tx 128 rx 0\n"}
        res = []
        for name, mut in (("good", None), ("one bad", ("can_250.txt", "0x01 OK", "0x00 BAD")), ("counter", ("can_125.txt", "tx 0 rx 0", "tx 8 rx 0")),
                          ("c1 same", ("c1.txt", "0/4 frames right; state ERROR-PASSIVE berr tx 128", "4/4 frames right; state ERROR-ACTIVE berr tx 0")),
                          ("c2 zero", ("c2.txt", "after 1 s state ERROR-PASSIVE berr tx 128", "after 1 s state ERROR-ACTIVE berr tx 0"))):
            d = tempfile.mkdtemp()
            for f, t in good.items():
                if mut and f == mut[0]:
                    t = t.replace(mut[1], mut[2], 1)
                open(os.path.join(d, f), "w").write(t)
            res.append((name, judge(d, 2)))
        ok = res[0][1] == "CAN_JUDGE PASS" and all(r.startswith("CAN_JUDGE FAIL") for _, r in res[1:])
        print("CAN_SELFTEST %s %s" % ("PASS" if ok else "FAIL", res if not ok else len(res)))
        sys.exit(0 if ok else 1)
    print(judge(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 20))
