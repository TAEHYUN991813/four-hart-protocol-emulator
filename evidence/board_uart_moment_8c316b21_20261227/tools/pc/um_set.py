# 비트 시간에서 펄스 재기 프로그램(chip/uart_moment.pe)의 설정 20 바이트를 계산하는 모듈 (시뮬레이션, 보드, PC 가 같이 씀)
"""settings(tb, ...) gives the bytes for DATA_W at address 0. All times are in clocks of the chip (20 ns).

    python3 um_set.py <bit time in clocks> [name=value ...]      prints them as hex digits
"""
import sys
from fractions import Fraction
from math import ceil, floor

SPACE = 11      # shortest time from one start edge to the next one, in bit times: a character has 10


def settings(tb, burst=100, bmin=1, bmax=6, keep=3, tout=2, seed=0x5EED, answer=None):
    """tb: the bit time of the receiver as far as known. answer: the bit time of what comes back, if it is another one.
    burst: pulses in a burst. bmin, bmax: bursts for one length. keep: lengths in a row with only one kind of answer that
    end the search on one side. tout: how long to wait for the last answer of a burst, in units of 13.1 ms."""
    tb = Fraction(tb).limit_denominator(10 ** 6)
    ta = tb if answer is None else Fraction(answer).limit_denominator(10 ** 6)
    n = floor(ta)
    frac = (ta - n).limit_denominator(4095)
    if frac == 1:
        n, frac = n + 1, Fraction(0)
    k, m = (frac.numerator, frac.denominator) if frac else (0, 0)
    # waitp needs 2 to 5 clocks to see the edge, the first look comes 2 ticks after the twait and shows the pin 2 to 3 clocks ago
    first = floor((ta * 3 / 2 - 7) / 2 + Fraction(1, 2))
    space = ceil(SPACE * tb / 2)
    whole = round(tb * 256)
    for name, v, lo, hi in (("bit time", whole, 256 * 16, 0xFFFFFF), ("first look", first, 2, 0xFFFF), ("space", space, 1, 0xFFFF), ("burst", burst, 1, 255),
                            ("bmin", bmin, 1, 255), ("bmax", bmax, bmin, 255), ("keep", keep, 1, 255), ("tout", tout, 1, 255), ("seed", seed, 1, 0xFFFF)):
        if not lo <= v <= hi:
            raise ValueError("%s = %s is not in %d to %d" % (name, v, lo, hi))
    return bytes([whole >> 16, whole >> 8 & 255, whole & 255, first >> 8, first & 255, n >> 8, n & 255, k >> 8, k & 255, m >> 8, m & 255,
                  space >> 8, space & 255, burst, bmin, bmax, keep, tout, seed >> 8, seed & 255])


if __name__ == "__main__":
    kw = {a.split("=")[0]: (Fraction(a.split("=")[1]) if a.startswith("answer=") else int(a.split("=")[1], 0)) for a in sys.argv[2:]}
    print("".join("%02x" % b for b in settings(Fraction(sys.argv[1]), **kw)))
