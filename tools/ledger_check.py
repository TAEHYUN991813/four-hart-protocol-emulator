#!/usr/bin/env python3
# 문서에 적힌 숫자가 수치 원장(docs/ledger.yaml)과 원자료에 맞는지 확인하는 검사 도구
"""Check the numbers of the documents against the numeric ledger and its raw evidence.

Python 3 standard library only. The ledger (docs/ledger.yaml) is written in a small YAML
subset (block maps and lists, quoted or plain scalars, [a, b] lists of simple scalars) and
read by the parser in this file. A double-quoted scalar may hold only the escapes of YAML,
and when PyYAML is installed `check` also reads the ledger with `yaml.safe_load` (as the site
build does) and requires the same data.

  ledger_check.py check       (a) every entry with a `derive:` recipe is computed again from
                              the raw file and compared with `value`; (b) every mention
                              (file + regex with one group) is looked up in the document and
                              the number written there compared with `value` under the
                              entry's rounding; a mention that no longer matches is an
                              error; (c) every occurrence of a watch pattern in the swept
                              documents must carry the ledger value or be covered by an
                              `allow:` item; (d) no `forbid:` pattern (a status phrase
                              that a later run made false) occurs in the swept documents
  ledger_check.py selftest    controls: a small fixture that must pass and four broken
                              copies of it that must fail; then a copy of this tree with one
                              document number changed, one raw source value changed and one
                              stray number added, each of which must add a problem
  ledger_check.py list        the ledger as a Markdown table

A watch item may carry `sample:` (the words after the number, for example `cocotb modules`);
the selftest uses it to plant a stray number. A forbid item has `id`, `regex`, `reason` and
`sample` (a line that the regex matches); the selftest plants the sample and expects FORBID.

An entry with `value: live` has no number of its own: the number its recipe derives from the
working tree is the value that its mentions and the watch patterns are checked against. It is
for counts of the tree that move with every added test or file (test modules, test
declarations); the ledger then needs no edit for each change, and a document that writes such
a count still has to follow it. A count of a fixed commit is pinned with a git recipe or with
`rev:` instead.

Options: --root DIR (tree to check, default: the parent of tools/), --ledger FILE
(default: <root>/docs/ledger.yaml), --git DIR (repository for the git recipes, default:
the root), -q (problems and the verdict only).

Exit status 0 only on PASS.

Derive kinds (paths relative to the root; `archive.tar.xz::member` reads one member of a tar
archive; numeric results take `invert`, `divide`, `scale` and `offset`, in that order):
  count_files     glob (string or list), exclude (list of paths or patterns)
  count_ots       glob, exclude: different files that the OpenTimestamps proofs found stamp (by
                  the SHA-256 inside each proof; two proofs of the same bytes count once)
  count_regex     files (glob or list), regex: number of matches (re.M); with `after` and/or
                  `before` (regexes) only the text after the first match of `after` and
                  before the next match of `before` is counted
  sum_regex       file, regex, group: sum of the numbers captured
  regex_in_file   file, regex, group (1), pick (first | last | only), parse; with `rev` the
                  file as it is in that commit (git show REV:file)
  csv_key         file, key: the value of a `key,value` line
  tsv_rows        file: data rows (header and # lines left out), where: {column: value}
  tsv_sum         file, column
  tsv_max         file, column
  tsv_cell        file, key_column, key, column: one cell of the row whose key_column is key
  time_span       file, start, end (regexes whose group 1 is `YYYY-MM-DD HH:MM:SS`): seconds
  sha256          file, length (leading hex digits kept; default all)
  git_diff_empty  a, b, paths: "empty" or "changed"
  git_diff_count  a, b, paths, status (A, M, D ...): files with that status
  git_ls_count    rev, path, regex: files of that revision under path matching regex
  git_author_count  rev, author: commits reachable from rev with that author name
  git_grep_count  rev, regex (extended), paths: matches in the files of that revision
  peasm_words     files (list): words of the assembled programs added up
  peasm_count     glob, over / equals / max / assembles: programs with more than `over`
                  words, with exactly `equals` words, the largest word count (max: true),
                  or (assembles: true) the programs that assemble at all
  sum             of: list of derive maps, added up
"""
import decimal
import fnmatch
import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import git_record  # noqa: E402  (answers about older commits in a clone without them)

NUM_MARK = re.compile(r"<!-- num:[\w.-]+ -->|<!-- /num -->")
STATUSES = ("derived", "in_repo", "outside", "document_only")
REQUIRED = ("id", "value", "unit", "what", "rtl", "source", "derive", "evidence_status")


# ----------------------------------------------------------------------------- YAML subset
class LedgerSyntax(Exception):
    pass


def _strip_comment(s):
    """Cut a ` #` comment that is outside quotes."""
    q = None
    for i, c in enumerate(s):
        if q:
            if c == q:
                q = None
        elif c in "'\"":
            q = c
        elif c == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i].rstrip()
    return s.rstrip()


# the escapes of a double-quoted YAML scalar (YAML 1.1 as PyYAML reads it; no \\x, \\u, \\U here)
YAML_ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v",
                "f": "\f", "r": "\r", "e": "\x1b", " ": " ", '"': '"', "\\": "\\", "/": "/",
                "N": "\x85", "_": "\xa0", "L": "\u2028", "P": "\u2029"}


def _scalar(tok, where):
    tok = tok.strip()
    if tok == "":
        return None
    if tok[0] == "'":
        if len(tok) < 2 or tok[-1] != "'":
            raise LedgerSyntax(f"{where}: unterminated single quote: {tok}")
        return tok[1:-1].replace("''", "'")
    if tok[0] == '"':
        if len(tok) < 2 or tok[-1] != '"':
            raise LedgerSyntax(f"{where}: unterminated double quote: {tok}")
        body = tok[1:-1]
        out, i = [], 0
        while i < len(body):
            c = body[i]
            if c == "\\" and i + 1 < len(body):
                n = body[i + 1]
                if n not in YAML_ESCAPES:
                    # YAML (PyYAML's safe_load, the site build) rejects it; write the
                    # string in single quotes, where a backslash is a plain character
                    raise LedgerSyntax(f"{where}: `\\{n}` is not a YAML escape in a double-quoted "
                                       f"string; use single quotes: {tok}")
                out.append(YAML_ESCAPES[n])
                i += 2
            else:
                out.append(c)
                i += 1
        return "".join(out)
    if tok[0] == "[":
        if tok[-1] != "]":
            raise LedgerSyntax(f"{where}: unterminated list: {tok}")
        items, cur, q = [], "", None
        for c in tok[1:-1]:
            if q:
                cur += c
                if c == q:
                    q = None
            elif c in "'\"":
                q = c
                cur += c
            elif c == ",":
                items.append(cur)
                cur = ""
            else:
                cur += c
        if cur.strip():
            items.append(cur)
        return [_scalar(x, where) for x in items]
    if tok in ("true", "True"):
        return True
    if tok in ("false", "False"):
        return False
    if tok in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", tok):
        return int(tok)
    if re.fullmatch(r"-?\d+\.\d+", tok):
        return Decimal(tok)
    return tok


_KEY = re.compile(r"^([A-Za-z_][\w-]*):(?:\s+(.*))?$")


def parse_yaml(text):
    lines = []
    for n, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise LedgerSyntax(f"line {n}: tab in the indentation")
        s = _strip_comment(raw)
        if s.strip() == "":
            continue
        lines.append((len(s) - len(s.lstrip(" ")), s.strip(), n))
    pos = 0

    def block(indent):
        if lines[pos][1].startswith("- ") or lines[pos][1] == "-":
            return seq(indent)
        return mapping(indent)

    def mapping(indent):
        nonlocal pos
        out = {}
        while pos < len(lines) and lines[pos][0] == indent and not lines[pos][1].startswith("- "):
            _, s, n = lines[pos]
            m = _KEY.match(s)
            if not m:
                raise LedgerSyntax(f"line {n}: expected `key: value`, got: {s}")
            key, rest = m.group(1), m.group(2)
            if key in out:
                raise LedgerSyntax(f"line {n}: key `{key}` twice")
            pos += 1
            if rest is None or rest == "":
                if pos < len(lines) and (
                    lines[pos][0] > indent
                    or (lines[pos][0] == indent and lines[pos][1].startswith("- "))
                ):
                    out[key] = block(lines[pos][0])
                else:
                    out[key] = None
            else:
                out[key] = _scalar(rest, f"line {n}")
        if pos < len(lines) and lines[pos][0] > indent:
            raise LedgerSyntax(f"line {lines[pos][2]}: unexpected indentation")
        return out

    def seq(indent):
        nonlocal pos
        out = []
        while pos < len(lines) and lines[pos][0] == indent and (
            lines[pos][1].startswith("- ") or lines[pos][1] == "-"
        ):
            _, s, n = lines[pos]
            rest = s[1:].strip()
            if _KEY.match(rest):
                # a map that starts on the dash line: its keys sit two columns in
                lines[pos] = (indent + 2, rest, n)
                out.append(mapping(indent + 2))
            elif rest == "":
                pos += 1
                out.append(block(lines[pos][0]))
            else:
                pos += 1
                out.append(_scalar(rest, f"line {n}"))
        return out

    if not lines:
        return {}
    doc = block(lines[0][0])
    if pos != len(lines):
        raise LedgerSyntax(f"line {lines[pos][2]}: could not parse: {lines[pos][1]}")
    return doc


# ----------------------------------------------------------------------------- numbers
def to_dec(x):
    if isinstance(x, bool):
        raise ValueError("boolean is not a number")
    if isinstance(x, Decimal):
        return x
    if isinstance(x, int):
        return Decimal(x)
    return Decimal(str(x).replace(",", "").strip())


def is_num(x):
    return isinstance(x, (int, Decimal)) and not isinstance(x, bool)


def decimals(x):
    d = to_dec(x)
    return max(0, -d.as_tuple().exponent)


def rnd(x, places):
    return to_dec(x).quantize(Decimal(1).scaleb(-places), rounding=decimal.ROUND_HALF_UP)


def show(x):
    if isinstance(x, Decimal):
        return format(x, "f")
    return str(x)


def parse_written(text, how):
    """The number as a document writes it -> Decimal (or str for parse: string)."""
    t = text.strip()
    if how == "string":
        return t
    if how == "hex":
        return Decimal(int(t.replace("0x", "").replace("0X", ""), 16))
    if how == "hmin":
        m = re.fullmatch(r"(\d+)\s*h\s*(\d+)\s*min", t)
        if not m:
            raise ValueError(f"not `H h M min`: {t}")
        return Decimal(int(m.group(1)) * 60 + int(m.group(2)))
    if how == "percent_of_one":
        return to_dec(t) * 100
    return to_dec(t)


# ----------------------------------------------------------------------------- derive
class DeriveError(Exception):
    pass


class Ctx:
    def __init__(self, root, git_root):
        self.root = os.path.abspath(root)
        self.git_root = os.path.abspath(git_root)
        self._text = {}
        self._peasm = {}

    def path(self, rel):
        return os.path.join(self.root, rel)

    def text(self, rel):
        if rel not in self._text:
            arc, _, member = rel.partition("::")
            p = self.path(arc)
            if not os.path.isfile(p):
                raise DeriveError(f"no such file: {arc}")
            if member:
                with tarfile.open(p) as tar:
                    names = [n for n in tar.getnames() if n == member or n.endswith("/" + member)]
                    if len(names) != 1:
                        raise DeriveError(f"{arc}: {len(names)} members named {member}")
                    self._text[rel] = tar.extractfile(names[0]).read().decode("utf-8", "replace")
            else:
                with open(p, encoding="utf-8", errors="replace") as f:
                    self._text[rel] = f.read()
                if rel.endswith(".md"):
                    # number markers of tools/readme_numbers.py are invisible on the page
                    self._text[rel] = NUM_MARK.sub("", self._text[rel])
        return self._text[rel]

    def globs(self, pats, exclude=()):
        if isinstance(pats, str):
            pats = [pats]
        out = set()
        for pat in pats:
            for p in glob.glob(os.path.join(self.root, pat)):
                if os.path.isfile(p):
                    out.add(os.path.relpath(p, self.root).replace(os.sep, "/"))
        return sorted(f for f in out if not any(fnmatch.fnmatch(f, x) for x in (exclude or ())))

    def git(self, *args):
        rc, out = git_record.git(self.git_root, *args)
        if rc != 0:
            raise DeriveError(f"git {' '.join(args)}: exit {rc}")
        return out

    def peasm(self, rel):
        """Words of one assembled program, or None when it does not assemble."""
        if rel not in self._peasm:
            tool = self.path("tools/peasm.py")
            if not os.path.isfile(tool):
                raise DeriveError("tools/peasm.py not found")
            r = subprocess.run([sys.executable, tool, self.path(rel), "-o", os.devnull],
                               capture_output=True, text=True)
            m = re.search(r"^(\d+) words", r.stderr, re.M)
            self._peasm[rel] = int(m.group(1)) if (r.returncode == 0 and m) else None
        return self._peasm[rel]


def _need(d, *keys):
    for k in keys:
        if d.get(k) is None:
            raise DeriveError(f"derive kind {d.get('kind')} needs `{k}`")


def _tsv(ctx, rel):
    rows = [l.split("\t") for l in ctx.text(rel).splitlines() if l.strip() and not l.startswith("#")]
    if not rows:
        raise DeriveError(f"{rel}: empty")
    return rows[0], rows[1:]


def _col(head, name, rel):
    if name not in head:
        raise DeriveError(f"{rel}: no column `{name}`")
    return head.index(name)


def derive(ctx, d):
    kind = d.get("kind")
    val = _derive_raw(ctx, d, kind)
    if isinstance(val, str):
        return val
    val = to_dec(val)
    if d.get("invert"):
        val = Decimal(1) / val
    if d.get("divide") is not None:
        val = val / to_dec(d["divide"])
    if d.get("scale") is not None:
        val = val * to_dec(d["scale"])
    if d.get("offset") is not None:
        val = val + to_dec(d["offset"])
    return val


def _derive_raw(ctx, d, kind):
    if kind == "count_files":
        _need(d, "glob")
        return len(ctx.globs(d["glob"], d.get("exclude")))
    if kind == "count_ots":
        _need(d, "glob")
        seen = set()
        for f in ctx.globs(d["glob"], d.get("exclude")):
            with open(ctx.path(f), "rb") as h:
                b = h.read(65)
            if not b.startswith(b"\x00OpenTimestamps\x00") or b[31:33] != b"\x01\x08" or len(b) != 65:
                raise DeriveError(f"{f}: not an OpenTimestamps proof of a SHA-256")
            seen.add(b[33:])
        return len(seen)
    if kind == "count_regex":
        _need(d, "files", "regex")
        files = ctx.globs(d["files"])
        if not files:
            raise DeriveError(f"no file matches {d['files']}")
        rx = re.compile(d["regex"], re.M)
        total = 0
        for f in files:
            t = ctx.text(f)
            if d.get("after") is not None:
                m = re.search(d["after"], t, re.M)
                if not m:
                    raise DeriveError(f"{f}: `after` not found: {d['after']}")
                t = t[m.end():]
            if d.get("before") is not None:
                m = re.search(d["before"], t, re.M)
                if not m:
                    raise DeriveError(f"{f}: `before` not found: {d['before']}")
                t = t[:m.start()]
            total += len(rx.findall(t))
        return total
    if kind == "sum_regex":
        _need(d, "file", "regex")
        ms = list(re.finditer(d["regex"], ctx.text(d["file"]), re.M))
        if not ms:
            raise DeriveError(f"{d['file']}: no match of {d['regex']}")
        return sum(to_dec(m.group(d.get("group") or 1)) for m in ms)
    if kind == "regex_in_file":
        _need(d, "file", "regex")
        text = ctx.git("show", f"{d['rev']}:{d['file']}") if d.get("rev") else ctx.text(d["file"])
        ms = list(re.finditer(d["regex"], text, re.M))
        if not ms:
            raise DeriveError(f"{d['file']}: no match of {d['regex']}")
        pick = d.get("pick") or "only"
        if pick == "only" and len({m.group(d.get("group") or 1) for m in ms}) != 1:
            raise DeriveError(f"{d['file']}: {len(ms)} different matches of {d['regex']} (pick: only)")
        m = ms[-1] if pick == "last" else ms[0]
        return parse_written(m.group(d.get("group") or 1), d.get("parse") or "number")
    if kind == "csv_key":
        _need(d, "file", "key")
        for line in ctx.text(d["file"]).splitlines():
            k, _, v = line.partition(",")
            if k == d["key"]:
                return to_dec(v)
        raise DeriveError(f"{d['file']}: no key {d['key']}")
    if kind in ("tsv_rows", "tsv_sum", "tsv_max"):
        _need(d, "file")
        head, rows = _tsv(ctx, d["file"])
        if kind == "tsv_rows":
            for col, want in (d.get("where") or {}).items():
                i = _col(head, col, d["file"])
                rows = [r for r in rows if len(r) > i and r[i] == str(want)]
            return len(rows)
        _need(d, "column")
        i = _col(head, d["column"], d["file"])
        vals = [to_dec(r[i]) for r in rows]
        return sum(vals) if kind == "tsv_sum" else max(vals)
    if kind == "tsv_cell":
        _need(d, "file", "key_column", "key", "column")
        head, rows = _tsv(ctx, d["file"])
        k, c = _col(head, d["key_column"], d["file"]), _col(head, d["column"], d["file"])
        hit = [r for r in rows if r[k] == str(d["key"])]
        if len(hit) != 1:
            raise DeriveError(f"{d['file']}: {len(hit)} rows with {d['key_column']} = {d['key']}")
        return to_dec(hit[0][c])
    if kind == "time_span":
        _need(d, "file", "start", "end")
        t = ctx.text(d["file"])
        a, b = re.search(d["start"], t, re.M), re.search(d["end"], t, re.M)
        if not a or not b:
            raise DeriveError(f"{d['file']}: start or end not found")
        fmt = "%Y-%m-%d %H:%M:%S"
        return int((datetime.strptime(b.group(1), fmt) - datetime.strptime(a.group(1), fmt)).total_seconds())
    if kind == "sha256":
        _need(d, "file")
        p = ctx.path(d["file"])
        if not os.path.isfile(p):
            raise DeriveError(f"no such file: {d['file']}")
        with open(p, "rb") as f:
            h = hashlib.sha256(f.read()).hexdigest()
        return h[: int(d["length"])] if d.get("length") else h
    if kind == "git_diff_empty":
        _need(d, "a", "b", "paths")
        paths = d["paths"] if isinstance(d["paths"], list) else [d["paths"]]
        out = ctx.git("diff", "--name-only", str(d["a"]), str(d["b"]), "--", *paths)
        return "empty" if out.strip() == "" else "changed"
    if kind == "git_diff_count":
        _need(d, "a", "b", "paths", "status")
        paths = d["paths"] if isinstance(d["paths"], list) else [d["paths"]]
        out = ctx.git("diff", "--name-status", "--no-renames", str(d["a"]), str(d["b"]), "--", *paths)
        return sum(1 for l in out.splitlines() if l.split("\t")[0] == str(d["status"]))
    if kind == "git_ls_count":
        _need(d, "rev", "path", "regex")
        out = ctx.git("ls-tree", "-r", "--name-only", str(d["rev"]), "--", d["path"])
        rx = re.compile(d["regex"])
        return sum(1 for l in out.splitlines() if rx.search(l))
    if kind == "git_grep_count":
        _need(d, "rev", "regex", "paths")
        paths = d["paths"] if isinstance(d["paths"], list) else [d["paths"]]
        rc, out = git_record.git(ctx.git_root, "grep", "-o", "-E", d["regex"], str(d["rev"]), "--", *paths)
        if rc not in (0, 1):
            raise DeriveError(f"git grep: exit {rc}")
        return len(out.splitlines())
    if kind == "git_author_count":
        _need(d, "rev", "author")
        out = ctx.git("log", "--format=%an", str(d["rev"]))
        return sum(1 for l in out.splitlines() if l == d["author"])
    if kind == "peasm_words":
        _need(d, "files")
        total = 0
        for f in d["files"]:
            w = ctx.peasm(f)
            if w is None:
                raise DeriveError(f"{f} does not assemble")
            total += w
        return total
    if kind == "peasm_count":
        _need(d, "glob")
        files = ctx.globs(d["glob"], d.get("exclude"))
        words = [ctx.peasm(f) for f in files]
        if d.get("over") is not None:
            return sum(1 for w in words if w is not None and w > int(d["over"]))
        if d.get("equals") is not None:
            return sum(1 for w in words if w == int(d["equals"]))
        if d.get("max"):
            return max(w for w in words if w is not None)
        return sum(1 for w in words if w is not None)
    if kind == "sum":
        _need(d, "of")
        return sum(to_dec(derive(ctx, x)) for x in d["of"])
    raise DeriveError(f"unknown derive kind: {kind}")


# ----------------------------------------------------------------------------- check
class Problem:
    def __init__(self, kind, ident, where, msg):
        self.kind, self.ident, self.where, self.msg = kind, ident, where, msg

    def key(self):
        return (self.kind, self.ident, self.where, self.msg)

    def __str__(self):
        return f"PROBLEM {self.kind} {self.ident} {self.where}: {self.msg}"


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def same(a, b, places):
    """Ledger value a against a written or derived b at `places` decimals."""
    if isinstance(a, str) or isinstance(b, str):
        return str(a) == str(b)
    return rnd(a, places) == rnd(b, places)


def load_ledger(path):
    with open(path, encoding="utf-8") as f:
        return parse_yaml(f.read())


def pyyaml_cross_read(path, mine):
    """The site build reads the ledger with PyYAML's safe_load. When PyYAML is installed it
    must read the same data as the parser here; returns a problem text or None, and None
    with a note when PyYAML is missing."""
    try:
        import yaml
    except ImportError:
        return None, "NOTE PyYAML not installed: the ledger was not read with yaml.safe_load"
    try:
        with open(path, encoding="utf-8") as f:
            theirs = yaml.safe_load(f)
    except yaml.YAMLError as e:
        return f"yaml.safe_load fails: {' '.join(str(e).split())}", None
    def norm(x):    # numbers with a fraction are Decimal here and float in PyYAML
        if isinstance(x, dict):
            return {k: norm(v) for k, v in x.items()}
        if isinstance(x, list):
            return [norm(v) for v in x]
        return float(x) if isinstance(x, Decimal) else x
    if norm(theirs) != norm(mine):
        return "yaml.safe_load reads data different from this parser", None
    return None, None


def run_check(root, ledger_path, git_root, quiet=False, out=sys.stdout):
    """Returns (problems, n_entries, n_mentions, warnings)."""
    ctx = Ctx(root, git_root)
    probs, warns = [], []
    try:
        led = load_ledger(ledger_path)
    except (OSError, LedgerSyntax) as e:
        probs = [Problem("LEDGER", "-", os.path.relpath(ledger_path, root), str(e))]
        print(probs[0], file=out)
        return probs, 0, 0, warns
    bad, note = pyyaml_cross_read(ledger_path, led)
    if bad:
        probs.append(Problem("LEDGER", "-", os.path.relpath(ledger_path, root), bad))
    if note:
        warns.append(note)
    entries = led.get("entries") or []
    by_id = {}
    n_mentions = 0

    for e in entries:
        ident = str(e.get("id", "?"))
        if ident in by_id:
            probs.append(Problem("LEDGER", ident, "ledger", "id used twice"))
        by_id[ident] = e
        missing = [k for k in REQUIRED if k not in e]
        if missing:
            probs.append(Problem("LEDGER", ident, "ledger", f"missing field(s): {', '.join(missing)}"))
            continue
        st, drv = e["evidence_status"], e["derive"]
        if st not in STATUSES:
            probs.append(Problem("LEDGER", ident, "ledger", f"evidence_status `{st}` is not one of {STATUSES}"))
        if isinstance(drv, dict) != (st == "derived"):
            probs.append(Problem("LEDGER", ident, "ledger",
                                 "evidence_status must be `derived` exactly when a derive recipe is given"))
        srcs = e["source"] if isinstance(e["source"], list) else ([e["source"]] if e["source"] else [])
        if st in ("derived", "in_repo") and not srcs:
            probs.append(Problem("LEDGER", ident, "ledger", f"evidence_status `{st}` needs a source path"))
        for s in srcs:
            if not (os.path.exists(ctx.path(str(s).partition("::")[0])) or ctx.globs(str(s))):
                probs.append(Problem("SOURCE", ident, str(s), "source path not found in the tree"))

        # (a) derive
        if isinstance(drv, dict):
            try:
                got = derive(ctx, drv)
            except (DeriveError, ValueError, decimal.InvalidOperation, re.error) as ex:
                probs.append(Problem("DERIVE", ident, str(drv.get("file") or drv.get("kind")),
                                     f"recipe failed: {ex}"))
            else:
                places = decimals(e["value"]) if is_num(e["value"]) else 0
                if e["value"] == "live":
                    e["value"] = got
                elif not same(e["value"], got, places):
                    probs.append(Problem("DERIVE", ident, str(drv.get("file") or drv.get("kind")),
                                         f"ledger value {show(e['value'])} but the raw evidence gives "
                                         f"{show(got)} ({drv.get('kind')})"))
        elif drv not in ("none", None):
            probs.append(Problem("LEDGER", ident, "ledger", "derive must be a recipe or `none`"))
        if e["value"] == "live" and not isinstance(drv, dict):
            probs.append(Problem("LEDGER", ident, "ledger", "value `live` needs a derive recipe"))

        # (b) mentions
        for m in e.get("mentions") or []:
            n_mentions += 1
            f, rx = m.get("file"), m.get("regex")
            if not f or not rx:
                probs.append(Problem("LEDGER", ident, "ledger", "a mention needs file and regex"))
                continue
            try:
                text = ctx.text(f)
                crx = re.compile(rx)
            except (DeriveError, re.error) as ex:
                probs.append(Problem("MENTION", ident, f, f"{ex}"))
                continue
            if crx.groups != 1:
                probs.append(Problem("LEDGER", ident, f, f"mention regex needs exactly one group: {rx}"))
                continue
            hits = list(crx.finditer(text))
            if not hits:
                probs.append(Problem("MENTION", ident, f, f"regex no longer matches: {rx}"))
                continue
            how = m.get("parse") or e.get("parse") or ("string" if isinstance(e["value"], str) else "number")
            places = m.get("round", e.get("round"))
            if places is None:
                places = decimals(e["value"]) if is_num(e["value"]) else 0
            for h in hits:
                where = f"{f}:{line_of(text, h.start(1))}"
                try:
                    written = parse_written(h.group(1), how)
                except (ValueError, decimal.InvalidOperation) as ex:
                    probs.append(Problem("MENTION", ident, where, f"cannot read `{h.group(1)}`: {ex}"))
                    continue
                if not same(e["value"], written, int(places)):
                    want = e["value"] if isinstance(e["value"], str) else rnd(e["value"], int(places))
                    probs.append(Problem("MENTION", ident, where,
                                         f"document says `{h.group(1)}`, ledger value {show(e['value'])}"
                                         f" (as written: {show(want)}) in `{h.group(0)[:90]}`"))

    # (c) sweep
    sweep_files = ctx.globs(led.get("sweep_files") or [])
    allows = led.get("allow") or []
    used = [False] * len(allows)
    allow_spans = {}
    for w in led.get("watch") or []:
        wid = str(w.get("id", "?"))
        ids = w.get("entries") or ([w["entry"]] if w.get("entry") else [])
        try:
            wrx = re.compile(w.get("regex") or "")
        except re.error as ex:
            probs.append(Problem("LEDGER", wid, "ledger", f"watch regex: {ex}"))
            continue
        if wrx.groups != 1 or not ids:
            probs.append(Problem("LEDGER", wid, "ledger", "a watch needs a regex with one group and entry/entries"))
            continue
        unknown = [i for i in ids if i not in by_id]
        if unknown:
            probs.append(Problem("LEDGER", wid, "ledger", f"watch names unknown entries: {unknown}"))
            continue
        how = w.get("parse") or "number"
        for f in ctx.globs(w["files"]) if w.get("files") else sweep_files:
            text = ctx.text(f)
            for h in wrx.finditer(text):
                try:
                    written = parse_written(h.group(1), how)
                except (ValueError, decimal.InvalidOperation):
                    continue
                ok = False
                for i in ids:
                    ev = by_id[i].get("value")
                    places = w.get("round", by_id[i].get("round"))
                    if places is None:
                        places = decimals(ev) if is_num(ev) else 0
                    if same(ev, written, int(places)):
                        ok = True
                        break
                if ok:
                    continue
                for k, a in enumerate(allows):
                    if a.get("watch") not in (None, wid) or not fnmatch.fnmatch(f, str(a.get("file", ""))):
                        continue
                    if (k, f) not in allow_spans:
                        try:
                            allow_spans[(k, f)] = [x.span() for x in re.finditer(a.get("regex") or "(?!)", text)]
                        except re.error as ex:
                            probs.append(Problem("LEDGER", wid, "ledger", f"allow regex: {ex}"))
                            allow_spans[(k, f)] = []
                    if any(s <= h.start(1) and h.end(1) <= t for s, t in allow_spans[(k, f)]):
                        used[k] = ok = True
                        break
                if not ok:
                    lo, hi = max(0, h.start() - 40), min(len(text), h.end() + 40)
                    ctxt = text[lo:hi].replace("\n", " ")
                    probs.append(Problem("SWEEP", wid, f"{f}:{line_of(text, h.start(1))}",
                                         f"`{h.group(1)}` is not the ledger value "
                                         f"({', '.join(show(by_id[i]['value']) for i in ids)}) and no allow item "
                                         f"covers it: ...{ctxt}..."))
    # (d) forbidden status phrases
    for fb in led.get("forbid") or []:
        fid = str(fb.get("id", "?"))
        if not fb.get("regex") or not fb.get("reason"):
            probs.append(Problem("LEDGER", fid, "ledger", "a forbid item needs regex and reason"))
            continue
        try:
            frx = re.compile(fb["regex"])
        except re.error as ex:
            probs.append(Problem("LEDGER", fid, "ledger", f"forbid regex: {ex}"))
            continue
        for f in sweep_files:
            text = ctx.text(f)
            for h in frx.finditer(text):
                probs.append(Problem("FORBID", fid, f"{f}:{line_of(text, h.start())}",
                                     f"`{h.group(0)[:80]}`: {fb['reason']}"))

    for k, a in enumerate(allows):
        if not a.get("reason"):
            probs.append(Problem("LEDGER", "allow", "ledger", f"allow item without a reason: {a.get('regex')}"))
        if not used[k]:
            warns.append(f"NOTE allow item not used: {a.get('file')} {a.get('regex')}")

    if not quiet:
        for wtxt in warns:
            print(wtxt, file=out)
    for p in probs:
        print(p, file=out)
    return probs, len(entries), n_mentions, warns


def cmd_check(root, ledger, git_root, quiet):
    probs, n, m, _ = run_check(root, ledger, git_root, quiet)
    print(f"LEDGER_CHECK {'FAIL' if probs else 'PASS'} ({n} entries, {m} mentions, {len(probs)} problems)")
    return 1 if probs else 0


# ----------------------------------------------------------------------------- list
def cmd_list(ledger):
    led = load_ledger(ledger)
    print("| id | value | unit | rtl | source | evidence_status |")
    print("|---|---|---|---|---|---|")
    for e in led.get("entries") or []:
        src = e.get("source")
        src = src if isinstance(src, list) else ([src] if src else [])
        cells = [e.get("id"), show(e.get("value")), e.get("unit"), e.get("rtl"),
                 ", ".join(f"`{s}`" for s in src) or "-", e.get("evidence_status")]
        print("| " + " | ".join(str(c).replace("|", "\\|") for c in cells) + " |")
    return 0


# ----------------------------------------------------------------------------- selftest
FIXTURE_LEDGER = r"""
sweep_files:
  - README.md
watch:
  - id: w_modules
    regex: '(\d[\d,]*) modules'
    entry: modules
allow:
  - file: README.md
    regex: '47 modules of the old run'
    reason: an earlier revision
entries:
  - id: modules
    value: 3
    unit: modules
    what: rows of the table
    rtl: fixture
    source: [data/summary.tsv]
    derive:
      kind: tsv_rows
      file: data/summary.tsv
    evidence_status: derived
    mentions:
      - file: README.md
        regex: 'ran (\d+) modules'
  - id: slack
    value: 1.266518
    unit: ns
    what: worst setup slack
    rtl: fixture
    source: [data/metrics.csv]
    derive:
      kind: csv_key
      file: data/metrics.csv
      key: timing__setup__ws
    evidence_status: derived
    round: 3
    mentions:
      - file: README.md
        regex: 'slack (\d\.\d+) ns'
  - id: passes
    value: 1252406
    unit: passes
    what: a count only the text states
    rtl: fixture
    source: []
    derive: none
    evidence_status: document_only
    mentions:
      - file: README.md
        regex: '([\d,]+) passes'
"""
FIXTURE_README = ("We ran 3 modules, slack 1.267 ns, 1,252,406 passes.\n"
                  "Earlier: 47 modules of the old run.\n")
FIXTURE_TSV = "module\ttests\na\t1\nb\t2\nc\t3\n"
FIXTURE_CSV = "Metric,Value\ntiming__setup__ws,1.2665175933161907\n"


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _fixture(d, readme=FIXTURE_README, tsv=FIXTURE_TSV, csv=FIXTURE_CSV, ledger=FIXTURE_LEDGER):
    _write(os.path.join(d, "README.md"), readme)
    _write(os.path.join(d, "data/summary.tsv"), tsv)
    _write(os.path.join(d, "data/metrics.csv"), csv)
    _write(os.path.join(d, "docs/ledger.yaml"), ledger)


def _quiet_check(root, ledger, git_root):
    with open(os.devnull, "w") as nul:
        return run_check(root, ledger, git_root, quiet=True, out=nul)[0]


def cmd_selftest(root, ledger, git_root):
    ok = True

    def verdict(name, good, detail=""):
        nonlocal ok
        ok = ok and good
        print(f"  {'ok  ' if good else 'BAD '} {name}{(': ' + detail) if detail else ''}")

    tmp = tempfile.mkdtemp(prefix="ledger_selftest_")
    try:
        # part 1: a fixture of three entries
        cases = [
            ("fixture clean: PASS", {}, None),
            ("fixture, document number changed (3 -> 4 modules): MENTION", dict(
                readme=FIXTURE_README.replace("ran 3 modules", "ran 4 modules")), "MENTION"),
            ("fixture, document rounding wrong (1.267 -> 1.266): MENTION", dict(
                readme=FIXTURE_README.replace("1.267", "1.266")), "MENTION"),
            ("fixture, raw table gets a row: DERIVE", dict(tsv=FIXTURE_TSV + "d\t4\n"), "DERIVE"),
            ("fixture, raw metric changed: DERIVE", dict(
                csv=FIXTURE_CSV.replace("1.2665175933161907", "1.3665")), "DERIVE"),
            ("fixture, mention text removed: MENTION", dict(
                readme=FIXTURE_README.replace("1,252,406 passes", "many passes")), "MENTION"),
            ("fixture, stray number (48 modules): SWEEP", dict(
                readme=FIXTURE_README + "A later note says 48 modules.\n"), "SWEEP"),
            ("fixture, thousands separator dropped but same number: PASS", dict(
                readme=FIXTURE_README.replace("1,252,406", "1252406")), None),
            ("fixture, live count, raw table and document both get a row: PASS", dict(
                ledger=FIXTURE_LEDGER.replace("value: 3", "value: live"), tsv=FIXTURE_TSV + "d\t4\n",
                readme=FIXTURE_README.replace("ran 3 modules", "ran 4 modules")), None),
            ("fixture, a double-quoted regex with `\\(` (not a YAML escape): LEDGER", dict(
                ledger=FIXTURE_LEDGER.replace("regex: 'ran (\\d+) modules'", 'regex: "ran \\(?(\\d+) modules"')),
             "LEDGER"),
            ("fixture, live count, raw table gets a row, document not: MENTION", dict(
                ledger=FIXTURE_LEDGER.replace("value: 3", "value: live"), tsv=FIXTURE_TSV + "d\t4\n"), "MENTION"),
        ]
        for i, (name, kw, want) in enumerate(cases):
            d = os.path.join(tmp, f"fx{i}")
            _fixture(d, **kw)
            ps = _quiet_check(d, os.path.join(d, "docs/ledger.yaml"), d)
            kinds = sorted({p.kind for p in ps})
            verdict(name, (want in kinds) if want else not kinds, f"problems: {kinds or 'none'}")

        # part 2: a copy of this tree
        copy = os.path.join(tmp, "tree")
        # simulation outputs are left out, but not under evidence/ (board runs keep a runs/ folder there)
        skip_gen = shutil.ignore_patterns(".git", "__pycache__", "*.fst", "*.vcd", "sim_build", "runs", "*.gds", "*.bit")

        def skip(d, names):
            rel = os.path.relpath(d, root)
            if rel == "evidence" or rel.startswith("evidence" + os.sep):
                return {n for n in names if n in (".git", "__pycache__")}
            return skip_gen(d, names)
        shutil.copytree(root, copy, symlinks=True, ignore=skip)
        cled = os.path.join(copy, os.path.relpath(ledger, root))
        real = {p.key() for p in _quiet_check(root, ledger, git_root)}
        base = {p.key() for p in _quiet_check(copy, cled, git_root)}
        verdict("copy of the tree gives the same problems as the tree", real == base,
                f"{len(real)} here, {len(base)} in the copy")

        led = load_ledger(cled)
        ctx = Ctx(copy, git_root)
        bad_ids = {k[1] for k in base}

        # control A: one registered number in a document, plus one
        done = False
        for e in led.get("entries") or []:
            if e["id"] in bad_ids or not is_num(e.get("value")) or decimals(e["value"]):
                continue
            for m in e.get("mentions") or []:
                if m.get("parse"):
                    continue
                text = ctx.text(m["file"])
                h = re.search(m["regex"], text)
                if not h:
                    continue
                new = str(int(to_dec(h.group(1))) + 1)
                p = os.path.join(copy, m["file"])
                _write(p, text[: h.start(1)] + new + text[h.end(1):])
                ps = {q.key() for q in _quiet_check(copy, cled, git_root)} - base
                verdict(f"copy, {m['file']}: `{h.group(1)}` -> `{new}` (entry {e['id']})",
                        any(k[0] == "MENTION" and k[1] == e["id"] for k in ps),
                        f"{len(ps)} new problem(s)")
                _write(p, text)
                done = True
                break
            if done:
                break
        if not done:
            verdict("copy, document control", False, "no entry with a passing integer mention found")

        # control B: one derived source value
        done = False
        for e in led.get("entries") or []:
            d = e.get("derive")
            if e["id"] in bad_ids or not isinstance(d, dict) or d.get("kind") not in ("csv_key", "tsv_sum"):
                continue
            p = os.path.join(copy, d["file"])
            text = Ctx(copy, git_root).text(d["file"])
            if d["kind"] == "csv_key":
                new = re.sub(r"(?m)^" + re.escape(d["key"]) + r",(.*)$",
                             lambda mm: f"{d['key']},{to_dec(mm.group(1)) + 1}", text, count=1)
                what = f"{d['key']} + 1"
            else:
                lines = text.split("\n")
                head = lines[0].split("\t")
                i = head.index(d["column"])
                row = lines[1].split("\t")
                row[i] = str(int(row[i]) + 1)
                lines[1] = "\t".join(row)
                new = "\n".join(lines)
                what = f"column {d['column']} of the first row + 1"
            _write(p, new)
            ps = {q.key() for q in _quiet_check(copy, cled, git_root)} - base
            verdict(f"copy, {d['file']}: {what} (entry {e['id']})",
                    any(k[0] == "DERIVE" and k[1] == e["id"] for k in ps), f"{len(ps)} new problem(s)")
            _write(p, text)
            done = True
            break
        if not done:
            verdict("copy, source control", False, "no passing csv_key or tsv_sum entry found")

        # control C: a stray number under a watch pattern
        watches = led.get("watch") or []
        sweep = Ctx(copy, git_root).globs(led.get("sweep_files") or [])
        if watches and sweep:
            w = next((x for x in watches if x.get("sample")), watches[0])
            line = f"987654 {w.get('sample', '')}".strip()
            if not (w.get("sample") and re.search(w["regex"], line)):
                line = None
            if line is None:
                verdict("copy, sweep control", False, f"watch {w.get('id')} has no usable `sample`")
            else:
                p = os.path.join(copy, sweep[0])
                text = Ctx(copy, git_root).text(sweep[0])
                _write(p, text + "\n" + line + "\n")
                ps = {q.key() for q in _quiet_check(copy, cled, git_root)} - base
                verdict(f"copy, {sweep[0]}: line `{line}` added (watch {w.get('id')})",
                        any(k[0] == "SWEEP" and k[1] == str(w.get("id")) for k in ps),
                        f"{len(ps)} new problem(s)")
                _write(p, text)
        else:
            verdict("copy, sweep control", False, "the ledger has no watch or no sweep_files")

        # control D: every forbidden status phrase, planted once
        for fb in led.get("forbid") or []:
            smp = fb.get("sample")
            if not (smp and sweep and re.search(fb.get("regex") or "(?!)", smp)):
                verdict(f"copy, forbid {fb.get('id')}", False, "no `sample` that the regex matches")
                continue
            p = os.path.join(copy, sweep[0])
            text = Ctx(copy, git_root).text(sweep[0])
            _write(p, text + "\n" + smp + "\n")
            ps = {q.key() for q in _quiet_check(copy, cled, git_root)} - base
            verdict(f"copy, {sweep[0]}: line `{smp}` added (forbid {fb.get('id')})",
                    any(k[0] == "FORBID" and k[1] == str(fb.get("id")) for k in ps),
                    f"{len(ps)} new problem(s)")
            _write(p, text)

        again = {p.key() for p in _quiet_check(copy, cled, git_root)}
        verdict("copy restored: the same problems as before the controls", again == base)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"LEDGER_SELFTEST {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


# ----------------------------------------------------------------------------- main
def main(argv):
    args = list(argv[1:])
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    opt = {"--root": None, "--ledger": None, "--git": None}
    quiet = False
    rest = []
    while args:
        a = args.pop(0)
        if a in opt:
            if not args:
                print(f"{a} needs a value", file=sys.stderr)
                return 2
            opt[a] = args.pop(0)
        elif a == "-q":
            quiet = True
        else:
            rest.append(a)
    root = os.path.abspath(opt["--root"] or here)
    ledger = os.path.abspath(opt["--ledger"] or os.path.join(root, "docs", "ledger.yaml"))
    git_root = os.path.abspath(opt["--git"] or root)
    if len(rest) != 1 or rest[0] not in ("check", "selftest", "list"):
        print(__doc__, file=sys.stderr)
        return 2
    if rest[0] == "check":
        return cmd_check(root, ledger, git_root, quiet)
    if rest[0] == "list":
        return cmd_list(ledger)
    return cmd_selftest(root, ledger, git_root)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
