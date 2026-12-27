# 허용 오차가 맞는지 빠른 모형으로 확인: 모든 줄의 설정으로 여러 번 돌려, 찾은 끝이 참 구간에서 몇 걸음 안쪽인지 분포를 적음
"""usage: python3 judge/tolerance.py [runs per row]      one line per row: how many of the 16 ends of each run lie 0, 1, 2, 3 or more steps inside the
true zone (negative: outside, which the search cannot give), and how well the fit finds start, width and bit time.
The last three lines, "bench": the rows of the microcontroller once more with two things that the simple model leaves out. The receiver looks only at the
beats of its 144 MHz clock, and the rise of each pulse jitters. On the bench 60,000 pulses of one length spread over 3 periods (row pwm_servo of
2026-12-26), which fits a standard deviation of 0.2 to 0.4 periods. Here it is 0.4, 1.4 and 2.8 periods."""
import os
import sys
import tempfile
from math import ceil, floor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "pc")]
sys.dont_write_bytecode = True
import numpy  # noqa: E402
import um_model  # noqa: E402
import um_plan  # noqa: E402
import um_rec  # noqa: E402


def beats(P, looks, late, jitter, rng):
    """P: periods of 144 MHz in a bit; late, jitter: in periods. The looks come at the beats floor(k P / looks), and a pulse starts anywhere between them."""
    look = numpy.floor(numpy.arange(3 * looks + 2) * P / looks)

    def answers(length, npb):
        fall = rng.random(npb) * P
        first = numpy.searchsorted(look, fall)                                          # look 1: the first one at or after the fall
        rise = fall + length * float(um_plan.COUNTS) + late + rng.normal(0, jitter, npb)
        x = (rise - look[first + looks // 2]) / P                                       # bit j is read j + 1 bits after the middle look of the start bit
        v, c = numpy.unique(numpy.clip(numpy.ceil(x) - 1, 0, 8).astype(int), return_counts=True)
        return dict(zip(v.tolist(), c.tolist()))
    return answers


def bench(n, rng, path):
    for jitter in (0.4, 1.4, 2.8):
        hist, spread = {}, []
        for r in [x for x in um_plan.rows("g474", 1) if x["kind"] == "moment"]:
            periods, over8, _, _ = um_plan.G474[r["row"]]
            tb, looks = float(periods / um_plan.COUNTS), 8 if over8 else 16
            for _ in range(n):
                late = 1.9 * float(um_plan.COUNTS) + rng.uniform(-1, 1)
                open(path, "w").write("\n".join(um_model.board_log(r["set"], tb, looks, 0, rng, answers=beats(periods, looks, late, jitter, rng))) + "\n")
                run = um_rec.read(path)
                assert not um_rec.check(run), um_rec.check(run)
                for x in um_rec.zones(run):
                    a = (x["bit"] + 1.5) * tb - late / float(um_plan.COUNTS)
                    for e in (x["S"] - floor(a), ceil(a + tb / looks) - x["E"]):
                        hist[e] = hist.get(e, 0) + 1
                w = numpy.floor(rng.random(1600) + 1874.9 + rng.normal(0, jitter, 1600))        # what the timer would say to 1,600 pulses of one length
                spread.append(int(w.max() - w.min()))
        print("bench jitter %.1f periods = %.2f steps: %d ends: %s | more than 2 steps off: %d | max - min of 1,600 timed pulses: %d to %d periods" % (
            jitter, jitter / float(um_plan.COUNTS), sum(hist.values()), ", ".join("%d: %d" % kv for kv in sorted(hist.items())),
            sum(v for k, v in hist.items() if abs(k) > 2), min(spread), max(spread)), flush=True)


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    rng = numpy.random.default_rng(20261227)
    fd, path = tempfile.mkstemp(dir="/dev/shm/jane_tmp/um"); os.close(fd)
    for part in ("g474", "conv"):
        for r in [x for x in um_plan.rows(part, 1) if x["kind"] != "width"]:
            hist, ds, dw, db, late = {}, [], [], [], 1.9
            if part == "g474":
                periods, over8, _, _ = um_plan.G474[r["row"]]
                tb, looks = float(periods / um_plan.COUNTS), 8 if over8 else 16
            else:
                tb, looks = float(um_plan.conv_bit(um_plan.CONV[r["row"]][0])), 10
            for _ in range(n):
                open(path, "w").write("\n".join(um_model.board_log(r["set"], tb, looks, late, rng)) + "\n")
                run = um_rec.read(path)
                if um_rec.check(run):
                    print(r["name"], um_rec.check(run)); return 1
                z = um_rec.zones(run)
                for x in z:
                    a = (x["bit"] + 1 + (looks // 2) / looks) * tb - late
                    b = a + tb / looks
                    for e in (x["S"] - floor(a), ceil(b) - x["E"]):
                        hist[e] = hist.get(e, 0) + 1
                    ds.append(x["start"] - a); dw.append(x["width"] - tb / looks)
                db.append(um_rec.summary(z)["bit"] / tb - 1)
            rms = lambda v: (sum(x * x for x in v) / len(v)) ** 0.5
            print("%-5s %-15s zone %6.2f steps wide, %d ends: %s | fit: start %.2f, width %.2f steps, bit time %.0f ppm (rms)" % (
                part, r["row"], tb / looks, sum(hist.values()), ", ".join("%d: %d" % kv for kv in sorted(hist.items())), rms(ds), rms(dw), 1e6 * rms(db)))
    bench(n, rng, path)
    os.remove(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
