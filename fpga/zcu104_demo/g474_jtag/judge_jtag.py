#!/usr/bin/env python3
# G474 JTAG 보드 기록(jtag.jsonl)을 시뮬 예측과 대조하고 IDCODE 두 개와 BYPASS 길이를 RM0440 값으로 따로 검사해 판정하는 도구
"""usage: python3 judge_jtag.py <jtag.jsonl> [<jtag_prediction_20261123.json>]

For every TCK speed (HALF) of the prediction the board record must hold:
  prediction  the TDO bytes of the IDCODE and BYPASS scans equal the simulation's; the IR
              scan's TDO equals it in the bits RM0440/IEEE 1149.1 fix (mask 0x033: the two
              least significant bits of each TAP's IR capture, 01); err = 0;
  datasheet   TDO bits 0..31 = 0x4BA00477 (Cortex-M4 TAP, next to JTDO, RM0440 47.6.3),
              bits 32..63 = 0x16469041 (boundary scan TAP, 47.6.2), bits 64..71 = the first
              TDI byte 0x5A (DR path 64 bits); with BYPASS in both TAPs the DR path is
              2 bits (47.5: one bit per TAP in BYPASS) and both bits captured 0.
The first line must carry a drand round. Prints one line per check and 'JTAG_JUDGE AGREES'
or 'JTAG_JUDGE DIFFERS'; exit 0, 1, or 2 for wrong arguments.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import jtag_seq  # noqa: E402

M4_ID, BSC_ID, IR_MASK = 0x4BA00477, 0x16469041, 0x033


def datasheet(r):
    """Checks against RM0440 values alone: [(ok, text)]."""
    idv, byv = jtag_seq.value(r["idcode"]), jtag_seq.value(r["bypass"])
    tdi = jtag_seq.value(jtag_seq.BYPASS_TDI)
    length = next((d for d in range(32) if byv == (tdi << d) & 0xFFFFFFFF), None)
    irv = jtag_seq.value(r["ir"])
    return [
        (idv & 0xFFFFFFFF == M4_ID, "IDCODE bits 0..31 0x%08X, Cortex-M4 TAP 0x%08X" % (idv & 0xFFFFFFFF, M4_ID)),
        (idv >> 32 & 0xFFFFFFFF == BSC_ID, "IDCODE bits 32..63 0x%08X, boundary scan TAP 0x%08X" % (idv >> 32 & 0xFFFFFFFF, BSC_ID)),
        (idv >> 64 == jtag_seq.IDCODE_TDI[0], "bits 64..71 0x%02X, first TDI byte 0x%02X" % (idv >> 64, jtag_seq.IDCODE_TDI[0])),
        (length == 2 and byv & 3 == 0, "BYPASS DR length %s (want 2), captured bits %d%d" % (length, byv & 1, byv >> 1 & 1)),
        (irv & 3 == 1 and irv >> 4 & 3 == 1, "IR capture 0x%03X: two LSBs 01 for both TAPs" % irv),
    ]


def main(argv):
    if not 1 <= len(argv) <= 2:
        print(__doc__)
        return 2
    lines = [json.loads(l) for l in open(argv[0]) if l.strip()]
    pred = json.load(open(argv[1] if len(argv) > 1 else os.path.join(HERE, "jtag_prediction_20261123.json")))
    want = pred["runs"]
    ok = True
    head, rows = lines[0], [l for l in lines[1:] if "half" in l]
    rounds = [v.get("round") for v in head.get("drand", {}).values() if isinstance(v, dict)]
    good = any(rounds)
    print(("ok    " if good else "WRONG ") + "drand at start: rounds %s" % rounds)
    ok &= good
    if [r["half"] for r in rows] != [w["half"] for w in want]:
        print("WRONG HALF of the runs %s, predicted %s" % ([r["half"] for r in rows], [w["half"] for w in want]))
        ok = False
    for r, w in zip(rows, want):
        checks = [(r["idcode"] == w["idcode"], "IDCODE scan TDO %s, predicted %s" % (r["idcode"], w["idcode"])),
                  (jtag_seq.value(r["ir"]) & IR_MASK == jtag_seq.value(w["ir"]) & IR_MASK,
                   "IR scan TDO 0x%03X, predicted 0x%03X (mask 0x%03X)" % (jtag_seq.value(r["ir"]), jtag_seq.value(w["ir"]), IR_MASK)),
                  (r["bypass"] == w["bypass"], "BYPASS scan TDO %s, predicted %s" % (r["bypass"], w["bypass"])),
                  (r["err"] == 0 == w["err"], "firmware ERR %d" % r["err"])]
        for good, text in checks:
            ok &= good
            print(("ok    " if good else "WRONG ") + "HALF %d prediction: %s" % (r["half"], text))
        for good, text in datasheet(r):
            ok &= good
            print(("ok    " if good else "WRONG ") + "HALF %d RM0440: %s" % (r["half"], text))
    print("JTAG_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
