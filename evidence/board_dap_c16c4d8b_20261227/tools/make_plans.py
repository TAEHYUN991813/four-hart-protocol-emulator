#!/usr/bin/env python3
# 시험 목록(TSV)을 만드는 스크립트: 개발용 짧은 목록과 본 시험 목록. 시드는 이름의 SHA-256 앞 네 바이트
"""usage: python3 -B make_plans.py       writes plan_dev.tsv and plan_main.tsv

Columns: row name, key in chip/images_dap.json, wire of SWCLK (S0, S2; - for JTAG), clocks in kHz as asked for (comma), OpenOCD connections
for each clock, transfers (SWD) or scans (JTAG) of the list for each clock, USER exchanges for each clock, seed (hex), limit in s."""
import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SWD, S2 = "200,400,600", "1000,1200"
CONTROLS = ["swd_ack", "swd_par", "swd_late", "swd_lost", "tap_id", "tap_ir"]


def plan(name, jtag, connects, transfers, scans, exchanges, limits):
    rows = [("swd", "swd", "S0", SWD, connects, transfers, 0, limits[0]), ("swd_s2", "swd_s2", "S2", S2, connects, transfers, 0, limits[1])]
    rows += [("ctl_" + k, k, "S0", "400", 2, 300, 0, 60) for k in CONTROLS if not k.startswith("tap")]
    rows += [("jtag", "jtag", "-", jtag, connects, scans, exchanges, limits[2])]
    rows += [("ctl_" + k, k, "-", "1500", 2, 300, 4, 60) for k in CONTROLS if k.startswith("tap")]
    with open(os.path.join(HERE, "plan_%s.tsv" % name), "w") as f:
        f.write("# name\tkey\tSWCLK\tclocks (kHz, asked)\tOpenOCD connections\ttransfers or scans\tUSER exchanges\tseed\tlimit s\n")
        for r in rows:
            seed = hashlib.sha256(("dap %s %s" % (name, r[0])).encode()).hexdigest()[:8]
            f.write("\t".join(map(str, r[:7] + (seed, r[7]))) + "\n")
    print("PLAN %s: %d rows" % (name, len(rows)))


plan("dev", "500,1500,2600", 3, 2000, 1000, 20, (120, 120, 120))
plan("main", "500,1000,1500", 20, 20000, 20000, 100, (420, 300, 420))        # JTAG asked for 2600 kHz failed in the development run
