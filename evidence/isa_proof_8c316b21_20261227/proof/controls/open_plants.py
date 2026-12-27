# 빈 비트를 회로가 쓰도록 바꾼 사본을 명령 묶음마다 하나씩 만들어, 빈 비트 증명이 그것을 보는지 시험하는 대조 스크립트
"""Usage: open_plants.py SRC/pe_core.v WORKDIR [JOBS]
Each line: name, group, old text, new text. In every copy one bit that the manual prints as 0 has an effect. The runs with
ALL_WORDS must fail in that group; the runs of the listed words must still pass (they never have such a bit set)."""
import concurrent.futures as cf
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROVE = os.path.dirname(HERE)
PLANTS = [
    ("alu_ldi_bit8", "alu", "rf_wdata = imm8;", "rf_wdata = imm8 ^ {7'd0, ins[8]};"),
    ("alu_flags_only_shl", "alu", "rf_we = !alu_nw;", "rf_we = !alu_nw || (alu_f == 3'd6);"),
    ("sys_halt_bit11", "sys", "hlt_d = 1'b1;", "hlt_d = !ins[11];"),
    ("sys_evs_0_to_3", "sys", "if (exec && evs_c && ins[10])", "if (exec && evs_c)"),
    ("branch_ret_bit0", "branch", "BR_RET: pc_d = lr_q;", "BR_RET: pc_d = lr_q ^ {9'd0, ins[0]};"),
    ("pin_rdp_bit0", "pin", "rf_wdata = pins_in;", "rf_wdata = pins_in ^ {7'd0, ins[0]};"),
    ("pin_word_10", "pin", "oe_d  = val ? (oe_q & ~pin_mask) : (oe_q | pin_mask);\n            end else begin\n              out_d = val",
     "oe_d  = val ? (oe_q & ~pin_mask) : oe_q;\n            end else begin\n              out_d = val"),
    ("wait_waite_bit6", "wait", "is_waite ? |(ev_now & rd_val)", "is_waite ? (|(ev_now & rd_val) ^ ins[6])"),
    ("timer_tsetr_bit0", "timer", "tmr_d = {rd_val, rs_val};", "tmr_d = {rd_val, rs_val} ^ {15'd0, ins[0]};"),
    ("fifo_rxb_bit3", "fifo", "rf_wdata = h_data;", "rf_wdata = h_data ^ {7'd0, ins[3]};"),
    ("launch_r_bit3", "launch", "assign pel_arm_off = ins[7] ? rs_val", "assign pel_arm_off = ins[7] ? (rs_val ^ {7'd0, ins[3]})"),
    ("mem_ra_bit3", "mem", "assign dm_addr  = (op == OP_X || ins[7]) ? rs_val",
     "assign dm_addr  = (op == OP_X || ins[7]) ? (rs_val ^ {7'd0, (op != OP_X) && ins[3]})"),
    ("crc_set_bit0", "crc", "crc_d = {rd_val, rs_val};", "crc_d = {rd_val, rs_val} ^ {15'd0, ins[0]};"),
]
src, work = sys.argv[1], sys.argv[2]
text = open(src).read()
os.makedirs(work, exist_ok=True)


def one(p):
    name, group, old, new = p
    assert text.count(old) == 1, (name, text.count(old))
    core = os.path.join(work, name + ".v")
    open(core, "w").write(text.replace(old, new))
    env = dict(os.environ, CORE=core)
    res = {}
    for mode, defs in (("all", "-D ALL_WORDS"), ("listed", "")):
        r = subprocess.run([sys.executable, os.path.join(PROVE, "run_groups.py"), os.path.join(work, name + "_" + mode),
                            "--groups", group, "--harts", "0", "--defs=" + defs, "--timeout", "300"],
                           capture_output=True, text=True, env=env)
        m = re.search(r"GROUP \S+ +(\S+) +\S+ s *(.*)", r.stdout)
        res[mode] = (m.group(1), m.group(2)) if m else ("NO_RESULT", r.stderr[-200:])
    return name, res


good = 0
with cf.ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 1) as ex:
    for name, res in ex.map(one, PLANTS):
        ok = res["all"][0] == "FAIL" and res["listed"][0] == "PASS"
        good += ok
        print(f"PLANT {name:20s} all words {res['all'][0]} ({res['all'][1]}), listed words {res['listed'][0]} -> "
              f"{'as expected' if ok else 'NOT AS EXPECTED'}", flush=True)
print(f"OPEN PLANTS {'PASS' if good == len(PLANTS) else 'FAIL'} ({good} of {len(PLANTS)} seen by the all-word runs only)")
sys.exit(good != len(PLANTS))
