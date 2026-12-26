# sim/out 의 final_*.txt 를 읽어 README 와 사전 등록에 쓰는 표(일곱 클럭, 배선별 최고 클럭, 훑기, 대조, 지연을 바꾼 범위)를 찍는 스크립트
"""usage: python3 -B tables.py [<folder>]        (default: out/ beside this file)"""
import os
import re
import sys

D = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")


def rows(name):
    """One dictionary per line of st_sim in final_<name>.txt."""
    r = []
    p = os.path.join(D, f"final_{name}.txt")
    for line in open(p, encoding="utf8") if os.path.exists(p) else []:
        if not line.startswith("ST "):
            continue
        g = lambda pat, f=float: (lambda m: f(m[1]) if m else None)(re.search(pat, line))
        tag = line.split()[-1].split(":")
        r.append(dict(prog=tag[0], wire=tag[1], extra=tag[2:], mhz=g(r"mhz ([\d.]+)"), lo=g(r"\blo (-?\d+)", int), hi=g(r"\bhi (-?\d+)", int), off=g(r"\boff (-?\d+)", int), differ=g(r"differ (\d+)", int),
                      miss=g(r"largest miss ([\d.]+)"), lost=g(r"misplaced (\d+)", int), n=g(r"pairs (\d+)", int), wrong=g(r"wrong_reads (\d+)", int), bits=g(r"wrong_bits (\d+)", int), cmd=g(r"cmd_byte_not_0 (\d+)", int),
                      setup=g(r"last change before a read ([\d.]+)"), hold=g(r"next one after it ([\d.]+)"), same="record after the pairs same" in line, early=g(r"early([\d.]+)")))
    return r


def span(v):
    v = [x for x in v if x is not None]
    return "-" if not v else str(min(v)) if min(v) == max(v) else f"{min(v)}..{max(v)}"


t = rows("table")
if t:
    print("== seven clocks: wrong reads (wrong bits) of", sorted({x["n"] for x in t}), "pairs")
    for c in sorted({x["mhz"] for x in t}):
        q = {x["prog"]: x for x in t if x["mhz"] == c}
        u = q.get("tuned")
        print(f"{c:7.4f} MHz | " + " | ".join(f"{p} {q[p]['wrong']} ({q[p]['bits']})" for p in ("fall", "rise", "shifter", "tuned") if p in q) + (f" | right from {u['lo']} to {u['hi']}, set to {u['off']}, setup {u['setup']} ns, hold {u['hold']} ns" if u else ""))
p = os.path.join(D, "final_limits.txt")
if os.path.exists(p):
    print("== highest clock without an error, 2,000 pairs per clock, steps of 0.01 MHz")
    for line in open(p, encoding="utf8"):
        if line.startswith("LIMIT"):
            print(line.strip()[:400])
s = rows("scan")
if s:
    print(f"== scan of the tuning program: {len(s)} clocks from {min(x['mhz'] for x in s)} to {max(x['mhz'] for x in s)} MHz, {s[0]['n']} pairs each; clocks with a wrong read:", [(x["mhz"], x["wrong"]) for x in s if x["wrong"]],
          "| record not equal to the host's map:", [x["mhz"] for x in s if x["differ"]], "| record changed:", [x["mhz"] for x in s if not x["same"]], "| rounds misplaced:", [(x["mhz"], x["lost"]) for x in s if x["lost"]],
          "| largest miss of a launch:", max(x["miss"] for x in s), "clocks")
for x in rows("controls"):
    print(f"== control {x['prog']} {':'.join(x['extra'])} {x['mhz']} MHz: wrong reads {x['wrong']} of {x['n']}, set to {x['off']}, record differs from the host's map in {x['differ']} rounds, record after the pairs {'same' if x['same'] else 'changed'}")
m = rows("margin")
for prog in ("tuned", "fall", "rise"):
    for c in sorted({x["mhz"] for x in m}):
        q = [x for x in m if x["prog"] == prog and x["mhz"] == c]
        print(f"== delays changed, {prog} {c} MHz, {len(q)} variants: lo {span([x['lo'] for x in q])} hi {span([x['hi'] for x in q])} set to {span([x['off'] for x in q])} wrong reads of {q[0]['n']}: {span([x['wrong'] for x in q])}, bits {span([x['bits'] for x in q])}")
w = rows("wires")
for r in sorted({x["wire"] for x in w}, key=lambda v: -int(v[4:])):
    q = {(x["prog"], x["mhz"]): x for x in w if x["wire"] == r}
    ends = ", ".join(f"{c} MHz {q['old', c]['lo']} to {q['old', c]['hi']}" for c in (1.125, 0.5625) if ("old", c) in q)
    wrong = ", ".join(f"{p} {c} MHz {q[p, c]['wrong']} of {q[p, c]['n']}" for p, c in (("shifter", 4.5), ("fall", 2.25), ("fall", 3.0)) if (p, c) in q)
    print(f"== rising edge {r[4:]} ns: older search {ends}; wrong reads: {wrong}")
