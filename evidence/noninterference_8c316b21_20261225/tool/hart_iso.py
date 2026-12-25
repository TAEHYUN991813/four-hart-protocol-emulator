#!/usr/bin/env python3
# 한 코어의 두 hart 가운데 하나가 무엇을 하든 다른 하나가 언제나 같음을 구조로 증명하는 도구 (core_iso.py 의 회로 모델을 씀)
"""Two copies of one core (pe_core) in which one hart may do anything, and in each copy something else.

  hart_iso.py <core.aig> <core.map> <claims.txt> [step.aig [pair.aig]]
  hart_iso.py <core.aig> <core.map> <claims.txt> - <pair.aig>                  only the model for a counterexample

The state of the two harts swaps places every clock, so "the same in both copies" is kept per value of the slot
register: Eq[0] and Eq[1] are the registers that are the same in both copies in clocks with slot 0 and 1. Every
case (each value of the split bits) is built as one circuit with the registers of Eq shared between the copies;
a register whose next value is not the same signal in both leaves the set of the slot that follows. When none
leaves, the sets hold in every clock after the reset: no solver, no depth.

Two models for a solver check the same with other code. step.aig is one clock with the two copies apart: output 0 is 1
when the sets hold and then fail in the next clock, or a claim fails, or the state after a reset is not in the sets;
a solver must find it always 0. pair.aig is the two copies from the reset on, one output per claim, with no word about
the sets: a solver has to find its own reason.

claims.txt: split BIT...            constant in each case: slot, and inputs that are the same in both copies
            fact FLAG BIT           in every reachable clock with the register bit FLAG, the register bit BIT is not slot
                                    (checked here in one step); FLAG is split too, in each copy by itself
            when FLAG REG...        kept too: registers that are the same in clocks in which the register bit FLAG is 1
                                    (and the same in both copies), whatever they are when it is 0
            same NET...             inputs that are the same in both copies
            same_if COND NET...     the same in clocks with COND (BIT=0/1, joined by commas), free in each copy otherwise
            event COND NET...       inputs that carry something for either hart: in a clock with COND, COND and the nets are the
                                    same in both copies; in every other clock each copy has any values of its own that are not COND
            channels NET...         nets inside the core cut by the export (inputs NET.i), listed under same or same_if
            claim NET...            the same in both copies in every clock
            claim_if COND NET...    the same in clocks with COND
            claim_when COND FLAG NET...   the same in clocks with COND in which the register bit FLAG is 1 (FLAG has a when line)
            zero_if COND NET...     0 in both copies in clocks with COND
            never COND              what the chip around the core never gives (the reason is in the claims file)
Inputs that no line names are free in each copy. Every register has an asynchronous reset."""
import itertools, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core_iso import Chip, Aig, event

bit = lambda b: b if b.endswith(']') else b + '[0]'
cond = lambda text: {bit(b): int(v) for b, v in (t.split('=') for t in text.split(','))}
at = lambda v, k: v[k >> 1] ^ (k & 1)

def given(g, k):
    """The function that rewrites a signal of g for the clocks in which signal k is 1: an AND that is 1 has both inputs 1."""
    f = {0: 0}; todo = [k]
    while todo:
        k = todo.pop(); i = k >> 1
        if i in f: continue
        f[i] = 1 ^ (k & 1)
        if f[i] and g.node[i][0] == 'a': todo += g.node[i][1:]
    def sub(l):
        i = l >> 1
        if i not in f: n = g.node[i]; f[i] = g.land(sub(n[1]), sub(n[2])) if n[0] == 'a' else 2 * i
        return f[i] ^ (l & 1)
    return sub

def main(aig, names, claim_file, step=None, pair=None):
    trace = os.environ.get('trace'); prove = step != '-'
    sys.setrecursionlimit(20000)
    c = Chip(aig, names); by_name = {n: v for v, n in c.input.items()}; ins = {}
    line = {k: [] for k in ('split', 'fact', 'when', 'same', 'same_if', 'channels', 'claim', 'claim_if', 'claim_when', 'zero_if', 'never', 'event')}
    for v, n in c.input.items(): ins.setdefault(n.rsplit('[', 1)[0], []).append(v)
    for l in open(claim_file, encoding='utf8'):
        w = l.split('#')[0].split()
        if w: line[w[0]].append(w[1:])
    def inputs(ns):
        for n in ns:
            if n in by_name: yield by_name[n]
            elif n in ins or n + '.i' in ins: yield from ins[n if n in ins else n + '.i']
            else: raise SystemExit(f'CLAIMS_ERROR no input {n}')
    same = {v for w in line['same'] for v in inputs(w)}; same_if = [(v, cond(w[0])) for w in line['same_if'] for v in inputs(w[1:])]
    claim = [(n, {}, None) for w in line['claim'] for n in w] + [(n, cond(w[0]), None) for w in line['claim_if'] for n in w[1:]] + [(n, cond(w[0]), bit(w[1])) for w in line['claim_when'] for n in w[2:]]
    zero = [(n, cond(w[0])) for w in line['zero_if'] for n in w[1:]]; never = [cond(w[0]) for w in line['never']]
    def bits(n):
        if n in c.lit: return [n]
        if n in c.net: return c.net[n]
        if ':' in n: a, b = n[:-1].rsplit('[', 1); hi, lo = map(int, b.split(':')); return [f'{a}[{i}]' for i in range(lo, hi + 1)]
        raise SystemExit(f'CLAIMS_ERROR no net {n}')
    for n, *_ in claim + zero:
        if any(b not in c.lit for b in bits(n)): raise SystemExit(f'CLAIMS_ERROR no net {n}')
    events = [({by_name[b]: x for b, x in cond(w[0]).items()}, [v for v in inputs(w[1:]) if v not in {by_name[b] for b in cond(w[0])}]) for w in line['event']]
    kinds = list(itertools.product(*[['yes', *((i, j) for i, j in itertools.product(range(len(need)), repeat=2) if i <= j or len(events) > 1)] for need, _ in events]))   # per event line: it happens; or (i, j): in copy a the first bit of COND that has the other value is number i, in copy b number j (with one event line, j < i is the mirror image of a case that is there)
    regs = range(c.I + 1, c.I + c.L + 1); nm = c.register_names('rst_n[0]'); reg = {n: r for r, n in nm.items()}; nxt = lambda r: c.next[r - c.I - 1]
    split = [bit(b) for w in line['split'] for b in w if b != 'slot']; same |= {by_name[b] for b in split}; slot = reg['slot[0]']
    fact = [(reg[bit(f)], reg[bit(b)]) for f, b in line['fact']] if prove else []; und = {v for v in range(1, c.I + 1) if v not in c.input}; Eq = [set(regs), set(regs)]
    when = [(reg[bit(w[0])], {r for n, r in reg.items() if n.rsplit('[', 1)[0] in w[1:]}) for w in line['when']]
    flag_of = {nm[f]: i for i, (f, _) in enumerate(when)}
    W = [[set(rs) for _, rs in when] for _ in (0, 1)]                       # W[slot][i]: the registers of when line i, the same while its flag is 1

    def build(case, s, flags, on, kind=()):
        """Both copies in one case. s: slot, or None while the reset is low (then every register is free in each copy)."""
        g = Aig(); one = {}; r = []; now = {v for v, k in same_if if s is not None and all(case[b] == x for b, x in k.items())}
        this = [{}, {}]; both = set()                                        # the inputs of the events: per copy, bits with a value; bits that are shared
        for (need, rest), k in zip(events, kind):
            if k == 'yes': both |= set(rest)
            for t in (0, 1): this[t].update({b: x if k == 'yes' else x ^ (i == k[t]) for i, (b, x) in enumerate(need.items()) if k == 'yes' or i <= k[t]})
        eq = set() if s is None else Eq[s] | {x for i, y in enumerate(on) if y for x in W[s][i]}
        for t in (0, 1):
            fixed = {} if s is None else {slot: s, **{when[i][0]: y for i, y in enumerate(on) if y is not None}}
            for (f, b), x in zip(fact, flags[t::2]): fixed[f] = x; fixed.update({b: 1 - s} if x else {})
            v = [0] * (c.M + 1)
            for i in range(1, c.I + c.L + 1):
                n = c.input.get(i)
                if i in und: continue                                        # undefined bits: 0 (core_iso.py undef: they cannot matter)
                if n in case: v[i] = case[n]
                elif i in fixed: v[i] = fixed[i]
                elif i in this[t]: v[i] = this[t][i]
                elif i in same or i in now or i in eq or i in both:
                    if i not in one: one[i] = g.input()
                    v[i] = one[i]
                else: v[i] = g.input()
            for i in range(c.I + c.L + 1, c.M + 1): x, y = c.a[i], c.b[i]; v[i] = g.land(at(v, x), at(v, y))
            r.append(v)
        return g, r

    _, (va, vb) = build({'rst_n[0]': 0}, None, [], [])                      # the reset: the next state is the same constants, slot 0, whatever was before
    if any(at(va, nxt(r)) != at(vb, nxt(r)) or at(va, nxt(r)) > 1 for r in regs) or at(va, nxt(slot)) or any(at(va, nxt(f)) for f, _ in fact): raise SystemExit('RESET FAIL')
    rounds = 0; count = 0
    while prove:
        gone = 0; rounds += 1; left = {}; count = 0
        for x in itertools.product((0, 1), repeat=1 + len(split)):
            case = dict(zip(['slot[0]'] + split, x), **{'rst_n[0]': 1}); s = case['slot[0]']
            if any(all(case[b] == y for b, y in k.items()) for k in never): continue
            for flags, on, kind in itertools.product(itertools.product((0, 1), repeat=2 * len(fact)), itertools.product(*[(0, 1) if f in Eq[s] else (None,) for f, _ in when]), kinds):
                if any(f in Eq[s] and flags[2 * i] != flags[2 * i + 1] for i, (f, _) in enumerate(fact)): continue
                if any(f == h and y is not None and y != flags[2 * i] for i, (f, _) in enumerate(fact) for y, (h, _) in zip(on, when)): continue
                g, (va, vb) = build(case, s, flags, on, kind); count += 1; ns = at(va, nxt(slot))
                if ns > 1 or ns != at(vb, nxt(slot)): raise SystemExit(f'SPLIT FAIL the next slot is not decided by {case}')
                for v in (va, vb):
                    for f, b in fact:
                        if g.land(at(v, nxt(f)), at(v, nxt(b)) ^ ns ^ 1): raise SystemExit(f'FACT FAIL {nm[f]} {nm[b]} in {case}')
                bad = {r for r in Eq[ns] if at(va, nxt(r)) != at(vb, nxt(r))}; Eq[ns] -= bad; gone += len(bad)
                if trace and bad: print('LEAVES slot', ns, case, flags, on, ' '.join(sorted({nm.get(r, '?').rsplit('[', 1)[0] for r in bad})))
                for i, (f, _) in enumerate(when):                            # compared for the clocks in which the flag's next value is 1
                    if f not in Eq[ns]: gone += len(W[ns][i]); W[ns][i] = set(); continue
                    k = at(va, nxt(f)); todo = {r for r in W[ns][i] if at(va, nxt(r)) != at(vb, nxt(r))}
                    if k == 0 or not todo: continue
                    sub = given(g, k); bad = {r for r in todo if sub(at(va, nxt(r))) != sub(at(vb, nxt(r)))}; W[ns][i] -= bad; gone += len(bad)
                    if trace and bad: print('LEAVES when slot', ns, case, flags, on, ' '.join(sorted({nm.get(r, '?').rsplit('[', 1)[0] for r in bad})))
                for n, k, w in claim:
                    if w and on[flag_of[w]] == 0: continue
                    if all(case[b] == y for b, y in k.items()) and any(at(va, c.lit[b]) != at(vb, c.lit[b]) for b in bits(n)): left.setdefault((n, f'{k} {w or ""}'), case)
                for n, k in zero:
                    if all(case[b] == y for b, y in k.items()) and any(at(v, c.lit[b]) for v in (va, vb) for b in bits(n)): left.setdefault((n + ' = 0', str(k)), case)
        if trace: print('ROUND', rounds, 'left the sets', gone, flush=True)
        if not gone: break
    if prove: print(f'{count} cases, {rounds} rounds; of {c.L} registers the same in both copies with slot 0: {len(Eq[0])}, with slot 1: {len(Eq[1])}')
    for s in (0, 1) if prove else ():
        w = {}
        for r in set(regs) - Eq[s]: n = nm.get(r, '(unnamed)').rsplit('[', 1)[0]; w[n] = w.get(n, 0) + 1
        print(f'MAY_DIFFER slot {s}:', ' '.join(f'{n}:{k}' for n, k in sorted(w.items())))
        for i, (f, _) in enumerate(when):
            if W[s][i]: print(f'SAME_WHEN slot {s}: {nm[f]} is 1:', ' '.join(sorted({nm[r].rsplit("[", 1)[0] for r in W[s][i]})), len(W[s][i]), 'registers')
    for (n, k), case in left.items() if prove else (): print('OPEN', n, k, 'first', case)

    def model(g, a, b, sl, first=1):
        """Both copies with their registers given (a, b: register -> signal): the values of all nodes, the shared inputs, the claims that fail."""
        va, vb = [0] * (c.M + 1), [0] * (c.M + 1); shared = {}
        for i in range(1, c.I + 1):
            if i not in und: va[i] = shared[i] = g.input(); va[i] = g.land(va[i], first) if c.input[i] == 'rst_n[0]' else va[i]
        def now(k):
            r = 1
            for b_, x in k.items(): r = g.land(r, (sl if b_ == 'slot[0]' else va[by_name[b_]]) ^ x ^ 1)
            return r
        for i in range(1, c.I + 1):
            if i in und: continue
            cs = [k for v, k in same_if if v == i]; y = 1 if i in same or c.input[i] == 'rst_n[0]' else 0
            for k in cs: y = g.lor(y, now(k))
            vb[i] = va[i] if y == 1 else g.mux(y, va[i], g.input())
        for need, rest in events:
            s_, sh = g.input(), {v: g.input() for v in rest}
            for v in (va, vb):
                for i, x in event(g, need, rest, s_, sh).items(): v[i] = x
        for v, st in ((va, a), (vb, b)):
            for r in regs: v[r] = st[r]
            for i in range(c.I + c.L + 1, c.M + 1): x, y = c.a[i], c.b[i]; v[i] = g.land(at(v, x), at(v, y))
        fails = []
        for n, k, w in claim:
            d = 0
            for b_ in bits(n): d = g.lor(d, g.xor(at(va, c.lit[b_]), at(vb, c.lit[b_])))
            if w: d = g.land(d, g.land(a[reg[w]], b[reg[w]]))
            fails.append((f'{n} {k} {w or ""}'.strip(), g.land(g.land(d, now(k)), va[by_name['rst_n[0]']])))
        for n, k in zero:
            d = 0
            for b_ in bits(n): d = g.lor(d, g.lor(at(va, c.lit[b_]), at(vb, c.lit[b_])))
            fails.append((f'{n} = 0 {k}', g.land(g.land(d, now(k)), va[by_name['rst_n[0]']])))
        out = 0
        for k in never: out = g.lor(out, now(k))
        return va, vb, fails, out

    if step and prove:                                                                # one clock from any state in the sets
        g = Aig(); sl = g.input(); a = {r: g.input() for r in regs}; a[slot] = sl; b = {}
        def in_sets(v, st):
            """Per register, when the sets say that it is the same: v is the slot, st the flags of copy a."""
            for r in regs:
                y = g.lor(g.land(v ^ 1, r in Eq[0]), g.land(v, r in Eq[1]))
                for i, (f, _) in enumerate(when):
                    for x in (0, 1): y = g.lor(y, g.land(g.land(v ^ x ^ 1, r in W[x][i]), st[f]))
                yield r, y
        for f, h in fact: a[h] = g.mux(a[f], sl ^ 1, a[h])
        flags = [f for f, _ in when]; order = sorted(in_sets(sl, a), key=lambda t: t[0] not in flags)
        for r, y in order: b[r] = sl if r == slot else g.mux(y, a[r], g.input())
        for f, h in fact: b[h] = g.mux(b[f], sl ^ 1, b[h])
        va, vb, fails, out = model(g, a, b, sl); bad = 0; na = {r: at(va, nxt(r)) for r in regs}; nb = {r: at(vb, nxt(r)) for r in regs}
        for _, x in fails: bad = g.lor(bad, x)
        bad = g.lor(bad, g.xor(na[slot], nb[slot]))
        for r, y in in_sets(na[slot], na): bad = g.lor(bad, g.land(y, g.xor(na[r], nb[r])))
        for st in (na, nb):
            for f, h in fact: bad = g.lor(bad, g.land(st[f], g.xor(st[h], na[slot]) ^ 1))
        bad = g.land(bad, out ^ 1)                                          # not in clocks that never come
        g2 = {r: g.input() for r in regs}; g3 = {r: g.input() for r in regs}   # the clock of a reset, from any two states
        ua, ub, *_ = model(g, g2, g3, g2[slot], 0)
        for r in regs: bad = g.lor(bad, g.xor(at(ua, nxt(r)), at(ub, nxt(r))))
        bad = g.lor(bad, at(ua, nxt(slot)))
        for f, _ in fact: bad = g.lor(bad, at(ua, nxt(f)))
        print('STEP', g.write(step, [('bad', bad)]))
    if pair:
        g = Aig(); first = g.reg(); g.node[first >> 1][1] = 1; a = {r: g.reg() for r in regs}; b = {r: g.reg() for r in regs}
        va, vb, fails, out = model(g, a, b, a[slot], first); was = g.reg(); out = g.node[was >> 1][1] = g.lor(was, out)
        for r in regs: g.node[a[r] >> 1][1] = at(va, nxt(r)); g.node[b[r] >> 1][1] = at(vb, nxt(r))
        open(pair + '.names', 'w', encoding='utf8').write(''.join(n + '\n' for n, _ in fails)); print('PAIR', g.write(pair, [(n, g.land(x, out ^ 1)) for n, x in fails]))
    if prove: print(f"HART_ISO {'PASS' if not left else 'NOT PROVED'}: {len(claim + zero) - len(left)} of {len(claim + zero)} claims closed, no depth bound")
if __name__ == '__main__': main(*sys.argv[1:6])
