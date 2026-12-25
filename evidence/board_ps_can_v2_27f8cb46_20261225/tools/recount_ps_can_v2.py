# PS CAN v2 보드 시험의 원문(칩 쪽 기록 can_*.txt, PS 쪽 업체 드라이버 기록 *_bm.txt, c1/c2, down, current, clk)만 읽어 판정기 없이 다시 세는 독립 재계산
"""Independent recount of the PS CAN v2 board runs (chip can_gen.pe against the PS CAN0 + canps).

Reads only the raw files of the two run folders; imports no judge (judge_can_v2.py, judge_can_v2_add1.py).
  - main run (first run folder): per rate, every chip->PS frame (CAN_TX line) must have the chip's record 0x81
    and the PS driver's next BM_RECV must carry the same id, IDE and DLC; every PS->chip frame (CAN_RX line)
    must have the chip's record 0x01 and the PS driver's next `send` must have the same id, IDE and DLC and
    end in BM_SENT ok; the PS driver's last BM_STATUS gives its state and counters.
  - controls (ADD1 run folder): C1 from c1.txt (the board program's line of the chip's DATA_R) and
    c1_bm.txt (the PS driver); C2 from c2_bm.txt; the stop lines from down.txt.
usage: recount_ps_can_v2.py <first run folder> <ADD1 run folder>
"""
import os, re, sys

F, A = sys.argv[1], sys.argv[2]


def text(*p):
    return open(os.path.join(*p), errors="replace").read()


def bm_events(t):
    """the PS driver's log: list of ('recv', id, ide, dlc) / ('recv', None) / ('send', id, ide, dlc, ok) and statuses"""
    ev, st, last = [], [], None
    for l in t.split("\n"):
        if l.startswith("> "):
            last = l[2:].split()
            continue
        m = re.match(r"BM_RECV ([0-9A-Fa-f]+) (\d) (\d+)", l)
        if m:
            ev.append(("recv", int(m.group(1), 16), int(m.group(2)), int(m.group(3))))
        elif l.startswith("BM_RECV none"):
            ev.append(("recv", None))
        m = re.match(r"BM_SENT (\w+)", l)
        if m and last and last[0] == "send":
            data = last[3] if len(last) > 3 else ""
            ev.append(("send", int(last[1], 16), int(last[2]), len(data) // 2, m.group(1)))
        m = re.search(r"estat=(\w+) errwrn=\d+ tec=(\d+) rec=(\d+)", l)
        if m:
            st.append((m.group(1), int(m.group(2)), int(m.group(3))))
    return ev, st


out = []
for kb in (125, 250):
    chip = text(F, "03_logs", "can_%d.txt" % kb)
    ev, st = bm_events(text(F, "03_logs", "can_%d_bm.txt" % kb))
    recv = [e for e in ev if e[0] == "recv"]
    send = [e for e in ev if e[0] == "send"]
    tx = re.findall(r"^CAN_TX (\d+) id ([0-9a-f]+) ide (\d) dlc (\d+) -> PS got, chip status (0x[0-9a-f]+)", chip, re.M)
    rx = re.findall(r"^CAN_RX (\d+) id ([0-9a-f]+) ide (\d) dlc (\d+) -> PS sent ok, chip status (0x[0-9a-f]+)", chip, re.M)
    ntx = sum(1 for i, (n, id_, ide, dlc, s) in enumerate(tx) if s == "0x81" and i < len(recv) and recv[i][1:] == (int(id_, 16), int(ide), int(dlc)))
    nrx = sum(1 for i, (n, id_, ide, dlc, s) in enumerate(rx) if s == "0x01" and i < len(send) and send[i][1:4] == (int(id_, 16), int(ide), int(dlc)) and send[i][4] == "ok")
    ext = sum(1 for x in tx + rx if x[2] == "1")
    out.append("MAIN %d kbit/s: chip->PS %d/%d (record 0x81 and the PS driver got the same id, IDE, DLC), PS->chip %d/%d (sent ok, record 0x01, same id, IDE, DLC); "
               "%d/%d frames right, %d of them extended; PS driver lines BM_RECV %d, send %d; last PS status %s tec %d rec %d"
               % (kb, ntx, len(tx), nrx, len(rx), ntx + nrx, len(tx) + len(rx), ext, len(recv), len(send), st[-1][0], st[-1][1], st[-1][2]))
first_c1 = os.path.isfile(os.path.join(F, "03_logs", "c1_bm.txt"))
if first_c1:
    ev, st = bm_events(text(F, "03_logs", "c1_bm.txt"))
    out.append("FIRST RUN C1: PS driver log ends after %d command(s): %s; c1.txt %s; C2 chip up: %s"
               % (len(ev), ev, "present" if os.path.isfile(os.path.join(F, "03_logs", "c1.txt")) else "absent",
                  text(F, "03_logs", "up_c2.txt").strip().split("\n")[-1] if os.path.isfile(os.path.join(F, "03_logs", "up_c2.txt")) else "-"))
# ---- ADD1 controls
c1 = text(A, "03_logs", "c1.txt")
m = re.search(r"chip record status (0x[0-9a-f]+); chip TXREQ (\d+) TEC (\d+) REC (\d+) STATE (\d+) OVR (\d+)", c1)
ev, st = bm_events(text(A, "03_logs", "c1_bm.txt"))
got = [e for e in ev if e[0] == "recv"]
out.append("ADD1 C1: PS driver received %s; PS status before %s tec %d rec %d, after %s tec %d rec %d; chip record status %s, TXREQ %s, TEC %s, REC %s, STATE %s, OVR %s -> %s"
           % ("NOTHING" if all(e[1] is None for e in got) else got, st[0][0], st[0][1], st[0][2], st[-1][0], st[-1][1], st[-1][2], *m.groups(),
              "DIFFERS (no frame got across)" if all(e[1] is None for e in got) and m.group(1) != "0x81" else "SAME"))
ev, st = bm_events(text(A, "03_logs", "c2_bm.txt"))
snd = [e for e in ev if e[0] == "send"]
out.append("ADD1 C2: chip stopped, the PS driver sends %d frame(s): %s; PS status before %s tec %d rec %d, after %s tec %d rec %d -> %s"
           % (len(snd), [e[4] for e in snd], st[0][0], st[0][1], st[0][2], st[-1][0], st[-1][1], st[-1][2], "tx error count > 0" if st[-1][1] > 0 else "tx error count 0"))
out.append("ADD1 stop lines PS_CAN_V2_DOWN: %d (down.txt)" % text(A, "03_logs", "down.txt").count("PS_CAN_V2_DOWN"))
for name, d in (("first run", F), ("ADD1", A)):
    cur = [l.split("\t") for l in text(d, "03_logs", "current.tsv").split("\n") if l.strip()]
    out.append("CURRENT %s 3.3 V mA: %s (%d samples %s to %s)" % (name, sorted({int(c[3]) for c in cur}), len(cur), cur[0][1], cur[-1][1]))


def clocks(t):
    return {w[0]: w[4] for w in (x.split() for x in t.split("\n")) if len(w) >= 5 and w[1].isdigit() and w[4].isdigit()}


a, b = text(A, "03_logs", "clk_start.txt"), text(A, "03_logs", "clk_end.txt")
out.append("CLK ADD1 start vs end: file %s; clock rows %d %d, rates %s" % ("byte for byte the same" if a == b else "DIFFERENT", len(clocks(a)), len(clocks(b)), "same" if clocks(a) == clocks(b) else "DIFFERENT"))
print("\n".join(out))
