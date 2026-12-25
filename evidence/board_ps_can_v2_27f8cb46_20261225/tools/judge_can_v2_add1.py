# ps_hosts CAN v2 ADD1 판정기: 대조군 C1(칩 125, PS 250, 프레임 하나)과 C2(칩 멈춤)만 보드 기록(c1.txt, c2.txt)에서 읽어 PASS/FAIL 을 내는 도구(본 측정은 첫 실행 그대로)
"""usage: judge_can_v2_add1.py <03_logs dir> | --selftest
C1: the CAN_C1_VERDICT line starts with DIFFERS (a host time limit counts as "DIFFERS: the chip got no ACK"),
and the chip was stopped (no CAN_ADD1_CLEANUP failure, no CAN_ADD1_STOP). C2 (chip stopped): tx error counter
above 0 after one frame, as in judge_can_v2.py. Last line: CAN_ADD1_JUDGE PASS | FAIL."""
import os, re, sys


def judge(d):
    rd = lambda f: open(os.path.join(d, f), errors="replace").read() if os.path.exists(os.path.join(d, f)) else ""
    why = []
    c1 = rd("c1.txt")
    m = re.search(r"^CAN_C1_VERDICT (\S+)", c1, re.M)
    if not m or m.group(1) != "DIFFERS:":
        why.append("C1 did not separate: %s" % (m.group(0) if m else "verdict missing"))
    for tag, t in (("C1", c1), ("C2", rd("c2.txt"))):
        bad = [l for l in t.splitlines() if l.startswith(("CAN_ADD1_CLEANUP", "CAN_ADD1_STOP"))]
        if bad:
            why.append("%s %s" % (tag, bad[0]))
    m = re.search(r"after 1 s state (\S+) berr tx (\S+) rx (\S+)", rd("c2.txt"))
    if not m or not m.group(2).isdigit() or int(m.group(2)) == 0:
        why.append("C2 tx error count not above 0: %s" % (str(m.groups()) if m else "missing"))
    return "CAN_ADD1_JUDGE " + ("PASS" if not why else "FAIL " + "; ".join(why))


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        import tempfile
        good = {"c1.txt": "CAN_C1 one chip -> PS frame id 00000226: fifo_write ok; PS recv NOTHING; chip record status 0x85; chip TXREQ 1 TEC 8 REC 0 STATE 0 OVR 0\n"
                          "CAN_SUMMARY 0/1 frames right; state ERROR-ACTIVE berr tx 0 rx 8\n"
                          "CAN_C1_VERDICT DIFFERS: chip record status 0x85, PS NOTHING; PS before state ERROR-ACTIVE berr tx 0 rx 0\n",
                "c2.txt": "CAN_NOACK one PS frame with the chip stopped (send timeout): before state ERROR-ACTIVE berr tx 0 rx 0; after 1 s state ERROR-PASSIVE berr tx 128 rx 0\n"}
        res = []
        for name, mut in (("good", None), ("time limit", ("c1.txt", "DIFFERS: chip record status 0x85, PS NOTHING", "DIFFERS: the chip got no ACK (TIME LIMIT 5 s)")),
                          ("c1 same", ("c1.txt", "CAN_C1_VERDICT DIFFERS: chip record status 0x85, PS NOTHING", "CAN_C1_VERDICT SAME: the frame went through")),
                          ("c1 not stopped", ("c1.txt", "CAN_SUMMARY", "CAN_ADD1_CLEANUP stop failed: TIME LIMIT 5 s\nCAN_SUMMARY")),
                          ("c2 zero", ("c2.txt", "after 1 s state ERROR-PASSIVE berr tx 128", "after 1 s state ERROR-ACTIVE berr tx 0")),
                          ("c1 missing", ("c1.txt", "CAN_C1_VERDICT", "XX"))):
            d = tempfile.mkdtemp()
            for f, t in good.items():
                if mut and f == mut[0]:
                    t = t.replace(mut[1], mut[2], 1)
                open(os.path.join(d, f), "w").write(t)
            res.append((name, judge(d)))
        ok = all(r == "CAN_ADD1_JUDGE PASS" for _, r in res[:2]) and all(r.startswith("CAN_ADD1_JUDGE FAIL") for _, r in res[2:])
        print("CAN_ADD1_SELFTEST %s %s" % ("PASS" if ok else "FAIL", res if not ok else len(res)))
        sys.exit(0 if ok else 1)
    print(judge(sys.argv[1]))
