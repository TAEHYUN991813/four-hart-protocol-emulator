#!/usr/bin/env python3
# fst2vcd 출력(표준 입력)에서 tb 최상위 p0..p2 세 선만 남긴 작은 VCD 를 쓰는 거르개(sigrok 판정 입력용)
"""Usage: fst2vcd tb.fst | vcd_pins.py out.vcd [flip_ns]

Keeps the 1-bit wires p0 (STB), p1 (CLK), p2 (DIO) of the top scope tb. With flip_ns, the DIO
value is inverted from the first p2 change at or after that time (ns) until the next p2
change (one data bit changed, the judge's negative control 2)."""
import sys

out = open(sys.argv[1], "w")
flip_ns = float(sys.argv[2]) if len(sys.argv) > 2 else None
keep, scope, ts_ps = {}, [], 1
header = True
t = 0
flip_state = 0      # 0 not yet, 1 inverting, 2 done
for line in sys.stdin:
    s = line.strip()
    if header:
        if s.startswith("$timescale"):
            tok = s.split()
            body = " ".join(tok[1:-1]) if s.endswith("$end") else next(sys.stdin).strip()
            unit = {"fs": 1e-3, "ps": 1, "ns": 1e3, "us": 1e6}
            num = "".join(c for c in body if c.isdigit()) or "1"
            ts_ps = int(num) * unit[body.lstrip("0123456789 ")]
            out.write(f"$timescale {body} $end\n")
        elif s.startswith("$scope"):
            scope.append(s.split()[2])
        elif s.startswith("$upscope"):
            scope.pop()
        elif s.startswith("$var"):
            tok = s.split()
            if scope == ["tb"] and tok[4] in ("p0", "p1", "p2") and tok[2] == "1":
                keep[tok[3]] = tok[4]
        elif s.startswith("$enddefinitions"):
            out.write("$scope module tb $end\n")
            for code, name in sorted(keep.items(), key=lambda kv: kv[1]):
                out.write(f"$var wire 1 {code} {name} $end\n")
            out.write("$upscope $end\n$enddefinitions $end\n")
            header = False
            assert len(keep) == 3, keep
        continue
    if not s:
        continue
    if s[0] == "#":
        t = int(s[1:])
        out.write(s + "\n")
    elif s[0] in "01xzXZ" and s[1:] in keep:
        v = s[0]
        if keep[s[1:]] == "p2" and flip_ns is not None:
            tns = t * ts_ps / 1000
            if flip_state == 0 and tns >= flip_ns:
                flip_state = 1
                v = {"0": "1", "1": "0"}.get(v, v)
                sys.stderr.write(f"flip p2 at {tns} ns: {s[0]} -> {v}\n")
            elif flip_state == 1:
                flip_state = 2
                sys.stderr.write(f"flip ends at {tns} ns (value {v})\n")
        out.write(v + s[1:] + "\n")
    elif s.startswith("$dump") or s.startswith("$end"):
        pass
out.close()
