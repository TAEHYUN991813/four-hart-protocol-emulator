#!/usr/bin/env python3
# JTAG 줄의 원본 기록(dap.log)에서 TDO 비트를 하나씩 기대 값과 견주어, 앞 비트와 새 비트의 네 경우마다 맞고 틀린 수를 세는 도구
"""usage: python3 -B tdo_bits.py <plan.tsv> <folder of the row jtag, with dap.log or dap.log.gz>
For each clock of the row: how many bits of TDO ARM's code read right and wrong in the list, sorted by the bit before and the bit itself. A wire that
rises too slowly shows as wrong bits only where a 0 is followed by a 1. The first bit of each scan stands apart: TDO was not driven before it."""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), os.path.join(HERE, "../pc")]
sys.dont_write_bytecode = True
import dap_lists as L  # noqa: E402
import judge_dap as J  # noqa: E402

name, _, _, clocks, _, amount, _, seed, _ = next(l.rstrip("\n").split("\t") for l in open(sys.argv[1]) if l.startswith("jtag\t"))
logs, _ = J.parts(os.path.join(sys.argv[2], "dap.log"))
for khz in map(int, clocks.split(",")):
    part, count = "%s %d" % (name, khz), collections.Counter()
    log = next(x[3] for x in logs if x[:2] == ("list", khz))
    want = L.jtag(seed, part, int(amount), L.rng(seed, part, "gpi").randrange(16))[0]
    got = log[len(L.start(khz, True)):][:len(want)]
    if [q for q, _, _ in got] != [w[0] for w in want]:
        sys.exit("TDO_BITS_STOP the log does not hold the commands of the list")
    for (q, a, _), (_, w, mask) in zip(got, want):
        i, o, before = 2, 2, "-"                                               # DAP_JTAG_Sequence: count, then for each sequence its info byte and TDI
        for _ in range(q[1]):
            info, bits = q[i], q[i] & 63 or 64
            size = (bits + 7) // 8
            i += 1 + size
            if not info & 0x80:                                                 # TDO not captured
                before = "-"
                continue
            e, g, m = (int.from_bytes(x[o:o + size], "little") if x else -1 for x in (w, a, mask))
            o += size
            for k in range(bits):
                if not m >> k & 1:
                    before = "-"
                    continue
                count[before, e >> k & 1, (e ^ g) >> k & 1] += 1
                before = e >> k & 1
    print("asked for %d kHz, %d bits:" % (khz, sum(count.values())), "; ".join("%s to %d: %d right, %d wrong" % (b, e, count[b, e, 0], count[b, e, 1]) for b in ("-", 0, 1) for e in (0, 1)))
print("TDO_BITS_DONE")
