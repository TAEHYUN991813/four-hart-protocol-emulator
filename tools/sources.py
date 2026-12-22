#!/usr/bin/env python3
# pick 의 시간 상자를 시작할 때 출처 문서(URL, 이름, 판, 받은 시각, SHA-256)를 docs/sources.tsv 에 남기는 출처 기록 도구
"""Record the source documents of a pick before any code: one line per file in docs/sources.tsv.

    sources.py add PICK FILE --url URL --name NAME --version REV [--retrieved UTC] [--keep]
    sources.py check [PICK] [--dir DIR]

add: hashes the local FILE (SHA-256, size) and appends a line with the pick, the file name,
the document's name and version (revision, date of issue), the URL it was downloaded from,
the time it was retrieved (UTC; default the file's modification time, which a browser or
plain curl sets to the download time; give --retrieved when it is not) and the time of the
record. The file itself stays outside the repository: vendor data sheets are not ours to
publish, and the hash identifies the copy that was read. --keep copies it to
docs/sources/<PICK>/ for a source whose licence allows it (an RFC, a free specification).

check: every line well formed; every kept copy has its recorded hash; with --dir, every
recorded file of the pick (or of all picks) found by name in DIR has its recorded hash.
Exit status 0 only if nothing is wrong. Python 3 standard library only.
"""
import argparse
import hashlib
import os
import re
import shutil
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = "docs/sources.tsv"
COLS = ["pick", "file", "name", "version", "url", "retrieved_utc", "size", "sha256", "kept", "recorded_utc"]
UTC = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rows():
    """(header comment lines, rows as dicts)."""
    with open(os.path.join(ROOT, TABLE), encoding="utf8") as f:
        lines = f.read().splitlines()
    head = [l for l in lines if l.startswith("#")]
    body = [l for l in lines if l and not l.startswith("#")]
    if not body or body[0].split("\t") != COLS:
        sys.exit(f"{TABLE}: the first line after the comments must be the columns {COLS}")
    out = []
    for l in body[1:]:
        f = l.split("\t")
        out.append(dict(zip(COLS, f + [""] * (len(COLS) - len(f))), _n=len(f)))
    return head, out


def problems(r):
    out = []
    if r["_n"] != len(COLS):
        return [f"{r['_n']} columns, not {len(COLS)}"]
    if not r["url"].startswith(("https://", "http://")):
        out.append(f"url is not http(s): {r['url']}")
    for k in ("retrieved_utc", "recorded_utc"):
        if not UTC.match(r[k]):
            out.append(f"{k} is not YYYY-MM-DDTHH:MM:SSZ: {r[k]}")
    if not re.fullmatch(r"[0-9a-f]{64}", r["sha256"]):
        out.append(f"sha256 is not 64 hex digits: {r['sha256']}")
    if not r["size"].isdigit():
        out.append(f"size is not a number: {r['size']}")
    if not all(r[k] for k in ("pick", "file", "name", "version")):
        out.append("pick, file, name and version must not be empty")
    return out


def cmd_add(a):
    if not os.path.isfile(a.file):
        sys.exit(f"no such file: {a.file}")
    head, rs = rows()
    r = {"pick": a.pick, "file": os.path.basename(a.file), "name": a.name, "version": a.version,
         "url": a.url, "retrieved_utc": a.retrieved or utc(os.path.getmtime(a.file)),
         "size": str(os.path.getsize(a.file)), "sha256": sha256(a.file), "kept": "no",
         "recorded_utc": utc(datetime.now(timezone.utc).timestamp()), "_n": len(COLS)}
    if any("\t" in r[k] or "\n" in r[k] for k in COLS):
        sys.exit("no tab or line break in a field")
    bad = problems(r)
    if bad:
        sys.exit("; ".join(bad))
    if any(x["pick"] == r["pick"] and x["sha256"] == r["sha256"] for x in rs):
        sys.exit(f"{r['file']} ({r['sha256'][:12]}) is already recorded for {r['pick']}")
    if a.keep:
        rel = f"docs/sources/{a.pick}/{r['file']}"
        os.makedirs(os.path.dirname(os.path.join(ROOT, rel)), exist_ok=True)
        shutil.copy2(a.file, os.path.join(ROOT, rel))
        r["kept"] = rel
    with open(os.path.join(ROOT, TABLE), "a", encoding="utf8") as f:
        f.write("\t".join(r[k] for k in COLS) + "\n")
    print(f"recorded {r['pick']}: {r['file']} {r['size']} bytes sha256 {r['sha256']}"
          f" retrieved {r['retrieved_utc']}{', kept in ' + r['kept'] if a.keep else ''}")
    return 0


def cmd_check(a):
    _, rs = rows()
    n_bad = n_file = 0
    for i, r in enumerate(rs, 1):
        if a.pick and r["pick"] != a.pick:
            continue
        bad = problems(r)
        if not bad and r["kept"] != "no":
            p = os.path.join(ROOT, r["kept"])
            bad += [] if os.path.isfile(p) and sha256(p) == r["sha256"] else [f"kept copy {r['kept']} missing or changed"]
        if not bad and a.dir:
            p = os.path.join(a.dir, r["file"])
            if os.path.isfile(p):
                n_file += 1
                if sha256(p) != r["sha256"]:
                    bad.append(f"{p}: SHA-256 differs from the record")
            else:
                print(f"NOTE line {i}: {r['file']} not in {a.dir}")
        for b in bad:
            print(f"line {i} ({r['pick']}, {r['file']}): {b}")
        n_bad += len(bad)
    n = sum(1 for r in rs if not a.pick or r["pick"] == a.pick)
    extra = f", {n_file} files of {a.dir} hashed" if a.dir else ""
    print(f"SOURCES {'PASS' if not n_bad else 'FAIL'} ({n} records{extra}, {n_bad} problems)")
    return 1 if n_bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add")
    p.add_argument("pick")
    p.add_argument("file")
    p.add_argument("--url", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--version", required=True)
    p.add_argument("--retrieved", help="UTC, YYYY-MM-DDTHH:MM:SSZ")
    p.add_argument("--keep", action="store_true")
    p = sub.add_parser("check")
    p.add_argument("pick", nargs="?")
    p.add_argument("--dir")
    a = ap.parse_args()
    return cmd_add(a) if a.cmd == "add" else cmd_check(a)


if __name__ == "__main__":
    sys.exit(main())
