# 한 시험을 원본과 변이에서 돌려 핀이 처음 달라지는 때를 찾는 스크립트: 그때까지 입력이 같았는지, 시험이 칩 안의 이름을 읽는지도 적음
"""usage: pin_diff.py <home> <pairs.tsv> <work dir> <cores>      env: VENV (the bin folder of cocotb), PATH (iverilog)
pairs.tsv: mutant, a tab, module.test. Writes one row for each pair to <work dir>/pin_diff.tsv; rows that are there are not run again.
Columns: mutant; test; verdict of the original; verdict of the mutant; first time (ns), after the first rising clock edge with the reset on, at
which an output pin (uo_out, uio_out, uio_oe) is 0 in one run and 1 in the other, or "none"; these pins of the original and of the mutant
(uo_out/uio_out/uio_oe); inputs: "same" if everything the test drives (ui_in, rst_n, ena, ext_oe, ext_out) was the same up to and including
that time; x: first time at which the pins differ in any way, x against 0 or 1 included; the names inside the chip that the test touched
(number, the first three)."""
import json
import multiprocessing as mp
import os
import re
import shutil
import sys

sys.dont_write_bytecode = True
LOG = """
  // pins and inputs with their times, for pin_diff.py
  integer pins_f;
  initial begin
    pins_f = $fopen("pins.txt");
    @(posedge clk);
    while (rst_n !== 1'b0) @(posedge clk);
    $fwrite(pins_f, "R %0.3f\\n", $realtime);
  end
  always @(uo_out or uio_out or uio_oe or ui_in or rst_n or ena or ext_oe or ext_out)
    $fwrite(pins_f, "%0.3f %b/%b/%b %b%b%b%b%b\\n", $realtime, uo_out, uio_out, uio_oe, ui_in, rst_n, ena, ext_oe, ext_out);
"""


class Runner:
    def __init__(self, home, work, cores):
        self.h, self.w, self.cores = os.path.abspath(home), os.path.abspath(work), cores
        h = self.h
        sys.path[:0] = [h + "/tools", h + "/base/tools/mutation_campaign"]
        import mutrun
        self.mr = mutrun
        os.environ["PATH"] = os.environ["VENV"] + ":" + os.environ["PATH"]
        os.environ["PYTHONPATH"] = ":".join([f"{h}/{d}" for d in ("tests_new", "tests_wand", "tests_icarus")] + [os.path.dirname(os.path.abspath(__file__))])
        mutrun.OWN_BENCH["test_open_wand"] = {"": (["WAND=1"], "sim_build/wand")}
        plain = mutrun.py_modules
        mutrun.py_modules = lambda pymod, args: "inner_log," + plain(pymod, args)
        self.m = {m["id"]: m for m in json.load(open(h + "/mutants.json", encoding="utf-8"))["mutants"]}
        os.makedirs(self.w + "/orig", exist_ok=True)
        shutil.rmtree(self.w + "/test", ignore_errors=True)
        shutil.copytree(h + "/base/test", self.w + "/test", ignore=shutil.ignore_patterns("sim_build", "__pycache__", "out", "results*.xml", "*.fst", "*.vcd"))
        t = open(self.w + "/test/tb.v", encoding="utf-8").read()
        k = t.rindex("endmodule")
        open(self.w + "/test/tb.v", "w", encoding="utf-8").write(t[:k] + LOG + t[k:])
        self.rows, self.orig = {}, {}
        for f, d in (("pin_diff.tsv", self.rows), ("orig.tsv", self.orig)):
            if os.path.exists(f"{self.w}/{f}"):
                for l in open(f"{self.w}/{f}"):
                    x = l.rstrip("\n").split("\t")
                    d[(x[0], x[1]) if d is self.rows else x[0]] = x

    def chip_bench(self, case):
        """The case runs the whole chip in tb.v: not a module alone, not two chips."""
        mod, _, var = case.split(".")[0].partition(":")
        return var in ("", "ethpb") and mod != "test_can_j7"

    def sim(self, core, who, case):
        """(verdict, names inside the chip, file of the pins)"""
        sb = f"{self.w}/w{core}"
        self.mr.make_sandbox(sb, self.w + "/test", None if who == "original" else self.m[who])
        ok, _ = self.mr.compile_sb(sb)
        if not ok:
            return "error", [], None
        mod, name = case.split(".")
        v, _, _ = self.mr.run_case(sb, mod, name, 6000)
        f = sb + "/test/inner.txt"
        return v, open(f).read().split() if os.path.exists(f) else [], sb + "/test/pins.txt"

    def work(self, core, q, out):
        os.sched_setaffinity(0, {core})
        while True:
            j = q.get()
            if j is None:
                return
            who, case = j
            v, names, f = self.sim(core, who, case)
            keep = f"{self.w}/orig/{case.replace(':', '_')}.txt"
            if who == "original":
                shutil.copyfile(f, keep)
                out.put([case, v, f"{len(names)} {' '.join(names[:3])}".strip()])
                continue
            o = self.orig[case]
            d = first(keep, f) if f else ("none", "", "", "", "none")
            names = sorted(set(names) | set(o[2].split()[1:]))
            out.put([who, case, o[1], v, *d, f"{len(names)} {' '.join(names[:3])}".strip()])

    def measure(self, pairs):
        for todo, f, d in (([("original", c) for c in dict.fromkeys(c for _, c in pairs) if c not in self.orig], "orig.tsv", self.orig),
                           ([p for p in dict.fromkeys(pairs) if p[0] != "original" and p not in self.rows], "pin_diff.tsv", self.rows)):
            if not todo:
                continue
            q, out = mp.Queue(), mp.Queue()
            ps = [mp.Process(target=self.work, args=(c, q, out)) for c in self.cores[:len(todo)]]
            [p.start() for p in ps]
            for j in todo + [None] * len(ps):
                q.put(j)
            for _ in todo:
                r = out.get()
                d[r[0] if d is self.orig else (r[0], r[1])] = r
                open(f"{self.w}/{f}", "a").write("\t".join(r) + "\n")
                print(*r, sep="\t", flush=True)
            [p.join() for p in ps]


def steps(f):
    """(time, output pins, inputs), the last value of every time"""
    cur = None
    for l in open(f):
        x = l.split()
        if x[0] == "R" or len(x) != 3:
            continue
        if cur and cur[0] != float(x[0]):
            yield cur
        cur = (float(x[0]), x[1], x[2])
    if cur:
        yield cur


def first(fa, fb):
    t0 = max(float(re.search(r"(?m)^R (\S+)", open(f).read()).group(1)) for f in (fa, fb))
    a, b = steps(fa), steps(fb)
    na, nb, ca, cb, same, anyx = next(a, None), next(b, None), ("x", "x"), ("x", "x"), "same", "none"
    while na or nb:
        t = min(x[0] for x in (na, nb) if x)
        if na and na[0] == t:
            ca, na = na[1:], next(a, None)
        if nb and nb[0] == t:
            cb, nb = nb[1:], next(b, None)
        if ca[1] != cb[1]:
            same = "not the same"
        if t > t0 and ca[0] != cb[0]:
            anyx = f"{t:.3f}" if anyx == "none" else anyx
            if any({p, q} == {"0", "1"} for p, q in zip(ca[0], cb[0])):
                return f"{t:.3f}", ca[0], cb[0], same, anyx
    return "none", "", "", same, anyx


if __name__ == "__main__":
    os.nice(19)
    r = Runner(sys.argv[1], sys.argv[3], [int(c) for c in sys.argv[4].split(",")])
    pairs = [tuple(l.rstrip("\n").split("\t")) for l in open(sys.argv[2]) if l.strip()]
    r.measure(pairs)
    print("END", len(pairs), flush=True)
