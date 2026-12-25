#!/usr/bin/env python3
# 칩의 Verilog 를 yosys 로 읽어, 한 clock 씩 계산하는 JavaScript 모형으로 옮기는 도구 (브라우저 시연용)
"""Translate the chip's Verilog into a JavaScript model that is exact to the clock.

  python3 tools/rtl2js.py -o chip.js            needs yosys (tested with 0.69)

yosys reads src/ and the behavioural SRAM models of macro/, flattens them and leaves word level
cells (add, mux, compare, flip-flop, memory). Every cell becomes one JavaScript expression, in
the order in which the values depend on each other. The model has no knowledge of any protocol
and nothing in it is written by hand for this chip.

  const c = makeChip();
  c.rise();                        // a rising clock edge: the registers take their next values
  c.settle(ui_in, uio_in, rst_n);  // the inputs after it; then c.uo_out(), c.uio_out(), c.uio_oe()
  c.fall();                        // the falling edge (a few registers use it), then settle() again

What it leaves out: delays inside a clock (the fine delay lines are wires, as in the FPGA build,
-DSYNTHESIS) and unknown values (a register that was never written starts at 0).
"""
import argparse
import collections
import glob
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOP = "tt_um_taehyun9999_protocol_emulator"
YS = """
read_verilog -DSYNTHESIS -DFUNCTIONAL {src}
read_verilog -DSYNTHESIS -DFUNCTIONAL {mem}
hierarchy -check -top {top}
proc
flatten
opt -full
memory -nomap
opt -full
pmuxtree
opt -full
opt_share
opt -full
delete */t:$scopeinfo
clean -purge
write_json {out}
"""
CHUNK = 20           # cells in one function; a function runs again only when a value that it reads has changed (20 was the fastest of 20 to 400)


def netlist(root, yosys):
    src = [os.path.join(root, "src", "project.v")] + sorted(glob.glob(os.path.join(root, "src", "pe_*.v")))
    m = os.path.join(root, "macro", "RM_IHPSG13_1P_{0}x16_c2_bm_bist", "{1}.v")
    mem = [m.format(1024, "RM_IHPSG13_1P_core_behavioral_bm_bist"), m.format(1024, "RM_IHPSG13_1P_1024x16_c2_bm_bist"),
           m.format(512, "RM_IHPSG13_1P_512x16_c2_bm_bist")]
    with tempfile.TemporaryDirectory() as d:
        out, ys = os.path.join(d, "chip.json"), os.path.join(d, "chip.ys")
        with open(ys, "w", encoding="utf8") as f:
            f.write(YS.format(src=" ".join(src), mem=" ".join(mem), top=TOP, out=out))
        subprocess.run([yosys, "-q", ys], check=True)
        with open(out, encoding="utf8") as f:
            return json.load(f)["modules"][TOP]


def lit(v):
    """an int32 literal"""
    v &= 0xFFFFFFFF
    return str(v - (1 << 32) if v >> 31 else v)


def mask(w):
    return (1 << w) - 1


class Gen:
    def __init__(self, mod):
        self.cells = {n: c for n, c in mod["cells"].items()}
        self.ports = mod["ports"]
        self.where = {}      # net bit -> (word, bit)
        self.words = []      # (width, kind) of each word; kind: "in", "ff", "wire"
        self.base = []       # first index of the word in S
        self.out_of = {}     # cell -> word
        self.build_words()

    def new_word(self, bits, kind):
        w = len(self.words)
        self.words.append((len(bits), kind))
        for i, b in enumerate(bits):
            if isinstance(b, int):
                assert b not in self.where, "net bit with two drivers"
                self.where[b] = (w, i)
        return w

    def build_words(self):
        self.ff, self.mem, self.comb = [], [], []
        self.port_word = {}
        for n, c in self.cells.items():
            t = c["type"]
            if t in ("$dff", "$dffe", "$adff", "$adffe", "$sdff", "$sdffe", "$sdffce"):
                self.ff.append(n)
            elif t == "$mem_v2":
                self.mem.append(n)
            else:
                self.comb.append(n)
        # registers of the rising edge first, then those of the falling edge
        self.ff.sort(key=lambda n: self.cells[n]["parameters"]["CLK_POLARITY"][-1] == "0")
        self.neg = {n for n in self.ff if self.cells[n]["parameters"]["CLK_POLARITY"][-1] == "0"}
        for n in self.ff:
            self.out_of[n] = self.new_word(self.cells[n]["connections"]["Q"], "neg" if n in self.neg else "ff")
        for n in self.mem:
            sync = int(self.cells[n]["parameters"]["RD_CLK_ENABLE"], 2)
            self.out_of[n] = self.new_word(self.cells[n]["connections"]["RD_DATA"], "ff" if sync else "wire")
        for p, d in self.ports.items():
            if d["direction"] == "input":
                self.port_word[p] = self.new_word(d["bits"], "in")
        for n in self.comb:
            self.out_of[n] = self.new_word(self.cells[n]["connections"]["Y"], "wire")
        order = sorted(range(len(self.words)), key=lambda w: {"ff": 0, "neg": 1, "in": 2, "wire": 3}[self.words[w][1]])
        self.base, at = [0] * len(self.words), 0
        self.n_pos = self.n_ff = 0
        for w in order:
            self.base[w] = at
            at += (self.words[w][0] + 31) // 32
            if self.words[w][1] == "ff":
                self.n_pos = at
            if self.words[w][1] in ("ff", "neg"):
                self.n_ff = at
        self.size = at

    # ---- expressions ----
    def pieces(self, bits):
        """runs of consecutive bits of one word: (word, limb, source bit, dest bit, length, repeat) and the constant"""
        out, const, i = [], 0, 0
        while i < len(bits):
            b = bits[i]
            if not isinstance(b, int):
                const |= (1 if b == "1" else 0) << i
                i += 1
                continue
            w, k = self.where[b]
            n = 1
            if i + 1 < len(bits) and bits[i + 1] == b:           # one bit repeated (sign extension)
                while i + n < len(bits) and bits[i + n] == b:
                    n += 1
                out.append((w, k // 32, k % 32, i, n, True))
            else:
                while i + n < len(bits) and isinstance(bits[i + n], int) and self.where[bits[i + n]] == (w, k + n) and (k + n) % 32:
                    n += 1
                out.append((w, k // 32, k % 32, i, n, False))
            i += n
        return out, const

    def expr(self, bits, ref):
        """an int32 expression for up to 32 bits"""
        assert len(bits) <= 32
        ps, const = self.pieces(bits)
        parts = []
        for w, limb, s, d, n, rep in ps:
            v = ref(w, limb)
            lw = min(32, self.words[w][0] - 32 * limb)           # valid bits of this limb
            m = mask(n) << d
            if rep:
                bit = f"({v}>>>{s}&1)" if lw > 1 else v
                parts.append(f"(-{bit}&{lit(m)})")
                continue
            if s == d:
                x = v if n == lw else f"({v}&{lit(m)})"
            elif s > d:
                x = f"({v}>>>{s - d})" if (s + n == lw and d == 0) else f"({v}>>>{s - d}&{lit(m)})"
            else:
                x = f"({v}<<{d - s})" if (s == 0 and n == lw) or d + n == 32 and s == 0 else f"({v}<<{d - s}&{lit(m)})"
            parts.append(x)
        if const:
            parts.append(lit(const))
        if not parts:
            return "0"
        return parts[0] if len(parts) == 1 else "(" + "|".join(parts) + ")"

    def deps(self, bits):
        return {self.where[b][0] for b in bits if isinstance(b, int)}

    # ---- one combinational cell -> list of limb expressions ----
    def cell(self, n, ref):
        c = self.cells[n]
        t, p, q = c["type"], c["parameters"], c["connections"]
        A, B, Y = q.get("A", []), q.get("B", []), q["Y"]
        sa, sb = (int(p.get(k, "0"), 2) for k in ("A_SIGNED", "B_SIGNED"))
        wy = len(Y)

        def ext(bits, signed, w):
            """bits extended to w (two's complement when signed)"""
            fill = bits[-1] if signed and bits else "0"
            return (bits + [fill] * w)[:w]

        def e(bits):
            return self.expr(bits, ref)

        def limbs(bits):
            return [bits[i:i + 32] for i in range(0, len(bits), 32)]

        def cut(x, w):
            return x if w >= 32 else f"({x}&{lit(mask(w))})"

        if t == "$mux":
            s = e(q["S"])
            return [f"({s}?{e(b)}:{e(a)})" for a, b in zip(limbs(A), limbs(B))]
        if t in ("$and", "$or", "$xor", "$xnor"):
            op = {"$and": "&", "$or": "|", "$xor": "^", "$xnor": "^~"}[t]
            r = [f"({e(a)}{op}{e(b)})" for a, b in zip(limbs(ext(A, sa, wy)), limbs(ext(B, sb, wy)))]
            return [cut(x, min(32, wy - 32 * i)) for i, x in enumerate(r)] if t == "$xnor" else r
        if t == "$not":
            return [cut(f"~{e(a)}", len(a)) for a in limbs(ext(A, sa, wy))]
        if t in ("$logic_not", "$logic_and", "$logic_or", "$reduce_or", "$reduce_bool", "$reduce_and", "$reduce_xor"):
            def nz(bits):
                return "(" + "|".join(e(x) for x in limbs(bits)) + ")"
            one = len(A) == 1
            if t == "$logic_not":
                r = f"({e(A)}^1)" if one else f"({nz(A)}?0:1)"
            elif t in ("$reduce_or", "$reduce_bool"):
                r = e(A) if one else f"({nz(A)}?1:0)"
            elif t == "$reduce_and":
                assert len(A) <= 32
                r = f"({e(A)}==={lit(mask(len(A)))}?1:0)"
            elif t == "$reduce_xor":
                assert len(A) <= 32
                r = f"par({e(A)})"
            elif one and len(B) == 1:
                r = f"({e(A)}{'&' if t == '$logic_and' else '|'}{e(B)})"
            else:
                r = f"(({nz(A)}!==0{'&&' if t == '$logic_and' else '||'}{nz(B)}!==0)?1:0)"
            return [r] + ["0"] * ((wy - 1) // 32)
        if t in ("$eq", "$ne", "$lt", "$le", "$gt", "$ge"):
            w = max(len(A), len(B))
            sg = sa and sb
            assert w <= 32, (t, w)
            if t in ("$eq", "$ne"):
                r = f"({e(ext(A, sg, w))}{'===' if t == '$eq' else '!=='}{e(ext(B, sg, w))}?1:0)"
            else:
                op = {"$lt": "<", "$le": "<=", "$gt": ">", "$ge": ">="}[t]
                a, b = (e(ext(x, sg, 32)) if sg else e(x) + (">>>0" if len(x) == 32 else "") for x in (A, B))
                r = f"(({a}){op}({b})?1:0)"
            return [r]
        if t in ("$add", "$sub", "$mul", "$neg"):
            # a 33 bit negate feeds signed shift amounts only: its low 32 bits are the same number
            w = min(wy, 32)
            a = e(ext(A, sa and (sb or t == "$neg"), w))
            if t == "$neg":
                r = f"(0-{a})"
            else:
                b = e(ext(B, sa and sb, w))
                r = f"Math.imul({a},{b})" if t == "$mul" else f"({a}{'+' if t == '$add' else '-'}{b})"
            r = f"({r}|0)" if w == 32 else cut(r, w)
            return [r] + ([f"({r}>>31&{lit(mask(wy - 32))})"] if wy > 32 else [])
        if t in ("$shl", "$shr", "$sshr", "$shift", "$shiftx"):
            assert t != "$sshr"
            wb = len(B)
            sg = sb and t in ("$shift", "$shiftx")
            amount = e(ext(B, True, 32)) if sg else e(B[:32])
            w = max(len(A), wy)
            a = limbs(ext(A, sa and t != "$shiftx", w))
            if t == "$shl":
                assert wy <= 32
                x = f"({e(a[0])}<<{amount})" if wb <= 5 else f"shl({e(a[0])},{amount})"
                return [cut(x, wy)]
            if len(a) == 1 and not sg:
                x = f"({e(a[0])}>>>{amount})" if wb <= 5 else f"shr({e(a[0])},{amount})"
                return [cut(x, wy)]
            assert len(a) <= 4
            args = ",".join(e(x) for x in a) + ",0" * (4 - len(a))
            return [cut(f"win({args},{amount}{'+' + str(32 * i) if i else ''})", min(32, wy - 32 * i)) for i in range((wy + 31) // 32)]
        raise SystemExit(f"cell type {t} is not handled")

    # ---- order and chunks ----
    def emit(self):
        nodes = self.comb + [n for n in self.mem if self.words[self.out_of[n]][1] == "wire"]
        need = {}
        for n in nodes:
            q = self.cells[n]["connections"]
            bits = q["RD_ADDR"] if self.cells[n]["type"] == "$mem_v2" else [b for k, v in q.items() if k != "Y" for b in v]
            need[n] = {w for w in self.deps(bits) if self.words[w][1] == "wire"}
        by_word = {self.out_of[n]: n for n in nodes}
        users, left = collections.defaultdict(list), {}
        for n in nodes:
            left[n] = len(need[n])
            for w in need[n]:
                users[by_word[w]].append(n)
        # depth first from the ready cells, so that a value is used soon after it is made
        order, stack = [], [n for n in reversed(nodes) if left[n] == 0]
        while stack:
            n = stack.pop()
            order.append(n)
            for u in users[n]:
                left[u] -= 1
                if left[u] == 0:
                    stack.append(u)
        if len(order) != len(nodes):
            raise SystemExit("combinational loop through " + ", ".join([n for n in nodes if left[n]][:5]))
        self.order = order
        chunks = [order[i:i + CHUNK] for i in range(0, len(order), CHUNK)]
        home = {self.out_of[n]: k for k, ch in enumerate(chunks) for n in ch}
        # a value that is only used inside its own chunk stays a local variable
        outside = set()
        for k, ch in enumerate(chunks):
            for n in ch:
                for w in need[n]:
                    if home[w] != k:
                        outside.add(w)
        ff_bits = []
        for n in self.ff:
            ff_bits += [b for k, v in self.cells[n]["connections"].items() if k != "Q" for b in v]
        for n in self.mem:
            ff_bits += [b for k, v in self.cells[n]["connections"].items() if k != "RD_DATA" for b in v]
        for d in self.ports.values():
            if d["direction"] == "output":
                ff_bits += d["bits"]
        outside |= {w for w in self.deps(ff_bits) if self.words[w][1] == "wire"}

        mem_id = {n: i for i, n in enumerate(self.mem)}
        code, reads = [], []             # reads[k]: the indices of S that function k reads
        mem_reader = {}
        for k, ch in enumerate(chunks):
            seen, body = set(), []
            mine = {self.out_of[n] for n in ch}

            def ref(w, limb):
                name = f"v{self.base[w] + limb}"
                if w not in mine:
                    seen.add(self.base[w] + limb)
                return name
            for n in ch:
                w = self.out_of[n]
                if self.cells[n]["type"] == "$mem_v2":
                    mem_reader[n] = k
                    xs = [f"M{mem_id[n]}[{self.expr(self.cells[n]['connections']['RD_ADDR'], ref)}]"]
                else:
                    xs = self.cell(n, ref)
                for i, x in enumerate(xs):
                    v = f"v{self.base[w] + i}"
                    body.append(f"const {v}={x};" + (f"if(S[{self.base[w] + i}]!=={v}){{S[{self.base[w] + i}]={v};k({self.base[w] + i});}}" if w in outside else ""))
            reads.append(sorted(seen))
            code.append(f"function f{k}(){{\n" + "".join(f"const v{i}=S[{i}];" for i in sorted(seen)) + "\n" + "\n".join(body) + "\n}")
        self.chunks = len(chunks)

        # flip-flops: the next values go to N, then all of them are taken at once
        seq = {0: [], 1: []}
        parts, seen, at_ = [], set(), []

        def sref(w, limb):
            seen.add(self.base[w] + limb)
            return f"v{self.base[w] + limb}"

        def flush(edge):
            if parts:
                seq[edge].append((len(reads), min(at_), max(at_) + 1))
                code.append(f"function f{len(reads)}(){{\n" + "".join(f"const v{i}=S[{i}];" for i in sorted(seen)) + "\n" + "\n".join(parts) + "\n}")
                reads.append(sorted(seen))
                at_.clear()
                parts.clear()
                seen.clear()
        started = False
        for n in self.ff:
            c = self.cells[n]
            q, p, w = c["connections"], c["parameters"], self.out_of[n]
            wd = len(q["Q"])
            if n in self.neg and not seq[1] and not started:
                flush(0)
                started = True
            for i in range((wd + 31) // 32):
                at = self.base[w] + i
                x = self.expr(q["D"][32 * i:32 * i + 32], sref)
                if "EN" in q:
                    en = self.expr(q["EN"], sref)
                    x = f"({en}?{x}:{sref(w, i)})" if int(p["EN_POLARITY"], 2) else f"({en}?{sref(w, i)}:{x})"
                for r in ("SRST", "ARST"):
                    if r in q:
                        val = p[r + "_VALUE"][::-1][32 * i:32 * i + 32]
                        val = sum(1 << k for k, ch in enumerate(val) if ch == "1")
                        rs = self.expr(q[r], sref)
                        x = f"({rs}?{lit(val)}:{x})" if int(p[r + "_POLARITY"], 2) else f"({rs}?{x}:{lit(val)})"
                assert c["type"] != "$sdffce"
                parts.append(f"N[{at}]={x};")
                at_.append(at)
            if len(parts) >= CHUNK:
                flush(1 if started else 0)
        flush(1 if started else 0)
        mem_code, seen = [], set()

        def mref(w, limb):
            seen.add(self.base[w] + limb)
            return f"v{self.base[w] + limb}"
        for n in self.mem:
            c = self.cells[n]
            q, p, i = c["connections"], c["parameters"], mem_id[n]
            assert int(p["WR_PORTS"], 2) == 1 and int(p["RD_PORTS"], 2) == 1 and len(q["WR_DATA"]) <= 32
            en = self.expr(q["WR_EN"], mref)
            wa = self.expr(q["WR_ADDR"], mref)
            wd = self.expr(q["WR_DATA"], mref)
            again = f"D[{mem_reader[n]}]=1;" if n in mem_reader else ""
            wr = f"{{const e={en};if(e){{const a={wa};M{i}[a]=M{i}[a]&~e|{wd}&e;{again}}}}}"
            rd = ""
            if self.words[self.out_of[n]][1] == "ff":
                at = self.base[self.out_of[n]]
                x = f"M{i}[{self.expr(q['RD_ADDR'], mref)}]"
                assert int(p["RD_TRANSPARENCY_MASK"], 2) == 1 and set(q["RD_ARST"]) == {"0"} and set(q["RD_SRST"]) == {"0"}
                rd = f"if({self.expr(q['RD_EN'], mref)}){{const x={x};if(S[{at}]!==x){{S[{at}]=x;k({at});}}}}"
            mem_code.append(wr + rd)                               # write first: the read port sees the new data
        code.append(f"function mem_(){{\n" + "".join(f"const v{i}=S[{i}];" for i in sorted(seen)) + "\n" + "\n".join(mem_code) + "\n}")

        def port(p):
            return self.expr(self.ports[p]["bits"], lambda w, limb: f"S[{self.base[w] + limb}]")
        sizes = [int(self.cells[n]["parameters"]["SIZE"], 2) for n in self.mem]
        ins = {p: self.base[w] for p, w in self.port_word.items()}
        users = collections.defaultdict(list)
        for k, r in enumerate(reads):
            for i in r:
                users[i].append(k)
        first, flat = [0], []
        for i in range(self.size):
            flat += users[i]
            first.append(len(flat))

        def table(edge):
            return "[" + ",".join(f"[f{k},{k},{lo},{hi}]" for k, lo, hi in seq[edge]) + "]"
        return "\n".join([
            "function makeChip(){",
            f"const S=new Int32Array({self.size}),N=new Int32Array({self.n_ff}),D=new Uint8Array({len(reads)}).fill(1);",
            "// D[f] = 1: function f has to run again. The functions that read S[i] are U[A[i]] to U[A[i+1]-1].",
            f"const A=new Uint16Array({json.dumps(first, separators=(',', ':'))}),U=new Uint16Array({json.dumps(flat, separators=(',', ':'))});",
            "function k(i){for(let j=A[i],e=A[i+1];j<e;j++)D[U[j]]=1;}",
            "const " + ",".join(f"M{i}=new Int32Array({s})" for i, s in enumerate(sizes)) + ";",
            "function par(x){x^=x>>>16;x^=x>>>8;x^=x>>>4;return 0x6996>>>(x&15)&1;}",
            "function shl(a,b){return b>>>0>31?0:a<<b;}",
            "function shr(a,b){return b>>>0>31?0:a>>>b;}",
            "// 32 bits of the 128 bit number d,c,b,a from bit s on (s may be negative)",
            "function win(a,b,c,d,s){if(s<0)return s<=-32?0:a<<-s;if(s>127)return 0;const k=s>>>5,o=s&31,",
            "l=k===0?a:k===1?b:k===2?c:d;if(!o)return l;const h=k===0?b:k===1?c:k===2?d:0;return l>>>o|h<<32-o;}",
            *code,
            "const C=[" + ",".join(f"f{k}" for k in range(self.chunks)) + f"],R={table(0)},L={table(1)};",
            "function put(i,v){if(S[i]!==v){S[i]=v;k(i);}}",
            "// next values of the registers of one edge first, then all of them are taken",
            "function edge(T,mem){for(let t=0;t<T.length;t++){const q=T[t];if(D[q[1]])q[0]();}if(mem)mem_();",
            "for(let t=0;t<T.length;t++){const q=T[t];if(D[q[1]]){D[q[1]]=0;for(let i=q[2],e=q[3];i<e;i++)if(S[i]!==N[i]){S[i]=N[i];G[g++]=i;}}}",
            "while(g)k(G[--g]);}",
            f"const G=new Uint16Array({self.n_ff});let g=0;",
            "return {",
            f"settle(ui_in,uio_in,rst_n){{put({ins['ui_in']},ui_in);put({ins['uio_in']},uio_in);put({ins['rst_n']},rst_n);put({ins['ena']},1);",
            "for(let j=0;j<C.length;j++)if(D[j]){D[j]=0;C[j]();}},",
            "rise(){edge(R,true);},fall(){edge(L,false);},",
            f"uo_out(){{return {port('uo_out')};}},uio_out(){{return {port('uio_out')};}},uio_oe(){{return {port('uio_oe')};}},",
            "state:S};",
            "}", ""])


def main():
    ap = argparse.ArgumentParser(description="Translate the chip's Verilog into a clock exact JavaScript model.")
    ap.add_argument("-o", "--output", default="chip.js")
    ap.add_argument("--root", default=ROOT, help="repository with src/ and macro/")
    ap.add_argument("--yosys", default="yosys")
    ap.add_argument("--json", help="use this yosys netlist instead of running yosys")
    a = ap.parse_args()
    if a.json:
        with open(a.json, encoding="utf8") as f:
            mod = json.load(f)["modules"][TOP]
    else:
        mod = netlist(a.root, a.yosys)
    g = Gen(mod)
    text = g.emit()
    with open(a.output, "w", encoding="utf8") as f:
        f.write(text)
    # does an output depend on an input in the same clock?
    reach = {}
    for n in g.order:
        q = g.cells[n]["connections"]
        s = set()
        for k, v in q.items():
            if k in ("Y", "RD_DATA"):
                continue
            for w in g.deps(v):
                kind = g.words[w][1]
                s |= reach.get(w, set()) if kind == "wire" else ({w} if kind == "in" else set())
        reach[g.out_of[n]] = s
    names = {w: p for p, w in g.port_word.items()}
    for p in ("uo_out", "uio_out", "uio_oe"):
        s = set()
        for w in g.deps(g.ports[p]["bits"]):
            s |= reach.get(w, set())
        print(f"{p} depends on {sorted(names[w] for w in s) or 'no input'} in the same clock")
    print(f"{a.output}: {len(g.comb)} cells, {len(g.ff)} registers ({sum(len(g.cells[n]['connections']['Q']) for n in g.ff)} bits), "
          f"{len(g.mem)} memories, {g.chunks} chunks, {len(text) // 1024} KB")


if __name__ == "__main__":
    sys.exit(main())
