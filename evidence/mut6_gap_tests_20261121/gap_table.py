#!/usr/bin/env python3
# MUT6 생존 변이에 새 시험을 돌린 결과(run_mut.py 의 summary.tsv)를 모듈별로 합치고, 살아남은 변이에 판독 근거를 붙여 mutants.tsv 로 쓰는 스크립트
"""Usage: gap_table.py <evidence/mutation_mut6_c74b3267> <out folder of each module> ... > mutants.tsv"""
import csv
import json
import os
import sys

E = sys.argv[1]
cls = json.load(open(os.path.join(E, "classes.json"), encoding="utf8"))
# Survivors of the new tests, read one by one (docs/mutation.md, Tests for the gaps)
READ = {
    ("pe_shm", 274): "reset value of a queue address: read only with the queue count above its slot, and every push writes the slot first",
    ("pe_shm", 255): "hart merge into slot 3: slot 3 holds a word only with four words queued, the queue is then urgent and the hart is never granted",
    ("pe_shm", 279): "reset value of the read-ahead word: used only while its valid bit is set, which a read sets with the word",
    ("pe_eth_rx", 188): "count reset when a skipped frame ends: the next middle edge comes after at least END_GAP half clocks, a gap that sets the count to 1",
    ("pe_eth_rx", 117): "saturation of the time since the last middle edge at 30 instead of 31: both above every compare (18 at most)",
    ("pe_eth_rx", 138): "saturation of the alternation count at 30 instead of 31: both at least ALT_MIN",
    ("pe_eth_rx", 161): "address match also updated at the 7th byte: the match is read only at the 6th",
    ("pe_rmii", 290): "count reset when a skipped frame ends: a new frame starts at least 96 bit times later, idle dibits that set the count to 0",
    ("pe_rmii", 237): "10 Mbit/s sample one clock earlier or later in the dibit: the PHY holds each dibit for ten clocks (RMII 5.3.2)",
    ("pe_rmii", 246): "saturation of the preamble count at 126, or bit 7 of the shared register set: both above 8 and 80, and the count is bits 6:0",
    ("pe_rmii", 200): "the transmitter's dibit clock update: the free-running update of the same register is the same function",
    ("pe_mbist", 162): "address reset at the start of a run: every run ends with the address at 0, and reset sets it to 0",
    ("pe_mbist", 146): "compare stage also outside a run: the collars' syndrome is 0 in every clock in which they do not compare",
}
RESET_LINES = {"pe_rmii": {144, 145, 147, 148, 154, 156, 158}}
w = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
w.writerow(["module", "id", "mut6_class", "verdict", "failed_tests", "seconds", "line", "change", "reading"])
for d in sys.argv[2:]:
    for r in csv.DictReader(open(os.path.join(d, "summary.tsv")), delimiter="\t"):
        mod = r["id"].split("_", 1)[1].rsplit("_", 1)[0]
        line = int(r["line"])
        why = ""
        if r["verdict"] != "killed":
            why = READ.get((mod, line)) or ("reset value written again before it is read (transmit start, arm or SFD)"
                                            if line in RESET_LINES.get(mod, ()) else "NOT READ")
        w.writerow([mod, r["id"], cls.get(r["id"], {}).get("class", "undecided"), r["verdict"],
                    r["failed_tests"], r["seconds"], line, r["change"], why])
