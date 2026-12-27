#!/usr/bin/env python3
# 찾기 시험의 계획표 두 개(plan_find_dev.tsv, plan_find.tsv)를 만드는 스크립트
"""usage: python3 -B make_plans_find.py"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
HEAD = """# name\tkey in images_find.json\twire of SWCLK\tclocks in kHz as asked for\tsweeps for each clock (moment) or searches\t1: the clock stays the first one\t-\tseed\tlimit in s
"""
CLOCKS = "300,600,1000"


def write(name, sweeps, finds, control, seed):
    rows = [("moment1", "silent", sweeps, 0, 120)]
    rows += [("find%d" % (k + 1) if len(finds) > 1 else "find", "find", n, 0, 600) for k, n in enumerate(finds)]
    rows += [("ctl_no_search", "no_search", control, 0, 300), ("ctl_polarity", "polarity", control, 0, 300), ("ctl_frozen", "find", control, 1, 300),
             ("moment2", "silent", sweeps, 0, 120)]
    with open(os.path.join(HERE, name), "w") as f:
        f.write(HEAD)
        for k, (row, key, n, frozen, limit) in enumerate(rows):
            f.write("\t".join((row, key, "S2", CLOCKS, str(n), str(frozen), "0", "%x" % (seed + k), str(limit))) + "\n")


write("plan_find_dev.tsv", 3, [12], 6, 0x12271)
write("plan_find.tsv", 10, [100, 100, 100], 20, 0x122701)
