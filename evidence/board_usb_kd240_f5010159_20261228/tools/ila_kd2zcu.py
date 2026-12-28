#!/usr/bin/env python3
# KD240 usbsel 비트의 ILA CSV(D+ = pin_in[0]/pad_oe[0], D- = pin_in[4]/pad_oe[4])를 12-25 판독기(dm_ila, se0_ila, ila_usbfs)가 읽는 ZCU104 배치(pad_in·pad_oe 의 5 번 비트 D+, 6 번 비트 D-)로 옮기는 변환기
"""usage: ila_kd2zcu.py <KD240 csv> <out csv>          | --selftest <ZCU104 csv>
Only the two USB bits move; uio_out is the chip's own and is copied. The other pad bits are left 0 in the output.
The selftest maps a ZCU104 capture to the KD240 layout and back, and wants the same file."""
import csv, sys
DP_KD, DM_KD, DP_Z, DM_Z = 0, 4, 5, 6


def find(h, start, width=8):
    c = [i for i, n in enumerate(h) if n.startswith(start) and n.endswith("[%d:0]" % (width - 1))]
    if len(c) != 1:
        raise SystemExit("ILA_KD2ZCU no single column %s*[%d:0] in %s" % (start, width - 1, h))
    return c[0]


def move(v, a, b, c, d):
    return ((v >> a & 1) << c) | ((v >> b & 1) << d)


def convert(rows_in, pin_name, oe_name, src, dst, out_names):
    h, radix, rows = rows_in[0], rows_in[1], [x for x in rows_in[2:] if len(x) == len(rows_in[0])]
    ip, io, iu = find(h, pin_name), find(h, oe_name), find(h, "uio_out")
    out = [["Sample in Buffer", "Sample in Window", "TRIGGER", out_names[0] + "[7:0]", out_names[1] + "[7:0]", "uio_out[7:0]"],
           ["Radix - UNSIGNED", "UNSIGNED", "UNSIGNED", "HEX", "HEX", "HEX"]]
    for x in rows:
        p, o = int(x[ip], 16), int(x[io], 16)
        out.append(x[:3] + ["%02x" % move(p, src[0], src[1], dst[0], dst[1]), "%02x" % move(o, src[0], src[1], dst[0], dst[1]), x[iu]])
    return out


if sys.argv[1] == "--selftest":
    z = list(csv.reader(open(sys.argv[2])))
    kd = convert(z, "pad_in", "pad_oe", (DP_Z, DM_Z), (DP_KD, DM_KD), ("pin_in", "pad_oe_1"))
    back = convert(kd, "pin_in", "pad_oe", (DP_KD, DM_KD), (DP_Z, DM_Z), ("pad_in", "pad_oe"))
    zz = convert(z, "pad_in", "pad_oe", (DP_Z, DM_Z), (DP_Z, DM_Z), ("pad_in", "pad_oe"))   # the ZCU104 file with only the two bits kept
    print("ILA_KD2ZCU_SELFTEST %s (%d rows)" % ("PASS" if back == zz else "FAIL", len(z) - 2)); sys.exit(0 if back == zz else 1)
rows = list(csv.reader(open(sys.argv[1])))
csv.writer(open(sys.argv[2], "w", newline="")).writerows(convert(rows, "pin_in", "pad_oe", (DP_KD, DM_KD), (DP_Z, DM_Z), ("pad_in", "pad_oe")))
print("ILA_KD2ZCU %d rows" % (len(rows) - 2))
