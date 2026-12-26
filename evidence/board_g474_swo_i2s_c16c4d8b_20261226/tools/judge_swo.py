#!/usr/bin/env python3
# SWO 시험(G474 TPIU 가 PB3 로 내는 ITM packet 을 칩 swo_p3.pe 가 받음)의 판정 함수: judge_units.py 의 judge() 와 같은 꼴로 PC 기록(G474 답)과 보드 기록(칩 보고·계수기)을 규칙과 비교
"""usage: python3 -B judge_swo.py <plan.tsv> <evidence folder>   (run_main/<name>.txt and 03_logs/board_<name>.txt, as run_units.sh)
       or import judge_swo and call judge(name, board args, PC args, PC lines, board lines) -> (True|False|None, text)
Rules (every number fixed before the run):
  swo_<nrz|man>_<rate>[_ts|_m2|_p2]
      The G474 wrote every stimulus packet (W_SEND sent = n, to = 0, both markers to = 0) and the set-up answered ok.
      The chip, in the window from the start to the end marker:
        - reported exactly the packets of the seed in order (board SWO_LIST: ok = all written, bad 0, missing 0, the end marker's
          k equal to the packets written);
        - counted stimulus packets = written + 1 (the end marker), no header error, no framing error (docs/swo.md, Host interface:
          0x16, 0x17), no extension packet (none is sent);
        - counted at least 2 synchronization packets (the second wsync, 1 s, CYCCNT bit 24 changes every 116.5 ms), at least 1
          overflow packet and at least 1 hardware packet (wovf: periodic PC samples far above the SWO rate);
        - timestamps: at least 1 with ts on, none with ts off.
      NRZ rows: hart 1 not late. Manchester rows: the late flag is written down, not ruled (a 4-byte packet gives 5 host bytes
      to a FIFO of 4; hart 1 waits after the frame's last byte and its next twait comes late; see README section 6).
      The G474's unit (ACPR + 1) / 144 MHz is within 2.5 % of the chip's unit (data memory 0x01 0x02, in 40 ns ticks): the row
      runs the rate its name says.
  ctl_swo_*  a wrong rate, a planted bug or the other line code: the row passes when the window is not whole by the rule above
      (a packet wrong or missing, a header or framing error, or no window at all), with every answer of the G474 there."""
import os, re, sys

TICK = 40e-9
FK = 144e6


def fields(s):
    return {k: int(v, 16) if v.startswith("0x") else int(v) for k, v in re.findall(r"(\w+)=(0x[0-9A-Fa-f]+|-?\d+)", s)}


def read(p):
    return open(p, encoding="utf8", errors="replace").read().splitlines() if os.path.exists(p) else []


def after(lines, tag):
    return [l[l.index(tag):] for l in lines if tag in l]


def judge(name, ba, pa, pc, board):
    if not pc or not after(pc, "DONE swo"):
        return None, "no complete record of the PC script"
    mode, acpr, ts, seed, n_a, n_b, gap, sizes = pa.split()[:8]
    mode, acpr, ts, n_a, n_b = int(mode), int(acpr), int(ts), int(n_a), int(n_b)
    cfg, sends, marks = after(pc, "W_CFG ok"), [fields(l) for l in after(pc, "W_SEND n=")], after(pc, "W_MARK ")
    lst, dl, lt, rd = after(board, "SWO_LIST "), after(board, "SWO_DELTA "), after(board, "SWO_LATE "), after(board, "SWO_BOARD_READY ")
    parts = -(-n_a // 1000) + -(-n_b // 1000)
    if not cfg or len(sends) != parts or len(marks) != 2 or not (lst and dl and lt and rd):
        return None, "W_CFG %d, W_SEND %d of %d, W_MARK %d, board lines %d%d%d%d" % (len(cfg), len(sends), parts, len(marks), len(lst), len(dl), len(lt), len(rd))
    s, to = sum(x["sent"] for x in sends), sum(x["to"] for x in sends) + sum(fields(m)["to"] for m in marks)
    wrote = s == n_a + n_b and to == 0 and all(x["sent"] == x["n"] for x in sends)
    L, late = fields(lst[-1]), lt[-1].split()[1:3]
    D = fields(dl[-1]) if "none" not in dl[-1] else {}
    unit = int(re.search(r"unit (\d+) ticks", rd[-1]).group(1))
    rate = abs((acpr + 1) / FK / (unit * TICK) - 1)
    text = "G474 wrote %d of %d (not written %d) | chip: started %d ended %d, right %d, wrong %d, missing %d, end k %d | counted %s | late %s | chip unit %d ticks, G474 unit %+.1f %% of it" % (
        s, n_a + n_b, to, L["started"], L["ended"], L["ok"], L["bad"], L["miss"], L["kend"],
        " ".join("%s=%d" % (k, D[k]) for k in ("sync", "ovf", "stim", "hw", "ts", "ext", "herr", "ferr")) if D else "none", "".join(late),
        unit, ((acpr + 1) / FK / (unit * TICK) - 1) * 100)
    whole = bool(D) and L["started"] == L["ended"] == 1 and L["ok"] == s and L["bad"] == L["miss"] == 0 and L["kend"] == s & 0xFFFF
    whole = whole and D["stim"] == s + 1 and D["herr"] == D["ferr"] == D["ext"] == 0 and D["sync"] >= 2 and D["ovf"] >= 1 and D["hw"] >= 1
    whole = whole and (D["ts"] >= 1 if ts else D["ts"] == 0)
    if name.startswith("swo_"):
        return wrote and whole and (mode == 1 or late[1] == "0") and rate < 0.025, text
    if name.startswith("ctl_swo_"):
        return wrote and not whole, text
    return None, "no rule for this name"


def main(plan, ev):
    rows = [l.rstrip("\n").split("\t") for l in open(plan) if l.strip() and not l.startswith("#")]
    res = []
    for r in rows:
        name, ba, pa = r[0], r[6], r[8]
        ok, text = judge(name, ba, pa, read(os.path.join(ev, "run_main", name + ".txt")), read(os.path.join(ev, "03_logs", "board_%s.txt" % name)))
        res.append(ok)
        print("ROW %s %s %s" % (name, {True: "PASS", False: "FAIL", None: "MISSING"}[ok], text))
    ctl = sum(1 for r in rows if r[0].startswith("ctl_"))
    print("SWO_JUDGE %s rows=%d controls=%d" % ("INCOMPLETE" if None in res else "PASS" if all(res) else "FAIL", len(rows), ctl))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
