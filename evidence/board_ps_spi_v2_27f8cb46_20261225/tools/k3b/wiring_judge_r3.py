# [r3 사본 12-23, ADD3] K3b v2 배선 확인 판정기: G474 명령 6 을 한 번 보낸 VCP 출력에서 48 개 read(main_autooff2.c 95 행 ROUNDS 48)가 모두 00 a5 5a c3 3c 인지 보는 도구
"""usage: wiring_judge.py <vcp.txt> | --selftest
Prints one line: WIRING PASS 48/48, WIRING FAIL k/48 (first bad round and bytes) or WIRING NOREAD.
The G474 firmware (main_autooff2.c) prints one line per round: 'AUTO2 BR6 k=NN R: b0 b1 b2 b3 b4 W: ...'."""
import re, sys

N = 48  # ROUNDS of fpga/zcu104_demo/g474_spi_master/main_autooff2.c line 95 (r3: was 32)

WANT = ["00", "a5", "5a", "c3", "3c"]
LINE = re.compile(r"AUTO2 BR6 k=(\d\d) R:((?: [0-9a-f]{2}){5})", re.I)


def judge(text):
    reads = {int(k): r.lower().split() for k, r in LINE.findall(text)}
    if len(reads) != N or sorted(reads) != list(range(N)):
        return "WIRING NOREAD (%d of %d rounds printed)" % (len(reads), N)
    bad = [k for k in range(N) if reads[k] != WANT]
    if not bad:
        return "WIRING PASS %d/%d" % (N, N)
    return "WIRING FAIL %d/%d right, first bad round %d read %s" % (N - len(bad), N, bad[0], " ".join(reads[bad[0]]))


def selftest():
    good = "".join("AUTO2 BR6 k=%02d R: 00 a5 5a c3 3c W: 00 a5 5a c3 3c\n" % k for k in range(N))
    one_bad = good.replace("k=17 R: 00 a5 5a c3 3c", "k=17 R: 00 d2 2d e1 1e")
    cases = [(good, "WIRING PASS"), (one_bad, "WIRING FAIL 47/48"), (good.split("\n", 5)[5], "WIRING NOREAD"), ("".join(good.splitlines(True)[:32]), "WIRING NOREAD"),
             ("AUTO2 BR6 k=%02d R: 00 ff 00 ff 00 W: 00 ff 00 ff 00\n" * 1 % 0, "WIRING NOREAD")]
    ok = all(judge(t).startswith(w) for t, w in cases)
    print("WIRING_SELFTEST %s (%d cases)" % ("PASS" if ok else "FAIL", len(cases)))
    return ok


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(0 if selftest() else 1)
    r = judge(open(sys.argv[1], errors="replace").read())
    print(r)
    sys.exit(0 if r.startswith("WIRING PASS") else 1)
