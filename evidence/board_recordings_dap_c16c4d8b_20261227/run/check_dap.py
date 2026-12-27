#!/usr/bin/env python3
# 제출 회로(비트 c16c4d8b)의 ILA csv 에서 SWD 읽기 하나(요청 8비트, ACK, 데이터 32비트, 패리티)와 JTAG IDCODE 읽기 하나를 풀어 한 줄로 내는 확인 도구
"""Read one SWD read or one JTAG IDCODE read from a Vivado ILA csv of bit c16c4d8b.

    check_dap.py swd  <csv> [--expect 1BA01477]
    check_dap.py jtag <csv> [--expect 4BA00477]

Lines (zcu104_demo_top.v, the preset of the bench): S0 = pad_in[2], S1 = pad_in[3] (one IOB flip-flop more,
so one sample late; moved back here), S2 = pad_in[7], S3 = pad_in[4]. One sample = 20 ns.
    SWD:  SWCLK = S0 (G474 PA7), SWDIO = S1 (PA6, both ways)
    JTAG: TCK = S0 (PA7), TDO = S1 (PA6, from the chip), TDI = S2 (PA5), TMS = S3 (PA4)

Every bit is the level of its line in the sample just before a rising clock edge: the debugger (CMSIS-DAP
SW_DP.c / JTAG_DP.c) sets its bits while the clock is low and samples just before the rise; the chip changes
SWDIO 200 ns after a rise and TDO at a fall.

SWD: the read that is reported is the first one that follows a line reset (50 or more clocks with SWDIO
high) after at most 32 idle clocks; if the window holds no such read, the first complete read anywhere
("no line reset before it"). Request: start 1, APnDP, RnW, A[2:3], parity, stop 0, park 1. Then one
turnaround clock, ACK[0:2] (OK = 1 0 0), and for an OK read RDATA[0:31] LSB first and its parity.
JTAG: the TAP state is followed from the TMS bits; it is known after five clocks with TMS high
(Test-Logic-Reset, which selects IDCODE). The first Shift-DR with IDCODE selected and 32 bits or more
gives the IDCODE (TDO, LSB first). IR scans are followed: a 4-bit IR other than 0001 deselects IDCODE.

One line: ILA_DAP <item> PASS|FAIL <csv> <what was on the wires> [: why]. Exit 0 on PASS, 1 on FAIL,
2 when the csv cannot be read. The column pad_oe, when it is there, shows where the chip drove pad 3
(S1); this is reported, not judged.
"""
import argparse
import csv
import os
import statistics
import sys


def load(path):
    rows = list(csv.reader(open(path)))
    if len(rows) < 1000 or not rows[0]:
        raise ValueError("%d rows" % len(rows))
    h = rows[0]
    ip = [k for k, n in enumerate(h) if n.startswith("pad_in")]
    io = [k for k, n in enumerate(h) if n.startswith("pad_oe")]
    if not ip:
        raise ValueError("no pad_in column")
    v, oe = [], []
    for r in rows[2:]:
        if len(r) <= ip[0]:
            continue
        v.append(int(r[ip[0]], 16))
        oe.append(int(r[io[0]], 16) >> 3 & 1 if io else None)
    s1 = [x >> 3 & 1 for x in v[1:]] + [v[-1] >> 3 & 1]
    return {"s0": [x >> 2 & 1 for x in v], "s1": s1, "s2": [x >> 7 & 1 for x in v],
            "s3": [x >> 4 & 1 for x in v], "oe": oe if io else None, "n": len(v)}


def rises(clk):
    return [i for i in range(1, len(clk)) if clk[i - 1] == 0 and clk[i] == 1]


def period_text(rs):
    if len(rs) < 3:
        return "clock -"
    p = statistics.median([b - a for a, b in zip(rs, rs[1:]) if b - a < 5000] or [0])
    return "clock period median %d ns (%.0f kHz)" % (p * 20, 50000.0 / p if p else 0)


def word(bits):
    return sum(b << k for k, b in enumerate(bits))


def swd_read_at(b, p):
    """The transfer whose start bit is b[p], or None if b[p:] is not a request."""
    if p + 8 > len(b) or b[p] != 1 or b[p + 6] != 0 or b[p + 7] != 1:
        return None
    if (b[p + 1] + b[p + 2] + b[p + 3] + b[p + 4]) & 1 != b[p + 5]:
        return None
    t = {"p": p, "req": word(b[p:p + 8]), "ap": b[p + 1], "rnw": b[p + 2], "a": (b[p + 3] | b[p + 4] << 1) << 2}
    if p + 12 > len(b):
        t["cut"] = "the window ends in the ACK"
        return t
    t["ack"] = word(b[p + 9:p + 12])
    if t["rnw"] and t["ack"] == 1:
        if p + 45 > len(b):
            t["cut"] = "the window ends in the data"
            return t
        t["data"] = word(b[p + 12:p + 44])
        t["par"] = b[p + 44]
        t["par_ok"] = bin(t["data"]).count("1") & 1 == t["par"]
    return t


def check_swd(d, a):
    rs = rises(d["s0"])
    b = [d["s1"][i - 1] for i in rs]
    why, what = [], []
    # line resets: runs of 50 or more ones; a read counts when its start bit follows within 32 idle zeros
    found, k = None, 0
    while k < len(b):
        if b[k] == 1:
            j = k
            while j < len(b) and b[j] == 1:
                j += 1
            if j - k >= 50:
                q = j
                while q < len(b) and q - j < 32 and b[q] == 0:
                    q += 1
                t = swd_read_at(b, q)
                if t and t["rnw"]:
                    found = (t, j - k, rs[k])
                    break
            k = j
        else:
            k += 1
    if found is None:
        for q in range(len(b)):
            t = swd_read_at(b, q)
            if t and t["rnw"] and "cut" not in t:
                found = (t, 0, None)
                break
    if found is None:
        return "%d rising SWCLK edges, %s; no SWD read in the window" % (len(rs), period_text(rs)), ["no read"]
    t, nreset, at = found
    what.append(("line reset of %d clocks at sample %d" % (nreset, at)) if nreset else "no line reset before it")
    what.append("request %02X (%s %s 0x%X) at sample %d" % (t["req"], "AP" if t["ap"] else "DP", "read", t["a"], rs[t["p"]]))
    if "cut" in t:
        why.append(t["cut"])
    else:
        ack = {1: "OK", 2: "WAIT", 4: "FAULT", 7: "no answer"}.get(t["ack"], "%d%d%d" % (t["ack"] & 1, t["ack"] >> 1 & 1, t["ack"] >> 2))
        what.append("ACK %s" % ack)
        if t["ack"] != 1:
            why.append("ACK is not OK")
        else:
            what.append("data %08X parity %d %s" % (t["data"], t["par"], "ok" if t["par_ok"] else "WRONG"))
            if not t["par_ok"]:
                why.append("data parity wrong")
            if a.expect and t["data"] != int(a.expect, 16):
                why.append("data is not %s" % a.expect.upper())
            if d["oe"] is not None:
                lo, hi = rs[t["p"] + 9] - 1, rs[t["p"] + 44]
                req = d["oe"][rs[t["p"]]:rs[t["p"] + 8]]
                what.append("chip drives pad 3 in %d of %d samples of ACK and data, %d of %d of the request"
                            % (sum(d["oe"][lo:hi]), hi - lo, sum(req), len(req)))
    what.append(period_text(rs))
    return "; ".join(what), why


NEXT = {  # TAP state: (TMS 0, TMS 1)
    "TLR": ("RTI", "TLR"), "RTI": ("RTI", "SDR"), "SDR": ("CDR", "SIR"), "CDR": ("ShDR", "E1DR"),
    "ShDR": ("ShDR", "E1DR"), "E1DR": ("PDR", "UDR"), "PDR": ("PDR", "E2DR"), "E2DR": ("ShDR", "UDR"),
    "UDR": ("RTI", "SDR"), "SIR": ("CIR", "TLR"), "CIR": ("ShIR", "E1IR"), "ShIR": ("ShIR", "E1IR"),
    "E1IR": ("PIR", "UIR"), "PIR": ("PIR", "E2IR"), "E2IR": ("ShIR", "UIR"), "UIR": ("RTI", "SDR")}


def check_jtag(d, a):
    rs = rises(d["s0"])
    tms = [d["s3"][i - 1] for i in rs]
    tdi = [d["s2"][i - 1] for i in rs]
    tdo = [d["s1"][i - 1] for i in rs]
    st, ones, idsel, dr, ir, reset_at, result = None, 0, False, None, [], None, None
    for k in range(len(rs)):
        if st == "ShDR":
            dr.append(tdo[k])
        if st == "ShIR":
            ir.append(tdi[k])
        ones = ones + 1 if tms[k] else 0
        if st is not None:
            st = NEXT[st][tms[k]]
        if ones >= 5 and st != "TLR":
            st, reset_at = "TLR", rs[k]
        if st == "TLR":
            idsel = True
        if st == "CDR":
            dr = []
        if st == "CIR":
            ir = []
        if st == "UIR":
            idsel = len(ir) == 4 and word(ir) == 1
        if st in ("E1DR",) and dr is not None and idsel and len(dr) >= 32 and result is None:
            result = (word(dr[:32]), len(dr), rs[k])
    why, what = [], []
    if reset_at is None:
        return "%d rising TCK edges, %s; TMS never high for 5 clocks: TAP state unknown" % (len(rs), period_text(rs)), ["no TAP reset"]
    what.append("TAP reset (TMS high 5 clocks) at sample %d" % reset_at)
    if result is None:
        why.append("no IDCODE scan of 32 bits after it")
    else:
        idc, n, at = result
        what.append("IDCODE %08X (%d bits shifted, Exit1-DR at sample %d): version %X, part %04X, maker %03X, bit 0 = %d"
                    % (idc, n, at, idc >> 28, idc >> 12 & 0xFFFF, idc >> 1 & 0x7FF, idc & 1))
        if idc & 1 != 1:
            why.append("bit 0 of the IDCODE is not 1")
        if a.expect and idc != int(a.expect, 16):
            why.append("IDCODE is not %s" % a.expect.upper())
    what.append(period_text(rs))
    return "; ".join(what), why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("item", choices=["swd", "jtag"])
    ap.add_argument("csv")
    ap.add_argument("--expect")
    a = ap.parse_args()
    name = os.path.basename(a.csv)
    try:
        d = load(a.csv)
    except (OSError, ValueError, IndexError) as e:
        print("ILA_DAP %s FAIL %s the csv cannot be read: %s" % (a.item, name, e))
        return 2
    what, why = (check_swd if a.item == "swd" else check_jtag)(d, a)
    print("ILA_DAP %s %s %s %s%s" % (a.item, "FAIL" if why else "PASS", name, what, (": " + "; ".join(why)) if why else ""))
    return 1 if why else 0


if __name__ == "__main__":
    sys.exit(main())
