#!/usr/bin/env python3
# (v2: SWD-to-JTAG 전환열을 쓴 JTAG 기록에 출처 표지를 붙임) F446 보드 기록(f446.jsonl)을 문서 기대값(f446_expect.json)과 IEEE 1149.1, ADIv5 구조 규칙으로 판정하는 도구(nTRST 1 의 JTAG/SWD, nTRST 0 대조군)
"""usage: python3 judge_f446.py <f446.jsonl> [<f446_expect.json>]

Record lines (written by drive_f446.py): {"ntrst": "1"|"0"|"z", "run": <RUN json of f446_board.py>}.
JTAG with nTRST 1: TDO bits 0..31 = idcode_tdo_side, 32..63 = idcode_tdi_side, 64..71 = the first
  TDI byte 0x5A (DR path 64 bits); IR capture two LSBs 01 at bit 0 and at bit ir_bits_tdo_side;
  BYPASS DR length 2 with both bits captured 0; firmware ERR 0.
JTAG with nTRST 0 or z (control): the TAPs are held in Test-Logic-Reset, TDO is released and
  R5 pulls S1 up: every TDO byte of the IDCODE scan is 0xFF.
SWD (nTRST 1): JTAG-to-SWD done; DPIDR ACK OK, no parity error, = dpidr (twice);
  CTRL/STAT ACK OK with bits 31 and 29 set; AP IDR (bank 0xF, 0xFC) ACK OK, = ap_idr.
A BSC IDCODE that differs from the printed value also gets a DOC_MISMATCH line (fields against the
DEV_ID of the same manual); it still counts as a difference. A check whose expected value is null in the expect file prints EXPECT_MISSING and is not passed.
Prints 'F446_JUDGE AGREES', 'F446_JUDGE DIFFERS' or 'F446_JUDGE INCOMPLETE'; exit 0, 1, 3 (2 = arguments).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import jtag_seq  # noqa: E402


def main(argv):
    if not 1 <= len(argv) <= 2:
        print(__doc__)
        return 2
    exp = json.load(open(argv[1] if len(argv) > 1 else os.path.join(HERE, "f446_expect.json")))
    rows = [json.loads(l) for l in open(argv[0]) if l.strip()]
    rows = [r for r in rows if "run" in r]
    state = {"ok": True, "missing": 0, "n": 0, "doc": 0}

    def check(good, text):
        state["n"] += 1
        state["ok"] &= bool(good)
        print(("ok    " if good else "WRONG ") + text)

    def want(sect, key, text_fn, got):
        v = exp[sect][key]
        if v is None:
            state["missing"] += 1
            print("EXPECT_MISSING " + text_fn("?"))
            return
        check(got == v, text_fn("0x%08X" % v))

    if not rows:
        print("WRONG no RUN lines")
        return 1
    ej = exp["jtag"]
    for r in rows:
        run, nt = r["run"], r["ntrst"]
        tag = "%s HALF %d nTRST %s:" % (run["mode"], run["half"], nt)
        if run["mode"] == "jtag":
            idv, byv, irv = jtag_seq.value(run["idcode"]), jtag_seq.value(run["bypass"]), jtag_seq.value(run["ir"])
            if nt != "1":
                check(all(b == 0xFF for b in run["idcode"]), "%s control: IDCODE scan TDO %s, want all 0xFF (TAPs in reset, R5 pull-up)" % (tag, run["idcode"]))
                continue
            if run.get("s2j_code"):
                print("note  %s SWD-to-JTAG sequence 0x%04X sent before this run: 0x%04X has no document source on this PC "
                      "(RM0390 33.3.1 p.1279 gives only JTAG-to-SWD; Arm IHI 0031G not here); it is checked on the board only, "
                      "by the IDCODE checks of this run (director 11-26)" % (tag, run["s2j_code"], run["s2j_code"]))
            got0, got1 = idv & 0xFFFFFFFF, idv >> 32 & 0xFFFFFFFF
            want("jtag", "idcode_tdo_side", lambda e: "%s TDO bits 0..31 0x%08X, want %s (TAP next to TDO)" % (tag, got0, e), got0)
            want("jtag", "idcode_tdi_side", lambda e: "%s TDO bits 32..63 0x%08X, want %s (TAP next to TDI)" % (tag, got1, e), got1)
            dm = exp.get("doc_mismatch", {}).get("idcode_tdi_side")
            if dm and ej["idcode_tdi_side"] is not None and got1 != ej["idcode_tdi_side"]:
                state["doc"] += 1
                ex = ej["idcode_tdi_side"]
                print("DOC_MISMATCH %s BSC IDCODE fields: measured version %d part 0x%04X manufacturer 0x%03X, document value version %d part 0x%04X "
                      "manufacturer 0x%03X; DEV_ID of the same manual 0x%03X: measured part low 12 bits 0x%03X %s, document part low 12 bits 0x%03X %s"
                      % (tag, got1 >> 28, got1 >> 12 & 0xFFFF, got1 >> 1 & 0x7FF, ex >> 28, ex >> 12 & 0xFFFF, ex >> 1 & 0x7FF, dm["dev_id"],
                         got1 >> 12 & 0xFFF, "matches" if got1 >> 12 & 0xFFF == dm["dev_id"] else "differs",
                         ex >> 12 & 0xFFF, "matches" if ex >> 12 & 0xFFF == dm["dev_id"] else "differs"))
            check(got0 & 1 and got1 & 1, "%s IDCODE bit 0 = 1 in both (IEEE 1149.1)" % tag)
            check(idv >> 64 == jtag_seq.IDCODE_TDI[0], "%s bits 64..71 0x%02X = first TDI byte 0x5A (DR path 64 bits)" % (tag, idv >> 64))
            tdi = jtag_seq.value(jtag_seq.BYPASS_TDI)
            length = next((d for d in range(32) if byv == (tdi << d) & 0xFFFFFFFF), None)
            check(length == 2 and byv & 3 == 0, "%s BYPASS DR length %s (want 2), captured bits %d%d" % (tag, length, byv & 1, byv >> 1 & 1))
            a = ej["ir_bits_tdo_side"]
            if a is None or ej["ir_bits_tdi_side"] is None:
                state["missing"] += 1
                print("EXPECT_MISSING %s IR lengths (the scan shifts %d bits)" % (tag, jtag_seq.IR_BITS))
            else:
                check(a + ej["ir_bits_tdi_side"] == jtag_seq.IR_BITS, "%s IR lengths %d + %d = scan length %d" % (tag, a, ej["ir_bits_tdi_side"], jtag_seq.IR_BITS))
                check(irv & 3 == 1 and irv >> a & 3 == 1, "%s IR capture 0x%03X: 01 at bit 0 and bit %d" % (tag, irv, a))
            check(run["err"] == 0, "%s firmware ERR %d" % (tag, run["err"]))
        else:
            if nt != "1":
                print("info  %s SWD with nTRST %s (not judged)" % (tag, nt))
                continue
            check(run["jtag_to_swd"] == [0], "%s JTAG-to-SWD reply %s" % (tag, run["jtag_to_swd"]))
            for k in ("dpidr", "dpidr_again"):
                d = run[k]
                check(d["ack"] == 1 and d["perr"] is False, "%s %s ACK %s parity error %s" % (tag, k, d["ack"], d["perr"]))
                want("swd", "dpidr", lambda e, d=d, k=k: "%s %s %s, want %s" % (tag, k, d["value"] if d["value"] is None else "0x%08X" % d["value"], e), d["value"])
            for k in ("abort", "select_0", "ctrlstat_wr", "select_apbank_f", "select_back"):
                check(run[k]["ack"] == 1, "%s write %s ACK %s" % (tag, k, run[k]["ack"]))
            cs = run["ctrlstat"]
            m = exp["structure"]["ctrlstat_ack_mask"]
            check(cs["ack"] == 1 and cs["value"] is not None and cs["value"] & m == m,
                  "%s CTRL/STAT %s ACK %s: bits 31 and 29 (power-up ACKs) set" % (tag, cs["value"] if cs["value"] is None else "0x%08X" % cs["value"], cs["ack"]))
            ai = run["ap_idr"]
            check(ai["ack"] == 1 and run["ap_idr_posted"]["ack"] == 1, "%s AP IDR read ACKs %s, %s" % (tag, run["ap_idr_posted"]["ack"], ai["ack"]))
            want("swd", "ap_idr", lambda e: "%s AP IDR %s, want %s" % (tag, ai["value"] if ai["value"] is None else "0x%08X" % ai["value"], e), ai["value"])
    res = "DIFFERS" if not state["ok"] else "INCOMPLETE" if state["missing"] else "AGREES"
    print("F446_JUDGE %s (%d checks, %d expectations missing, %d of the differences classified DOC_MISMATCH)" % (res, state["n"], state["missing"], state["doc"]))
    return {"AGREES": 0, "DIFFERS": 1, "INCOMPLETE": 3}[res]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
