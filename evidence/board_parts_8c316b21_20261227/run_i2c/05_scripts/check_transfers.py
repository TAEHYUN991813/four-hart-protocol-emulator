#!/usr/bin/env python3
# 시뮬레이션의 선 기록기가 모은 I2C 전송을 하나씩 허용 목록(board/i2c1_rules.py)과 대조하는 검사기: 목록에 없는 전송, 쓰기, 스위치 채널 2, 전원 장치 주소가 하나라도 있으면 FAIL
"""usage: check_transfers.py <bus log> [bus log ...]
Besides the list, three facts are checked here in their own words, so that a mistake in the list cannot hide them:
no address byte of 0x43, 0x44, 0x13, 0x14 (write or read form), no switch value with bit 2, the switch ends at its start value."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board"))
sys.dont_write_bytecode = True
import i2c1_rules as R


def parse(path):
    """[(clock, start or repeated start, address, read, [(byte, acked)], end, partial)], {name: ns}, {name: count}, [violations of the models]"""
    seg, times, cnt, viol = [], {}, {}, []
    for line in open(path):
        w = line.split()
        if w[0] == "X":
            i = w.index("P") if "P" in w[3:] else len(w) - 1 if w[-1] == "R" else w.index("R", 3)
            b = [(int(x[:2], 16), x[2] == "A") for x in w[3:i]]
            seg.append((int(w[1]), w[2], b, w[i], "PARTIAL" in w))
        elif w[0] == "M": times[w[1]] = int(w[2])
        elif w[0] == "C": cnt[w[1]] = int(w[2])
        elif w[0] == "V": viol.append(line.strip())
    return seg, times, cnt, viol


def transfers(seg):
    """Segments joined into transfers [address, written bytes, bytes read, status]: S A+W data (Sr A+R data) P."""
    out, cur, bad = [], None, []
    for clk, kind, b, end, partial in seg:
        if partial or not b: bad.append("cut transfer at clock %d" % clk)
        if not b: continue
        a7, rd = b[0][0] >> 1, b[0][0] & 1
        if kind == "S": cur = [a7, [], 0, b[0][1]]
        elif cur is None or cur[0] != a7 or cur[2]: bad.append("repeated start to another address at clock %d" % clk)
        if cur is None: cur = [a7, [], 0, b[0][1]]
        if rd: cur[2] += len(b) - 1
        else: cur[1] += [x for x, _ in b[1:]]
        if end == "P": out.append(cur); cur = None
    if cur is not None: bad.append("transfer without a STOP")
    return out, bad


def check(path):
    seg, times, cnt, viol = parse(path)
    tr, bad = transfers(seg)
    bad += viol
    if tr and (tr[0][0] != R.SWITCH or tr[0][1] or tr[0][2] != 1): bad.append("the first transfer is not a read of the switch")
    # the value read at the start is not in the transfer list (only its length), so it is taken from the segment
    vals = [b[1][0] for _, _, b, _, _ in seg if b and b[0][0] == (R.SWITCH << 1 | 1) and len(b) == 2]
    sw0 = vals[0] if vals else None
    for a7, wr, nrd, acked in tr:
        if not acked and not wr and not nrd and a7 in (R.SWITCH, R.TCA, R.INA, R.ABSENT) + R.EEPROM: continue      # nobody answered the address: nothing followed it
        why = R.check(a7, wr, nrd, sw0)
        if why: bad.append("0x%02x wr %s rd %d: %s" % (a7, wr, nrd, why))
    for _, _, b, _, _ in seg:
        if b and b[0][0] >> 1 in (0x43, 0x44, 0x13, 0x14): bad.append("address byte 0x%02x on the bus" % b[0][0])
        if b and b[0][0] == 0xE8 and any(x & 4 for x, _ in b[1:]): bad.append("a switch value with bit 2")
    if cnt.get("fpga_drives_1"): bad.append("the FPGA drove a 1 for %d clocks" % cnt["fpga_drives_1"])
    if cnt.get("pmod_driven_clocks"): bad.append("a PMOD pin was driven for %d clocks" % cnt["pmod_driven_clocks"])
    if cnt.get("wire_mismatch"): bad.append("wire model mismatch %d" % cnt["wire_mismatch"])
    if cnt.get("linux_while_bus_busy"): bad.append("Linux used the bus inside a chip transfer")
    put = [b[1][0] for _, _, b, _, _ in seg if b and b[0][0] == R.SWITCH << 1 and len(b) == 2]
    if put and put[-1] != sw0: bad.append("the switch was left at 0x%02x, start value 0x%02x" % (put[-1], sw0 if sw0 is not None else -1))
    kinds = {}
    for a7, wr, nrd, _ in tr: k = "%02x %s" % (a7, ("w" + ("%02x" % wr[0] if a7 == R.SWITCH else "")) if wr and not nrd else "r" if nrd else "probe"); kinds[k] = kinds.get(k, 0) + 1
    return {"ok": not bad, "bad": bad, "transfers": tr, "times": times, "count": cnt, "kinds": kinds,
            "text": "%d transfers, %d off the list" % (len(tr), len(bad)) + (" (%s)" % "; ".join(bad[:3]) if bad else "")}


if __name__ == "__main__":
    ok = True
    for p in sys.argv[1:]:
        c = check(p); ok &= c["ok"]
        print("CHECK_TRANSFERS %s %s: %s; %s" % ("PASS" if c["ok"] else "FAIL", os.path.basename(p), c["text"], " ".join("%s x%d" % k for k in sorted(c["kinds"].items()))))
    sys.exit(0 if ok else 1)
