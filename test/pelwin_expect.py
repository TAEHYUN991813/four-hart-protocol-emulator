# i2c_target_pelwin 펌웨어에서 호스트가 바이트를 바르게 읽는 N 창을 시험 전에 모델 매개변수로 계산하는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""Expected N window of firmware/i2c_target_pelwin.pe, computed before any run.

Usage: python3 test/pelwin_expect.py      (prints the windows of the modes of test_i2c_pelwin)

Model (all times in ns, measured from the SCL fall F_i that starts clock i of a byte):
  - The controller of test_i2c_pelwin keeps a fixed SCL shape: LOW from each fall to the rise,
    HIGH from the rise to the next fall, period T = LOW + HIGH. It reads SDA at one instant
    it chooses, the SCL rise + t_read (0 < t_read < HIGH). Bit i is read at F_i + LOW + t_read;
    the previous bit at F_i - HIGH + t_read.
  - The target puts bit 1 (bit 7 of the byte) by shout.od at F_1 + d_shout. For bits 2 to 8
    the launcher puts the change at the predicted SCL fall F_i plus off(N) = (N - 16) * 4
    system clocks (the launcher compensates its own latency: the change is at F_i + off within
    one clock, test/test_v2_c1.py). With the fixed-time control firmware bits 2 to 8 are put by
    shout.od at F_i + d_shout as well, whatever N is.
  - Open drain: a change to 0 (pull) reaches the host at once; a change to 1 (release) reaches
    the host's input threshold only t_rise later, the pull-up RC charging the bus to 0.7 VDD:
    t_rise = Rp * Cb * ln(1 / 0.3). The two edges are computed separately.
  - A bit equal to the bit before it makes no change on the bus and sets no bound.

Expected window: for each N the SDA change for bit i happens at (predicted SCL fall before
bit i) + (N - 16) * 4 clocks (+ t_rise for a release). The byte reads correctly when, for every
launched bit, the change comes after the host has read the previous bit (previous SCL rise +
t_read) and before the host reads this bit (this SCL rise + t_read). So the window's low end is
the first N whose change is later than the previous read instant, the high end the last N whose
change is before this bit's read instant. This window is "the host's read instant, found to 4
clocks": with pulls and releases in the byte, the low end is set by a pull,
    off(N) > t_read - HIGH,
and the high end by a release,
    off(N) + t_rise < LOW + t_read.
Only N = 0 to 31 exist (off -64 to +60 clocks, -1280 to +1200 ns), so an end beyond them is
clamped and does not measure anything; the report says which ends are measured.
The test accepts a measured end within TOL_N (one N = 4 clocks) of the expected one.
"""
import math

CLK_NS = 20                 # system clock 50 MHz
STEP_CLK = 4                # off(N) = (N - 16) * STEP_CLK clocks
N_RANGE = range(32)         # GPI ui_in[7:3]
TOL_N = 1
VIH = 0.7                   # input threshold of the host, fraction of VDD (UM10204 VIH)
D_SHOUT = (60, 400)         # SCL fall to the shout.od change: synchronizer and a few ticks (bounds)

# The bytes the sweep reads (registers 0 to 2): every one has pulls and releases in bits 2 to 8.
PATTERN = (0xA5, 0x5A, 0xC3)


def rise_ns(rp_ohm, cb_f, vih=VIH):
    """Release to the host's threshold: Rp * Cb * ln(1 / (1 - VIH)), in ns."""
    return rp_ohm * cb_f * math.log(1.0 / (1.0 - vih)) * 1e9


# Per mode: the controller's SCL shape (test_i2c.CTL_SHAPE), its read instant after the rise,
# and the pull-up of the bus. tr (0.3 to 0.7 VDD = 0.847 RC) is 186 ns at Fm and 796 ns at Sm,
# below the UM10204 maximums (300 ns, 1000 ns).
MODES = {
    "Fm": dict(low=1300, high=1200, t_read=120, rp=2200, cb=100e-12),
    "Sm": dict(low=5300, high=4700, t_read=4020, rp=4700, cb=200e-12),
}


def params(mode):
    p = dict(MODES[mode])
    p["t_rise"] = rise_ns(p["rp"], p["cb"])
    p["period"] = p["low"] + p["high"]
    return p


def off_ns(n):
    return (n - 16) * STEP_CLK * CLK_NS


def bits(byte):
    """Bits 1 to 8 as sent, MSB first."""
    return [(byte >> (7 - k)) & 1 for k in range(8)]


def byte_ok(byte, p, n=None, d_shout=D_SHOUT[0]):
    """True when the host reads `byte` right. n: the launch offset of firmware i2c_target_pelwin;
    None: the fixed-time control (bits 2 to 8 by shout.od at d_shout after the fall)."""
    lo = p["t_read"] - p["high"]           # the previous bit's read instant, from F_i
    hi = p["low"] + p["t_read"]            # this bit's read instant, from F_i
    prev = 0                               # before bit 1: the ACK (own or host's) holds SDA low
    for i, b in enumerate(bits(byte), start=1):
        if b != prev:
            t = d_shout if (i == 1 or n is None) else off_ns(n)
            if b:
                t += p["t_rise"]
            if not lo < t < hi:
                return False
        prev = b
    return True


def window(mode, pattern=PATTERN, control=False):
    """(list of N read right for every byte of pattern, low end, high end, low measured, high measured)."""
    p = params(mode)
    if control:
        ok = [n for n in N_RANGE
              if all(byte_ok(v, p, None, d) for v in pattern for d in D_SHOUT)]
    else:
        ok = [n for n in N_RANGE
              if all(byte_ok(v, p, n, d) for v in pattern for d in D_SHOUT)]
    if not ok:
        return ok, None, None, False, False
    assert ok == list(range(ok[0], ok[-1] + 1)), f"window not contiguous: {ok}"
    return ok, ok[0], ok[-1], ok[0] > N_RANGE[0], ok[-1] < N_RANGE[-1]


def bounds(mode):
    """The two bounds on off in ns and their distance to the nearest N step."""
    p = params(mode)
    b_lo = p["t_read"] - p["high"]
    b_hi = p["low"] + p["t_read"] - p["t_rise"]

    def to_step(x):
        return min(abs(x - off_ns(n)) for n in N_RANGE)

    return b_lo, b_hi, to_step(b_lo), to_step(b_hi)


def describe(mode):
    p = params(mode)
    ok, lo, hi, mlo, mhi = window(mode)
    b_lo, b_hi, d_lo, d_hi = bounds(mode)
    cok = window(mode, control=True)[0]
    return (f"{mode}: LOW {p['low']} ns HIGH {p['high']} ns (T {p['period']} ns = {p['period'] / CLK_NS:g} clocks), "
            f"t_read {p['t_read']} ns, t_rise {p['t_rise']:.1f} ns (Rp {p['rp']} ohm, Cb {p['cb'] * 1e12:g} pF); "
            f"bounds on off: > {b_lo:.1f} ns (pull, {d_lo:.1f} ns from a step), "
            f"< {b_hi:.1f} ns (release, {d_hi:.1f} ns from a step); "
            f"window N = {lo}..{hi} (low end {'measured' if mlo else 'clamped'}, "
            f"high end {'measured' if mhi else 'clamped'}); "
            f"control: {'all N right' if cok == list(N_RANGE) else 'no N right' if not cok else cok}")


if __name__ == "__main__":
    print(f"clock {CLK_NS} ns, off(N) = (N - 16) * {STEP_CLK} clocks, pattern {[hex(v) for v in PATTERN]}, "
          f"tolerance +-{TOL_N} N at each end")
    for m in MODES:
        print(describe(m))
