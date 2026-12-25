# 정답을 아는 시험(SCK 상승 근처 자리 판)의 공통 부분: G474 가 VCP 로 내보내는 줄을 읽고, 칩이 찾은 창의 양 끝(lo, hi)과 호스트의 설정(T, S) 사이의 관계를 계산하는 함수
"""A setting (T, S): one SPI bit lasts T ticks of 144 MHz, MISO is read S ticks after the SCK fall.

The chip reports lo and hi, the first and the last launch offset (in its 20 ns clocks, from the SCK
fall at which the bit is due) that the host read right. The bit has to be there when the host reads it, and the
bit before it must stay until the host has read that one, one period earlier. So, with RHO clocks
per tick and one constant for each end (the delays of wires, pads and the host's reading path):
    lo = RHO * (S - T) + c_lo        hi = RHO * S + c_hi
The two constants come from 64 searches with open settings; nothing else is fitted.

This second test draws the hidden setting only from the zone the first test left out: S from 4 ticks before to
10 ticks after the host's own SCK rise (T / 2), where an ordinary SPI host reads. There the late end is expected to
come late (the SCK rise lifts the slowly rising MISO line), so the late end has an asymmetric window and only the
early end is held to the slope. The 64 open settings are the first test's list, unchanged (all outside the zone).
"""
import hashlib, re

RHO = 50 / 144                       # chip clocks per host tick: 50 MHz against 144 MHz, both from crystals
TOL = 2.5                            # clocks (50 ns): the early end of a matching trial is this close to its line
HI_TOL = (-2.5, 4.5)                 # clocks: the late end of a matching trial is between these two distances from its line (first instruction +4.0, changed to +4.5 before the stamp from the development data)
SLOPE_TOL = 0.01                     # over all trials (setting really used), the early end follows S - T with a slope of 1 within this
T_MIN, T_MAX = 128, 256
SCK_SPEED = 3                        # speed setting of the host's SCK pin (g474_ka/main_ka.c)


def s_range(t):
    """the reading moments used with period t (g474_ka/ka_core.h s_min, s_max)"""
    return max(48, t - 170), min(t - 16, 185)


def near_rise(t, s):
    """the zone: from 4 ticks before to 10 ticks after the host's own SCK rise, both ends included, T / 2 not rounded (ka_core.h near_rise)"""
    return -8 <= 2 * s - t <= 20


def outer(t, s):
    """the first test's outer range; a false envelope may hold any setting in it"""
    return T_MIN <= t <= T_MAX and s_range(t)[0] <= s <= s_range(t)[1]


def allowed(t, s):
    """the settings this test hides: in the outer range and in the zone"""
    return outer(t, s) and near_rise(t, s)


def first_allowed(t, s):
    """the first test's settings (outer range, outside the zone); the 64 open settings are taken from them"""
    return outer(t, s) and not near_rise(t, s)


def open_settings():
    """64 open settings: 8 periods, 8 reading moments each, from end to end of the range; a moment near the SCK rise moves to the nearest one that is used"""
    out = []
    for i in range(8):
        t = round(T_MIN + i * (T_MAX - T_MIN) / 7)
        a, b = s_range(t)
        for k in range(8):
            s = round(a + k * (b - a) / 7)
            out.append((t, min((x for x in range(a, b + 1) if first_allowed(t, x)), key=lambda x: abs(x - s))))
    return out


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
    el, eh = errors(setting, lo, hi, c)
    return abs(el) <= TOL and HI_TOL[0] <= eh <= HI_TOL[1]


def read_error(setting, lo, hi, c):
    """the read moment S estimated with the bit length T known, minus S, in ticks: (from the early end, from the late end).
    The early end gives S = T + (lo - c_lo) / RHO; the late end gives S = (hi - c_hi) / RHO (the first test's way)"""
    t, s = setting
    return (lo - c[0]) / RHO + t - s, (hi - c[1]) / RHO - s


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
