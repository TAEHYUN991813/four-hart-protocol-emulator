#!/usr/bin/env python3
# device 역할 skew sweep 결과(sweep.tsv)를 다시 판정해 "1 bit 밀림 = hold 통과" 를 가려내는 도구
#
# skew_run.sh 가 남긴 sweep.tsv 의 first_error 칸에는 "want AA BB CC DD got data EE FF GG HH" 가 적혀 있다.
# host 가 MISO 를 한 edge 늦게 읽으면 got 은 want 를 1 bit 오른쪽으로 민 값이 된다.
# 그 경우 MISO 는 샘플 edge 뒤에 바뀐 것이므로 hold 는 만족하고 setup 만 깨진 것이다.
#
# 분류: pass(전부 일치), late1(got == want >> 1), timeout, other(그 밖의 실패).
#
# 사용법: hold_judge.py <sweep.tsv | cocotb 로그> ...
#   cocotb 로그(test_device.py 의 kd240 sweep)는 "LAT spi586k N=.. read FAIL ... got [..]" 줄을 읽고,
#   기대값은 test_device.py 와 같은 규칙 [0x5A ^ n, 0xA5, 0x0F ^ n, 0xF0] 으로 만든다.
import re
import sys

PAT = re.compile(r"want ((?:[0-9a-f]{2} ?)+) got data ((?:[0-9a-f]{2} ?)+)")
SIM = re.compile(r"LAT spi586k N=(\d+) read (pass|FAIL).*got \[([^\]]*)\]")


def classify(ok, reps, err):
    if ok == reps:
        return "pass"
    if ok < 0 or "timeout" in err and "got data" not in err:
        return "timeout"
    m = PAT.search(err)
    if not m:
        return "other"
    want = int(m.group(1).replace(" ", ""), 16)
    got = int(m.group(2).replace(" ", ""), 16)
    nbytes = len(m.group(1).split())
    mask = (1 << (8 * nbytes)) - 1
    if got == (want >> 1):
        return "late1"
    # The first bit of the stream may carry the previous transfer's last level.
    if (got & (mask >> 1)) == ((want >> 1) & (mask >> 1)):
        return "late1*"
    return "other"


def sim_rows(path):
    """cocotb 로그를 (proto, N, ok, reps, err) 행으로 바꾼다. reps 는 1 이다."""
    with open(path, encoding="utf8", errors="replace") as f:
        for line in f:
            m = SIM.search(line)
            if not m:
                continue
            n = int(m.group(1))
            want = [0x5A ^ n, 0xA5, 0x0F ^ n, 0xF0]
            got = [int(x, 16) for x in m.group(3).replace("'", "").split(",") if x.strip()]
            ok = 1 if m.group(2) == "pass" else 0
            err = "" if ok else "want %s got data %s" % (" ".join(f"{b:02x}" for b in want),
                                                        " ".join(f"{b:02x}" for b in got))
            yield "spi", n, ok, 1, err


def tsv_rows(path):
    with open(path, encoding="utf8") as f:
        next(f)
        for line in f:
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 4:
                continue
            yield cols[0], int(cols[1]), int(cols[2]), int(cols[3]), (cols[4] if len(cols) > 4 else "")


def main(paths):
    for path in paths:
        print(f"# {path}")
        print("proto\tN\tok/reps\tclass\tnote")
        edges = {}
        rows = tsv_rows(path) if path.endswith(".tsv") else sim_rows(path)
        for proto, n, ok, reps, err in rows:
                cls = classify(ok, reps, err)
                note = err[:48] if cls not in ("pass",) else ""
                print(f"{proto}\t{n}\t{ok}/{reps}\t{cls}\t{note}")
                edges.setdefault(proto, []).append((n, cls))
        for proto, rows in edges.items():
            first_fail = next((n for n, c in rows if c in ("other", "late1", "late1*")), None)
            first_late = next((n for n, c in rows if c in ("late1", "late1*")), None)
            last_late = max((n for n, c in rows if c in ("late1", "late1*")), default=None)
            print(f"# {proto}: first non-pass N={first_fail}, late1 range N={first_late}..{last_late}")


if __name__ == "__main__":
    main(sys.argv[1:])
