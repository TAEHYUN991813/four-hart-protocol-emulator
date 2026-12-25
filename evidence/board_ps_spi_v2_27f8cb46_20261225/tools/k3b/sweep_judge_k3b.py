# K3b r4 의 DIFFERS 원인 판별: 고정 offset 펌웨어(pel_sweep)로 호스트가 훑은 창을 offset 마다 48 read 로 판정하고 r4 의 칩 탐색값·11-23 G6 창과 비교하는 도구(sub2, ADD5)
"""usage: sweep_judge_k3b.py <run_sweep dir> | --selftest | --one <file> <br>
Each file br<6|7>_off_<n>.txt holds the VCP output of one '6' or '7' at fixed offset n.
An offset passes when all 48 rounds read 00 a5 5a c3 3c (as the wiring check).
The window of a BR is the run of passing offsets that contains 0: lo is its lowest offset,
hi its highest. A gap (a failing offset inside) is printed and makes that end 'GAP'.
Prints per offset 'OFF BR6 -22 48/48', then per BR the window and two comparisons:
  R4  = the chip's own search in k3b_v2_504654b1_20261223_1222 (BR6 lo -24 hi +15, BR7 lo -46 hi +38), +-1 clock
  G6  = the host sweep of 2026-11-23 (BR6 -22 to +20 every clock; BR7 -44 to +40 on a 4-clock grid,
        so its ends are only known to lie in -48 < lo <= -44 and +40 <= hi < +44)
Last line: SWEEP_K3B <BR6 verdict> <BR7 verdict>, each MATCHES_R4, MATCHES_G6, NEITHER, BOTH or NOT_RUN."""
import glob, os, re, sys

N = 48
WANT = ["00", "a5", "5a", "c3", "3c"]
R4 = {6: (-24, 15), 7: (-46, 38)}
G6 = {6: ((-23, -21), (19, 21)), 7: ((-47, -44), (40, 43))}   # (lo range, hi range), inclusive; BR6 is G6's -22/+20 +-1


def rounds(text, br):
    line = re.compile(r"AUTO2 BR%d k=(\d\d) R:((?: [0-9a-f]{2}){5})" % br, re.I)
    reads = {int(k): r.lower().split() for k, r in line.findall(text)}
    if sorted(reads) != list(range(N)):
        return None
    return sum(1 for k in range(N) if reads[k] == WANT)


def window(res):
    if res.get(0) != N:
        return None, None, "0 does not pass"
    offs = sorted(res)
    lo = hi = 0
    for o in sorted((o for o in offs if o < 0), reverse=True):
        if res[o] == N: lo = o
        else: break
    for o in sorted(o for o in offs if o > 0):
        if res[o] == N: hi = o
        else: break
    note = []
    if any(res[o] == N for o in offs if o < lo): note.append("pass below lo (gap)")
    if any(res[o] == N for o in offs if o > hi): note.append("pass above hi (gap)")
    if lo == min(offs) and res[lo] == N: note.append("lo at the edge of the swept range")
    if hi == max(offs) and res[hi] == N: note.append("hi at the edge of the swept range")
    return lo, hi, "; ".join(note)


def judge_br(res, br, out):
    if not res:
        out.append("BR%d NOT_RUN" % br); return "NOT_RUN"
    for o in sorted(res):
        out.append("OFF BR%d %+d %s" % (br, o, "NOREAD" if res[o] is None else "%d/%d" % (res[o], N)))
    if any(v is None for v in res.values()):
        out.append("BR%d NOREAD at %s" % (br, [o for o in res if res[o] is None])); return "NOREAD"
    lo, hi, note = window(res)
    if lo is None:
        out.append("BR%d WINDOW NONE (%s)" % (br, note)); return "NEITHER"
    r4 = abs(lo - R4[br][0]) <= 1 and abs(hi - R4[br][1]) <= 1
    g6 = G6[br][0][0] <= lo <= G6[br][0][1] and G6[br][1][0] <= hi <= G6[br][1][1]
    out.append("BR%d WINDOW lo %+d hi %+d%s; R4 chip search lo %+d hi %+d -> %s; G6 11-23 -> %s" % (
        br, lo, hi, " (%s)" % note if note else "", R4[br][0], R4[br][1], "same" if r4 else "differs", "same" if g6 else "differs"))
    if note and "gap" in note:
        return "GAP"
    return {(True, True): "BOTH", (True, False): "MATCHES_R4", (False, True): "MATCHES_G6", (False, False): "NEITHER"}[(r4, g6)]


def judge(d):
    out, v = [], []
    for br in (6, 7):
        res = {}
        for f in glob.glob(os.path.join(d, "br%d_off_*.txt" % br)):
            o = int(re.search(r"_off_(-?\d+)\.txt$", f).group(1))
            res[o] = rounds(open(f, errors="replace").read(), br)
        v.append("BR%d %s" % (br, judge_br(res, br, out)))
    out.append("SWEEP_K3B " + " ".join(v))
    return out


def selftest():
    import tempfile
    def write(d, br, o, good):
        rd = WANT if good else ["00", "d2", "2d", "e1", "1e"]
        open(os.path.join(d, "br%d_off_%d.txt" % (br, o)), "w").write(
            "".join("AUTO2 BR%d k=%02d R: %s W: 00 a5 5a c3 3c\n" % (br, k, " ".join(rd)) for k in range(N)))
    ok = True
    for name, lo, hi, want in (("r4", -24, 15, "BR6 MATCHES_R4"), ("g6", -22, 20, "BR6 MATCHES_G6"), ("none", -30, 8, "BR6 NEITHER")):
        d = tempfile.mkdtemp()
        for o in list(range(-28, -17)) + [-10, 0, 5] + list(range(11, 25)):
            write(d, 6, o, lo <= o <= hi)
        last = judge(d)[-1]
        ok &= last.startswith("SWEEP_K3B " + want) and "BR7 NOT_RUN" in last
    d = tempfile.mkdtemp()
    for o in range(-28, 25): write(d, 6, o, -24 <= o <= 15 and o != -10)
    ok &= "GAP" in judge(d)[-1]
    print("SWEEP_SELFTEST %s" % ("PASS" if ok else "FAIL"))
    return ok


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(0 if selftest() else 1)
    if sys.argv[1] == "--one":   # --one <file> <br>: the count of right rounds of one file
        print(rounds(open(sys.argv[2], errors="replace").read(), int(sys.argv[3])))
        sys.exit(0)
    print("\n".join(judge(sys.argv[1])))
