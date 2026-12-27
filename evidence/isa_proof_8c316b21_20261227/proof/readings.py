#!/usr/bin/env python3
# 설명서 모델(isa_step.v)의 사본에서, 증명이 찾아 표에 올린 차이만 회로가 읽는 쪽으로 바꾸는 도구
"""Usage: readings.py MODEL_IN.v MODEL_OUT.v [all | none | all-M03 | M01 M02 ...]   (no list: all)

The author's model is never changed. This makes a copy of it in which the places of readings.tsv say what the circuit
does, so that everything else can be proven. Every change is one entry here, with the number of the mismatch. A text to
be replaced must stand in the model exactly once, or the tool stops. "all-M03" leaves one of them out: the proof with
that copy must fail, else the entry would not be needed.
"""
import sys

R = {}
# The freeze of the timer stops the count only; the ticks inside a unit go on.
R["M01"] = [('''        if (~s_freeze) begin
            if (unit_last) begin
                t_unit  = 7'd0;
                t_count = (s_count == 16'd0) ? 16'd0 : s_count - 16'd1;
            end else
                t_unit  = s_unit + 7'd1;
        end
''', '''        t_unit = unit_last ? 7'd0 : s_unit + 7'd1;
        if (~s_freeze & unit_last) t_count = (s_count == 16'd0) ? 16'd0 : s_count - 16'd1;
''')]
# After a halt the PC stays on the halt.
R["M02"] = [("        F_LJMP, F_LCALL: pc_end = instr[9:0];", "        F_HALT: pc_end = s_pc;\n        F_LJMP, F_LCALL: pc_end = instr[9:0];")]
# A launch of an output bit that fires in the clock in which a held .h write lands wins for its bit.
R["M03"] = [("assign n_out = w_late ? ((b_out & ~h_mask) | (i_out & h_mask)) : b_out;",
             "assign n_out = ((w_late ? ((a_out & ~h_mask) | (i_out & h_mask)) : a_out) & ~set_b_out) | "
             "(w_fire_b_val ? set_b_out : 8'h00);")]
# The same for a launch of an enable bit.
R["M04"] = [("assign n_oe  = w_late ? i_oe : b_oe;",
             "assign n_oe  = ((w_late ? i_oe : a_oe) & ~set_b_oe) | (w_fire_b_val ? set_b_oe : 8'h00);")]
# A store that the frame buffer rule drops does not ask for the SRAM: it never waits and never counts as a steal.
R["M05"] = [("F_LD_A, F_ST_A, F_LD_R, F_ST_R:          stay = w_mem_refused;",
             "F_LD_A, F_ST_A, F_LD_R, F_ST_R:          stay = w_mem_refused & ~q_mem_drop;"),
            ("F_LDX, F_STX:                            stay = w_mem_refused;",
             "F_LDX, F_STX:                            stay = w_mem_refused & ~q_mem_drop;"),
            ("= q_mem & w_mem_refused;", "= q_mem & w_mem_refused & ~q_mem_drop;")]
# M06 and M07 (Z of pbread and pbwrite) are not here: the author had not been given docs/pblock.md, and corrected the
# model from its text. M10 (the words that the tables do not print) is in isa_open.vh.
# A tick that meets a pending one in the very clock of a tfn does not set the late flag.
R["M08"] = [("(tick_a & s_tg_pend & ~tg_take);", "(tick_a & s_tg_pend & ~tg_take & ~tg_wr_n);")]
# tfn starts the accumulator at k only with the fraction on (0 < k < M), else at 0.
R["M09"] = [("acc_a     = tg_wr_n ? s_tg_k          : tg_a[11:0];",
             "acc_a     = tg_wr_n ? ((s_tg_k != 12'd0 && s_tg_k < s_tg_m) ? s_tg_k : 12'd0) : tg_a[11:0];")]


def pick(args):
    names = sorted(R)
    if not args or args == ["all"]:
        return names
    if args == ["none"]:
        return []
    if len(args) == 1 and args[0].startswith("all-"):
        out = args[0][4:].split(",")
        assert all(m in R for m in out), out
        return [m for m in names if m not in out]
    return args


if __name__ == "__main__":
    text = open(sys.argv[1]).read()
    names = pick(sys.argv[3:])
    for m in names:
        for old, new in R[m]:
            if text.count(old) != 1:
                sys.exit(f"READINGS ERROR: {m}: a text to be replaced stands {text.count(old)} times in the model:\n{old}")
            text = text.replace(old, new)
    open(sys.argv[2], "w").write(text)
    print(f"MODEL PASS (a copy of the model with {len(names)} readings: {' '.join(names)})")
