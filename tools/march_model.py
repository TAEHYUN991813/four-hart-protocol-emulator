# SRAM 결함 모델과 March 알고리즘(C-, SS, 대조 변형)을 돌려 MBIST 의 첫 실패와 검출 여부를 예측하는 기준 모델
"""Reference model for src/pe_mbist.v.

The fault semantics here are the same as those of test/sram_fault_bm_bist.v (the copy of
the PDK behavioural SRAM core with fault injection); test/test_mbist.py runs both and
requires the RTL's result bytes (first failing address, syndrome, element, operation,
background, failure count, clocks) to equal what this model predicts.

Run as a script for the coverage table of docs/mbist.md:
    python3 tools/march_model.py coverage [words] [samples]
"""
import random
import sys

W = 16
MASK = (1 << W) - 1
BACKGROUNDS = [0x0000, 0x5555, 0x3333, 0x0F0F, 0x00FF]

# A March element is (direction, ops); direction "u" (address 0 first) or "d"; an op is
# ("r" or "w", x): x = 0 means the background value, x = 1 its complement.
MARCH_CM = [
    ("u", [("w", 0)]),
    ("u", [("r", 0), ("w", 1)]),
    ("u", [("r", 1), ("w", 0)]),
    ("d", [("r", 0), ("w", 1)]),
    ("d", [("r", 1), ("w", 0)]),
    ("u", [("r", 0)]),
]
_SS0 = [("r", 0), ("r", 0), ("w", 0), ("r", 0), ("w", 1)]
_SS1 = [("r", 1), ("r", 1), ("w", 1), ("r", 1), ("w", 0)]
MARCH_SS = [("u", [("w", 0)]), ("u", _SS0), ("u", _SS1), ("d", _SS0), ("d", _SS1), ("u", [("r", 0)])]

# Variants with a step left out (controls of docs/mbist.md); the RTL controls of
# test/controls_mbist.sh make the same changes to src/pe_mbist.v.
VARIANTS = {
    "march_cm": MARCH_CM,
    "march_ss": MARCH_SS,
    "cm_no_down": [MARCH_CM[0], MARCH_CM[1], MARCH_CM[2], ("u", MARCH_CM[3][1]), ("u", MARCH_CM[4][1]),
                   MARCH_CM[5]],
    "cm_no_final_read": MARCH_CM[:5],
    "ss_single_read": [MARCH_SS[0]] + [(d, ops[1:]) for d, ops in MARCH_SS[1:5]] + [MARCH_SS[5]],
    "mats_plus": [("u", [("w", 0)]), ("u", [("r", 0), ("w", 1)]), ("d", [("r", 1), ("w", 0)])],
}

# Fault kinds: the numbers are those of test/sram_fault_bm_bist.v (f_kind).
NONE, SAF, TF, AF_NA, AF_MAP, AF_MULTI, AF_BIT, CFIN, CFID, CFST, DRDF, RDF, WDF, IRF, IO = range(15)
KIND_NAMES = ["none", "SAF", "TF", "AF_NA", "AF_MAP", "AF_MULTI", "AF_BIT", "CFin", "CFid", "CFst",
              "DRDF", "RDF", "WDF", "IRF", "IO"]


class Fault:
    """One fault. a, b: the cell (address, bit) or the address/bit the fault sits on;
    a2, b2: the second cell (victim of a coupling fault, target of an address fault);
    v: two bits whose meaning depends on the kind (see the table in docs/mbist.md)."""

    def __init__(self, kind, a=0, b=0, a2=0, b2=0, v=0):
        self.kind, self.a, self.b, self.a2, self.b2, self.v = kind, a, b, a2, b2, v

    def __repr__(self):
        return f"{KIND_NAMES[self.kind]}(a={self.a},b={self.b},a2={self.a2},b2={self.b2},v={self.v})"


def init_word(a):
    """Power-up contents of the fault model (the PDK model starts at X)."""
    return ((a * 40503) ^ 0x5A5A) & MASK


def _bit(x, b):
    return (x >> b) & 1


def _set(x, b, v):
    return (x & ~(1 << b)) | (v << b)


class Mem:
    def __init__(self, n, fault=None):
        self.n = n
        self.f = fault or Fault(NONE)
        self.m = [init_word(a) for a in range(n)]
        self._static()

    def _static(self):
        f = self.f
        if f.kind == SAF:
            self.m[f.a] = _set(self.m[f.a], f.b, f.v & 1)
        elif f.kind == CFST and _bit(self.m[f.a], f.b) == (f.v >> 1) & 1:
            self.m[f.a2] = _set(self.m[f.a2], f.b2, f.v & 1)

    def _addr(self, a):
        f = self.f
        if f.kind == AF_BIT:
            a = _set(a, f.b, f.v & 1)
        if f.kind == AF_MAP and a == f.a:
            a = f.a2
        return a

    def write(self, a, d, bm=MASK):
        f = self.f
        if f.kind == AF_NA and a == f.a:
            return
        multi = f.kind == AF_MULTI and a == f.a
        a = self._addr(a)
        old = self.m[a]
        new = (old & ~bm) | (d & bm)
        if a == f.a and f.kind == TF:
            ob, nb = _bit(old, f.b), _bit(new, f.b)
            if ob != nb and nb == (f.v & 1):  # v = 1: cannot rise, v = 0: cannot fall
                new = _set(new, f.b, ob)
        if a == f.a and f.kind == WDF and _bit(bm, f.b) and _bit(old, f.b) == _bit(new, f.b):
            new ^= 1 << f.b
        self.m[a] = new
        if multi:
            self.m[f.a2] = (self.m[f.a2] & ~bm) | (d & bm)
        if a == f.a and f.kind in (CFIN, CFID):
            ob, nb = _bit(old, f.b), _bit(new, f.b)
            rise = (f.v & 1) if f.kind == CFIN else (f.v >> 1) & 1
            if ob != nb and nb == rise:
                vic = self.m[f.a2]
                self.m[f.a2] = vic ^ (1 << f.b2) if f.kind == CFIN else _set(vic, f.b2, f.v & 1)
        self._static()

    def read(self, a):
        f = self.f
        if f.kind == AF_NA and a == f.a:
            return 0
        multi = f.kind == AF_MULTI and a == f.a
        a = self._addr(a)
        val = self.m[a]
        if multi:
            val &= self.m[f.a2]
        if a == f.a and f.kind == DRDF:
            self.m[a] ^= 1 << f.b
        elif a == f.a and f.kind == RDF:
            self.m[a] ^= 1 << f.b
            val = self.m[a]
        elif a == f.a and f.kind == IRF:
            val ^= 1 << f.b
        if f.kind == IO:
            val = _set(val, f.b, f.v & 1)
        return val


def run(n, fault, elements=MARCH_CM, bgs=(0,), stop_after=None):
    """Run the March test; returns the list of failures (bg index, element, op, address,
    syndrome) in the order the RTL meets them, and the number of operations."""
    mem = Mem(n, fault)
    fails, ops_done = [], 0
    for bi in bgs:
        bg = BACKGROUNDS[bi]
        for ei, (dr, ops) in enumerate(elements):
            for a in (range(n) if dr == "u" else range(n - 1, -1, -1)):
                for oi, (rw, x) in enumerate(ops):
                    d = bg ^ (MASK if x else 0)
                    ops_done += 1
                    if rw == "w":
                        mem.write(a, d)
                    else:
                        got = mem.read(a)
                        if got != d:
                            fails.append((bi, ei, oi, a, got ^ d))
                            if stop_after and len(fails) >= stop_after:
                                return fails, ops_done
    return fails, ops_done


def expect(n, fault, alg=0, allbg=False):
    """What pe_mbist should report for this fault: a dict with the fields of the result
    bytes (fail, count, first address, syndrome, element, op, background, bit)."""
    els = MARCH_SS if alg else MARCH_CM
    bgs = tuple(range(5)) if allbg else (0,)
    fails, ops = run(n, fault, els, bgs)
    r = {"fail": bool(fails), "count": min(len(fails), 0xFFFF), "ops": ops}
    if fails:
        bi, ei, oi, a, syn = fails[0]
        r.update(bg=bi, el=ei, op=oi, addr=a, syn=syn, bit=(syn & -syn).bit_length() - 1)
    return r


def universe(n, samples, seed=1):
    """The fault list of the coverage table: every SAF, TF, read and write fault on a cell,
    every address fault, and `samples` random coupling faults per class (inter-word and
    intra-word)."""
    rng = random.Random(seed)
    cls = {}
    cells = [(a, b) for a in range(n) for b in range(W)]
    cls["SAF"] = [Fault(SAF, a, b, v=v) for a, b in cells for v in (0, 1)]
    cls["TF"] = [Fault(TF, a, b, v=v) for a, b in cells for v in (0, 1)]
    for k in (DRDF, RDF, WDF, IRF):
        cls[KIND_NAMES[k]] = [Fault(k, a, b) for a, b in cells]
    cls["IO"] = [Fault(IO, 0, b, v=v) for b in range(W) for v in (0, 1)]
    cls["AF_NA"] = [Fault(AF_NA, a) for a in range(n)]
    cls["AF_MAP"] = [Fault(AF_MAP, a, a2=a2) for a in range(n) for a2 in range(n) if a != a2]
    cls["AF_MULTI"] = [Fault(AF_MULTI, a, a2=a2) for a in range(n) for a2 in range(n) if a != a2]
    cls["AF_BIT"] = [Fault(AF_BIT, 0, b, v=v) for b in range((n - 1).bit_length()) for v in (0, 1)]
    for k, nv in ((CFIN, 2), (CFID, 4), (CFST, 4)):
        for scope in ("inter", "intra"):
            lst = []
            for _ in range(samples):
                a, b = rng.randrange(n), rng.randrange(W)
                if scope == "inter":
                    a2 = rng.choice([x for x in range(n) if x != a])
                    b2 = rng.randrange(W)
                else:
                    a2, b2 = a, rng.choice([x for x in range(W) if x != b])
                lst.append(Fault(k, a, b, a2, b2, rng.randrange(nv)))
            cls[f"{KIND_NAMES[k]} {scope}"] = lst
    return cls


def coverage(n=16, samples=300):
    cls = universe(n, samples)
    cols = [("march_cm", (0,)), ("march_cm", tuple(range(5))), ("march_ss", tuple(range(5))),
            ("cm_no_down", tuple(range(5))), ("cm_no_final_read", tuple(range(5))),
            ("ss_single_read", tuple(range(5))), ("mats_plus", tuple(range(5)))]
    head = ["class", "faults"] + [f"{v} {'5bg' if len(b) > 1 else '1bg'}" for v, b in cols]
    rows = []
    for name, faults in cls.items():
        row = [name, str(len(faults))]
        for v, bgs in cols:
            det = sum(1 for f in faults if run(n, f, VARIANTS[v], bgs, stop_after=1)[0])
            row.append(f"{100.0 * det / len(faults):.1f}")
        rows.append(row)
    return head, rows


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "coverage":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 16
        s = int(sys.argv[3]) if len(sys.argv) > 3 else 300
        head, rows = coverage(n, s)
        print("| " + " | ".join(head) + " |")
        print("|" + "---|" * len(head))
        for r in rows:
            print("| " + " | ".join(r) + " |")
    else:
        print(__doc__)
