# SeaTalk 1 외부 판정기 실행기: 시뮬레이션 tb.fst 의 P0 를 VCD 로 뽑아 sigrok uart(9 data bit) 디코더로 읽고 기대 문자열과 비교
# SPDX-License-Identifier: Apache-2.0
"""External judge of blind pick 3 (heldout/judge_rules_blind3.md, row seatalk1: sigrok `uart`,
9 data bits). Usage:

  python3 seatalk1_sigrok_judge.py tb.fst OUT_DIR [--flip N] [--until-ns T]

1. `fst2vcd` streams the simulation dump; only `tb.p0` (the SeaTalk line) is kept and written
   as OUT_DIR/p0.vcd with a 100 ns timescale (edges rounded to 100 ns; a bit is 208.33 us), so
   sigrok does not expand picoseconds into samples.
2. `--flip N` inverts data bit 0 of the N-th character (0-based, found from the start edges at
   4800 baud) in that VCD: negative control 2.
3. `sigrok-cli -I vcd -P uart:rx=p0:baudrate=4800:data_bits=9:parity=none` with the decoders of
   SIGROKDECODE_DIR; the 9-bit values (command bit = bit 8) and any error annotation are
   compared with the expected characters of test_seatalk1_tx_datagrams (lamp, depth,
   equipment ID, keystroke). The command line and output are kept in OUT_DIR.
Prints MATCH or DIFFER and exits 0 or 1.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import seatalk1_model as st  # noqa: E402

TS_PS = 100_000              # 100 ns
BIT_TS = st.BIT_PS / TS_PS   # 2083.33 units


def expected():
    out = []
    for d in (st.LAMP, st.DEPTH, st.EQUIP, st.KEY):
        out += [b | (0x100 if i == 0 else 0) for i, b in enumerate(d)]
    return out


def extract_p0(fst):
    """[(time_ps, level)] of tb.p0 from the FST dump."""
    p = subprocess.Popen(["fst2vcd", fst], stdout=subprocess.PIPE, text=True, bufsize=1 << 20)
    scope, code, ev, t = [], None, [], 0
    header = True
    for line in p.stdout:
        if header:
            w = line.split()
            if not w:
                continue
            if w[0] == "$scope":
                scope.append(w[2])
            elif w[0] == "$upscope":
                scope.pop()
            elif w[0] == "$var" and scope == ["tb"] and w[4] == "p0":
                code = w[3]
            elif w[0] == "$enddefinitions":
                header = False
                assert code is not None, "tb.p0 not in the dump"
            continue
        if line[0] == "#":
            t = int(line[1:])
        elif line[1:].strip() == code and line[0] in "01xz":
            v = 1 if line[0] in "1z" else 0
            if not ev or ev[-1][1] != v:
                ev.append((t, v))
    p.wait()
    return ev


def flip(ev, n):
    """Invert data bit 0 (bit time 1 after the start edge) of the n-th character."""
    ts = [t for t, _ in ev]
    lv = [v for _, v in ev]
    k, starts, i = 0, [], 0
    while i < len(ev):
        t, v = ev[i]
        if v == 0 and (not starts or t >= starts[-1] + 10.5 * st.BIT_PS):
            starts.append(t)
        i += 1
    s = starts[n]
    a, b = round(s + st.BIT_PS), round(s + 2 * st.BIT_PS)
    pts = sorted(set(ts + [a, b]))

    def lvl(t):
        out = 1
        for t2, v2 in ev:
            if t2 > t:
                break
            out = v2
        return out
    new = []
    for t in pts:
        v = lvl(t)
        if a <= t < b:
            v ^= 1
        if not new or new[-1][1] != v:
            new.append((t, v))
    return new, s


def write_vcd(ev, path):
    with open(path, "w") as f:
        f.write("$timescale 100 ns $end\n$scope module tb $end\n$var wire 1 ! p0 $end\n"
                "$upscope $end\n$enddefinitions $end\n")
        last = None
        for t, v in ev:
            u = round(t / TS_PS)
            if u != last:
                f.write(f"#{u}\n")
                last = u
            f.write(f"{v}!\n")
        f.write(f"#{last + int(20 * BIT_TS)}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fst")
    ap.add_argument("out")
    ap.add_argument("--flip", type=int)
    ap.add_argument("--until-ns", type=float, help="keep edges before this time (the end of "
                    "test_seatalk1_tx_datagrams in a dump of the whole module)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    ev = extract_p0(a.fst)
    if a.until_ns is not None:
        ev = [(t, v) for t, v in ev if t < a.until_ns * 1000]
    note = f"input {a.fst}; until {a.until_ns} ns; p0 edges: {len(ev)}"
    if a.flip is not None:
        ev, s = flip(ev, a.flip)
        note += f"; data bit 0 of character {a.flip} (start edge at {s} ps) inverted"
    vcd = os.path.join(a.out, "p0.vcd")
    write_vcd(ev, vcd)
    cmd = ["sigrok-cli", "-I", "vcd", "-i", vcd, "-P",
           "uart:rx=p0:baudrate=4800:data_bits=9:parity=none:bit_order=lsb-first",
           "-A", "uart=rx-data:rx-warnings"]
    env = dict(os.environ)
    if not env.get("SIGROKDECODE_DIR"):
        sys.exit("seatalk1_sigrok_judge.py: set SIGROKDECODE_DIR to the decoders folder of "
                 "libsigrokdecode 71f45144 (heldout/judge_rules_blind3.md)")
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    with open(os.path.join(a.out, "sigrok.txt"), "w") as f:
        f.write(f"SIGROKDECODE_DIR={env['SIGROKDECODE_DIR']}\n$ {' '.join(cmd)}\n{note}\n"
                f"--- stdout\n{r.stdout}--- stderr\n{r.stderr}")
    vals, errs = [], []
    for line in r.stdout.splitlines():
        body = line.split(":", 1)[1].strip() if ":" in line else line
        if line.startswith("uart-1: ") and len(body) <= 3:
            try:
                vals.append(int(body, 16))
                continue
            except ValueError:
                pass
        low = body.lower()
        if "error" in low or "warning" in low or "frame" in low:
            errs.append(body)
    want = expected()
    ok = vals == want and not errs
    rep = (f"{note}\ndecoded {len(vals)}: {' '.join(f'{v:03X}' for v in vals)}\n"
           f"expected {len(want)}: {' '.join(f'{v:03X}' for v in want)}\nerror annotations: {errs}\n"
           f"{'MATCH' if ok else 'DIFFER'}\n")
    with open(os.path.join(a.out, "verdict.txt"), "w") as f:
        f.write(rep)
    print(rep, end="")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
