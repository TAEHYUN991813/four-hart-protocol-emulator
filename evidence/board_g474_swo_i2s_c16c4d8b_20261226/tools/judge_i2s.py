#!/usr/bin/env python3
# G474 SAI1 I2S controller -> 칩 I2S target 수신기 시험의 판정기: 시험 목록의 줄마다 G474 의 W_SERVE 줄(run_main/<이름>.txt)과 보드 기록(03_logs/board_<이름>.txt)을 규칙과 비교해 PASS/FAIL/MISSING 을 냄(judge_units.py 의 judge() 와 같은 꼴)
"""usage: python3 -B judge_i2s.py <plan.tsv> <evidence folder>
One line a row: ROW <name> PASS|FAIL|MISSING <what was counted>. Last line: I2S_JUDGE PASS|FAIL|INCOMPLETE rows=.. controls=..
Rules, by the row's name (the numbers are below and are fixed before a registered run):
  i2s_f<n>          the G474 sent format n (g474_i2s_unit.c FMT) with FS low for the left word for the whole time: no underrun, no
                    wrong clock setting, the blocks stopped, and as many frames as fs x ms (within G474_FRAMES); the board read the
                    chip's ring at least USED_MIN times without a collision and checked at least FRAMES_MIN frames: every one right
                    (R = word_r(seed, L)), every left word one more than the frame before, and the newest left word moved by
                    SPAN_MIN to 1 times the frames the G474 sent; the chip wrote back RXW 16, RXA 0xA0, RXE 0x00 (0x100); no hart
                    late and no dropped host write. The steal flag is allowed: the board's reads of the data memory take the
                    port from the receiver's ld/st for one tick at times (docs/architecture.md, "Data memory": a hart refused at
                    its edge waits one tick and the sticky steal flag records it)
  ctl_i2s_bug_f0    the chip copy whose left word keeps 7 bits of its low byte: the G474 sent cleanly as above, and at least
                    BAD_MIN of the frames the board checked are wrong
  ctl_i2s_fspol_f0  the G474 sends the left word with FS high (FSPOL = 1): sent cleanly, and at least BAD_MIN of the frames wrong
  ctl_i2s_speed_f4  4 MHz, faster than the receiver (docs/i2s.md, Limits: 400 ns or longer): sent cleanly, and the board did not
                    see a right run (a wrong frame or left word, fewer than FRAMES_MIN frames, or the newest left word moved by
                    less than SPAN_MIN of the frames sent)"""
import os, re, sys

FS = {0: 15625, 1: 15625, 2: 31250, 3: 31250, 4: 62500}
G474_FRAMES = 0.005
USED_MIN, FRAMES_MIN = 100, 500
SPAN_MIN = 0.98
BAD_MIN = 0.9


def fields(s):
    return {k: int(v, 16) if v.startswith("0x") else int(v) for k, v in re.findall(r"(\w+)=(0x[0-9A-Fa-f]+|-?\d+)", s)}


def read(p):
    return open(p, encoding="utf8", errors="replace").read().splitlines() if os.path.exists(p) else []


def after(lines, tag):
    return [l[l.index(tag):] for l in lines if tag in l]


def judge(name, ba, pa, pc, board):
    if not pc or not after(pc, "DONE"):
        return None, "no complete record of the PC script"
    if not name.startswith(("i2s_f", "ctl_i2s_")):
        return None, "no rule for this row"
    w, cnt, d, late, sw = after(pc, "W_SERVE ms="), after(board, "I2S_BOARD_COUNTS "), after(board, "DATA 00:"), after(board, "LATE "), after(board, "STEAL ")
    if not (w and cnt and d and late and sw):
        return None, "no W_SERVE, I2S_BOARD_COUNTS, DATA, LATE or STEAL line"
    a = pa.split()
    fmt, seed, fspol = int(a[0]), int(a[1], 16), int(a[3])
    bseed = [int(x[5:], 16) for x in ba.split() if x.startswith("seed=")]
    g, b = fields(w[-1]), fields(cnt[-1])
    m = bytes.fromhex(d[-1].split(":")[1].strip())
    lt, st = late[-1].split()[1:3], fields(sw[-1].replace("STEAL ", "steal=").replace("WDROP ", "wdrop="))
    sent = g["frames"]
    clean = (g["fmt"] == fmt and g["fspol"] == fspol and g["udr"] == 0 and g["wck_a"] == 0 and g["wck_b"] == 0 and g["stop_to"] == 0
             and abs(sent - FS[fmt] * g["ms"] / 1000.0) <= G474_FRAMES * FS[fmt] * g["ms"] / 1000.0 and bseed == [seed])
    span = b["span"] / float(sent) if sent else 0.0
    text = "G474 fmt %d fspol %d: %d frames in %d ms, underruns %d, clock flags %d%d, stop %d | board: snapshots used %d (torn %d, slow %d, idle %d), frames %d, wrong %d, steps %d, newest moved %.4f of sent, first wrong %s | chip RXW/RXA/RXE %02x %02x %02x, late %s, steal %d, wdrop %d" % (
        g["fmt"], g["fspol"], sent, g["ms"], g["udr"], g["wck_a"], g["wck_b"], g["stop_to"], b["used"], b["torn"], b["slow"], b["idle"], b["frames"], b["bad"], b["seq"], span,
        cnt[-1].split("first_bad=")[1].split()[0], m[8], m[9], m[10], "".join(lt), st.get("steal", -1), st.get("wdrop", -1))
    chip_ok = (m[8], m[9], m[10]) == (16, 0xA0, 0x00) and lt == ["0", "0"] and st.get("wdrop") == 0
    right = b["used"] >= USED_MIN and b["frames"] >= FRAMES_MIN and b["bad"] == 0 and b["seq"] == 0 and b["badptr"] == 0 and b["span_skip"] == 0 and SPAN_MIN <= span <= 1.0
    if name.startswith("i2s_f"):
        return clean and chip_ok and right and int(name[5:]) == fmt and fspol == 0, text
    if name == "ctl_i2s_bug_f0" or name == "ctl_i2s_fspol_f0":
        return clean and fmt == 0 and fspol == (1 if "fspol" in name else 0) and b["frames"] >= FRAMES_MIN and b["bad"] >= BAD_MIN * b["frames"], text
    if name == "ctl_i2s_speed_f4":
        return clean and fmt == 4 and not right, text
    return None, "no rule for this row"


def main(plan, ev):
    rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and not l.startswith("#")]
    n = {"PASS": 0, "FAIL": 0, "MISSING": 0}
    ctl = 0
    for name, _, _, _, _, _, ba, _, pa in rows:
        ok, text = judge(name, "" if ba == "-" else ba, "" if pa == "-" else pa, read("%s/run_main/%s.txt" % (ev, name)), read("%s/03_logs/board_%s.txt" % (ev, name)))
        v = "MISSING" if ok is None else "PASS" if ok else "FAIL"
        n[v] += 1
        ctl += name.startswith("ctl_")
        print("ROW %s %s %s" % (name, v, text[:600]))
    v = "INCOMPLETE" if n["MISSING"] else "FAIL" if n["FAIL"] else "PASS"
    print("I2S_JUDGE %s rows=%d controls=%d pass=%d fail=%d missing=%d" % (v, len(rows) - ctl, ctl, n["PASS"], n["FAIL"], n["MISSING"]))
    return 0 if v == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
