#!/usr/bin/env python3
# half_clock.py 가 만든 사본이 원래 칩과 같다는 것을 한 클록씩의 귀납으로 증명하는 도구
"""usage: half_clock_proof.py <chip.aig> <chip.map> <copy.aig> <copy.map> <work.aig>

The proofs of this folder run on a copy of the RTL with rising edges only (half_clock.py). This tool proves that the copy is the chip: at
every rising edge every register, every output and every signal to the memories has the same value in both, for any number of clocks.

What holds at a rising edge, by induction over the clocks: the registers that change at rising edges are the same in both, and the six that
change at falling edges (pins_fm, pins_fs, four pin_x) hold what the wires or registers of these names have in the copy. Shown here:
  reset low at this rising edge (the first clock too): whatever the registers held, the outputs and the memory signals are the same and every
      register gets its reset value, the same in both; the falling edge after it leaves the six at 0, and so are their wires in the copy;
  reset high: for every state in which it holds and all inputs, the outputs and the memory signals are the same, the rising edge gives every
      register the same value in both, and the falling edge after it, with pins of its own, gives the six what their wires have in the copy
      at the next rising edge, when the copy's input uio_fall is the pins at that falling edge.
The reset may change at any time, but if it is low at a falling edge it is still low at the next rising edge. Undefined bits are 0 here;
core_iso.py undef shows for both circuits that they cannot matter. The memories are outside: they answer any word at each edge, the same in both."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core_iso import Aig, Chip, can_differ
FALL = ('pins_fm', 'pins_fs', 'u_core.u_pad.pin_x', 'u_core1.u_pad.pin_x', 'u_pblock.pin_x', 'u_pblock1.pin_x')
g = Aig(); known = {}

def free(name):
    if name not in known: known[name] = g.input()
    return known[name]

def signal_nets(c):
    """The outputs of the chip and the signals to its memories."""
    return sorted(n for n in c.net if n in ('uo_out', 'uio_out', 'uio_oe') or '.u_sram.A_' in n and not n.endswith(('CLK', 'A_DOUT')))

def registers(c):
    """Register bit -> its own name, from the list of registers, and the registers that are always 0."""
    rst = {c.lit[n] >> 1 for n in ('rst_s[0]', 'rst_n[0]')}; nm = {}; zero = set(); top = c.I + c.L
    def behind(v, d=2): return set() if v == 0 or v in rst else {v} if v <= top or d == 0 else behind(c.a[v] >> 1, d - 1) | behind(c.b[v] >> 1, d - 1)
    for n in sorted(c.regnets):
        for b in c.net[n]:
            v = c.lit[b] >> 1; r = behind(v) if v not in rst else behind(c.a[v] >> 1) | behind(c.b[v] >> 1)          # rst_s is a register too, behind rst_n
            if c.lit[b] == 0: zero.add(b)
            elif len(r) != 1 or not c.I < min(r) <= top: raise SystemExit(f'HALF_CLOCK_PROOF ERROR {b} is not a register behind its reset')
            else: nm.setdefault(min(r), b)
    if len(nm) != c.L: raise SystemExit(f'HALF_CLOCK_PROOF ERROR {c.L - len(nm)} register bits without a name')
    return nm, zero

def values(c, regs, tag, rst, **pins):
    """The value of every node of c at one edge: registers as in regs, inputs free but the same in chip and copy for the same tag."""
    mem = c.sram_bits([n for n in c.net if n.endswith('.u_sram.d')]); und = c.undefined(mem); v = [0] * (c.M + 1)
    for i in range(1, c.I + 1):
        n = mem.get(i) or c.input.get(i)
        if i not in und: v[i] = rst if n == 'rst_n[0]' else free(pins['fall'] + n[8:]) if n.startswith('uio_fall') else free(f'{tag} {n}')
    for i in range(c.I + 1, c.I + c.L + 1): v[i] = regs[i]
    for i in range(c.I + c.L + 1, c.M + 1): x, y = c.a[i], c.b[i]; v[i] = g.land(v[x >> 1] ^ (x & 1), v[y >> 1] ^ (y & 1))
    return v

chip, copy = Chip(*sys.argv[1:3]), Chip(*sys.argv[3:5]); (A, zeroA), (B, zeroB) = registers(chip), registers(copy); at = lambda v, k: v[k >> 1] ^ (k & 1)
fall = {v for v, n in A.items() if n.rsplit('[', 1)[0] in FALL}; twin = {n: v for v, n in B.items()}; rise = [v for v in A if v not in fall]
nets = lambda s: ' '.join(sorted({n.rsplit('[', 1)[0] for n in s})); more = set(B.values()) - set(A.values()); less = {A[v] for v in rise} - set(B.values())
if less or zeroA != zeroB: raise SystemExit(f'HALF_CLOCK_PROOF ERROR not the same registers: {nets(less)} {nets(zeroA ^ zeroB)}')
ports = signal_nets(chip)
if ports != signal_nets(copy): raise SystemExit('HALF_CLOCK_PROOF ERROR not the same outputs and memory signals')
print(f'REGISTERS {len(chip.regnets)} of the chip: {len(A)} bits, {len(fall)} of them at the falling edge, and {len(zeroA)} that are always 0; the copy has {len(B)} bits, of its own: {nets(more)}')
nA = lambda v, i: at(v, chip.next[i - chip.I - 1]); nB = lambda v, i: at(v, copy.next[i - copy.I - 1]); wire = lambda v, i: at(v, copy.lit[A[i]])
def signals(x, y, when): return [(f'{b} {when}', at(x, chip.lit[b]), at(y, copy.lit[b])) for n in ports for b in chip.net[n]]

# reset low at this rising edge
x, y = values(chip, {v: g.input() for v in A}, 'low', 0), values(copy, {v: g.input() for v in B}, 'low', 0, fall='before low'); ask = signals(x, y, 'in reset')
upA, upB = {v: nA(x, v) for v in rise}, {v: nB(y, v) for v in B}; ask += [(f'{A[v]} after a reset', upA[v], upB[twin[A[v]]]) for v in rise]
if any(k > 1 for k in (*upA.values(), *upB.values())): raise SystemExit('HALF_CLOCK_PROOF ERROR a register is not a constant after a reset')
x = values(chip, {**upA, **{v: g.input() for v in fall}}, 'low fall', free('reset at this falling edge')); y = values(copy, upB, 'after low', 1, fall='low fall uio_in')
ask += [(f'{A[v]} after a reset', nA(x, v), 0) for v in fall] + [(f'wire {A[v]} of the copy after a reset', wire(y, v), 0) for v in fall]; low = len(ask)
# reset high
y = values(copy, {v: free('register ' + n) for v, n in B.items()}, 'edge', 1, fall='before'); state = {v: wire(y, v) if v in fall else free('register ' + n) for v, n in A.items()}
x = values(chip, state, 'edge', 1); ask += signals(x, y, 'at a rising edge') + [(A[v], nA(x, v), nB(y, twin[A[v]])) for v in rise]
half = values(chip, {v: state[v] if v in fall else nA(x, v) for v in A}, 'fall', 1); y = values(copy, {v: nB(y, v) for v in B}, 'next', 1, fall='fall uio_in')
ask += [(A[v] + ' after a falling edge', nA(half, v), wire(y, v)) for v in fall]

same = sum(p == q for _, p, q in ask); bad = can_differ(g, {(p, q) for _, p, q in ask}, sys.argv[5]); wrong = [n for n, p, q in ask if (p, q) in bad]
print(f'COMPARED {len(ask)} bits ({low} for a reset, {len(rise)} next values, {len(fall)} at the falling edge, {len(ports)} outputs and memory signals): {same} the same circuit, {len(ask) - same - len(wrong)} by a solver')
print('HALF_CLOCK_PROOF ' + ('PASS at every rising edge the copy is the chip' if not wrong else f'FAIL {len(wrong)} bits differ: {nets(wrong)[:200]}'))
