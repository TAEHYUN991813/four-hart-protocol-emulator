# 시간 제한 대기(.to)가 시간 초과로 끝난 뒤 타이머 재시작 없이 다음 .to 대기에 닿는 경로를 찾는 정적 검사
"""Usage: python3 tools/tmo_lint.py [--allow tools/tmo_lint_allow.txt] [-v] file.pe ...

The trap (src/pe_core.v, OP_WAITP and SYS_TWAIT): a wait with a timeout (waitp.to, waitp2.to,
waitm.to, waite.to; ins[1] = 1) ends with Z = 1 when tmr_end = (tmr[15:1] == 0) && ptick. In
that tick the count drops from 1 to 0 and then stays at 0 (it only counts down while it is not
0), and the wait does not reload it. tmr_end is then true in every ptick (every tick at tpre 0,
at most one prescale unit later otherwise), so the next .to wait reached without a reload ends
by timeout at once. Only tset and tsetr (tmr = per = value, pre = 0) and twait / twait.t (tmr =
per when tmr_end) reload the count. tpre only restarts the prescaler, a wait that ends by its
pin/event (Z = 0) reloads nothing either, and twait.f is the tick generator, not this timer.

For every .to wait W the tool follows the paths that start in the word after W with Z = 1 (the
timeout exit) and reports each .to wait W2 (W itself included) reached before a tset, tsetr or
twait. A path ends at halt and at a restart. Output: one WARN line per (W, W2) with file:line
of both waits and the source lines of one shortest path. Exit status 1 if a warning is not in
the allow list.

Control flow is built from the assembled words (tools/peasm.py), so far branches, ljmp and
lcall are seen as the core runs them. Approximations (all conservative, i.e. may report more):
- Z: after the timeout Z = 1 is known, so jz is taken and jnz falls through, until an
  instruction that may write Z (addi, cmpi, ALU, shin, rxb/txb, opcode 0xF, rxwait, a .to wait);
  after that both directions of jz/jnz are followed. C is not tracked (jc/jnc both ways).
- call/ret: the core has one link register (no stack); the state carries lr. call and lcall set
  it; ret goes to it. When W is inside a subroutine (lr unknown at W), ret goes to the return
  sites of every call to a subroutine whose body contains W (body = words reachable from the
  call target with calls stepped over); if W is in no body, to every return site of the file.
- jtab: followed to the word after it and every jmp/ljmp word directly after it (the usual
  jump table); other targets of a computed jump are not seen.
- Data and pin values are not tracked: both ways of every djnz and of every wait's end.
- All .to waits are checked, also ones not reachable from a hart entry (word 0, hart1, hart3).
The line map comes from a wrapper around peasm.encode that reads the source line number of
the assembler's loop (sys._getframe); peasm.py is not changed.
"""
import argparse
import os
import sys
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import peasm  # noqa: E402

SEGMASK = 0x200


def assemble_with_lines(text):
    """(words, labels, line_of_word) using peasm.assemble unchanged."""
    lines = {}
    orig = peasm.encode

    def enc(line, syms, pc=0):
        w = orig(line, syms, pc)
        n = sys._getframe(1).f_locals.get("n")
        for k in range(len(w) if isinstance(w, list) else 1):
            lines[pc + k] = n
        return w

    peasm.encode = enc
    try:
        words, labels = peasm.assemble(text)
    finally:
        peasm.encode = orig
    return words, labels, lines


def nxt(pc):
    return (pc & SEGMASK) | ((pc + 1) & 0x1FF)


def decode(w, pc):
    """Kind of word w at pc: (kind, target). kinds: halt restart wait_to wait jmp jcc_z jcc_c call
    ret jtab djnz plain; plus whether Z may be written (zw)."""
    op = w >> 12
    near = (pc & SEGMASK) | (w & 0x1FF)
    if op == 0x0:
        s = w & 0xF
        if s == 1:
            return "halt", None, False
        if s == 2:
            return "restart", None, False   # twait, twait.t: tmr = per at tmr_end
        return "plain", None, s == 10        # rxwait writes Z; tpre (12) does not reload
    if op in (0x2, 0x3, 0x4, 0xB):
        return "plain", None, True
    if op == 0x5:
        c = (w >> 9) & 7
        return ({0: "jmp", 1: "jz", 2: "jnz", 3: "jc", 4: "jnc", 5: "call", 6: "ret",
                 7: "jtab"}[c], near, False)
    if op == 0x6:
        return "djnz", near, False
    if op == 0x7:
        return "plain", None, ((w >> 3) & 7) == 2   # shin writes Z
    if op == 0x8:
        return ("wait_to" if w & 2 else "wait"), None, bool(w & 2)
    if op in (0x9, 0xA):
        return "restart", None, False       # tset, tsetr
    if op == 0xF:
        if w & 0x800:
            return ("call" if w & 0x400 else "jmp"), w & 0x3FF, False
        return "plain", None, True
    return "plain", None, False             # ldi, plaunch, ld/st, crc


class Prog:
    def __init__(self, path):
        with open(path, encoding="utf8") as f:
            self.words, self.labels, self.lines = assemble_with_lines(f.read())
        self.path = path
        self.n = len(self.words)
        self.dec = {pc: decode(self.words[pc], pc) for pc in self.lines}
        self.ret_sites = sorted(nxt(pc) for pc, d in self.dec.items() if d[0] == "call")
        self.calls = {}
        for pc, d in self.dec.items():
            if d[0] == "call":
                self.calls.setdefault(d[1], []).append(nxt(pc))
        self.bodies = {t: self.reach(t, step_over_calls=True) for t in self.calls}

    def succ_plain(self, pc):
        """Successors ignoring Z/lr (for reachability)."""
        k, t, _ = self.dec.get(pc, ("halt", None, False))
        if k == "halt":
            return []
        if k == "jmp":
            return [t]
        if k in ("jz", "jnz", "jc", "jnc", "djnz"):
            return [t, nxt(pc)]
        if k == "jtab":
            return self.jtab_targets(pc)
        if k == "ret":
            return []
        return [nxt(pc)]

    def jtab_targets(self, pc):
        out, q = [], nxt(pc)
        while q in self.dec:
            out.append(q)
            if self.dec[q][0] != "jmp":
                break
            q = nxt(q)
        return out

    def reach(self, start, step_over_calls):
        seen, todo = set(), [start]
        while todo:
            p = todo.pop()
            if p in seen or p not in self.dec:
                continue
            seen.add(p)
            if self.dec[p][0] == "call":
                todo.append(nxt(p) if step_over_calls else self.dec[p][1])
                if not step_over_calls:
                    todo.append(nxt(p))
            else:
                todo.extend(self.succ_plain(p))
        return seen

    def harts(self):
        h = {"hart0": 0}
        for name in ("hart1", "hart3"):
            if name in self.labels:
                h[name] = self.labels[name]
        return {name: self.reach(e, False) for name, e in h.items()}

    def to_waits(self):
        return sorted(pc for pc, d in self.dec.items() if d[0] == "wait_to")

    def unknown_ret(self, w):
        sites = set()
        for t, body in self.bodies.items():
            if w in body:
                sites.update(self.calls[t])
        return sorted(sites) if sites else self.ret_sites

    def search(self, w):
        """BFS from the timeout exit of wait w. Returns {w2: path(list of pcs)}."""
        ret_unknown = self.unknown_ret(w)
        start = (nxt(w), 1, None)      # (pc, z: 1 known / None unknown, lr: pc or None)
        parent = {start: None}
        q = deque([start])
        found = {}
        while q:
            st = q.popleft()
            pc, z, lr = st
            if pc not in self.dec:
                continue
            k, t, zw = self.dec[pc]
            if k == "wait_to":
                if pc not in found:
                    path, s = [], st
                    while s is not None:
                        path.append(s[0])
                        s = parent[s]
                    found[pc] = [w] + path[::-1]
                continue                  # a second timeout is W2's own start, checked there
            if k in ("halt", "restart"):
                continue
            z2 = None if zw else z
            if k == "jmp":
                nx = [(t, z2, lr)]
            elif k in ("jz", "jnz"):
                if z is None:
                    nx = [(t, z, lr), (nxt(pc), z, lr)]
                else:
                    nx = [(t if (k == "jz") == bool(z) else nxt(pc), z, lr)]
            elif k in ("jc", "jnc", "djnz"):
                nx = [(t, z2, lr), (nxt(pc), z2, lr)]
            elif k == "call":
                nx = [(t, z2, nxt(pc))]
            elif k == "ret":
                nx = [(lr, z2, lr)] if lr is not None else [(r, z2, None) for r in ret_unknown]
            elif k == "jtab":
                nx = [(p, z2, lr) for p in self.jtab_targets(pc)]
            else:
                nx = [(nxt(pc), z2, lr)]
            for s in nx:
                if s not in parent:
                    parent[s] = st
                    q.append(s)
        return found

    def loc(self, pc):
        return f"{self.path}:{self.lines.get(pc, '?')}"


def load_allow(path):
    allow = {}
    if path and os.path.exists(path):
        with open(path, encoding="utf8") as f:
            for raw in f:
                s = raw.split("#")[0].strip()
                if s:
                    key, _, reason = s.partition(" ")
                    allow[key] = reason.strip()
    return allow


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--allow", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                    "tmo_lint_allow.txt"))
    ap.add_argument("-v", action="store_true", help="print the path of allowed warnings too")
    a = ap.parse_args()
    allow = load_allow(a.allow)
    used = set()
    nfiles = nwaits = nwarn = nallowed = 0
    for path in a.files:
        try:
            p = Prog(path)
        except peasm.AsmError as e:
            print(f"ASMERR {path}: {e}")
            continue
        nfiles += 1
        harts = p.harts()
        for w in p.to_waits():
            nwaits += 1
            for w2, path_pcs in sorted(p.search(w).items()):
                nwarn += 1
                key = f"{path}:{p.lines[w]}:{p.lines[w2]}"
                hs = ",".join(h for h, r in harts.items() if w in r) or "unreached"
                lines = []
                for pc in path_pcs:
                    ln = p.lines.get(pc)
                    if not lines or lines[-1] != ln:
                        lines.append(ln)
                via = " ".join(str(x) for x in lines)
                if key in allow:
                    nallowed += 1
                    used.add(key)
                    if a.v:
                        print(f"ALLOW {key} [{hs}] path {via} :: {allow[key]}")
                    continue
                print(f"WARN {p.loc(w)} timeout -> {p.loc(w2)} without reload [{hs}] path {via}")
    for key in sorted(set(allow) - used):
        if any(key.startswith(f + ":") for f in a.files):
            print(f"STALE allow entry {key}")
    print(f"TMO_LINT files={nfiles} to_waits={nwaits} warnings={nwarn} allowed={nallowed} "
          f"open={nwarn - nallowed}")
    sys.exit(1 if nwarn - nallowed else 0)


if __name__ == "__main__":
    main()
