# (개발용) SCK 핀의 상승 기울기가 창의 위 끝을 옮기는지 짝으로 견주는 도구: 읽는 순간이 SCK 상승과 가까운 열린 설정마다 핀 빠르기 3, 1, 0 을 번갈아 재고 끝 값의 차이를 찍음
# ka_loop.py 가 KA_DEV_SPEED=<설정 수> 일 때 부름
import collections, random, time
import ka_common as K


def run(ask, drain, note, n):
    r, tab, rows = random.Random(20261225), collections.defaultdict(lambda: collections.defaultdict(list)), []
    for i in range(n):
        t = r.randint(K.T_MIN, K.T_MAX); lo_s, hi_s = K.s_range(t)
        d = r.randint(-8, 14); s = min(max(t // 2 + d, lo_s), hi_s)
        for sp in r.sample((0, 1, 3), 3):
            if not ask("D%d" % sp, [K.SPEED]): return print("DEV no SPEED line", flush=True)
            m = ask("O%03d%03d" % (t, s), [K.SET, K.CHIP])
            if not m or m[1].group(4) != "0": print("DEV unreadable", t, s, sp, flush=True); drain(0.5); continue
            lo, hi, off, same = K.chip_answer(m[1])
            tab[sp][s - t / 2].append((lo - K.RHO * (s - t), hi - K.RHO * s)); rows.append((t, s, sp, lo, hi))
    for sp in (3, 1, 0):
        print("DEV SCK speed %d: S-T/2 -> mean of lo and hi minus the line [clocks]" % sp, flush=True)
        b = collections.defaultdict(list)
        for d, v in tab[sp].items(): b[int(d // 2) * 2] += v
        print("   " + "  ".join("%+d: %+.2f %+.2f (%d)" % (d, sum(x for x, y in b[d]) / len(b[d]), sum(y for x, y in b[d]) / len(b[d]), len(b[d])) for d in sorted(b)), flush=True)
