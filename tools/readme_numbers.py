#!/usr/bin/env python3
# 첫 화면 문서(README, overview 첫 표, submission)의 숫자를 원자료에서 계산해 검사하고 다시 쓰는 도구
"""Compute the numbers of the first-screen documents from their raw files, check them, rewrite them.

A number in a document is tied to an entry of the numeric ledger (docs/ledger.yaml) by a marker
that the rendered page does not show (an HTML comment):

    151 runs  ->  <!-- num:int8_reg2_runs -->151<!-- /num --> runs

The entry must have a `derive:` recipe (evidence_status `derived`); the recipe is run on the raw
file of the repository (tools/ledger_check.py does the work) and the result, formatted, must equal
the text between the markers.

  readme_numbers.py check     every marker of the marked files: known entry, derived, text equal
                              to the derived value; and docs/numbers/first_screen.md equal to what
                              `inventory` writes now
  readme_numbers.py update    rewrite the text of every marker with the derived value
  readme_numbers.py list      the marked numbers as a table (entry, value, places, raw file)
  readme_numbers.py inventory write docs/numbers/first_screen.md: every number of the swept regions
                              with its state (marked, checked by a ledger mention, or not
                              generated and why)

Options: --root DIR (default: the parent of tools/), --file F (more marked files, repeatable;
for example the Korean README of the site: the same markers in it are checked against the same
raw files), -q (problems and the verdict only).

Format of a value: the decimals of the entry (its `round`, else the decimals of its `value`),
thousands separated by commas from 10,000 up, strings (`parse: string`) as they are.
Python 3 standard library only. Exit status 0 only on PASS.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ledger_check as L  # noqa: E402

MARK = re.compile(r"<!-- num:([\w.-]+) -->(.*?)<!-- /num -->")
LOOSE = re.compile(r"<!-- /?num\b")
FILES = ["README.md", "docs/writeup.md", "docs/tour.md", "docs/overview.md", "docs/submission.md", "docs/submission_details.md", "docs/revisions.md", "docs/verification.md"]
INVENTORY = "docs/numbers/first_screen.md"

# The swept regions: (file, start text, end text); end None = end of file.
REGIONS = [
    ("README.md", None, None),
    ("docs/tour.md", None, None),
    ("docs/overview.md", "| Check | The RTL in `src/` |", "| Fastest in firmware |"),
    ("docs/submission.md", None, None),
    ("docs/submission_details.md", "## Claims and evidence", "## How AI tools were used"),
    # the right column of the status table of docs/overview.md, moved there on 2026-12-24
    ("docs/revisions.md", "## Evidence of the steps before the submitted RTL", None),
]
NUM = re.compile(r"(?<![\w.#/`-])(\d[\d,]*\d|\d)(\.\d+)?(?![\w`])")
DATE = re.compile(r"\d{4}-\d\d-\d\d")


def fmt(e, v):
    if isinstance(v, str):
        return v
    places = e.get("round")
    if places is None:
        places = L.decimals(e["value"]) if L.is_num(e["value"]) else 0
    v = L.rnd(v, int(places))
    s = format(v, "f")
    if abs(v) >= 10000:
        whole, _, frac = s.partition(".")
        sign = "-" if whole.startswith("-") else ""
        whole = f"{int(whole.lstrip('-')):,}"
        s = sign + whole + ("." + frac if frac else "")
    return s


def shown(f, v):
    """The value as file f writes it: on the first two pages a four-digit number has a comma, like the numbers in their text."""
    return f"{int(v):,}" if f in ("README.md", "docs/writeup.md") and v is not None and re.fullmatch(r"\d{4}", v) else v


def derived_values(root, ids, by_id):
    ctx = L.Ctx(root, root)
    out, probs = {}, []
    for i in sorted(ids):
        e = by_id.get(i)
        if e is None:
            probs.append(f"UNKNOWN {i}: no such ledger entry")
            continue
        if not isinstance(e.get("derive"), dict):
            probs.append(f"NOT_DERIVED {i}: evidence_status `{e.get('evidence_status')}`; only entries "
                         "with a derive recipe may be marked")
            continue
        try:
            out[i] = fmt(e, L.derive(ctx, e["derive"]))
        except Exception as ex:  # noqa: BLE001 - every recipe failure is a problem of the check
            probs.append(f"DERIVE {i}: {ex}")
    return out, probs


def marks(text):
    return list(MARK.finditer(text))


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def collect(root, files):
    found = {}
    probs = []
    for f in files:
        p = f if os.path.isabs(f) else os.path.join(root, f)
        if not os.path.isfile(p):
            probs.append(f"FILE {f}: not found")
            continue
        t = read(p)
        ms = marks(t)
        loose = len(LOOSE.findall(t)) - 2 * len(ms)
        if loose:
            probs.append(f"MARKER {f}: {loose} marker part(s) without a partner")
        fences = [(x.start(), x.end()) for x in re.finditer(r"^```.*?^```", t, re.M | re.S)]
        for m in ms:
            if any(a0 <= m.start() < b0 for a0, b0 in fences):
                probs.append(f"MARKER {f}:{t.count(chr(10), 0, m.start()) + 1}: inside a code block, "
                             "where the page shows it")
            if "<!--" in m.group(2):
                probs.append(f"MARKER {f}:{t.count(chr(10), 0, m.start()) + 1}: nested marker")
        found[f] = (p, t, ms)
    return found, probs


def load(root):
    led = L.load_ledger(os.path.join(root, "docs", "ledger.yaml"))
    return {str(e.get("id")): e for e in led.get("entries") or []}


# ----------------------------------------------------------------------------- inventory
def region(t, a, b):
    i = 0 if a is None else t.index(a)
    j = len(t) if b is None else t.index("\n", t.index(b))
    return i, j


def mention_spans(root, by_id, f):
    ctx = L.Ctx(root, root)
    try:
        t = ctx.text(f)
    except L.DeriveError:
        return t, []
    spans = []
    for e in by_id.values():
        for m in e.get("mentions") or []:
            if m.get("file") != f:
                continue
            for h in re.finditer(m["regex"], t):
                spans.append((h.start(1), h.end(1), str(e["id"]), e["evidence_status"]))
    return t, spans


def skip_reason(pre, num, post):
    if pre.count("`") % 2:
        return "code"
    if re.search(r"\]\([^)\s]*$", pre) or re.search(r"<[^>]*$", pre) or re.search(r"\(#[^)]*$", pre):
        return "link or tag"
    if DATE.fullmatch((pre[-5:] + num + post[:6])[-15:].strip("( ,;")) or re.search(r"\d{4}-\d\d-$", pre) \
            or (re.fullmatch(r"\d{4}", num) and post.startswith("-")):
        return "date"
    if re.search(r"(?:[Ss]ection|[Cc]laim|[Ii]tems?|and|C)\s*$", pre) and re.fullmatch(r"\d{1,2}", num) \
            and re.search(r"[Ss]ection|[Cc]laim|[Ii]tem", pre[-25:]):
        return "reference"
    if re.fullmatch(r"\|\s*", pre[-3:]) and re.match(r"\s*\|", post) and len(num) <= 2:
        return "row number"
    return None


def inventory(root, by_id):
    rows = []
    for f, a, b in REGIONS:
        raw = read(os.path.join(root, f))
        t, spans = mention_spans(root, by_id, f)   # marker-free text, as the ledger sees it
        i, j = region(t, a, b)
        # positions of the marked numbers in the marker-free text
        mpos = []
        for m in MARK.finditer(raw):
            pre_len = len(L.NUM_MARK.sub("", raw[:m.start()]))
            mpos.append((pre_len, pre_len + len(m.group(2)), m.group(1)))
        fences = [(m.start(), m.end()) for m in re.finditer(r"^```.*?^```", t, re.M | re.S)]
        for h in NUM.finditer(t, i, j):
            s, e = h.start(), h.end()
            if any(a0 <= s < b0 for a0, b0 in fences):
                continue
            num = h.group(0)
            line_start = t.rfind("\n", 0, s) + 1
            pre, post = t[line_start:s], t[e:e + 8]
            why = skip_reason(pre, num, post)
            if why:
                continue
            line = t.count("\n", 0, s) + 1
            ctxt = re.sub(r"\s+", " ", t[max(line_start, s - 40):e + 30]).replace("|", "/").replace("](", "] (")
            mk = [x for x in mpos if x[0] <= s and e <= x[1]]
            if mk:
                state, ent = "marked", mk[0][2]
            else:
                c = [x for x in spans if x[0] <= s and e <= x[1]]
                if c:
                    st = c[0][3]
                    state = "ledger mention (derived)" if st == "derived" else f"not generated: ledger `{st}`"
                    ent = c[0][2]
                else:
                    state, ent = "not generated: no ledger entry", ""
            rows.append((f, line, num, state, ent, ctxt))
    return rows


def inventory_text(rows):
    from collections import Counter
    n = Counter(r[3] for r in rows)
    out = [
        "# Numbers of the first screen and how each is checked",
        "",
        "Written by `python3 tools/readme_numbers.py inventory`; `check` fails when this page is not what the "
        "tool writes now. Do not edit by hand.",
        "",
        "The swept regions: all of `README.md` and `docs/tour.md`, the first two tables of `docs/overview.md` (results and the "
        "chip at a glance), all of `docs/submission.md` and `docs/submission_details.md` from *Claims and evidence* to its end of *What is not shown*. "
        "Left out: numbers in code and code blocks, link targets, dates, and section, claim, item and row numbers.",
        "",
        "States:",
        "",
        "- **marked**: in a `<!-- num:ID -->` marker; `tools/readme_numbers.py` computes it from the raw file of "
        "ledger entry ID and checks or rewrites it.",
        "- **ledger mention (derived)**: not marked, but a mention of a ledger entry with a recipe on a raw file "
        "of the repository; `tools/ledger_check.py check` compares it.",
        "- **not generated: ledger `outside`**: the raw log is not in the repository.",
        "- **not generated: ledger `in_repo` / `document_only`**: a file of the repository states it, or only prose does; no recipe.",
        "- **not generated: no ledger entry**: mostly design constants (clock, tiles, widths), counts read from "
        "the text of a claim (for example `4 of 4 frames`), versions and run numbers of older layouts; nothing "
        "checks these against a raw file.",
        "",
        "| State | Numbers |",
        "|---|---|",
    ]
    for k in sorted(n):
        out.append(f"| {k} | {n[k]} |")
    out += ["", "| Where | Number | State | Ledger entry | Context |", "|---|---|---|---|---|"]
    for f, line, num, state, ent, ctxt in rows:
        out.append(f"| `{f}:{line}` | {num} | {state} | {('`' + ent + '`') if ent else ''} | {ctxt} |")
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------- commands
def run(cmd, root, extra, quiet):
    by_id = load(root)
    files = FILES + extra
    found, probs = collect(root, files)
    ids = {m.group(1) for _, _, ms in found.values() for m in ms}
    vals, p2 = derived_values(root, ids, by_id)
    probs += p2
    n = sum(len(ms) for _, _, ms in found.values())

    if cmd == "list":
        print("| Entry | Value | Places | Raw file |")
        print("|---|---|---|---|")
        for i in sorted(ids):
            places = ", ".join(f"{os.path.relpath(p, root) if not os.path.isabs(f) else f}:"
                               f"{t.count(chr(10), 0, m.start()) + 1}"
                               for f, (p, t, ms) in found.items() for m in ms if m.group(1) == i)
            src = by_id.get(i, {}).get("source")
            print(f"| `{i}` | {vals.get(i, '?')} | {places} | {src} |")
        return 0

    if cmd == "update":
        changed = 0
        for f, (p, t, ms) in found.items():
            def sub(m):
                nonlocal changed
                v = shown(f, vals.get(m.group(1)))
                if v is None or v == m.group(2):
                    return m.group(0)
                changed += 1
                return f"<!-- num:{m.group(1)} -->{v}<!-- /num -->"
            new = MARK.sub(sub, t)
            if new != t:
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(new)
        for x in probs:
            print("PROBLEM", x)
        print(f"README_NUMBERS UPDATE {changed} of {n} markers rewritten" + (" (problems above)" if probs else ""))
        return 1 if probs else 0

    if cmd == "inventory":
        with open(os.path.join(root, INVENTORY), "w", encoding="utf-8") as fh:
            fh.write(inventory_text(inventory(root, by_id)))
        print(f"wrote {INVENTORY}")
        return 0

    # check
    for f, (p, t, ms) in found.items():
        for m in ms:
            v = shown(f, vals.get(m.group(1)))
            if v is not None and v != m.group(2):
                probs.append(f"VALUE {f}:{t.count(chr(10), 0, m.start()) + 1}: `{m.group(2)}` but the raw "
                             f"file gives `{v}` (entry {m.group(1)})")
            elif v is not None and not quiet:
                print(f"ok  {f}:{t.count(chr(10), 0, m.start()) + 1} {m.group(1)} = {v}")
    for f in files:
        if f in found and not found[f][2]:
            probs.append(f"MARKER {f}: no markers")
    inv_path = os.path.join(root, INVENTORY)
    want = inventory_text(inventory(root, by_id))
    if not os.path.isfile(inv_path) or read(inv_path) != want:
        probs.append(f"INVENTORY {INVENTORY}: not what `readme_numbers.py inventory` writes now")
    for x in probs:
        print("PROBLEM", x)
    verdict = "PASS" if not probs else "FAIL"
    print(f"README_NUMBERS {verdict} ({n} markers, {len(ids)} entries, {len(found)} files, {len(probs)} problems)")
    return 0 if not probs else 1


def main(argv):
    root = os.path.dirname(HERE)
    extra, quiet, cmd = [], False, None
    it = iter(argv)
    for a in it:
        if a == "--root":
            root = next(it)
        elif a == "--file":
            extra.append(os.path.abspath(next(it)))
        elif a == "-q":
            quiet = True
        elif a in ("check", "update", "list", "inventory") and cmd is None:
            cmd = a
        else:
            print(__doc__)
            return 2
    return run(cmd or "check", os.path.abspath(root), extra, quiet)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
