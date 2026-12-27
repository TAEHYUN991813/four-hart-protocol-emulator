# project.v 사본의 연결식에 잘못을 하나씩 심어 연결 증명이 그것을 보는지 시험하는 대조 스크립트
"""Usage: glue_plants.py SRC/project.v WORKDIR [JOBS]     (SRC in the environment, as for run_glue.sh)
Every one of the 18 comparisons must fail for at least one of the mistakes."""
import concurrent.futures as cf
import os
import re
import subprocess
import sys

PROVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLANTS = [
    ("map_core0", "(dm_addr[7:5] == 3'd0) || (dm_addr >= 8'hA0)", "(dm_addr[7:5] == 3'd0) || (dm_addr > 8'hA0)"),
    ("map_core1", "(dm_addr1 >= 8'hA0)", "(dm_addr1 > 8'hA0)"),
    ("rule_dropped", "wire        dm_skip  = fb_we && !fb_ok;", "wire        dm_skip  = fb_we;"),
    ("page_core1", "{3'b000, dm_addr1[6:0]} : {2'b10, fb_off1}", "{3'b000, dm_addr1[6:0]} : {2'b11, fb_off1}"),
    ("pelper_core0", "!dly_sel0[0] ? pel_period[15:8]", "!dly_sel0[0] ? pel_period[14:7]"),
    ("dlyr_core1", "assign dly_rdata1 = !dly_per1    ? dly_rd1", "assign dly_rdata1 = !dly_per1    ? dly_rd0"),
    ("load_core0", ".dm_rdata(dm_rdata),\n      .tx_busy (tx_busy)", ".dm_rdata({dm_rdata[7:1], dm_rdata1[0]}),\n      .tx_busy (tx_busy)"),
    ("load_core1", ".dm_rdata(dm_rdata1),\n      .tx_busy (1'b0)", ".dm_rdata({dm_rdata1[7:1], dm_rdata[0]}),\n      .tx_busy (1'b0)"),
    ("dlyw_core0", ".sel0    (dly_sel0)", ".sel0    (dly_sel1)"),
    ("dlyw_core1", ".wdata1  (dm_wdata1)", ".wdata1  (dm_wdata)"),
    ("rule_core1", ".dm_skip (1'b0)", ".dm_skip (dm_skip)"),
    ("ask_core1", ".h_req  (dm_req1),", ".h_req  (dm_req1 && !dm_x1),"),
    ("io_core0", ".dm_io   (1'b0),\n      .dm_io_rdata(8'd0),\n      .dm_gnt  (dm_gnt),", ".dm_io   (dm_x),\n      .dm_io_rdata(8'd0),\n      .dm_gnt  (dm_gnt),"),
    ("io_core1", ".dm_io   (1'b0),\n      .dm_io_rdata(8'd0),\n      .dm_gnt  (dm_gnt1),", ".dm_io   (dm_x1),\n      .dm_io_rdata(8'd0),\n      .dm_gnt  (dm_gnt1),"),
]
text = open(sys.argv[1]).read()
work = sys.argv[2]
os.makedirs(work, exist_ok=True)


def one(p):
    name, old, new = p
    assert text.count(old) == 1, (name, text.count(old))
    top = os.path.join(work, name + ".v")
    open(top, "w").write(text.replace(old, new))
    r = subprocess.run([os.path.join(PROVE, "run_glue.sh"), os.path.join(work, name)], capture_output=True, text=True,
                       env=dict(os.environ, TOP=top))
    return name, (r.stdout.strip().splitlines() or ["NO RESULT " + r.stderr[-200:]])[-1]


seen, failed = 0, set()
with cf.ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 1) as ex:
    for name, line in ex.map(one, PLANTS):
        seen += line.startswith("GLUE FAIL")
        failed |= set(line.split())
        print(f"PLANT {name:14s} {line}", flush=True)
checks = re.findall(r"(\w+):\s*assert \(", open(os.path.join(PROVE, "glue_proof.sv")).read())
never = [n for n in checks if n not in failed]
ok = seen == len(PLANTS) and not never
print(f"GLUE PLANTS {'PASS' if ok else 'FAIL'} ({seen} of {len(PLANTS)} seen; of {len(checks)} comparisons {len(never)} never failed{': ' * bool(never)}{' '.join(never)})")
sys.exit(not ok)
