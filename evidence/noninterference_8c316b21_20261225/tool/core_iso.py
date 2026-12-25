#!/usr/bin/env python3
# 한 코어의 메모리 내용만 다른 두 칩을 한 모델로 만들어, 다른 코어가 언제나 같음을 증명할 문제를 내는 도구
"""Two copies of the chip that differ only in what one core reads from its two SRAMs.

  core_iso.py undef  <chip.aig> <chip.map> <claims.txt> <out.aig>
      One circuit that is 1 if an undefined bit of the elaborated RTL can change any next register value or any
      named net, in any state (two copies of the logic, same state and inputs, undefined bits free in each).
  core_iso.py pair   <chip.aig> <chip.map> <claims.txt> <out.aig>
      The whole model: every register twice, one output per claim (1 = the claim is broken). For ABC or another checker.
  core_iso.py struct <chip.aig> <chip.map> <claims.txt> <out.aig>
      A second way, one clock at a time: a set E of registers with this property: if the two copies agree on E, on the
      pins and on the channels in one clock, they agree on E in the next. So they agree on E for ever. E starts as all
      registers. One leaves when its next value is not the same circuit over the same signals in both copies; for the
      registers whose names start with a word of the settle line, only when a SAT solver (ABC, named by the variable
      ABC) does not prove the two circuits the same in every state. Claims that hold because of E are closed; the
      others are written to <out.aig>, a small model with E shared.
  core_iso.py started <chip.aig> <chip.map> <claims.txt> <out.aig>
      The model of pair, but both copies start where the chip is in use: simulated here from a reset, with the line receive on, all
      four harts running, and the launcher locked to a clock on a pin. For counterexamples: a trace of a few clocks from this state
      is a trace from the reset too.

Common to the others: rst_n is low in the first clock (every register has an asynchronous reset). The channels (the nets
export_chip.sh cut, inputs NET.i) and the pins are free inputs, the same in both copies. claims.txt says which
SRAM reads are the same in both copies, which are free in each, and what is claimed. An event line (event COND NET...,
COND is BIT=0/1 joined by commas) is about nets that carry something for either core: in a clock with COND, COND and
the nets are the same in both copies; in every other clock each copy has any values of its own that are not COND.
claim regs PREFIX... claims every register whose name starts with a prefix, but those of an except line."""
import heapq, os, random, re, subprocess, sys

class Chip:
    """One copy of the chip, as export_chip.sh wrote it (binary AIGER and Yosys -vmap names)."""
    def __init__(s, aig, names):
        d = open(aig, 'rb').read(); p = d.index(b'\n') + 1; h = d[:p].split(); s.M, s.I, s.L, O, A = map(int, h[1:6]); rows = []
        for _ in range(s.L + O): q = d.index(b'\n', p); rows.append(d[p:q].split()); p = q + 1
        assert all(len(r) == 1 or r[1] == b'0' for r in rows[:s.L]), 'a register that does not start at 0'
        s.next = [int(r[0]) for r in rows[:s.L]]; out = [int(r[0]) for r in rows[s.L:]]; s.a = [0] * (s.M + 1); s.b = [0] * (s.M + 1)
        def num():
            nonlocal p
            x = k = 0
            while True:
                c = d[p]; p += 1; x |= (c & 127) << k; k += 7
                if c < 128: return x
        for v in range(s.I + s.L + 1, s.M + 1): s.a[v] = 2 * v - num(); s.b[v] = s.a[v] - num()
        s.lit = {}; s.input = {}
        for l in open(names, encoding='utf8'):
            c = l.rstrip('\n').split(' ', 3)
            if c[0] == 'wire': s.lit[f'{c[3]}[{c[2]}]'] = int(c[1])
            elif c[0] == 'input': s.input[int(c[1]) + 1] = f'{c[3]}[{c[2]}]'
        for l in d[p:].split(b'\n'):                                  # the symbol table also names the outputs that are constants
            if l[:1] == b'o' and b' ' in l: k, n = l[1:].decode().split(' ', 1); s.lit.setdefault(n if n.endswith(']') else n + '[0]', out[int(k)])
        s.net = {}
        for n in s.lit: s.net.setdefault(n.rsplit('[', 1)[0], []).append(n)
        for n in s.net: s.net[n].sort(key=lambda b: int(b.rsplit('[', 1)[1][:-1]))
        r = names[:-4] + '.regnets'                                   # every register by its own name: TOP/NAME
        s.regnets = [l.strip().split('/', 1)[1] for l in open(r, encoding='utf8') if '$' not in l] if os.path.exists(r) else []
    def sram_bits(s, nets): return {s.lit[b] >> 1: b for n in nets for b in s.net.get(n, []) if 0 < s.lit[b] >> 1 <= s.I}
    def undefined(s, sram): return {v for v in range(1, s.I + 1) if v not in s.input and v not in sram}
    def register_names(s, reset='rst_s[0]'):
        """Register number -> name of the net it drives (the net is the register, or 0 while reset is low)."""
        node = {}; rst = {s.lit[n] >> 1 for n in (reset, 'rst_n[0]')}; nm = {}
        for n, k in s.lit.items():
            if '$' not in n: node.setdefault(k >> 1, []).append(n)
        def leaves(v, d):
            if v == 0 or v in rst: return set()
            return {v} if v <= s.I + s.L or d == 0 else leaves(s.a[v] >> 1, d - 1) | leaves(s.b[v] >> 1, d - 1)
        for v, names in node.items():
            r = leaves(v, 2)
            if len(r) == 1 and s.I < min(r) <= s.I + s.L: nm.setdefault(min(r), min(names, key=lambda n: (n.count('.'), len(n), n)))
        return nm

class Aig:
    """The model being built. A literal is 2 * node, + 1 when inverted; 0 is false. Equal circuits get the same literal."""
    def __init__(s): s.node = [None]; s.known = {}
    def input(s): s.node.append(('i',)); return 2 * (len(s.node) - 1)
    def reg(s): s.node.append(['l', None]); return 2 * (len(s.node) - 1)
    def land(s, x, y):
        if x > y: x, y = y, x
        if x == 0 or x == y ^ 1: return 0
        if x == 1 or x == y: return y
        for u, w in ((x, y), (y, x)):                                      # rules over two gates (w = a and b, or its inverse)
            if s.node[w >> 1][0] == 'a':
                (_, a, b), n = s.node[w >> 1], w & 1
                if u in (a, b): return s.land(u, (b if u == a else a) ^ 1) if n else w          # u and (u and b) = u and b; u and not (u and b) = u and not b
                if u ^ 1 in (a, b): return u if n else 0                                        # u and not (not u and b) = u; u and (not u and b) = 0
        if x & y & 1 and s.node[x >> 1][0] == 'a' == s.node[y >> 1][0]:    # a choice between two equal values is that value: (c and v) or (not c and v) = v
            (_, a, b), q = s.node[x >> 1], s.node[y >> 1][1:]
            if (min(a ^ 1, b), max(a ^ 1, b)) == q: return b ^ 1
            if (min(a, b ^ 1), max(a, b ^ 1)) == q: return a ^ 1
        if (x, y) not in s.known: s.node.append(('a', x, y)); s.known[x, y] = 2 * (len(s.node) - 1)
        return s.known[x, y]
    def lor(s, x, y): return s.land(x ^ 1, y ^ 1) ^ 1
    def xor(s, x, y): return s.lor(s.land(x, y ^ 1), s.land(x ^ 1, y))
    def mux(s, c, x, y): return s.lor(s.land(c, x), s.land(c ^ 1, y))
    def write(s, path, outs, comb=False):
        """comb: the registers are written as inputs, for a question about one clock."""
        kind = lambda n: 'i' if comb and n[0] == 'l' else n[0]
        order = [i for k in 'ila' for i, n in enumerate(s.node) if n and kind(n) == k]; new = [0] * len(s.node); b = bytearray()
        for j, i in enumerate(order): new[i] = j + 1
        m = lambda l: 2 * new[l >> 1] + (l & 1); c = {k: sum(kind(n) == k for n in s.node[1:]) for k in 'ila'}
        head = f"aig {len(order)} {c['i']} {c['l']} {len(outs)} {c['a']}"; b += (head + '\n').encode()
        for i in order:
            if kind(s.node[i]) == 'l': b += f'{m(s.node[i][1])}\n'.encode()
        for _, o in outs: b += f'{m(o)}\n'.encode()
        def num(x):
            while x > 127: b.append(x & 127 | 128); x >>= 7
            b.append(x)
        for i in order:
            if s.node[i][0] == 'a': y, x = sorted(m(t) for t in s.node[i][1:]); num(2 * new[i] - x); num(x - y)
        for j, (n, _) in enumerate(outs): b += f'o{j} {n}\n'.encode()
        open(path, 'wb').write(b); return head

def read_claims(path):
    c = {'same': [], 'free': [], 'claim': [], 'channels': [], 'lemma': [], 'other': [], 'settle': [], 'event': [], 'except': []}
    for l in open(path, encoding='utf8'):
        w = l.split('#')[0].split()
        if w: c[w[0]] += [w[1:]] if w[0] in ('claim', 'event') else w[1:]
    return c

def event(g, need, rest, now, shared):
    """One copy's values of the bits of an event. need: bit -> the value it has in an event; rest: the other bits; now: the signal
    that is 1 in clocks with an event, the same in both copies; shared: bit -> the value of both copies in an event."""
    f = {b: g.input() for b in (*need, *rest)}; is_one = 1
    for b, x in need.items(): is_one = g.land(is_one, f[b] ^ x ^ 1)
    b = next(iter(need)); f[b] = g.mux(is_one, need[b] ^ 1, f[b])             # free values that would be an event are made something else
    return {**{b: g.mux(now, x, f[b]) for b, x in need.items()}, **{b: g.mux(now, shared[b], f[b]) for b in rest}}

PROGRAM = [0x1086, 0xf091, 0x1008, 0xf094, 0x1080, 0xf09d, 0x10c0, 0xf0b8, 0x1084, 0xf090]      # hart 0 sets the Protocol Block up for a receive in line mode: PINS 86, DIVI 8, LEN 80 (page 1), EDGE C0, CTRL 84

def in_use():
    """The inputs (rst_n, ui_in, P0) of every clock from a reset to a chip in use: line receive on (host: LINE_W 0 40), all four harts
    running (CTRL 1B), then 40 clocks in which hart 0 runs PROGRAM. SPI with 5 clocks per half bit: SCK is bit 0, CS# bit 1, MOSI bit 2. P0
    is a clock of 10 clocks per period from the start, so the launcher locks to it."""
    half = [0] * 5 + [1] * 5; wave = [(0, 2)] * 5 + [(1, 2)] * 5
    for transfer in ((0x47, 0x00, 0x40), (0x01, 0x1B)):
        wave += [(1, 0)] * 5 + [(1, 4 * (byte >> k & 1) | sck) for byte in transfer for k in range(7, -1, -1) for sck in half] + [(1, 0)] * 5 + [(1, 2)] * 5
    return [(rst, ui, half[t % 10]) for t, (rst, ui) in enumerate(wave + [(1, 2)] * 40)]

def started(chip, want=None):
    """The value of every register after the clocks of in_use(), or of the nets in want. start_state.py checks it against the RTL in Icarus."""
    ins = {n: v for v, n in chip.input.items()}; a, b = chip.a, chip.b; top = chip.I + chip.L; v = [0] * (chip.M + 1); fan = [[] for _ in v]
    for i in range(top + 1, chip.M + 1): fan[a[i] >> 1].append(i); fan[b[i] >> 1].append(i)
    todo = list(range(top + 1, chip.M + 1)); waiting = set(todo); at = lambda k: v[k >> 1] ^ (k & 1)
    cut = [(i, chip.lit[n.replace('.i[', '[')]) for i, n in chip.input.items() if '.i[' in n]; word = [(i, int(n[:-1].rsplit('[', 1)[1])) for i, n in chip.sram_bits(['u_prog.u_sram.d']).items()]
    def put(i, x):                                                        # a new value: the nodes that read it are computed again
        if v[i] == x: return
        v[i] = x
        for j in fan[i]:
            if j not in waiting: waiting.add(j); heapq.heappush(todo, j)
    def settle():
        while True:
            while todo: i = heapq.heappop(todo); waiting.discard(i); put(i, at(a[i]) & at(b[i]))
            for i, k in cut: put(i, at(k))                                # a cut net feeds its own value back
            if not todo: return
    put(ins['ena[0]'], 1); wave = in_use()
    for rst, ui, clock in wave:
        put(ins['rst_n[0]'], rst); put(ins['uio_in[0]'], clock); put(ins['uio_fall[0]'], clock)
        for k in range(8): put(ins[f'ui_in[{k}]'], ui >> k & 1)
        settle(); new = [at(k) for k in chip.next]; address = sum(at(chip.lit[n]) << i for i, n in enumerate(chip.net['u_prog.u_sram.A_ADDR']))
        for j, x in enumerate(new): put(chip.I + 1 + j, x)
        for i, k in word: put(i, (PROGRAM[address] if address < len(PROGRAM) else 0) >> k & 1)      # the program memory: PROGRAM from address 0, then nops
    settle(); show = lambda n: sum(at(chip.lit[x]) << i for i, x in enumerate(chip.net[n]))
    if want: return {n: show(n) for n in want}
    print(f'STARTED STATE after {len(wave)} clocks:', ', '.join(f'{n} {show(n):#x}' for n in ('u_pel.locked', 'lm_rx', 'su_rxeok', 'u_core.u_hart0.pc', 'u_core1.u_hart0.pc') if n in chip.net))
    return v[chip.I + 1:top + 1]

def pair(chip, cl, shared, start=None):
    """Build both copies. `shared`: registers that get one node for both copies. Returns the model and, per copy, the
    literal of every node of the chip. Undefined bits are 0 (undef: they cannot matter)."""
    g = Aig(); same = chip.sram_bits(cl['same']); free = chip.sram_bits(cl['free']); und = chip.undefined({**same, **free})
    one = {}; copies = []; first = 1 if start else g.reg()                 # first: 0 in the first clock, 1 after it
    ins = {n: v for v, n in chip.input.items()}; bits = lambda n: [v for v, m in chip.input.items() if m.startswith(n + '.i[')]; ev = []
    for c, *nets in cl['event']:
        need = {ins[(b if b[-1] == ']' else b + '[0]').replace('[', '.i[')]: int(x) for b, x in (t.split('=') for t in c.split(','))}
        rest = [v for n in nets for v in bits(n) if v not in need]; ev.append((need, rest, g.input(), {v: g.input() for v in rest}))
    if not start: g.node[first >> 1][1] = 1
    def once(k, make):
        if k not in one: one[k] = make()
        return one[k]
    for t in 'ab':
        v = [0] * (chip.M + 1); events = {}
        for e in ev: events.update(event(g, *e))
        for i in range(1, chip.I + chip.L + 1):
            if i in und: v[i] = 0
            elif i in events: v[i] = events[i]
            elif i in free: v[i] = g.input()
            elif i <= chip.I: v[i] = once(i, g.input); v[i] = g.land(v[i], first) if chip.input.get(i) == 'rst_n[0]' else v[i]
            else: v[i] = once(i, g.reg) if i in shared else g.reg() ^ (start[i - chip.I - 1] if start else 0)     # a register that starts at 1 is kept inverted
        for i in range(chip.I + chip.L + 1, chip.M + 1): x, y = chip.a[i], chip.b[i]; v[i] = g.land(v[x >> 1] ^ (x & 1), v[y >> 1] ^ (y & 1))
        copies.append(v)
    for v in copies:
        for j, k in enumerate(chip.next): r = v[chip.I + 1 + j]; g.node[r >> 1][1] = v[k >> 1] ^ (k & 1) ^ (r & 1)
    return g, copies, first

def claims(chip, cl, g, copies, first):
    """One output per claim: 1 in a clock in which it is broken."""
    val = lambda t, b: copies[t][chip.lit[b] >> 1] ^ (chip.lit[b] & 1)
    def differs(nets):
        r = 0
        for n in nets:
            if n not in chip.net: raise SystemExit(f'CLAIMS_ERROR no net {n}')
            for b in chip.net[n]: r = g.lor(r, g.xor(val(0, b), val(1, b)))
        return r
    def prev(b, t=0): r = g.reg(); g.node[r >> 1][1] = val(t, b); return r  # the value of the clock before
    on = g.land(first, g.land(val(0, 'rst_s[0]'), val(1, 'rst_s[0]'))); outs = []
    named = {n for k, *w in cl['claim'] if k == 'same' for n in w}
    for kind, *w in cl['claim']:
        if kind == 'same': outs += [(n, differs([n])) for n in w]                                  # the net is the same in every clock
        elif kind == 'regs':                                                                       # every register of these blocks
            some = [n for n in chip.regnets if n.startswith(tuple(w))]; there = [n for n in some if n in chip.net and n not in cl['except']]; outs += [(n, differs([n])) for n in there if n not in named]
            if not all(any(n.startswith(x) for n in there) for x in w) or set(cl['except']) - set(some): raise SystemExit(f'CLAIMS_ERROR no register {[x for x in w if not any(n.startswith(x) for n in there)]} {set(cl["except"]) - set(some)}')
            print(f'REGISTERS {len(there)} claimed ({sum(len(chip.net[n]) for n in there)} bits), {len(cl["except"])} not:', *cl['except'], '; constant, or read by nothing, so not in the circuit:', *(n for n in some if n not in chip.net))
        elif kind == 'when': outs.append((f'{w[0]}: ' + ' '.join(w[1:]), g.land(val(0, w[0] + '[0]'), differs(w[1:]))))      # ... in a clock with w[0]
        elif kind == 'after':                                                                      # ... in the clock after one with all of w[0] (A,B,...) in both copies
            c = 1
            for n in w[0].split(','): c = g.land(c, g.land(prev(n + '[0]'), prev(n + '[0]', 1)))
            outs.append((f'after {w[0]}: ' + ' '.join(w[1:]), g.land(c, differs(w[1:]))))
        elif kind == 'lands':                                                                      # lands WE SEL ENTRIES NET...: entry SEL of NET, the clock after WE
            we, sel, n = prev(w[0] + '[0]'), [prev(b) for b in chip.net[w[1]]], int(w[2])
            for e in range(n):
                hit = we; r = 0
                for i, s in enumerate(sel): hit = g.land(hit, s ^ (e >> i & 1 ^ 1))
                for net in w[3:]:
                    bits = chip.net[net]; k = len(bits) // n
                    for b in bits[e * k:e * k + k]: r = g.lor(r, g.xor(val(0, b), val(1, b)))
                outs.append((f'after {w[0]} {e}: ' + ' '.join(w[3:]), g.land(hit, r)))
        else: raise SystemExit(f'CLAIMS_ERROR kind {kind}')
    return [(n, g.land(on, o)) for n, o in outs]

def undef(chip, cl, out):
    g = Aig(); und = chip.undefined({**chip.sram_bits(cl['same']), **chip.sram_bits(cl['free'])}); base = {}; copies = []
    for t in 'ab':
        v = [0] * (chip.M + 1)
        for i in range(1, chip.I + chip.L + 1):
            if i in und: v[i] = g.input()
            else:
                if i not in base: base[i] = g.input()
                v[i] = base[i]
        for i in range(chip.I + chip.L + 1, chip.M + 1): x, y = chip.a[i], chip.b[i]; v[i] = g.land(v[x >> 1] ^ (x & 1), v[y >> 1] ^ (y & 1))
        copies.append(v)
    keys = set(chip.next) | {k for n, k in chip.lit.items() if '$' not in n}; r = 0
    for k in sorted(keys): r = g.lor(r, g.xor(copies[0][k >> 1], copies[1][k >> 1]))
    print(f'UNDEF {len(und)} undefined bits, {len(keys)} next values and named nets:', g.write(out, [('an_undefined_bit_matters', r)]))

def can_differ(g, pairs, tmp):
    """The pairs of signals of g that are not the same in every state. Not the same circuit is not enough: random states
    show most of the real differences, and ABC has to prove that the others are the same."""
    d = {}; r = set()
    for x, y in pairs:
        o = 0 if x == y else g.xor(x, y)
        if o == 1: r.add((x, y))
        elif o: d.setdefault(o, []).append((x, y))
    if not d: return r
    rnd = random.Random(1); n = 16384; full = (1 << n) - 1; v = [0] * len(g.node)
    for i, x in enumerate(g.node):
        if x and x[0] == 'a': a, b = (v[k >> 1] ^ (full if k & 1 else 0) for k in x[1:]); v[i] = a & b
        elif x: v[i] = rnd.getrandbits(n)
    todo = [[o for o in d if not v[o >> 1] ^ (full if o & 1 else 0)]]; r |= {p for o in d if o not in set(todo[0]) for p in d[o]}
    while todo:                                                           # a group is proved the same at once, or cut in two
        group = todo.pop(); any1 = 0
        if not group: continue
        for o in group: any1 = g.lor(any1, o)
        g.write(tmp, [('differ', any1)], comb=True)
        t = subprocess.run([os.environ.get('ABC', 'yosys-abc'), '-c', f'read_aiger {tmp}; iprove'], capture_output=True, text=True, timeout=900).stdout
        if os.environ.get('trace'): print('  ', len(group), 'of', len(d), 'not hit:', [l for l in t.split('\n') if 'SATISF' in l or 'Time' in l][-1:], flush=True)
        if 'UNSATISFIABLE' in t: continue
        if 'SATISFIABLE' not in t: raise SystemExit(f'STRUCT UNDECIDED {len(group)} pairs')
        if len(group) == 1: r |= set(d[group[0]])
        else: todo += [group[:len(group) // 2], group[len(group) // 2:]]
    return r

def struct(chip, cl, out):
    regs = set(range(chip.I + 1, chip.I + chip.L + 1)); E = set(regs); rounds = 0; nm = chip.register_names()
    while True:
        g, (va, vb), first = pair(chip, cl, E); rounds += 1
        nx = {i: (va[chip.next[i - chip.I - 1] >> 1], vb[chip.next[i - chip.I - 1] >> 1]) for i in E}; ask = {i for i in E if nm.get(i, '').startswith(tuple(cl['settle']))}
        bad = can_differ(g, {nx[i] for i in ask}, out); out_of = {i for i in E if (nx[i] in bad if i in ask else nx[i][0] != nx[i][1])}
        if os.environ.get('trace'): print('round', rounds, len(E), 'leave', len(out_of), flush=True)
        if not out_of: break
        E -= out_of
    outs = claims(chip, cl, g, (va, vb), first); D = regs - E
    bad = can_differ(g, {(o, 0) for _, o in outs}, out) if cl['settle'] else {(o, 0) for _, o in outs if o}; left = [(n, o) for n, o in outs if (o, 0) in bad]
    print(f'STRUCT {len(E)} of {len(regs)} registers agree for ever once they agree ({rounds} rounds); {len(outs) - len(left)} of {len(outs)} claims closed, {len(left)} left:', '; '.join(n for n, _ in left) or 'none')
    w = {}
    for i in D: n = nm.get(i, '(unnamed)').rsplit('[', 1)[0]; w[n] = w.get(n, 0) + 1
    print('MAY_DIFFER', ' '.join(f'{n}:{c}' for n, c in sorted(w.items())))
    print('SMALL', g.write(out, left))

if __name__ == '__main__':
    if len(sys.argv) != 6 or sys.argv[1] not in ('undef', 'pair', 'struct', 'started'): raise SystemExit(__doc__)
    mode, aig, names, claim_file, out = sys.argv[1:]; chip, cl = Chip(aig, names), read_claims(claim_file)
    if mode == 'undef': undef(chip, cl, out)
    if mode == 'struct': struct(chip, cl, out)
    if mode in ('pair', 'started'):
        g, copies, first = pair(chip, cl, set(), started(chip) if mode == 'started' else None); outs = claims(chip, cl, g, copies, first); print(f'{mode.upper()} {len(outs)} claims:', g.write(out, outs))
        open(out + '.names', 'w', encoding='utf8').write(''.join(n + '\n' for n, _ in outs))
