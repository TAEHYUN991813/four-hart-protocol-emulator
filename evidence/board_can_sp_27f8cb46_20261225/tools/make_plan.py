# CAN 시험의 설정 72개(비트 길이 12가지, 길이마다 제어기 설정 여섯)를 펌웨어 파일의 해시를 씨로 뽑는 도구
"""usage: python3 make_plan.py [rehearsal | other] > plan.tsv
A setting is (brp, ts1, ts2, sjw) in time quanta (register value + 1) of a controller clocked with 46.875 MHz. Pool: bit length q = brp * (1 + ts1 + ts2) clocks
of the controller from 135 to 468 (347 to 100 kbit/s), 8 to 25 quanta a bit, brp 10 or more, ts2 2 or more, sjw up to 4 and up to ts2, read point at 50 to 88 % of the
bit, ts1 >= sjw + 1 + (quanta a bit) / 8 rounded up (so that a late acknowledge can move the read point by the whole jump width). Left out: every bit length that was
measured before (8 settings of the development, 24 of the last rehearsal), and the multiples of 15 clocks: there a bit is a whole number of ticks of the chip, both
clocks come from one PLL, and 100 searches would be one search repeated 100 times. The range of q is cut into 12 equal bands; one q with at least 12 settings is
drawn from each, then six settings of that q."""
import hashlib, os, random, sys
DEV = [(15, 6, 3, 2), (10, 13, 8, 2), (25, 7, 8, 4), (16, 12, 2, 2), (43, 6, 3, 3), (12, 14, 4, 3), (24, 5, 3, 1), (18, 13, 4, 4)]
OTHER = [(12, 8, 3, 3), (10, 11, 3, 3), (19, 6, 2, 2), (17, 8, 2, 1), (10, 13, 5, 4), (19, 6, 4, 1), (21, 5, 5, 2), (14, 11, 5, 3),
         (16, 7, 8, 2), (21, 8, 4, 4), (19, 8, 6, 3), (13, 14, 8, 1), (19, 10, 5, 4), (25, 7, 5, 3), (19, 11, 6, 4), (25, 7, 6, 2),
         (23, 10, 5, 3), (47, 4, 3, 1), (17, 14, 8, 3), (25, 7, 8, 2), (53, 5, 2, 2), (23, 14, 4, 2), (26, 12, 4, 3), (31, 11, 3, 2)]
USED = {b * (1 + t1 + t2) for b, t1, t2, s in DEV + OTHER}
HERE = os.path.dirname(os.path.abspath(__file__))
def pool(q):
    out = []
    if q % 15 == 0 or q in USED: return out
    for nq in range(8, 26):
        if q % nq or q // nq < 10: continue
        for ts2 in range(2, 9):
            ts1 = nq - 1 - ts2
            for sjw in range(1, min(4, ts2) + 1):
                if ts1 <= 16 and 0.5 <= (1 + ts1) / nq <= 0.88 and ts1 >= sjw + 1 + -(-nq // 8): out.append((q // nq, ts1, ts2, sjw))
    return out
def plan():
    r = random.Random(hashlib.sha256(open(os.path.join(HERE, "can_ack_auto.pe"), "rb").read()).hexdigest()); rows = []
    for k in range(12):
        lo, hi = 135 + 334 * k // 12, 135 + 334 * (k + 1) // 12
        q = r.choice([x for x in range(lo, hi) if len(pool(x)) >= 12]); rows += r.sample(pool(q), 6)
    return rows
if __name__ == "__main__":
    rows = {"": plan, "rehearsal": lambda: DEV, "other": lambda: OTHER}[" ".join(sys.argv[1:])]()
    print("# n\tbrp\tts1\tts2\tsjw\tkbit/s\tbit (ticks of 40 ns)\tquantum (ticks)\tread point (ticks)\tjump width (ticks)")
    for i, (brp, ts1, ts2, sjw) in enumerate(rows):
        tq = brp * 8 / 15; nq = 1 + ts1 + ts2; print("%d\t%d\t%d\t%d\t%d\t%.1f\t%.2f\t%.2f\t%.2f\t%.2f" % (i, brp, ts1, ts2, sjw, 46875 / (brp * nq), nq * tq, tq, (1 + ts1) * tq, sjw * tq))
