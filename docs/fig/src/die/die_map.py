#!/usr/bin/env python3
# 최종 배치(DEF)와 네트리스트에서 플립플롭마다 속한 블록을 정해 표(die_flops.tsv)와 배치 그림(die_map.png)을 만드는 도구
"""usage: die_map.py table <final.def> <final.nl.v> > die_flops.tsv
          die_map.py draw <final.def> die_flops.tsv die_map.png
The block of a flip-flop is read from the name of its output net, which synthesis keeps from the RTL."""
import collections, re, sys
W, H = 1724160, 710640                                     # die, in nm (DIEAREA of the DEF)
MACRO = {"RM_IHPSG13_1P_512x16_c2_bm_bist": (236800, 191340), "RM_IHPSG13_1P_1024x16_c2_bm_bist": (236800, 336460)}
COLOUR = {"core0": "#1f6fd0", "pblock0": "#e8590c", "core1": "#58a6f5", "pblock1": "#f59f5b", "delay": "#6a4ce2", "capture": "#00b894", "launcher": "#d60000", "rest": "#8a8a8a"}
def block(net):
    h = re.split(r"[./\[]", net.lstrip("\\").strip())[0]
    if h.startswith(("u_pblock1", "su1_")): return "pblock1"
    if h in ("u_pblock", "u_pulse", "u_frule", "u_sym") or h.startswith(("su_", "sy_", "lm_", "pl_")): return "pblock0"
    if h.startswith(("u_pel", "pel_")): return "launcher"
    if h.startswith(("u_dly", "dly_")): return "delay"
    if h.startswith(("u_cap", "cap")): return "capture"
    if h in ("u_core1", "u_in_fifo1", "u_out_fifo1", "u_shm1", "u_prog1", "out_full1", "in_full1") or h.startswith("c1_"): return "core1"
    if h in ("u_core", "u_in_fifo", "u_out_fifo", "u_shm", "u_prog", "out_full", "in_full", "cont_q", "fr_hit", "p_val", "rx_arm_req", "rx_cancel", "tx_start", "tx_len") or h.startswith(("lw_", "l_")): return "core0"
    return "rest"                                          # host link, queues between the cores, self test, debug, pad registers, 25 nets without an RTL name
def placed(f):
    for l in open(f):
        if l.startswith("END COMPONENTS"): return
        m = re.match(r"\s+- (\S+) (\S+) .*?(?:PLACED|FIXED) \( (-?\d+) (-?\d+) \) (\S+)", l)
        if m: yield m[1].replace("\\", ""), m[2], int(m[3]), int(m[4])
def table(de, nl):
    q = {}
    for name, ports in re.findall(r"^\s*sg13cmos5l_dfr\w+\s+(\\\S+ |\w+)\s*\((.*?)\);", open(nl).read(), re.S | re.M):
        m = re.search(r"\.Q\s*\(([^)]*)\)", ports) or re.search(r"\.Q_N\s*\(([^)]*)\)", ports); q[name.strip().lstrip("\\")] = m[1].strip().lstrip("\\")
    rows = [(x, y, block(q[n]), q[n]) for n, c, x, y in placed(de) if n in q]; assert len(rows) == len(q), (len(rows), len(q))
    print("x_nm\ty_nm\tblock\toutput_net"); [print(*r, sep="\t") for r in sorted(rows)]
    print(collections.Counter(r[2] for r in rows), len(rows), file=sys.stderr)
def draw(de, tsv, out, wide=1760, high=726):
    from PIL import Image, ImageDraw
    a, b = wide / W, high / H; im = Image.new("RGB", (wide, high), "white"); d = ImageDraw.Draw(im)
    def rect(x, y, w, h, c, o=None): d.rectangle([round(x * a), round((H - y - h) * b), round((x + w) * a) - 1, round((H - y) * b) - 1], fill=c, outline=o, width=2 if o else 0)
    fl = [l.split("\t") for l in open(tsv).read().split("\n")[1:] if l]; at = {(int(r[0]), int(r[1])) for r in fl}
    for n, c, x, y in placed(de):
        if c in MACRO: rect(x, y, *MACRO[c], "#ffe6cc", "#000000")
        elif not re.search("fill|decap|antenna", c) and (x, y) not in at: rect(x, y, 3000, 3780, "#e6e6e6")
    for x, y, k, _ in fl: rect(int(x), int(y), 12960, 3780, COLOUR[k])
    im.save(out, optimize=True); print(im.size)
if __name__ == "__main__": {"table": table, "draw": draw}[sys.argv[1]](*sys.argv[2:])
