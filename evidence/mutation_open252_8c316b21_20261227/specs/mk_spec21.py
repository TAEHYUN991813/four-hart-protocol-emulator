# 다른 도구로 이미 증명한 21개를 step_equiv.py 로 한 번 더 증명할 때 줄 "쓰이지 않는 동안에는 달라도 되는 레지스터"의 조건 목록
"""usage: mk_spec21.py OUT.json    Same form as mk_spec.py. The 21 mutants had been proved by sec.py or sec3.py before; this second proof
changes no result. A mutant that is not in the list needs no condition."""
import json
import sys

S = {}
S["pe_capture_004"] = {"pe_capture": ["wire [2:0] __use_pre_q = {3{state != S_IDLE}};"]}             # only an armed capture reads the prescale
_hp = {"pe_core": [f"wire [7:0] __use_{r} = {{8{{hp_v}}}};" for r in ("hp_out", "hp_oe", "hp_mo")]}   # a half-tick write that waits (hp_v)
S["pe_core_033"] = _hp
S["pe_core_039"] = _hp
S["pe_mbist_005"] = {"pe_mbist": ["wire __invst = (st <= 3'd5);"]}                                    # the states that exist
S["pe_pblock_119"] = {"pe_pblock": ["wire __use_stb_c = stb;"]}                                       # the kind of a stored sample
S["pe_pblock_316"] = {"pe_pblock": ["wire [4:0] __use_e_k = {5{e_on}};"]}                             # counts of a sum that runs
S["pe_pblock_333"] = {"pe_pblock": ["wire [15:0] __use_e_hs = {16{e_on}};"]}
S["pe_pblock_373"] = {"pe_pblock": ["wire [1:0] __use_s_l = {2{sv}};"]}                               # the number of lanes of a sample
S["pe_pblock_465"] = {"pe_pblock": ["reg __c; always @(posedge clk or negedge rst_n) if (!rst_n) __c <= 1'b0; else __c <= clear;",
                                    "wire __use_dmis = !__c && rst_n;", "wire __invd = !__c || !seg1;"]}   # the clock after a soft reset: the mode is off
S["pe_pblock_513"] = {"pe_pblock": ["wire [3:0] __use_s_v = (s_l == 2'd0) ? 4'd1 : 4'd15;"]}          # one lane: bit 0 only
S["pe_pulse_011"] = {"pe_pulse": ["wire __use_pls = (hc != 16'd0);"]}                                 # a pulse or a gap runs
S["pe_pulse_032"] = S["pe_pulse_011"]
_q = {"pe_shm": [f"wire [5:0] __use_qw{i} = {{6{{qn > 3'd{i}}}}}; wire [15:0] __use_qd{i} = {{16{{qn > 3'd{i}}}}};" for i in range(4)]}
S["pe_shm_023"] = _q                                                                                  # the entries of the queue in use
S["pe_shm_047"] = _q
S["pe_sym_053"] = {"pe_sym": ["wire [9:0] __use_rhold = {10{rhv}};"]}                                 # a symbol is held
S["pe_sym_142"] = {"pe_sym": ["wire [9:0] __use_nx = {10{nx_v}};"]}                                   # a second symbol is due
S["pe_tickgen_016"] = {"pe_tickgen": ["wire __use_last = (n != 16'd0);"]}                             # a period is set
json.dump(S, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
