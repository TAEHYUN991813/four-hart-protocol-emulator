#!/usr/bin/env python3
# F446 JTAG-DP 기록(mode jtagdp)을 RM0390 33.7 의 IR/DR 배치와 ACK 부호, CTRL/STAT 전원 ACK 비트로 판정하고 AHB-AP IDR 값을 적는 도구
"""usage: python3 judge_jtagdp.py <f446.jsonl> [<f446_expect.json>]
Checks per jtagdp run (f446_board_v3.py):
  IR scans: each TAP's IR capture ends 01 (IEEE 1149.1 as in docs/jtag.md 67); the other capture bits are not
  fixed (1711: 0x011 on the first scan, 0x1D1 later).
  DPACC/APACC scans after the first one: ACK 010 (RM0390 Table 243 p.1284-1285: 010 = OK/FAULT, 001 = WAIT).
  CTRL/STAT: the DATA of the scan after the CTRL/STAT read (rdbuff_rd) has bits 31 and 29 (power-up ACKs).
  AP IDR: the DATA of the DPACC RDBUFF read after the APACC read (rdbuff_after_ap); compared with ap_idr of the
  expect file when that is not null, else printed (EXPECT_MISSING), and it must not be 0.
  firmware ERR 0.
Prints JTAGDP_JUDGE AGREES / DIFFERS / INCOMPLETE; exit 0, 1, 3."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
exp = json.load(open(sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "f446_expect.json")))
ok, miss, n = True, 0, 0
for l in open(sys.argv[1]):
    if not l.strip():
        continue
    r = json.loads(l).get("run", {})
    if r.get("mode") != "jtagdp":
        continue
    st = dict((k, v) for k, v in r["steps"])
    tag = "jtagdp HALF %d:" % r["half"]
    def chk(good, text):
        global ok, n
        n += 1; ok &= bool(good); print(("ok    " if good else "WRONG ") + tag + " " + text)
    for k, v in r["steps"]:
        if k.startswith("ir_"):
            chk(v & 3 == 1 and (v >> 4) & 3 == 1, "%s IR capture 0x%03X: two LSBs 01 for both TAPs (Cortex-M4 bits 0..3, BSC bits 4..8)" % (k, v))
    first = True
    for k, v in r["steps"]:
        if isinstance(v, dict) and k != "abort_clear":
            if first and k == "select_0":
                first = False
                print("info  %s %s ACK %d (first DPACC scan: its output belongs to no request of this run)" % (tag, k, v["ack"]))
                continue
            chk(v["ack"] == 0b010, "%s ACK %s (want 010)" % (k, format(v["ack"], "03b")))
    cs = st["rdbuff_rd"]["data"]
    chk(cs & 0xA0000000 == 0xA0000000, "CTRL/STAT 0x%08X: bits 31 and 29 (power-up ACKs) set" % cs)
    idr = st["rdbuff_after_ap"]["data"]
    want = exp["swd"].get("ap_idr")
    if want is None:
        miss += 1
        print("EXPECT_MISSING %s AHB-AP IDR read 0x%08X (no document value on this PC; see f446_expect.json swd.source.ap_idr)" % (tag, idr))
        chk(idr != 0, "AHB-AP IDR not 0")
    else:
        chk(idr == want, "AHB-AP IDR 0x%08X, want 0x%08X" % (idr, want))
    chk(r["err"] == 0, "firmware ERR %d" % r["err"])
    if r.get("s2j_code"):
        print("note  %s SWD-to-JTAG 0x%04X sent first: no document source on this PC, board check only" % (tag, r["s2j_code"]))
res = "DIFFERS" if not ok else "INCOMPLETE" if miss else "AGREES"
print("JTAGDP_JUDGE %s (%d checks, %d expectations missing)" % (res, n, miss))
sys.exit({"AGREES": 0, "DIFFERS": 1, "INCOMPLETE": 3}[res])
