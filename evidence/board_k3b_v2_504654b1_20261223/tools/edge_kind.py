# K3b 훑기의 첫 회차에서 창 바깥의 틀린 비트를 네 가지(1 이 0 으로/0 이 1 로, 앞 비트 또는 뒤 비트와 다른 자리)로 나누는 분석 도구
import re, sys, glob
E = "".join(f"{x:08b}" for x in (0x00, 0xA5, 0x5A, 0xC3, 0x3C))
def rounds(p):
    return [[int(x, 16) for x in m.split()] for m in re.findall(r"R: ((?:[0-9a-f]{2} ){5})", open(p).read())]
def kind(r):
    b = "".join(f"{x:08b}" for x in r); k = dict(rise_late=0, fall_late=0, rise_early=0, fall_early=0, other=0)
    for i in range(8, 40):
        if b[i] == E[i]: continue
        prev, nxt = E[i - 1], E[i + 1] if i < 39 else E[i]
        late, early = b[i] == prev, b[i] == nxt                 # the host saw the bit before, or already the bit after
        if late and not early: k["rise_late" if E[i] == "1" else "fall_late"] += 1
        elif early and not late: k["fall_early" if E[i] == "1" else "rise_early"] += 1
        else: k["other"] += 1
    return k
if __name__ == "__main__":
    for br in (6, 7):
        fs = sorted(glob.glob(f"{sys.argv[1]}/run_sweep/br{br}_off_*.txt"), key=lambda p: int(p.split("_off_")[1][:-4]))
        for p in fs:
            r = rounds(p)
            if not r: continue
            k = kind(r[0]); acc = sum(1 for a, c in zip(r, r[1:]) if any(y & ~x for x, y in zip(a, c)))
            if any(k.values()): print(f"BR{br} off {p.split('_off_')[1][:-4]:>4}", " ".join(f"{x:02x}" for x in r[0]), {a: b for a, b in k.items() if b}, "rounds that regain a 1:", acc)
