#!/usr/bin/env python3
# 새 프로토콜 문서·펌웨어·시험을 넣은 뒤 shard 계획, 프로토콜 표, 목차, 개수, ledger 값을 한 번에 갱신하는 등록 도구
"""Register a new protocol: every file that lists or counts the protocols, in one command.

    register_protocol.py PAGE --family ROW --label TEXT [--after OTHER.md]

Run it after docs/PAGE.md, its firmware (firmware/*.pe) and its test module
(test/test_*.py) are in the tree. It then
  1. counts the tree again with the ledger's own recipes: fw_files, fw_assemble,
     fw_hand_written, docs_protocol_pages (stops if a firmware file does not assemble);
  2. writes those values into docs/ledger.yaml, the number of every mention of those entries
     (README.md, docs/overview.md), and every occurrence of a watch pattern of those entries
     (`N firmware files`) that still carries the old value, except inside an `allow:` item
     of the ledger (a number of a past run or of another revision);
  3. puts [PAGE](PAGE.md) into the protocol list of docs/README.md (alphabetical) and its
     page count;
  4. puts [TEXT](PAGE.md) into the row ROW of the family table of docs/overview.md, at the
     end or after the link to OTHER.md;
  5. writes .github/ci_shards.json (tools/ci_shards.py write) and docs/protocols.md
     (tools/protocol_table.py write);
  6. runs ledger_check.py check, doclinks.py, evidence_check.py check, ci_shards.py check and
     protocol_table.py check; exit status 0 only if all five pass.
Steps 3 and 4 do nothing for a page already listed, so the command can be run again.
Every changed number is printed with its file and line.
"""
import argparse
import fnmatch
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ledger_check as lc  # noqa: E402

LEDGER = "docs/ledger.yaml"
COUNTED = ("fw_files", "fw_assemble", "fw_hand_written", "docs_protocol_pages")
CHECKS = [["tools/ledger_check.py", "-q", "check"], ["tools/doclinks.py", "-q"],
          ["tools/evidence_check.py", "check"], ["tools/ci_shards.py", "check"],
          ["tools/protocol_table.py", "check"]]


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf8") as f:
        return f.read()


def write(rel, text):
    with open(os.path.join(ROOT, rel), "w", encoding="utf8") as f:
        f.write(text)


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def allowed_spans(led, wid, rel, text):
    """Spans (start, end, reason) of the ledger's allow items for watch wid in file rel: numbers
    of a past run or of another revision, which stay as they are written."""
    spans = []
    for a in led.get("allow") or []:
        if a.get("watch") not in (None, wid) or not fnmatch.fnmatch(rel, str(a.get("file", ""))):
            continue
        spans += [(x.start(), x.end(), a.get("reason", "")) for x in re.finditer(a.get("regex") or "(?!)", text)]
    return spans


def set_group(rel, rx, new, only_old=None, keep=()):
    """Write `new` into group 1 of every match of rx in rel (only where it says only_old), except
    inside a span of keep."""
    text = read(rel)
    hits = []
    for m in re.finditer(rx, text):
        if only_old is not None and m.group(1) != str(only_old):
            continue
        inside = [r for s, e, r in keep if s <= m.start(1) and m.end(1) <= e]
        if inside:
            print(f"  {rel}:{line_of(text, m.start(1))}: {m.group(1)} kept (allow item: {inside[0][:70]})")
        else:
            hits.append(m)
    for m in reversed(hits):
        if m.group(1) != str(new):
            print(f"  {rel}:{line_of(text, m.start(1))}: {m.group(1)} -> {new}")
            text = text[:m.start(1)] + str(new) + text[m.end(1):]
    write(rel, text)


def counts(led):
    ctx = lc.Ctx(ROOT, ROOT)
    by_id = {e["id"]: e for e in led["entries"]}
    new = {i: int(lc.derive(ctx, by_id[i]["derive"])) for i in COUNTED}
    if new["fw_assemble"] != new["fw_files"]:
        broken = [f for f in ctx.globs(by_id["fw_files"]["derive"]["glob"]) if ctx.peasm(f) is None]
        sys.exit(f"stopped: {len(broken)} firmware file(s) do not assemble: {' '.join(broken)}")
    return by_id, new


def numbers(led, by_id, new):
    for i in COUNTED:
        old = by_id[i]["value"]
        if old != new[i]:
            print(f"{i}: {old} -> {new[i]}")
        set_group(LEDGER, rf"  - id: '{i}'\n    value: (\d+)\n", new[i])
        for m in by_id[i].get("mentions") or []:
            set_group(m["file"], m["regex"], new[i])
    sweep = lc.Ctx(ROOT, ROOT).globs(led.get("sweep_files") or [])
    for w in led.get("watch") or []:
        for i in COUNTED:
            if i not in (w.get("entries") or []) or by_id[i]["value"] == new[i]:
                continue
            others = {by_id[x]["value"] for x in w["entries"] if x != i}
            if by_id[i]["value"] in others:
                print(f"  {w['id']}: old value {by_id[i]['value']} is also another entry's; left by hand")
                continue
            for f in sweep:
                set_group(f, w["regex"], new[i], only_old=by_id[i]["value"],
                          keep=allowed_spans(led, w.get("id"), f, read(f)))


def docs_index(page, n_pages):
    rel = "docs/README.md"
    text = read(rel)
    m = re.search(r"\n## Protocols\n\n.*\n(.*)\n", text)
    items = m.group(1).split(" · ")
    link = f"[{page}]({page}.md)"
    if link not in items:
        items = sorted(items + [link], key=lambda x: x[1:x.index("]")])
        text = text[:m.start(1)] + " · ".join(items) + text[m.end(1):]
        print(f"  {rel}: {link} added to the protocol list")
    write(rel, text)
    set_group(rel, r"One page per protocol or family \((\d+) pages\)", n_pages)


def family_row(page, family, label, after):
    rel = "docs/overview.md"
    text = read(rel)
    m = re.search(rf"^\| {re.escape(family)} \| (.*) \|$", text, re.M)
    if not m:
        sys.exit(f"stopped: no row `| {family} |` in {rel}")
    if f"]({page}.md)" in m.group(1):
        return
    items = m.group(1).split(" · ")
    k = len(items)
    if after:
        k = next((n + 1 for n, x in enumerate(items) if x.endswith(f"]({after})")), None)
        if k is None:
            sys.exit(f"stopped: no link to {after} in the row `{family}`")
    items.insert(k, f"[{label}]({page}.md)")
    write(rel, text[:m.start(1)] + " · ".join(items) + text[m.end(1):])
    print(f"  {rel}:{line_of(text, m.start(1))}: [{label}]({page}.md) added to the row `{family}`")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("page", help="the page name without .md, e.g. sht1x")
    ap.add_argument("--family", required=True, help="first cell of the row in the family table of docs/overview.md")
    ap.add_argument("--label", required=True, help="link text in that row")
    ap.add_argument("--after", help="put the link after the link to this page (e.g. onewire.md)")
    a = ap.parse_args()
    page = a.page[:-3] if a.page.endswith(".md") else a.page
    if not os.path.isfile(os.path.join(ROOT, "docs", page + ".md")):
        sys.exit(f"stopped: docs/{page}.md does not exist")

    led = lc.load_ledger(os.path.join(ROOT, LEDGER))
    by_id, new = counts(led)
    numbers(led, by_id, new)
    docs_index(page, new["docs_protocol_pages"])
    family_row(page, a.family, a.label, a.after)
    for tool in ("tools/ci_shards.py", "tools/protocol_table.py"):
        sys.stdout.flush()
        subprocess.run([sys.executable, os.path.join(ROOT, tool), "write"], cwd=ROOT, check=True)

    bad = 0
    for cmd in CHECKS:
        p = subprocess.run([sys.executable, os.path.join(ROOT, cmd[0])] + cmd[1:], cwd=ROOT,
                           capture_output=True, text=True)
        out = (p.stdout + p.stderr).strip().splitlines()
        print(f"{cmd[0]}: {out[-1] if out else ''}")
        bad += p.returncode != 0
    print(f"REGISTER {'PASS' if not bad else 'FAIL'} ({page}: {5 - bad} of 5 checks pass)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
