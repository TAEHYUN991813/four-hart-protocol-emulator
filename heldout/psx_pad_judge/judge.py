#!/usr/bin/env python3
# psx_pad 통과 실행의 FST 에서 P0~P4 를 뽑아 작은 VCD 로 만들고 sigrok spi decoder(LSB first)로 접근별 CMD/DAT 바이트를 기대값과 대조하는 외부 판정기
"""Usage: judge.py <tb.fst> <out_dir> [--flip ACCESS,BYTE,BIT,LINE] [--range A:B]

Writes out_dir/psx.vcd (P0 /SEL, P1 CLK, P2 CMD, P3 DAT, P4 /ACK, 10 ns timescale), runs
sigrok-cli 0.7.2 with the spi decoder of libsigrokdecode 71f45144 (cs active low, CPOL 1,
CPHA 1: data changes at the falling edge and is read at the rising edge, LSB first),
keeps the command line and its output, and compares the transfers with EXPECTED (the
values of test/test_psx_pad.py, in the order its tests run). --flip inverts one data bit
of one access on the line CMD or DAT (the level between that bit's falling edge and the
next falling edge). --range A:B compares with EXPECTED[A:B] (a run of some tests). Exit 0 when every transfer equals EXPECTED, 1 otherwise.
"""
import os
import subprocess
import sys

DEC = os.environ.get("SIGROKDECODE_DIR")
if not DEC:
    sys.exit("judge.py: set SIGROKDECODE_DIR to the decoders folder of libsigrokdecode 71f45144 "
             "(heldout/judge_rules_blind3.md)")
NAMES = ["sel", "clk", "cmd", "dat", "ack"]
H = bytes.fromhex
# (CMD bytes, DAT bytes) of every access, in test order
EXPECTED = [
    # test_psx_host_digital
    ("014200 00ff", "ff415a f6ff"), ("014200 4001", "ff415a ef7f"),
    # test_psx_host_analog
    ("014200 0000 00000000", "ff735a fdbf 00ff803c"),
    # test_psx_host_ack_boundary: 95 us /ACK, 105 us (E1), none (E1), third byte 5Bh (E2)
    ("014200 0000", "ff415a 7fff"), ("01", "ff"), ("01", "ff"), ("014200", "ff415b"),
    # test_psx_host_no_pad
    ("01", "ff"),
    # test_psx_pad_digital: two accesses and an 81h (memory card) access
    ("014200 1234", "ff415a feff"), ("014200 0000", "ff415a ff6f"), ("81", "ff"),
    # test_psx_pad_analog
    ("014200 aa55 00000000", "ff735a ffff 807f01fe"), ("014200 0000 00000000", "ff735a ffff 10203040"),
    # test_psx_pad_boundary: CLK halves 1.6, 2.4, 2.0 us
    ("014200 0000", "ff415a cbed"), ("014200 0000", "ff415a cbed"), ("014200 0000", "ff415a cbed"),
]
EXPECTED = [(H(c.replace(" ", "")), H(d.replace(" ", ""))) for c, d in EXPECTED]


def read_vcd(path):
    """Edges (t_ps, name, level) of tb.p0..p4 from a VCD written by fst2vcd."""
    ids, scope, t, out = {}, [], 0, []
    with open(path) as f:
        for line in f:
            s = line.split()
            if not s:
                continue
            if s[0] == "$scope":
                scope.append(s[2])
            elif s[0] == "$upscope":
                scope.pop()
            elif s[0] == "$var" and scope == ["tb"] and s[4] in ("p0", "p1", "p2", "p3", "p4"):
                ids[s[3]] = NAMES[int(s[4][1])]
            elif s[0][0] == "#":
                t = int(s[0][1:])
            elif s[0][0] in "01xz" and s[0][1:] in ids:
                out.append((t, ids[s[0][1:]], 1 if s[0][0] == "1" else 0 if s[0][0] == "0" else 1))
    return out


def timescale_ps(path):
    with open(path) as f:
        txt = f.read(4000)
    i = txt.index("$timescale")
    ts = txt[i + 10:txt.index("$end", i)].strip()
    num = int("".join(ch for ch in ts if ch.isdigit()))
    unit = ts.lstrip("0123456789 ").strip()
    return num * {"s": 10**12, "ms": 10**9, "us": 10**6, "ns": 10**3, "ps": 1, "fs": 10**-3}[unit]


def flip(edges, acc, byte, bit, line):
    """Invert data bit `bit` of byte `byte` of access `acc` on `line` (cmd or dat)."""
    ev = sorted(edges)
    sel_falls = [t for t, n, v in ev if n == "sel" and v == 0]
    t0 = sel_falls[acc]
    t1 = min([t for t, n, v in ev if n == "sel" and v == 1 and t > t0] + [ev[-1][0] + 1])
    falls = [t for t, n, v in ev if n == "clk" and v == 0 and t0 < t < t1]
    f = falls[8 * byte + bit]
    nxt = falls[8 * byte + bit + 1] if 8 * byte + bit + 1 < len(falls) else t1
    lvl = 1
    for t, n, v in ev:
        if t >= f:
            break
        if n == line:
            lvl = v
    a, b = f + 1, nxt - 1
    # level of the line over [a, b] inverted: drop its edges inside, add edges at a and b
    inside = [(t, n, v) for t, n, v in ev if n == line and a <= t <= b]
    last = lvl
    for t, n, v in ev:
        if n == line and t < a:
            last = v
    rest = [e for e in ev if e not in inside]
    end = inside[-1][2] if inside else last
    # the bit as read at the rising edge is the level at the end of the window (`end`):
    # the whole window gets the other level, and the line goes back to `end` at b
    rest += [(a, line, 1 - end), (b, line, end)]
    return sorted(rest)


def write_vcd(edges, path, start):
    with open(path, "w") as f:
        f.write("$timescale 10 ns $end\n$scope module psx $end\n")
        for i, n in enumerate(NAMES):
            f.write(f"$var wire 1 {chr(33 + i)} {n} $end\n")
        f.write("$upscope $end\n$enddefinitions $end\n#0\n")
        for i, n in enumerate(NAMES):
            f.write(f"{start[n]}{chr(33 + i)}\n")
        cur = None
        for t, n, v in sorted(edges):
            tt = round(t / 10_000)
            if tt != cur:
                f.write(f"#{tt}\n")
                cur = tt
            f.write(f"{v}{chr(33 + NAMES.index(n))}\n")
        # a sample after the last edge, so the decoder sees the last /SEL release (100 us later)
        f.write(f"#{(cur or 0) + 10_000}\n")


def main():
    fst, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    full = os.path.join(out, "full.vcd")
    subprocess.run(["fst2vcd", "-f", fst, "-o", full], check=True, stdout=subprocess.DEVNULL)
    ps = timescale_ps(full)
    edges = [(t * ps, n, v) for t, n, v in read_vcd(full)]
    os.remove(full)
    # level before the first edge: released lines float high
    start = {n: 1 for n in NAMES}
    edges = [e for e in edges if e[0] > 0] if edges else edges
    if "--flip" in sys.argv:
        a, by, bi, ln = sys.argv[sys.argv.index("--flip") + 1].split(",")
        edges = flip(edges, int(a), int(by), int(bi), ln)
    vcd = os.path.join(out, "psx.vcd")
    write_vcd(edges, vcd, start)
    env = dict(os.environ, SIGROKDECODE_DIR=DEC)
    res = {}
    log = open(os.path.join(out, "sigrok.txt"), "w")
    for row in ("mosi-transfers", "miso-transfers"):
        cmd = ["sigrok-cli", "-I", "vcd", "-i", vcd, "-P",
               "spi:clk=clk:mosi=cmd:miso=dat:cs=sel:cpol=1:cpha=1:bitorder=lsb-first:cs_polarity=active-low",
               "-A", "spi=" + row]
        r = subprocess.run(cmd, capture_output=True, text=True, env=env)
        log.write("$ SIGROKDECODE_DIR=" + DEC + " " + " ".join(cmd) + "\n" + r.stdout + r.stderr)
        vals = []
        for line in r.stdout.splitlines():
            if line.startswith("spi-1:"):
                vals.append(bytes.fromhex(line.split(":", 1)[1].replace(" ", "")))
        res[row] = vals
    log.close()
    mosi, miso = res["mosi-transfers"], res["miso-transfers"]
    got = list(zip(mosi, miso))
    global EXPECTED
    if "--range" in sys.argv:  # a run of some of the tests only: EXPECTED[a:b]
        a, b = (int(x) for x in sys.argv[sys.argv.index("--range") + 1].split(":"))
        EXPECTED = EXPECTED[a:b]
    ok = got == EXPECTED
    lines = [f"transfers decoded {len(got)}, expected {len(EXPECTED)}"]
    for i in range(max(len(got), len(EXPECTED))):
        g = got[i] if i < len(got) else None
        e = EXPECTED[i] if i < len(EXPECTED) else None
        tag = "ok" if g == e else "DIFF"
        fmt = (lambda p: f"CMD {p[0].hex(' ')} | DAT {p[1].hex(' ')}" if p else "-")
        lines.append(f"{i:2d} {tag}: got {fmt(g)}  want {fmt(e)}")
    lines.append("JUDGE " + ("AGREES" if ok else "DIFFERS"))
    txt = "\n".join(lines)
    with open(os.path.join(out, "verdict.txt"), "w") as f:
        f.write(txt + "\n")
    print(txt)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
