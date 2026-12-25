#!/usr/bin/env python3
# sigrok spi(LSB first, STB=CS) 판정기 출력의 STB 구간별 바이트를 test_tm1638 계약에서 낸 기대값과 비교하는 외부 판정 스크립트
"""Usage: judge.py pins.vcd out_prefix [modules]

Runs sigrok-cli 0.7.2 with the spi decoder of libsigrokdecode 71f45144 (clk = p1 CLK, mosi =
p2 DIO, cs = p0 STB active low, CPOL 1, CPHA 1, LSB first, 8-bit words) on the VCD, reads
the mosi-transfer annotations (one line per STB-low period, its bytes), and compares with the transfers that the host requests
of test_tm1638 (and test_tm1638_bound with 'bound') must produce under the contract of
test_tm1638.py. Prints MATCH or DIFF; exit 0 on MATCH."""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "test"))
from tm1638_model import key_bytes  # noqa: E402

DIGITS = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F]


def expected_main():
    e = [[0x40], [0xC0] + [0] * 16]
    for g in range(8):
        e += [[0x40], [0xC0 | 2 * g, DIGITS[g]]]
    e += [[0x8F]]
    e += [[0x44], [0xCF, 0x80], [0x44], [0xC0, 0x3F], [0x88], [0x87]]
    for keys in (set(), {(1, 1)}, {(3, 2)}, {(2, 5)}, {(1, 8), (2, 8)}, {(1, 1), (3, 2), (2, 5), (3, 7)}):
        e.append([0x42] + key_bytes(keys))
    for keys in ({(3, 1), (1, 1), (2, 2), (3, 3), (1, 3), (2, 4), (3, 5), (1, 5), (2, 6), (3, 7), (1, 7), (2, 8)},
                 {(2, 1), (3, 2), (1, 2), (2, 3), (3, 4), (1, 4), (2, 5), (3, 6), (1, 6), (2, 7), (3, 8), (1, 8)}):
        e.append([0x42] + key_bytes(keys))
    e += [[0x40], [0xC4, 0x5B, 0x4F], [0x42] + key_bytes({(1, 4)})]
    return e


def expected_bound():
    e = [[0x40], [0xCE, 0x11, 0x22], [0x40], [0xCF, 0x33], [0x44], [0xCF, 0x44],
         [0x40], [0xC0] + list(range(0xF0, 0x100))]
    e += [[0x42, 0x77, 0x77, 0x77, 0x77], [0x42, 0, 0, 0, 0]]
    return e


def main():
    vcd, prefix = sys.argv[1], sys.argv[2]
    exp = expected_bound() if len(sys.argv) > 3 and sys.argv[3] == "bound" else expected_main()
    cmd = ["sigrok-cli", "-I", "vcd:downsample=1000", "-i", vcd,
           "-P", "spi:clk=p1:mosi=p2:cs=p0:cs_polarity=active-low:cpol=1:cpha=1:bitorder=lsb-first:wordsize=8",
           "-A", "spi=mosi-transfer:warning"]
    env = dict(os.environ, SIGROKDECODE_DIR=os.path.expanduser("~/jane_tools/libsigrokdecode/decoders"))
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    with open(prefix + ".cmd", "w") as f:
        f.write("SIGROKDECODE_DIR=~/jane_tools/libsigrokdecode/decoders " + " ".join(cmd) + "\n")
    with open(prefix + ".out", "w") as f:
        f.write(r.stdout + r.stderr)
    trans, warn = [], []
    for line in r.stdout.splitlines():
        s = line.strip()
        body = s[len("spi-1: "):] if s.startswith("spi-1: ") else None
        if body is not None and re.fullmatch(r"[0-9A-Fa-f]{2}( [0-9A-Fa-f]{2})*", body):
            trans.append([int(x, 16) for x in body.split()])
        elif s:
            warn.append(s)
    ok = trans == exp and not warn
    lines = [f"decoded STB periods {len(trans)} ({sum(map(len, trans))} bytes), expected {len(exp)} "
             f"({sum(map(len, exp))} bytes)", f"other annotations {warn[:5]}"]
    for i, (a, b) in enumerate(zip(trans, exp)):
        if a != b:
            lines.append(f"first difference at STB period {i}: got {bytes(a).hex()} want {bytes(b).hex()}")
            break
    lines.append("MATCH" if ok else "DIFF")
    print("\n".join(lines))
    with open(prefix + ".verdict", "w") as f:
        f.write("\n".join(lines) + "\n")
    sys.exit(0 if ok else 1)


main()
