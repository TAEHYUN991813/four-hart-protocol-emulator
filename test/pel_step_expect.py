# 발사기(pe_pel) 추정기의 정수 모형으로, 멈춤 뒤 주기가 8 클럭 미만 바뀔 때의 예측 오차와 회복 edge 수를 시험 전에 계산하는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""Expected prediction errors of the launcher after a small period step, written before any run.

Usage: python3 test/pel_step_expect.py      (prints the cases of test/test_pel_step.py)

Model: the edge_hit block of src/pe_pel.v in integers (per 15.8, dph 6.8 signed, age, gap_q, the
lock flag), fed with the interval of every reference edge in clocks (tsl at the edge: the clocks
since the previous edge, held at 0x8000). The bench drives the reference on whole clocks, so the
intervals are exact integers and the model has no free parameter.

Prediction error of edge i + 1: e_i = floor(ph) - P after edge i, ph = per + dph (src/pe_pel.v
ph_int), P the interval the host really makes; positive means the predicted edge is late. A launch
at offset 0 changes its pin floor(ph) - 1 clocks after the cycle that follows the edge_hit cycle
of the edge it is anchored on (src/pe_pel.v header: + floor(ph) + off - LAT + 2), and the edge_hit
cycle is the second clock edge after the pin change of the reference (two flip-flops,
src/project.v), so a launch is e_i + LAUNCH_OFS clocks after the reference edge it aims at, with
LAUNCH_OFS = +0.5 for a reference that changes half a clock after a clock edge (that of the bench).

The case: lock at P0 = 100 clocks (soft reset, then LEARN_EDGES edges), PAUSE clocks without an
edge (the stale guard drops the lock; the first edge after it is a gap: the phase re-anchors, per
and age stay, the lock returns at once), then P0 + s clocks. While the error is above 1 clock the
launcher stays locked and err stays 0, so nothing tells the firmware or the host.

Workarounds (both give errors within 1 clock from the first launch, as computed here):
  soft reset:  the host soft-resets the chip in the pause; the launcher learns the new period from
               the start (per_v cleared, 32 consistent intervals to the lock).
  look away:   the firmware selects an idle pin (no edge) over one reference edge, twice, as
               firmware/clkfollow_tx.pe: the launcher sees two intervals of two periods and one of
               one period after the gap edge, so one is a second long interval or a short one and
               the estimate starts again (e_reinit).
"""

P0 = 100
STEPS = (-8, -7, -4, -2, -1, 1, 2, 4, 7)   # the director's table (pe_pel alone, iverilog), 1224
LEARN_EDGES = 60       # edges at P0 before the pause (the lock needs 34)
PAUSE = 3000           # clocks without an edge: more than two periods, a gap at the next edge
TRACK_EDGES = 90       # edges at the new period after the pause: more than the slowest return (72)
RELEARN_EDGES = 40     # edges the firmware counts after a soft reset or after looking away
WORK_STEPS = (-8, 7)   # the two largest steps, for the workarounds and the control
LAUNCH_OFS = 0.5       # clocks from the reference edge to a launch with e = 0 (derivation above)
TOL = 1                # the launch is judged to the clock: |measured - (e + LAUNCH_OFS)| <= TOL
SAT = 0x8000           # tsl holds there


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def s13(v):
    v &= 0x1FFF
    return v - 0x2000 if v & 0x1000 else v


def s15(v):
    v &= 0x7FFF
    return v - 0x8000 if v & 0x4000 else v


class Pel:
    """The estimator of src/pe_pel.v at reference edges. rst_n and soft_rst clear the control state
    only: per and dph stay (the data path has no soft reset)."""

    def __init__(self):
        self.per = 0
        self.dph = 0
        self.soft_reset()

    def soft_reset(self):
        self.seen = self.per_v = self.locked = False
        self.age = 0
        self.gap_q = False

    def ph_int(self):
        fc = (self.per & 0xFF) + (self.dph & 0xFF)
        return ((self.per >> 8) + (self.dph >> 8) + (fc >> 8)) & 0x7FFF

    def edge(self, interval):
        """One reference edge, interval clocks after the previous one. Returns the kind of update."""
        tsl = min(interval, SAT)
        if not self.seen:
            self.seen = True
            return "first"
        d = (tsl - (self.per >> 8)) & 0xFFFF
        consistent = (d >> 3) in (0, 0x1FFF)
        neg = bool(d & 0x8000)
        err_per = s13(((d >> 3) & 1) << 12 | (d & 0xF) << 8) - (self.per & 0xFF)
        err_per = s13(err_per)
        err_r = s13(err_per + 8)
        upd = err_r >> 2 if self.age < 8 else err_r >> 4
        lock_ok = self.age == 31
        gap = self.per_v and not consistent and not neg
        kind = None
        if not self.per_v:
            kind = "init"
            self.per_v, self.age = True, 0
            self.per, self.dph = (tsl & 0x7FFF) << 8, 0
        elif consistent:
            kind = "norm"
            dph_x = s16(self.dph - err_per)
            self.per = (self.per + upd) & 0x7FFFFF
            self.dph = s15(dph_x - (dph_x >> 3))
            if not lock_ok:
                self.age += 1
            self.locked = lock_ok
        elif not neg and not self.gap_q:
            kind = "gap"
            self.dph = 0
            self.locked = lock_ok
        else:
            kind = "reinit"
            self.age, self.locked = 0, False
            self.per, self.dph = (tsl & 0x7FFF) << 8, 0
        self.gap_q = gap
        return kind


def learn(pel, p, n):
    for _ in range(n):
        pel.edge(p)


def step_case(s, workaround=None):
    """Errors after the pause for a step of s clocks: [(i, e_i, locked after edge i)], i = 1 the first
    edge after the pause, e_i the error of the prediction of edge i + 1. workaround None, 'reset' or
    'away'. With a workaround the list starts at the first edge after the firmware's relearning."""
    pel = Pel()
    pel.per = pel.dph = 0
    learn(pel, P0, LEARN_EDGES)
    assert pel.locked, "no lock at P0"
    p = P0 + s
    rows = []
    if workaround == "reset":
        pel.soft_reset()
        pel.edge(PAUSE)                    # the first edge after the reset: seen only
        learn(pel, p, RELEARN_EDGES)       # counted by the firmware: 40 edges after the first
        i0 = 1 + RELEARN_EDGES
    elif workaround == "away":
        pel.edge(PAUSE)                    # edge 1: a gap
        pel.edge(2 * p)                    # edge 3, after looking away over edge 2
        pel.edge(2 * p)                    # edge 5, after looking away over edge 4
        learn(pel, p, RELEARN_EDGES)       # edges 6 to 45
        i0 = 5 + RELEARN_EDGES
    else:
        pel.edge(PAUSE)
        rows.append((1, pel.ph_int() - p, pel.locked))
        i0 = 1
    for i in range(i0 + 1 if workaround else 2, i0 + TRACK_EDGES + 1 if workaround else TRACK_EDGES + 1):
        if workaround and i == i0 + 1:
            rows.append((i0, pel.ph_int() - p, pel.locked))
        pel.edge(p)
        rows.append((i, pel.ph_int() - p, pel.locked))
    return rows, pel.per


def summary(rows):
    """(peak error with its sign, last edge whose prediction is more than 1 clock off or 0)."""
    peak = max((e for _, e, _ in rows), key=abs)
    last = max((i for i, e, _ in rows if abs(e) > 1), default=0)
    return peak, last


def control_window():
    """Edges at which the look-away firmware launches (from the 45th after the pause on, as in
    step_case 'away'): the control without a workaround is judged on the same edges."""
    return 5 + RELEARN_EDGES, 5 + RELEARN_EDGES + TRACK_EDGES


def main():
    print(f"P0 {P0}, pause {PAUSE} clocks, {TRACK_EDGES} edges after it; e_i = floor(ph) - P after edge i")
    for s in STEPS:
        rows, per = step_case(s)
        peak, last = summary(rows)
        print(f"step {s:+d}: peak error {peak:+d} clocks, more than 1 clock off up to edge {last}, "
              f"locked throughout {all(lk for _, _, lk in rows)}, per at the end {per / 256:.4f}")
    lo, hi = control_window()
    for s in WORK_STEPS:
        for w in ("reset", "away"):
            rows, per = step_case(s, w)
            peak, last = summary(rows)
            print(f"step {s:+d} {w}: peak error {peak:+d} from edge {rows[0][0]}, per {per / 256:.4f}")
        rows, _ = step_case(s)
        out = [(i, e) for i, e, _ in rows if lo <= i <= hi and abs(e) > 1]
        print(f"step {s:+d} control on edges {lo}..{hi}: {len(out)} predictions more than 1 clock off, "
              f"first {out[:3]}")


if __name__ == "__main__":
    main()
