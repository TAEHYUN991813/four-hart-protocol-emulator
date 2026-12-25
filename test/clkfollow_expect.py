# clkfollow_tx 펌웨어 응답 프레임의 기대 에지 시각과 오차 한계를 시험 전에 계산하는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""Expected response edges of firmware/clkfollow_tx.pe and their error bounds, written before any run.

Usage: python3 test/clkfollow_expect.py      (prints the nine cases of test_clkfollow)

Setup of test_clkfollow: the host drives REF_EDGES = 65 rising edges (64 periods) on P4 at
t_n = t_0 + round(n P CLK_PS) ps, 50 % high, then holds P4 low. The firmware answers on P5 with
64 bits 1010..., bit j on tick j + 2 after the last reference edge, so frame edge j is tick
i = j + 2 (i = 2 to 65), rising for even j.

Ideal time of edge i: t_last + i P + C, C = CENTRE_CLK = 10 clocks, derived from the instruction
timing (firmware/clkfollow_tx.pe header, src/pe_core.v, src/pe_tickgen.v, src/project.v), not
fitted:
  - P4 changes at t (clocks). pins_m samples it at edge a = ceil(t), pins_s shows it in clock
    a + 1 (two flip-flops, src/project.v 45-58); u = a - t in [0, 1).
  - The hart runs every second clock (slot). waitp.to REF, 1 passes in the first hart clock
    c >= a + 1: c = a + 1 + b1, b1 in {0, 1} (the hart's slot parity against a).
  - jz (c + 2, not taken), tfn (c + 4): the start of the generator registers at edge s = c + 5.
  - Tick i is pending from edge s + T_i, T_i = i N + floor(i k / 256) = i P' - phi_i,
    P' = N + k / 256, phi_i in [0, 1) (src/pe_tickgen.v: period 1 is N, acc starts at k).
  - twait.f passes in the first hart clock c' >= s + T_i: c' = s + T_i + b2, b2 in {0, 1}
    (the hart clocks and s have opposite parity, so b2 = 1 exactly when T_i is even).
  - shout runs in c' + 2 and the pad register changes at edge c' + 3 (pin_out is registered
    from the hart's next value, src/pe_core.v 990-1000; tb.v has no delay).
  So edge i = t + i P' + 9 + u + b1 + b2 - phi_i, with u + b1 in [0, 2) and b2 - phi_i in (-1, 1]:
  centre t + i P' + 10, at most 2 clocks off it (strictly below 2 but for an edge on a clock
  edge, then 2): 1 clock of twait.f (docs/tickgen.md "Precision seen by a hart": +-1 clock)
  and 1 clock of the anchor (the synchronizer phase and the hart slot at the edge wait).

Error bound of edge i (residual r_i = edge_i - (t_last + i P + C)):
    |r_i| <= EPS_READ i + JIT_TWAIT + JIT_ANCHOR = i / 16 + 1 + 1
  EPS_READ = 1/16 clock per period: the error of one pelper read (docs/architecture.md "A rate
  made of one read keeps the error of that read, up to 1/16 clock per period"). The note on a
  reference of a whole number of clocks (up to 8/256 off) applies only to integer periods; none
  of the nine is one, and 8/256 < 1/16 in any case (INT_NOTE is added to EPS_READ only for an
  integer period). pel_model() below follows the estimator arithmetic of src/pe_pel.v for the
  intervals the bench makes and gives the read error per case for every phase of t_0 (printed;
  a check of EPS_READ, not part of the bound).

Negative control (k = 0, only N): P'_c = N = floor(P) (the estimate is within 1/16 of P and no
case has its fraction within 1/16 of an integer, checked below), so
    r_i = -f i + (jitter in (-2, 2)),  f = P - floor(P).
It exceeds the bound surely when f i - 2 > i / 16 + 2, i.e. i > 4 / (f - 1/16) (I_SURE), and
at the centre from i > 2 / (f - 1/16) (I_CENTRE). The frame is 64 bits long so that I_SURE is
inside it (last i = 65) for 38.148 clocks (f = 0.148, I_SURE = 47); a 16-bit frame (last i = 17)
would not reach it.
"""
import math

CLK_PS = 20000
CENTRE_CLK = 10             # fixed offset of edge i from t_last + i P (derivation above)
JIT_TWAIT = 1               # docs/tickgen.md: +-1 clock around the centre
JIT_ANCHOR = 1              # synchronizer phase [0, 1) + hart slot {0, 1}: [0, 2) around 1
EPS_READ = 1 / 16           # docs/architecture.md: one read, up to 1/16 clock per period
INT_NOTE = 8 / 256          # docs/architecture.md: a whole-number period may stay 8/256 off
REF_EDGES = 65              # 64 reference periods
FW_EDGES = 45               # the read of the firmware follows the 45th rising edge: 5 for the new start, then EDGES = 40
FW_SEEN = [1, 3, 5] + list(range(6, FW_EDGES + 1))   # the rising edges the launcher sees (it looks away over 2 and 4)
FRAME_BITS = 64
FIRST_TICK = 2              # bit j on tick j + 2
TICKS = [FIRST_TICK + j for j in range(FRAME_BITS)]
BASES = (37.4, 211.7, 1000.3)
SCALES = (0.98, 1.0, 1.02)
CASES = [round(b * s, 6) for b in BASES for s in SCALES]
# test_clkfollow_change: one program load per base, one burst per step, period base + step. The launcher keeps its
# estimate over the pause between two bursts; a step within -8..+7 clocks would be approached with the gain 1/16 only.
CHANGES = {37.4: (0, 7.5, 0, 3.2, 0, 1.1, 0), 211.7: (0, 7.5, 0, 3.2, 0, 1.1, 0), 1000.3: (0, 7.5, 0)}
# the control judges every burst after a step; both steps are well inside the launcher's window (+7.5 is not: the
# interval 8 clocks long restarts the estimate, and the control then answers like the firmware)
CHANGE_CTL = {211.7: (0, 5.5, 0, 3.2, 0)}


def is_integer(p):
    return abs(p - round(p)) < 1e-9


def eps(p):
    return EPS_READ + (INT_NOTE if is_integer(p) else 0.0)


def bound(i, p):
    return eps(p) * i + JIT_TWAIT + JIT_ANCHOR


def frac(p):
    return p - math.floor(p)


def control_i(p):
    """(I_CENTRE, I_SURE): first tick i at which the k = 0 control exceeds the bound at its
    centre, and from which it exceeds it for every jitter."""
    f = frac(p)
    assert EPS_READ < f < 1 - EPS_READ, f"{p}: fraction {f} within 1/16 of an integer"
    g = f - EPS_READ
    return (math.floor((JIT_TWAIT + JIT_ANCHOR) / g) + 1,
            math.floor(2 * (JIT_TWAIT + JIT_ANCHOR) / g) + 1)


def ref_times_ps(p, t0_ps):
    return [t0_ps + round(n * p * CLK_PS) for n in range(REF_EDGES)]


def pel_model(p, t0_ps, kept=None, seen=None):
    """Estimate per (in 1/256 clock) at the read, the arithmetic of src/pe_pel.v on the intervals of the
    sampled edges a_n = ceil(t_n) the launcher sees (FW_SEEN): gain 1/4 for 8 updates then 1/16, round term
    +8, consistent -8..+7; the first long interval keeps per, a second one or a short one starts again.
    kept: the estimate an earlier reference left (None after a soft reset); the first edge follows a pause."""
    a = [-(-t // CLK_PS) for t in ref_times_ps(p, t0_ps)]
    a = [a[n - 1] for n in (seen or FW_SEEN)]
    per, age, gap = kept, 31, kept is not None
    for iv in (y - x for x, y in zip(a, a[1:])):
        d = iv - (per >> 8) if per is not None else 0
        if per is None or d < -8 or (d > 7 and gap):
            per, age, gap = iv * 256, 0, d > 7
        elif d > 7:
            gap = True
        else:
            err = d * 256 - (per & 255) + 8
            per += (err >> 2) if age < 8 else (err >> 4)
            age, gap = min(age + 1, 31), False
    return per


def pel_range(p, phases=200):
    """min and max of (per / 256 - P) over t_0 phases in [0, 1) clock."""
    errs = [pel_model(p, 1_000_000 + round(q * CLK_PS / phases)) / 256 - p for q in range(phases)]
    return min(errs), max(errs)


def model_edges(t_last_clk, n, k, h):
    """Frame edge times (clocks) by the timing chain of the docstring. h: parity of the hart
    clocks (0 or 1)."""
    a = math.ceil(t_last_clk)
    c = a + 1 + ((h - (a + 1)) % 2)
    s = c + 5
    out = []
    for i in TICKS:
        t_i = i * n + (i * k) // 256 if 0 < k < 256 else i * n
        c2 = s + t_i + ((h - (s + t_i)) % 2)
        out.append(c2 + 3)
    return out


def judge(ref_ps, events, p):
    """events: [(ps, level)] of P5 from the run. Returns (list of (i, residual, bound), problems)."""
    probs = []
    if len(events) != FRAME_BITS:
        probs.append(f"{len(events)} edges on P5, expected {FRAME_BITS}")
    lv = [v for _, v in events]
    want = [1 - j % 2 for j in range(len(events))]
    if lv != want:
        probs.append(f"levels {lv[:8]}..., expected 1, 0, 1, ...")
    t_last = ref_ps[-1] / CLK_PS
    rows = []
    for (ps, _), i in zip(events, TICKS):
        r = ps / CLK_PS - (t_last + i * p + CENTRE_CLK)
        rows.append((i, r, bound(i, p)))
    return rows, probs


def describe(p):
    lo, hi = pel_range(p)
    ic, isure = control_i(p)
    b = [bound(i, p) for i in (TICKS[0], 17, TICKS[-1])]
    return (f"P {p} clocks (N {math.floor(p)}, k/256 {frac(p) * 256:.1f}/256): bound |r_i| <= i/16 + 2 "
            f"(i = 2: {b[0]:.3f}, i = 17: {b[1]:.3f}, i = 65: {b[2]:.3f} clocks); "
            f"pel model read error {lo:+.4f}..{hi:+.4f} clock (EPS_READ {EPS_READ:.4f}); "
            f"control k = 0: drift -{frac(p):.3f} clock per period, exceeds at the centre from i = {ic}, "
            f"surely from i = {isure}" + (" (beyond the frame)" if isure > TICKS[-1] else ""))


if __name__ == "__main__":
    print(f"clock {CLK_PS} ps, centre offset {CENTRE_CLK} clocks, frame ticks {TICKS[0]}..{TICKS[-1]}, "
          f"bound |r_i| <= {EPS_READ:g} i + {JIT_TWAIT} + {JIT_ANCHOR}")
    for p in CASES:
        print(describe(p))
