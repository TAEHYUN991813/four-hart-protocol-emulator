# PC 에서 UART 사양표 witness 의 보드 시험 파형을 만들고, 보드 실행 결과를 생성 cocotb 판정기와 비교하는 스크립트
# usage: python3 witness_uart_board.py <table, e.g. uart_8n1_115200> <out dir>
import json
import os
import random
import subprocess
import sys
import importlib.util
import shutil

H = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(H, "..", "..", ".."))
Z = os.environ.get("ZCU104_SSH", "zcu104")  # ssh destination of the board: a name from ~/.ssh/config, or user@address
CLK_NS = 20.0

if len(sys.argv) != 3:
    sys.exit("usage: python3 witness_uart_board.py <table, e.g. uart_8n1_115200> <out dir>")
# sigrok-cli for the sigrok judge: $SIGROK_CLI if set, else the one on PATH
SIGROK_CLI = os.environ.get("SIGROK_CLI") or shutil.which("sigrok-cli")
if not SIGROK_CLI:
    sys.exit("witness_uart_board.py: sigrok-cli not found; put it on PATH or set SIGROK_CLI")
os.environ["SIGROK_CLI"] = SIGROK_CLI
table, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
spec = importlib.util.spec_from_file_location("judge", "%s/test/judges/%s.py" % (T, table))
J = importlib.util.module_from_spec(spec)
spec.loader.exec_module(J)
meta = json.load(open("%s/firmware/gen/witness_%s.json" % (T, table)))
BIT = J.BIT / CLK_NS                         # clocks per bit
DATA = 8
random.seed(1118)


class Wave:
    def __init__(self):
        self.t, self.lv, self.ev = 0.0, 1, [(0.0, 1)]

    def hold(self, bits, lv):
        if lv != self.lv:
            self.ev.append((self.t, lv))
            self.lv = lv
        self.t += bits * BIT

    def frame(self, byte, stop_lv=1, stop_bits=None, noise_bit=None):
        bits = [0] + [(byte >> i) & 1 for i in range(DATA)]
        if J.PARITY:
            p = sum(bits[1:]) & 1
            bits.append(p ^ (1 if J.PARITY_ODD else 0))
        for i, b in enumerate(bits):
            if noise_bit == i:               # a 0.2-bit opposite pulse between two samples
                self.hold(0.15, b)
                self.hold(0.2, 1 - b)
                self.hold(0.65, b)
            else:
                self.hold(1, b)
        self.hold(J.STOPS if stop_bits is None else stop_bits, stop_lv)


w = Wave()
w.hold(20, 1)
plan = []
for _ in range(10):
    w.frame(random.randrange(256)); w.hold(2, 1); plan.append("good")
w.frame(0x55, stop_lv=0); w.hold(4, 1); plan.append("framing")
w.frame(0xA3, stop_bits=0.6)   # the next start falls 0.1 bit after the stop sample (window 0.25)
plan.append("short stop, the fall starts the next frame")
w.frame(0x3C); w.hold(4, 1); plan.append("good")
w.hold(0.3, 0); w.hold(4, 1); plan.append("start glitch 0.3 bit")
w.frame(0xF0, noise_bit=4); w.hold(4, 1); plan.append("noise in data bit 4")
for _ in range(10):
    w.frame(random.randrange(256)); w.hold(2, 1); plan.append("good")
w.hold(10, 1)

with open(out + "/wave.txt", "w") as f:
    for t, lv in w.ev[1:]:
        f.write("%d %02x\n" % (round(t), lv))
json.dump(meta, open(out + "/meta.json", "w"))
ideal = [(t * CLK_NS, (lv,)) for t, lv in w.ev]
exp_ideal = J.counts(ideal)

for f in ("pe_demo.py", "witness_run.py", "pad_wave.c", "images_witness.json"):
    subprocess.run(["scp", "-q", "-o", "BatchMode=yes", H + "/" + f, Z + ":pe_demo/"], check=True,
                   env=dict(os.environ, LD_LIBRARY_PATH=""))
for f in ("wave.txt", "meta.json"):
    subprocess.run(["scp", "-q", "-o", "BatchMode=yes", out + "/" + f, Z + ":pe_demo/wit_" + f], check=True)
r = subprocess.run(["ssh", "-o", "BatchMode=yes", Z,
                    "cd ~/pe_demo && gcc -O2 -o pad_wave pad_wave.c && sudo python3 witness_run.py "
                    "images_witness.json witness_%s wit_meta.json wit_wave.txt 01" % table],
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
open(out + "/board_raw.txt", "w").write(r.stdout)
res = json.loads(r.stdout.strip().split("\n")[-1])
drv = [l.split() for l in res["driven"] if l.strip()]
# the pin changed between the reading before and after the write: midpoint, and the run is
# used only if no write took longer than GAP clocks (a preempted write leaves the time unknown)
GAP = 12
gaps = [int(d[0]) - int(d[2]) for d in drv]
# the reference: the pin as the chip's capture block recorded it (80 ns ticks); time 0 is idle,
# the trigger entry (the first falling edge) at 100 us
caps = res["capture"]
act, t, last = [(0.0, (1,))], 0, 1
for i, (pins, dt) in enumerate(caps):
    if i:
        t += (dt << 2) + 1
    lv = pins & 1
    if lv != last:
        act.append((100000.0 + t * CLK_NS, (lv,)))
        last = lv
host_edges = len(drv)
exp_act = J.counts(act)
viol_act = J.judge(act)
with open(out + "/actual.vcd", "w") as f:
    f.write("$timescale 20ns $end\n$scope module top $end\n$var wire 1 ! p0 $end\n$upscope $end\n$enddefinitions $end\n#0\n1!\n")
    for t, (lv,) in act[1:]:
        f.write("#%d\n%d!\n" % (round(t / CLK_NS), lv))
    f.write("#%d\n1!\n" % (round(act[-1][0] / CLK_NS) + 20000))
gs = importlib.util.spec_from_file_location("G", "%s/tools/judges/sigrok_%s.py" % (T, table))
G = importlib.util.module_from_spec(gs)
gs.loader.exec_module(G)
sg_viol, sg_cnt = G.judge(out + "/actual.vcd")
chip = [tuple(p) for p in res["log"]]
chip_cnt = {str(c): v for c, v in res["counters"].items()}
ref = [(c, b) for c, _, _, b in viol_act][-8:]
sgr = [(c, b) for c, _, _, b in sg_viol][-8:]
ref_cnt = {str(c): sum(1 for x in viol_act if x[0] == c) for c in sorted({int(k) for k in res["counters"]})}
sgr_cnt = {str(c): sum(1 for x in sg_viol if x[0] == c) for c in sorted({int(k) for k in res["counters"]})}
lines = ["table %s, bit %.2f clocks, plan: %s" % (table, BIT, "; ".join(plan)),
         "reference (generated cocotb judge) on the ideal edges: %s" % (exp_ideal,),
         "reference on the edges as actually written (TICK after each write): %s" % (exp_act,),
         "chip witness: frames %d, counters %s, extra %s, log %s" % (res["frames"], res["counters"], res["extra"], res["log"]),
         "cocotb judge on actual edges: %s" % ([(c, r, b) for c, r, _, b in viol_act],),
         "sigrok judge on actual edges: %s, frames %s" % ([(c, r, b) for c, r, _, b in sg_viol], sg_cnt.get("frames")),
         "THREE-WAY %s (chip log == cocotb == sigrok, frames %d/%d/%s; reference counters over the whole run %s)" % (
             "NOT USABLE" if len(act) - 1 != host_edges else "PASS" if chip == ref == sgr and chip_cnt == ref_cnt == sgr_cnt and res["frames"] == exp_act["frames"] == sg_cnt.get("frames") else "FAIL",
             res["frames"], exp_act["frames"], sg_cnt.get("frames"),
             ref_cnt),
         "capture: %d entries (status %s), %d edges rebuilt, host wrote %d edges%s" % (len(caps), res["cap_status"][7:11], len(act) - 1, host_edges, "" if len(act) - 1 == host_edges else " -> RUN NOT USABLE (capture missed edges or overflowed)"),
         "host write gap (after - before) max %d clocks (not used for the reference)" % max(gaps),
         "capture-measured edge time minus planned (first edge aligned), max %.0f ns" % max(abs((a[0] - act[1][0]) - (b[0] - w.ev[1][0]) * CLK_NS) for a, b in zip(act[1:], w.ev[1:]))]
print("\n".join(lines))
open(out + "/result.txt", "w").write("\n".join(lines) + "\n")
