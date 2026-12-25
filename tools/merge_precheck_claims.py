#!/usr/bin/env python3
# docs/claims.md 표의 짧은 명령을 사본에서 돌려 끝 줄이 표의 기대 끝 줄과 같은지 대조하는 도구(merge_precheck.sh 가 부름)
"""Compare the "Last line printed" column of docs/claims.md with what the commands print here.

Usage: python3 tools/merge_precheck_claims.py [--max-s 60]     (run from the root of a copy)

Rows run: a single-line command whose recorded time is at most --max-s seconds (default 60),
that needs no placeholder (<pdk>) and whose program is here (python3, git, grep, ls, bash, ots
when found on PATH). The long rows (simulations, formal, doc_controls) are the claims run's
own business and are listed as not run. In the expected line "..." (U+2026) stands for any text.
A row is a mismatch when its last non-empty output line does not match the expected line; the
exit code is not compared (the table does not record it). Exit 1 if any row run mismatches.
"""
import re
import shutil
import subprocess
import sys

ROW = re.compile(r"^\| `([a-z_0-9]+)` \| `(.*?)` \| ([0-9.]+) s \|.*\| `(.*)` \| [^|]*\|\s*$")


def main(argv):
    max_s = float(argv[argv.index("--max-s") + 1]) if "--max-s" in argv else 60.0
    rows, skipped = [], []
    with open("docs/claims.md", encoding="utf-8") as f:
        for line in f:
            m = ROW.match(line.rstrip("\n"))
            if not m:
                if re.match(r"^\| `[a-z_0-9]+` \|", line):
                    skipped.append((line.split("`")[1], "row not in one line"))
                continue
            rid, want, secs, cmd = m.group(1), m.group(2), float(m.group(3)), m.group(4)
            want, cmd = want.replace("\\|", "|"), cmd.replace("\\|", "|")   # a table cell escapes the pipe
            prog = cmd.split()[0]
            if secs > max_s:
                skipped.append((rid, f"{secs:g} s recorded"))
            elif "<" in cmd and ">" in cmd and re.search(r"<[a-z]+>", cmd):
                skipped.append((rid, "needs a placeholder value"))
            elif shutil.which(prog) is None:
                skipped.append((rid, f"{prog} not found here"))
            else:
                rows.append((rid, want, cmd))
    bad = 0
    for rid, want, cmd in rows:
        p = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, timeout=600)
        out = [l for l in (p.stdout + p.stderr).splitlines() if l.strip()]
        last = out[-1].strip() if out else ""
        pat = "^" + ".*?".join(re.escape(x) for x in want.split("\u2026")) + "$"
        ok = re.match(pat, last) is not None
        bad += not ok
        print(f"  {'same' if ok else 'DIFFERS'}  {rid}: {last[:160]}" + ("" if ok else f"  (table: {want[:160]})"))
    for rid, why in skipped:
        print(f"  not run  {rid}: {why}")
    print(f"CLAIMS_LINES {'PASS' if bad == 0 else 'FAIL'} ({len(rows) - bad} of {len(rows)} rows run match; {len(skipped)} not run)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
