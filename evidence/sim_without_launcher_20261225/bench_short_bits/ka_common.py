# 짧은 비트 시험의 공통 부분: G474 가 VCP 로 내보내는 줄을 읽고, 칩이 찾은 창의 양 끝(lo, hi)과 호스트의 설정(T, S) 사이의 관계를 계산하는 함수
"""A setting (T, S): one SPI bit lasts T ticks of 144 MHz, MISO is read S ticks after the SCK fall.

The chip reports lo and hi, the first and the last launch offset (in its 20 ns clocks, from the SCK
fall at which the bit is due) that the host read right. The bit has to be there when the host reads it, and the
bit before it must stay until the host has read that one, one period earlier. So, with RHO clocks
per tick and one constant for each end (the delays of wires, pads and the host's reading path):
    lo = RHO * (S - T) + c_lo        hi = RHO * S + c_hi
The two constants come from 64 searches with open settings; nothing else is fitted.
"""
import hashlib, re

RHO = 50 / 144                       # chip clocks per host tick: 50 MHz against 144 MHz, both from crystals
TOL = 2.5                            # clocks (50 ns): a trial matches when both ends are this close to the straight line
SLOPE_TOL = 0.01                     # over all trials, the ends follow the setting with a slope of 1 within this
T_MIN, T_MAX = 56, 103              # 2.57 to 1.40 MHz
S_LOW, S_END = 40, 16                # first reading moment, and the ticks between the last one and the end of the bit
SCK_SPEED = 3                        # speed setting of the host's SCK pin (g474_fast/main_ka.c)


def s_range(t):
    """the reading moments used with period t (g474_fast/ka_core.h S_LOW, S_END)"""
    return S_LOW, t - S_END


def near_rise(t, s):
    """reading moments not used: from 4 ticks before to 10 ticks after the host's own SCK rise (ka_core.h near_rise)"""
    return -8 <= 2 * s - t <= 20


def allowed(t, s):
    return T_MIN <= t <= T_MAX and s_range(t)[0] <= s <= s_range(t)[1] and not near_rise(t, s)


def open_settings():
    """64 different open settings, evenly spaced in the list of all settings that can be drawn (sorted by period, then reading moment)"""
    a = [(t, s) for t in range(T_MIN, T_MAX + 1) for s in range(s_range(t)[0], s_range(t)[1] + 1) if allowed(t, s)]
    return [a[(2 * i + 1) * len(a) // 128] for i in range(64)]


def s8(v):
    return v - 256 if v > 127 else v


def constants(rows):
    """rows of (T, S, lo, hi) -> (c_lo, c_hi), the means, rounded to 0.01 clock"""
    n = len(rows)
    return (round(sum(lo - RHO * (s - t) for t, s, lo, hi in rows) / n, 2),
            round(sum(hi - RHO * s for t, s, lo, hi in rows) / n, 2))


def errors(setting, lo, hi, c):
    """distance of the two ends from the line of a setting, in chip clocks"""
    t, s = setting
    return lo - (RHO * (s - t) + c[0]), hi - (RHO * s + c[1])


def matches(setting, lo, hi, c):
    return all(abs(e) <= TOL for e in errors(setting, lo, hi, c))


def slopes(rows):
    """rows of (T, S, lo, hi) -> least-squares slopes of hi on S and of lo on S - T; 1 means clock for clock"""
    def fit(x, y):
        mx, my = sum(x) / len(x), sum(y) / len(y)
        return sum((a - mx) * (b - my) for a, b in zip(x, y)) / sum((a - mx) ** 2 for a in x)
    return fit([RHO * s for t, s, lo, hi in rows], [r[3] for r in rows]), fit([RHO * (s - t) for t, s, lo, hi in rows], [r[2] for r in rows])


def guess(lo, hi, c):
    """the setting that the chip's answer stands for, in ticks: (T, S)"""
    s = (hi - c[1]) / RHO
    return round(s - (lo - c[0]) / RHO, 1), round(s, 1)


ID = re.compile(r"^KA ID CLK (HSE24|HSI16) TIMHZ 144000000 SCKSPEED (\d)$")
SPEED = re.compile(r"^KA SPEED (\d)$")
EDGE = re.compile(r"^KA EDGE T (\d+) R (\d+) S0 (\d+) N ([0-9a-f]{82}) ERR (\d+)$")
SET = re.compile(r"^KA (\d+) SET (\d+) (\d+)$")
SEAL = re.compile(r"^KA (\d+) SEAL ([0-9a-f]{64})$")
CHIP = re.compile(r"^KA (\d+) CHIP ([0-9a-f]{20}) HOST ([0-9a-f]{12}) ERR (\d+)$")
ENV = re.compile(r"^KA (\d+) ENV ([0-9a-f]{32}) USED (\d+) (\d+)$")
CONST = re.compile(r"^# [0-9.]+ PC CONST c_lo (-?[0-9.]+) c_hi (-?[0-9.]+) from (\d+) open settings$")
GUESS = re.compile(r"^# [0-9.]+ PC GUESS (\d+) T (-?[0-9.]+) S (-?[0-9.]+)$")


def chip_answer(m):
    """(lo, hi, offset, maps equal) of a CHIP line; the result read is 00, six bytes of the map, lo, hi, offset"""
    b = bytes.fromhex(m.group(2))
    return s8(b[7]), s8(b[8]), s8(b[9]), b[0] == 0 and b[1:7].hex() == m.group(3)


def open_envelope(m, seal):
    """((T, S) written in the envelope, does the hash fit) of an ENV line"""
    e = bytes.fromhex(m.group(2))
    return (e[12] << 8 | e[13], e[14] << 8 | e[15]), hashlib.sha256(e).hexdigest() == seal


def edge_at(m):
    """the first S (in ticks after the SCK fall) at which all 40 reads found the host's own SCK high, and the ticks between
    'never high' and 'always high' (0: no jitter seen)"""
    n = bytes.fromhex(m.group(4)); s0 = int(m.group(3))
    full = next((i for i, v in enumerate(n) if v == 40 and all(x == 40 for x in n[i:])), None)
    if full is None or full == 0:
        return None, None
    return s0 + full, sum(1 for v in n if 0 < v < 40)
