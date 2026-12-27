# 수신기 모형 네 가지와 일부러 틀리게 한 대조 모형으로 펄스 재기 프로그램을 시뮬레이션하고, 찾은 구간을 모형의 참값과 견주는 스크립트
"""python3 sim/sim_um.py [case ...] [--out <folder>] [--seed <n>]        no case: all of them, one after the other
   python3 sim/sim_um.py --record        all of them, then the four models once more with another seed; if everything passed, the lines go to
                                         sim/results/sim_um.txt with the hashes of the files (PRECHECK of the runners wants it). About 45 minutes

How a run is judged. The model knows when it looks, so the true gray zone of bit j is
    start = (j + 1 + (mid - 1) / N) bit times of the model,   end = start + 1 / N bit time.
The last length with only the smaller count must be the largest whole number of clocks not above the start, or one step more.
The first length with only the larger count must be the smallest whole number of clocks not below the end, or one step less.
(A length one step inside the zone meets the rare phase only sometimes, so the found zone can be a step too narrow, never too wide.)
Then: no late flag, every record there, every count adds up, the chip's own result is the one its raw counts give (judge/um_rec.py check).

A control is judged as if the model were right. It must be noticed:
    late1    the model looks 1/16 bit later             all 16 ends must be wrong
    drop     the model loses 1 character of 700         bursts must be thrown away, and the zones must still be right
    extra    the model sends 1 character of 700 twice   the same
    slow2    the clock of the model is 2 % off          the ends must be wrong, and the slope must say 2 %
"""
import hashlib
import os
import subprocess
import sys
import time
from math import ceil, floor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "judge"), os.path.join(HERE, "..", "pc")]
sys.dont_write_bytecode = True
import um_rec  # noqa: E402
import um_set  # noqa: E402

TB = 325.0 / 3                                          # 460,800 baud of a receiver at 144 MHz with the divisor 312
# name: (bit time that the chip is told, options of the model, settings, what must come out)
QUICK = dict(burst=50, bmin=1, bmax=4, keep=2, tout=1)
BOARD = dict(burst=100, bmin=1, bmax=6, keep=3, tout=2)
CASES = {
    "x16vote": (TB, dict(looks=16, vote=3, ppm=0), QUICK, "right"),
    "x16one": (TB, dict(looks=16, vote=1, ppm=-3000), QUICK, "right"),
    "x8vote": (TB, dict(looks=8, vote=3, ppm=700), QUICK, "right"),
    "x10vote": (TB, dict(looks=10, vote=3, ppm=-60), QUICK, "right"),
    "x16fast2": (TB, dict(looks=16, vote=3, ppm=-20000), QUICK, "right"),
    "x8slow2": (TB, dict(looks=8, vote=3, ppm=20000), QUICK, "right"),
    "late1": (TB, dict(looks=16, vote=3, ppm=0, late=1), QUICK, "late"),
    "drop": (TB, dict(looks=16, vote=3, ppm=40, drop=700), QUICK, "drop"),
    "slow2": (TB, dict(looks=16, vote=3, ppm=20000), QUICK, "slope"),
    "extra": (TB, dict(looks=16, vote=3, ppm=40, extra=700), QUICK, "drop"),
    # the settings of the board runs (pc/um_plan.py) at the fast speeds of the converter; its answers come in lumps, one each millisecond
    "usb921600": (325.0 / 6, dict(looks=10, vote=3, ppm=30, lump=1000), BOARD, "right"),
    "usb2000000": (25.0, dict(looks=10, vote=3, ppm=-50, lump=1000), BOARD, "right"),
    "usb3000000": (50.0 / 3, dict(looks=10, vote=3, ppm=50, lump=1000), BOARD, "right"),
    # the slowest speed: the longest pulses and the widest zones
    "slow57600": (7812.5 / 9, dict(looks=16, vote=3, ppm=0), QUICK, "right"),
}


def truth(tb, ppm, looks, mid, late=0):
    t = tb * (1 + ppm * 1e-6)
    return t, [((j + 1 + (mid - 1 + late) / looks) * t, (j + 1 + (mid + late) / looks) * t) for j in range(8)]


def ends(z, true):
    """How many steps each end lies inside the true zone: (S - largest whole number not above the start, smallest not below the end - E)."""
    return [(x["S"] - floor(a + 1e-6), ceil(b - 1e-6) - x["E"]) for x, (a, b) in zip(z, true)]


FILES = ("chip/uart_moment.pe", "chip/image.json", "sim/sim_um.py", "sim/um_vl.cpp", "sim/build.sh", "judge/um_rec.py", "pc/um_set.py")


def hashes():
    return ["SHA %s %s" % (hashlib.sha256(open(os.path.join(HERE, "..", f), "rb").read()).hexdigest(), f) for f in FILES]


def record():
    before, lines = hashes(), []
    for seed, names in ((1, list(CASES)), (2, ["x16vote", "x16one", "x8vote", "x10vote"])):
        p = subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), "--seed", str(seed)] + names, stdout=subprocess.PIPE, universal_newlines=True)
        lines.append("seed %d" % seed)
        for l in p.stdout:
            print(l, end="", flush=True)
            lines.append(l.rstrip())
        if p.wait() or lines[-1] != "SIM_ALL_PASS":
            print("SIM_RECORD not written: a case failed")
            return 1
    if hashes() != before:
        print("SIM_RECORD not written: a file changed while the simulation ran")
        return 1
    n = sum(l.startswith("SIM_PASS") for l in lines)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    open(os.path.join(HERE, "results", "sim_um.txt"), "w", encoding="utf-8").write(
        "ALL_PASS %d simulations of the submitted RTL with models of a receiver, %s\n" % (n, time.strftime("%Y-%m-%d %H:%M:%S")) + "\n".join(lines + before) + "\n")
    print("SIM_RECORD sim/results/sim_um.txt %d simulations" % n)
    return 0


def main():
    args, out, seed = sys.argv[1:], "/dev/shm/jane_tmp/um/sim", 1
    if args == ["--record"]:
        return record()
    if "--out" in args:
        i = args.index("--out"); out = args[i + 1]; del args[i:i + 2]
    if "--seed" in args:
        i = args.index("--seed"); seed = int(args[i + 1]); del args[i:i + 2]
    os.makedirs(out, exist_ok=True)
    failed = []
    for name in args or list(CASES):
        tb, model, kw, want = CASES[name]
        log = os.path.join(out, "%s_s%d.log" % (name, seed))
        hexs = "".join("%02x" % b for b in um_set.settings(tb, seed=0x1D0F + 257 * seed, **kw))
        t0 = time.time()
        p = subprocess.run([os.path.join(HERE, "build", "um_vl"), "image=" + os.path.join(HERE, "..", "chip", "image.json"), "set=" + hexs, "out=" + log, "tb=%.9f" % tb,
                            "seed=%d" % seed] + ["%s=%s" % kv for kv in model.items()], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        run = um_rec.read(log)
        bad = um_rec.check(run)
        z = None if bad and run["end"] is None else um_rec.zones(run)
        if p.returncode or z is None:
            print("SIM_FAIL %s: %s %s" % (name, p.stdout.strip(), "; ".join(bad[:3])))
            failed.append(name)
            continue
        mid = int(run["model"]["mid"])
        real, believed = truth(tb, model["ppm"], model["looks"], mid, model.get("late", 0)), truth(tb, 0 if want in ("slope",) else model["ppm"], model["looks"], mid)
        e_real, e_bel, s = ends(z, real[1]), ends(z, believed[1]), um_rec.summary(z)
        right = all(0 <= a <= 1 and 0 <= b <= 1 for a, b in e_real)
        wrong = sum(not 0 <= v <= 1 for ab in e_bel for v in ab)
        ppm = (s["bit"] / tb - 1) * 1e6
        if want == "right":
            ok = not bad and right and not run["thrown"]
        elif want == "late":
            ok = not bad and right and wrong == 16
        elif want == "drop":
            ok = not bad and right and len(run["thrown"]) > 0
        else:
            ok = not bad and right and wrong >= 14 and abs(ppm - model["ppm"]) < 1000
        print("%s %-9s zones %s, %d of 16 ends not where a right receiver has them; bit time %+.0f ppm (model %+d), start %.4f bit, width 1/%.2f bit; thrown away %d; %.1f s"
              % ("SIM_PASS" if ok else "SIM_FAIL", name, "right to %d step" % max(max(e) for e in e_real) if right else "WRONG " + str(e_real), wrong, ppm, model["ppm"], s["start"], s["looks"], len(run["thrown"]), time.time() - t0))
        for b in bad[:5]:
            print("    " + b)
        sys.stdout.flush()
        if not ok:
            failed.append(name)
    print("SIM_ALL_PASS" if not failed else "SIM_SOME_FAILED " + " ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
