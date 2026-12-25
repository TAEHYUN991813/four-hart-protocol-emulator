# ps_hosts I2C v2 ADD1 의 시험 자료 생성과 자료 검사: 난수 발생기를 한 번 만들어 256 값을 뽑고(ps_i2c_board.py fill 의 결함 고침), 주소 비트 고정·반전·한 page 밀림을 가려낼 수 있는 자료인지 검사하는 모듈(보드와 PC 공용)
"""fill(seed): one random.Random(seed), 256 draws (ps_i2c_board.py lines 45-46 made a new generator per byte,
so its fill was one value repeated 256 times).
old_fill(seed): that defective generator, kept only for the self-test.
pattern_problems(data): [] if the pattern can tell address errors apart, otherwise the reasons:
  at least 100 distinct values; for each address bit b (0..7) the image read with b stuck at 0, stuck at 1, and
  inverted, and the image read one page (8 bytes) shifted, must each differ from data."""
import random

N = 256
PAGE = 8


def fill(seed):
    r = random.Random(seed)
    return [r.randrange(256) for _ in range(N)]


def old_fill(seed):
    return [random.Random(seed).randrange(256) for _ in range(N)]


def aliases():
    out = []
    for b in range(8):
        m = 1 << b
        out.append(("bit %d stuck 0" % b, lambda a, m=m: a & ~m))
        out.append(("bit %d stuck 1" % b, lambda a, m=m: a | m))
        out.append(("bit %d inverted" % b, lambda a, m=m: a ^ m))
    out.append(("shifted one page", lambda a: (a + PAGE) % N))
    return out


def pattern_problems(data):
    data = list(data)
    why = []
    if len(data) != N:
        return ["length %d, not %d" % (len(data), N)]
    if len(set(data)) < 100:
        why.append("%d distinct values (fewer than 100)" % len(set(data)))
    for name, f in aliases():
        if [data[f(a)] for a in range(N)] == data:
            why.append("%s reads the same pattern" % name)
    return why


def check_line(tag, data):
    p = pattern_problems(data)
    return "PATTERN_CHECK %s %s (%d distinct, %d alias images)" % (
        tag, "OK" if not p else "FAIL: " + "; ".join(p[:3]) + ("; ..." if len(p) > 3 else ""), len(set(data)), len(aliases()))


if __name__ == "__main__":
    import sys
    bad = 0
    for s in (1, 1001, 2, 1002, 3):
        l = check_line("fill(%d)" % s, fill(s))
        print(l)
        bad += "FAIL" in l
    b16 = fill(3 + 2000)[:16]
    print("PATTERN_CHECK C1 block fill(2003)[:16]: %d distinct of 16, first 8 vs last 8 %s" % (
        len(set(b16)), "differ in all 8" if all(x != y for x, y in zip(b16[:8], b16[8:])) else "SAME AT SOME BYTE"))
    bad += len(set(b16)) != 16 or not all(x != y for x, y in zip(b16[:8], b16[8:]))
    old = check_line("old_fill(1) (self-test, must FAIL)", old_fill(1))
    print(old)
    bad += "FAIL" not in old
    print("PATTERN_SELFTEST %s" % ("PASS" if not bad else "FAIL"))
    sys.exit(1 if bad else 0)
