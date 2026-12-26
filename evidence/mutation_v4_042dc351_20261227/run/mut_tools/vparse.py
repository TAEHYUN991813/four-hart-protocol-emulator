# 변이 위치를 찾으려고 Verilog 소스를 토큰으로 나누고 식과 문장을 해석하는 작은 파서
"""Tokenizer and expression/statement parser for the Verilog subset used in src/.

It is not a general Verilog front end. It understands exactly what the mutation
generator needs: module items (declarations with initializers, localparams, continuous
assignments, always blocks, generate loops, instances) and expressions, and it records
the character span of every node so a mutation is a plain text edit of the original
file. Anything it does not understand raises ParseError, so a silent gap is not
possible: the generator stops instead of skipping code.
"""

import re

TOKEN_RE = re.compile(
    r"""
    (?P<ws>\s+)
  | (?P<lcom>//[^\n]*)
  | (?P<bcom>/\*.*?\*/)
  | (?P<attr>\(\*(?!\)).*?\*\))
  | (?P<dir>`[A-Za-z_]\w*)
  | (?P<num>\d[\d_]*\s*'[sS]?[bBoOdDhH][0-9a-fA-FxXzZ_?]+|'[sS]?[bBoOdDhH][0-9a-fA-FxXzZ_?]+|\d[\d_]*)
  | (?P<sys>\$[A-Za-z_]\w*)
  | (?P<id>[A-Za-z_][\w$]*)
  | (?P<op><<<|>>>|===|!==|==|!=|<=|>=|&&|\|\||<<|>>|~&|~\||~\^|\^~|\+:|-:|\*\*|[-+*/%<>!~&|^?:=;,.()\[\]{}\#@])
    """,
    re.S | re.X,
)

DIRECTIVES_WITH_ARG = {"`ifdef", "`ifndef", "`default_nettype", "`include", "`timescale"}


class ParseError(Exception):
    pass


class Tok:
    __slots__ = ("kind", "text", "start", "end", "line")

    def __init__(self, kind, text, start, end, line):
        self.kind, self.text, self.start, self.end, self.line = kind, text, start, end, line

    def __repr__(self):
        return f"Tok({self.kind},{self.text!r},L{self.line})"


def tokenize(src, defines=()):
    """Significant tokens of src, with inactive `ifdef regions removed."""
    toks = []
    pos, line = 0, 1
    while pos < len(src):
        m = TOKEN_RE.match(src, pos)
        if not m:
            raise ParseError(f"line {line}: cannot tokenize {src[pos:pos + 20]!r}")
        kind = m.lastgroup
        text = m.group()
        if kind not in ("ws", "lcom", "bcom", "attr"):
            toks.append(Tok(kind, text, pos, m.end(), line))
        line += text.count("\n")
        pos = m.end()

    # stack: one [active, taken] per open `ifdef; taken = a branch of the chain was active
    out, stack, i = [], [], 0
    macros = set()
    while i < len(toks):
        t = toks[i]
        active = all(s[0] for s in stack)
        if t.kind == "dir":
            if t.text in ("`ifdef", "`ifndef"):
                name = toks[i + 1].text
                hit = name in defines
                on = hit if t.text == "`ifdef" else not hit
                stack.append([on, on])
                i += 2
                continue
            if t.text == "`elsif":
                on = not stack[-1][1] and toks[i + 1].text in defines
                stack[-1] = [on, stack[-1][1] or on]
                i += 2
                continue
            if t.text == "`else":
                stack[-1] = [not stack[-1][1], True]
                i += 1
                continue
            if t.text == "`endif":
                stack.pop()
                i += 1
                continue
            if t.text == "`timescale":  # `timescale 1ns / 1ps: the rest of its line
                i += 1
                while i < len(toks) and toks[i].line == t.line:
                    i += 1
                continue
            if t.text in DIRECTIVES_WITH_ARG:
                i += 2
                continue
            # v4: `define NAME VALUE on one line (pe_pblock.v PE_SU_RXD): the line is skipped, and a
            # later use of `NAME is read as an identifier, so no operator edits the macro itself
            if t.text == "`define":
                if active:
                    macros.add("`" + toks[i + 1].text)
                i += 1
                while i < len(toks) and toks[i].line == t.line:
                    i += 1
                continue
            if t.text in macros:
                if active:
                    out.append(Tok("id", t.text, t.start, t.end, t.line))
                i += 1
                continue
            raise ParseError(f"line {t.line}: unsupported directive {t.text}")
        if active:
            out.append(t)
        i += 1
    if stack:
        raise ParseError("unterminated `ifdef")
    return out


class Node:
    """Expression node. start/end are token indexes (end exclusive)."""

    __slots__ = ("kind", "op", "kids", "start", "end", "tok")

    def __init__(self, kind, start, end, op=None, kids=(), tok=None):
        self.kind, self.start, self.end, self.op, self.kids, self.tok = kind, start, end, op, list(kids), tok

    def walk(self):
        yield self
        for k in self.kids:
            yield from k.walk()


BINARY_PREC = {
    "**": 12,
    "*": 11, "/": 11, "%": 11,
    "+": 10, "-": 10,
    "<<": 9, ">>": 9, "<<<": 9, ">>>": 9,
    "<": 8, "<=": 8, ">": 8, ">=": 8,
    "==": 7, "!=": 7, "===": 7, "!==": 7,
    "&": 6, "~&": 6,
    "^": 5, "~^": 5, "^~": 5,
    "|": 4, "~|": 4,
    "&&": 3,
    "||": 2,
}
UNARY_OPS = {"+", "-", "!", "~", "&", "~&", "|", "~|", "^", "~^", "^~"}


# Named generate blocks that only give tests a view of internal state (pe_core u_hart0 and
# u_hart1, read by test_iss_diff and test_iss_chip; unused, so synthesis drops them).
PROBE_BLOCKS = {"u_hart0", "u_hart1"}


class Parser:
    """Parses one file. Collects 'sites': (context, payload) tuples for the generator."""

    def __init__(self, src, defines=()):
        self.src = src
        self.t = tokenize(src, defines)
        self.i = 0
        self.modules = []  # dicts: name, sites

    # ---- token helpers ----
    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else None

    def text(self, k=0):
        p = self.peek(k)
        return p.text if p else None

    def take(self, expect=None):
        tok = self.peek()
        if tok is None:
            raise ParseError("unexpected end of file")
        if expect is not None and tok.text != expect:
            raise ParseError(f"line {tok.line}: expected {expect!r}, got {tok.text!r}")
        self.i += 1
        return tok

    def skip_balanced(self, open_, close):
        """At an opening token: skip to just after its matching close."""
        self.take(open_)
        depth = 1
        while depth:
            tok = self.take()
            if tok.text == open_:
                depth += 1
            elif tok.text == close:
                depth -= 1

    def skip_to(self, stop):
        while self.text() != stop:
            if self.text() in ("(", "[", "{"):
                self.skip_balanced(self.text(), {"(": ")", "[": "]", "{": "}"}[self.text()])
            else:
                self.take()
        self.take(stop)

    # ---- expressions ----
    def expr(self, min_prec=0):
        if self.text() is None:
            raise ParseError("unexpected end in expression")
        start = self.i
        left = self.unary()
        while True:
            op = self.text()
            tok = self.peek()
            if op == "?" and min_prec <= 1:
                self.take("?")
                a = self.expr(0)
                self.take(":")
                b = self.expr(1)
                left = Node("ternary", start, self.i, "?", (left, a, b), tok)
                continue
            prec = BINARY_PREC.get(op) if tok is not None and tok.kind == "op" else None
            if prec is None or prec < min_prec or prec <= 1:
                break
            self.take()
            right = self.expr(prec + 1)
            left = Node("binary", start, self.i, op, (left, right), tok)
        return left

    def unary(self):
        tok = self.peek()
        if tok.kind == "op" and tok.text in UNARY_OPS:
            start = self.i
            self.take()
            operand = self.unary()
            return Node("unary", start, self.i, tok.text, (operand,), tok)
        return self.primary()

    def primary(self):
        tok = self.peek()
        start = self.i
        if tok.kind == "num":
            self.take()
            return Node("num", start, self.i, tok=tok)
        if tok.kind == "sys":
            self.take()
            self.take("(")
            arg = self.expr()
            self.take(")")
            return Node("call", start, self.i, tok.text, (arg,), tok)
        if tok.text == "(":
            self.take("(")
            inner = self.expr()
            self.take(")")
            return Node("paren", start, self.i, None, (inner,), tok)
        if tok.text == "{":
            self.take("{")
            first = self.expr()
            if self.text() == "{":
                self.take("{")
                items = [self.expr()]
                while self.text() == ",":
                    self.take(",")
                    items.append(self.expr())
                self.take("}")
                self.take("}")
                return Node("repl", start, self.i, None, [first] + items, tok)
            items = [first]
            while self.text() == ",":
                self.take(",")
                items.append(self.expr())
            self.take("}")
            return Node("concat", start, self.i, None, items, tok)
        if tok.kind == "id" and self.t[self.i + 1].text == "(":
            # function call: the arguments are expressions of the caller
            self.take()
            self.take("(")
            args = [self.expr()]
            while self.text() == ",":
                self.take(",")
                args.append(self.expr())
            self.take(")")
            return Node("fcall", start, self.i, tok.text, args, tok)
        if tok.kind == "id":
            self.take()
            node = Node("id", start, self.i, tok=tok)
            while self.text() == "[":
                self.take("[")
                a = self.expr()
                if self.text() in (":", "+:", "-:"):
                    sel = self.take().text
                    b = self.expr()
                    self.take("]")
                    node = Node("select", start, self.i, sel, (node, a, b), tok)
                else:
                    self.take("]")
                    node = Node("select", start, self.i, "[]", (node, a), tok)
            return node
        raise ParseError(f"line {tok.line}: unexpected {tok.text!r} in expression")

    # ---- module structure ----
    def parse(self):
        while self.peek() is not None:
            if self.text() == "module":
                self.module()
            else:
                raise ParseError(f"line {self.peek().line}: expected module, got {self.text()!r}")
        return self.modules

    def module(self):
        first = self.take("module").start
        name = self.take().text
        self.mod = {"name": name, "sites": [], "ports": [], "instances": [], "stmts": [],
                    "decls": {}, "header_end": None}
        self.mod["params"] = {}
        if self.text() == "#":
            self.take("#")
            a = self.i
            self.skip_balanced("(", ")")
            head = self.src[self.t[a].start:self.t[self.i - 1].end]
            for pn, pv in re.findall(r"parameter\s+(?:integer\s+)?(\w+)\s*=\s*(\d+)\b", head):
                self.mod["params"][pn] = int(pv)
        if self.text() == "(":
            self.ports()
        self.mod["header_end"] = self.take(";").end
        while self.text() != "endmodule":
            self.item()
        self.mod["span"] = (first, self.take("endmodule").start)  # characters, up to endmodule
        self.modules.append(self.mod)

    def ports(self):
        """ANSI port list: records (direction, signed, range text, name)."""
        self.take("(")
        direction, signed, rng = None, False, ""
        while self.text() != ")":
            if self.text() in ("input", "output", "inout"):
                direction, signed, rng = self.take().text, False, ""
                while self.text() in ("wire", "reg", "signed"):
                    signed |= self.take().text == "signed"
                if self.text() == "[":
                    a = self.i
                    self.skip_balanced("[", "]")
                    rng = self.src[self.t[a].start:self.t[self.i - 1].end]
            name = self.take().text
            self.mod["ports"].append((direction, signed, rng, name))
            self.mod["decls"][name] = (signed, rng)
            if self.text() == ",":
                self.take(",")
        self.take(")")

    def site(self, ctx, **kw):
        if getattr(self, "no_sites", 0):  # inside a test-probe block (PROBE_BLOCKS)
            return
        kw["ctx"] = ctx
        kw["reset"] = getattr(self, "in_reset", 0) > 0
        self.mod["sites"].append(kw)

    def item(self):
        w = self.text()
        if w in ("input", "output", "inout", "wire", "reg", "integer", "genvar"):
            self.declaration()
        elif w == "localparam":
            self.localparam()
        elif w == "parameter":
            self.skip_to(";")
        elif w == "function":
            # The header and the local declarations are not mutated; the body statements are.
            self.take("function")
            if self.text() == "automatic":
                self.take()
            while self.text() in ("signed", "integer"):
                self.take()
            if self.text() == "[":
                self.skip_balanced("[", "]")
            self.take()  # name
            if self.text() == "(":
                self.skip_balanced("(", ")")
            self.take(";")
            while self.text() in ("input", "reg", "integer"):
                self.skip_to(";")
            while self.text() != "endfunction":
                self.statement()
            self.take("endfunction")
        elif w == "assign":
            self.take("assign")
            while True:
                lhs = self.expr()  # left side, not mutated
                self.take("=")
                self.site("expr", node=self.expr(), where="assign", lhs=lhs)
                if self.text() != ",":
                    break
                self.take(",")
            self.take(";")
        elif w == "always":
            self.take("always")
            if self.text() == "@":
                self.take("@")
                if self.text() == "*":
                    self.take("*")
                else:
                    self.skip_balanced("(", ")")
            self.statement()
        elif w == "initial":
            raise ParseError(f"line {self.peek().line}: initial block outside `ifdef")
        elif w == "generate":
            self.take("generate")
            while self.text() != "endgenerate":
                self.item()
            self.take("endgenerate")
        elif w == "if":
            self.generate_if()
        elif w == "for":
            # generate loop: header is not mutated, body items are
            self.take("for")
            self.skip_balanced("(", ")")
            self.take("begin")
            if self.text() == ":":
                self.take(":")
                self.take()
            while self.text() != "end":
                self.item()
            self.take("end")
        elif self.peek().kind == "id":
            self.instance()
        else:
            raise ParseError(f"line {self.peek().line}: unexpected module item {w!r}")

    def generate_if(self):
        """generate if (COND) begin [: name] items end [else begin [: name] items end].
        With COND a literal or a parameter of the module with a literal default, only the
        branch the defaults elaborate is mutated (the other one is parsed, without sites);
        any other COND (a genvar inside a generate loop) mutates both branches.
        A branch named in PROBE_BLOCKS is a test probe (wires that synthesis removes) and is
        not mutated either."""
        self.take("if")
        a = self.i
        self.skip_balanced("(", ")")
        cond = self.src[self.t[a + 1].start:self.t[self.i - 2].end].strip()
        if re.fullmatch(r"\d+", cond):
            on = int(cond) != 0
        elif cond in self.mod["params"]:
            on = self.mod["params"][cond] != 0
        else:  # depends on a genvar (inside a generate loop): both branches elaborate
            on = None
        for branch_on in ((on, not on) if on is not None else (True, True)):
            self.take("begin")
            name = None
            if self.text() == ":":
                self.take(":")
                name = self.take().text
            off = (not branch_on) or name in PROBE_BLOCKS
            self.no_sites = getattr(self, "no_sites", 0) + off
            while self.text() != "end":
                self.item()
            self.take("end")
            self.no_sites -= off
            if self.text() != "else":
                break
            self.take("else")

    def declaration(self):
        kw = self.take().text
        signed, rng = False, ""
        while self.text() in ("input", "output", "wire", "reg", "signed", "integer"):
            signed |= self.take().text == "signed"
        if self.text() == "[":
            a = self.i
            self.skip_balanced("[", "]")
            rng = self.src[self.t[a].start:self.t[self.i - 1].end]
        while True:
            name = self.take()
            array = self.text() == "["
            while self.text() == "[":
                self.skip_balanced("[", "]")
            if not array:
                self.mod["decls"][name.text] = (signed, rng)
            if self.text() == "=":
                self.take("=")
                node = self.expr()
                if kw == "wire" and not name.text.startswith("_unused"):
                    self.site("expr", node=node, where="wire " + name.text)
            if self.text() == ",":
                self.take(",")
                # port lists are skipped elsewhere; here a comma separates names
                if self.text() in ("input", "output", "inout"):
                    raise ParseError("ANSI port declaration inside module body")
                continue
            break
        self.take(";")

    def localparam(self):
        self.take("localparam")
        if self.text() == "signed":
            self.take()
        ranged = self.text() == "["
        if ranged:
            self.skip_balanced("[", "]")
        while True:
            name = self.take().text
            self.take("=")
            node = self.expr()
            # Only explicitly sized localparams are design constants (timing limits, CRC
            # polynomial); unranged ones are encodings of opcodes and FSM states.
            if ranged:
                self.site("param", node=node, where="localparam " + name)
            if self.text() != ",":
                break
            self.take(",")
        self.take(";")

    def instance(self):
        mtype = self.take().text
        params = ""
        if self.text() == "#":
            self.take("#")
            a = self.i
            self.skip_balanced("(", ")")
            params = self.src[self.t[a].start:self.t[self.i - 1].end]
        inst = self.take().text
        self.mod["instances"].append((mtype, inst, params))
        self.take("(")
        while self.text() != ")":
            self.take(".")
            port = self.take().text
            self.take("(")
            if self.text() != ")":
                self.site("expr", node=self.expr(), where=f"{inst}.{port}")
            self.take(")")
            if self.text() == ",":
                self.take(",")
        self.take(")")
        self.take(";")

    # ---- procedural statements ----
    def statement(self):
        start = self.i
        self._statement()
        self.mod["stmts"].append((start, self.i))

    def _statement(self):
        w = self.text()
        start = self.i
        if w == "begin":
            self.take("begin")
            if self.text() == ":":
                self.take(":")
                self.take()
                # a named block may declare local variables (not mutated)
                while self.text() in ("reg", "integer"):
                    self.skip_to(";")
            while self.text() != "end":
                self.statement()
            self.take("end")
        elif w == "if":
            self.take("if")
            self.take("(")
            cond = self.expr()
            self.take(")")
            self.site("cond", node=cond, where="if")
            # the branch taken while rst_n is low (asynchronous reset)
            is_reset = (cond.kind == "unary" and cond.op == "!" and cond.kids[0].kind == "id"
                        and cond.kids[0].tok.text == "rst_n")
            self.in_reset = getattr(self, "in_reset", 0) + is_reset
            self.statement()
            self.in_reset -= is_reset
            if self.text() == "else":
                self.take("else")
                self.statement()
        elif w in ("case", "casez", "casex"):
            self.take()
            self.take("(")
            self.site("expr", node=self.expr(), where="case")
            self.take(")")
            while self.text() != "endcase":
                if self.text() == "default":
                    self.take("default")
                    if self.text() == ":":
                        self.take(":")
                else:
                    while True:
                        self.site("label", node=self.expr(), where="case item")
                        if self.text() != ",":
                            break
                        self.take(",")
                    self.take(":")
                self.statement()
            self.take("endcase")
        elif w == "for":
            self.take("for")
            self.skip_balanced("(", ")")
            self.statement()
        elif w == ";":
            self.take(";")
        else:
            self.expr(13)  # left side: a primary with selects, or a concatenation
            op = self.take().text
            if op not in ("=", "<="):
                raise ParseError(f"line {self.t[start].line}: expected assignment, got {op!r}")
            node = self.expr()
            self.take(";")
            self.site("expr", node=node, where="rhs")
            self.site("stmt", first=start, last=self.i, where=op)
