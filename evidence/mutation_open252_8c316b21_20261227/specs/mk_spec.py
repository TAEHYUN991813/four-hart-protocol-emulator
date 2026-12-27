# 한 걸음 귀납 증명(step_equiv.py)에 줄 "쓰이지 않는 동안에는 달라도 되는 레지스터"의 조건을 변이마다 적은 목록
"""usage: mk_spec.py OUT.json CONTROLS.json    One entry per mutant: which bits are in use (all others may differ), and facts that are
proved along. CONTROLS.json: mutants that must not come out EQUAL."""
import json
import sys

S = {}
# capture unit: a time and a divider count only while the unit is armed or runs; arm sets both to 0
S["pe_capture_010"] = {"pe_capture": ["wire [7:0] __use_dt = {8{state != S_IDLE}};"]}
S["pe_capture_021"] = {"pe_capture": ["wire [14:0] __use_div = {15{state != S_IDLE}};"]}
# delay lines: the second copy of a tap is looked at only with fine edges on
S["pe_dly_028"] = {"pe_dly": ["wire [5:0] __use_ftap_q = {6{fine}};"]}
# frame rules: the level counter matters only with a run length set, and the write of the length clears it
S["pe_frule_021"] = {"pe_frule": ["wire [7:0] __use_lcnt = {8{l_on}};"]}
# prescaler of a hart: with psc 0 every tick counts and the count goes to 0
S["pe_hart_regs_005"] = {"pe_hart_regs": ["wire [6:0] __use_pre = {7{psc != 3'd0}};"]}
# host link: registers that a command loads before it uses them
S["pe_hostif_037"] = {"pe_hostif": ["wire [7:0] __use_lw_d = {8{lw_we}};"]}
S["pe_hostif_114"] = {"pe_hostif": ["wire [3:0] __use_lw_sel = {4{lw_we || state == S_LW}};"]}
S["pe_hostif_100"] = {"pe_hostif": ["wire [7:0] __use_hi_byte = {8{state == S_PW_LO || state == S_EW_LO}};"]}
S["pe_hostif_076"] = {"pe_hostif": ["wire __use_cmdf = (state != S_CMD);"]}
# host link: bits 9:8 of the address matter only in PROG_W and PROG_R after their address byte. While PROG_R waits for that byte
# the program memory reads at the old address; the word (__s0) and the fetched instruction made of it (__s1) are not used,
# since no hart of that core runs then: its run bits are 0 and a step or an injection that waited is taken within three clocks
# (__k counts them, from the clock it was written in or the self test ended). A reset starts with both marks set: no hart runs
_mine = "{{u_core1.slot}, !{u_core1.slot}, {u_core.slot}, !{u_core.slot}}"
_run0 = "(!{u_host.%s}[0] || {u_host.run}[1:0] == 2'd0) && (!{u_host.%s}[1] || {u_host.run}[3:2] == 2'd0)"
# what a load leaves for the clock after it (register, byte, forwarded word): loaded in every clock, read only with ldw_pend
_ld = {f"{u}{k}.{r}": f"{{{n}{{{{u_core{k}.ldw_pend}}}}}}" for k in ("", "1") for u, r, n in
       (("u_core", "ldw_addr", 4), ("u_shm", "lane", 1), ("u_shm", "hf_v", 1), ("u_shm", "hf_d", 16))}
_mb = {f"en{i}": f"!{{u_mbist.bist_en}}[{i}] || ({{u_mbist.mac}} == 3'd{i} && ({{u_mbist.st}} == 3'd2 || {{u_mbist.st}} == 3'd3 || {{u_mbist.st}} == 3'd4))" for i in range(5)}
_mb.update({f"hold{i}": f"!{{u_mbist.func_hold}}[{i}] || ({{u_mbist.mac}} == 3'd{i} && {{u_mbist.st}} != 3'd0 && {{u_mbist.st}} < 3'd6)" for i in range(5)})
_mb["crd"] = "!{u_mbist.c_rd} || {u_mbist.st} == 3'd3 || {u_mbist.st} == 3'd4"
S["pe_hostif_059"] = {
    "pe_hostif": ["wire [9:0] __use_prog_addr = {{2{state == S_PW_HI || state == S_PW_LO || state == S_PR_HI || state == S_PR_LO}}, 8'hFF};",
                  "wire __sr = (state == S_PR_ADDR) && !run_any && !(selected && byte_valid);",
                  "(* keep *) reg [1:0] __s0; (* keep *) reg [1:0] __s1; (* keep *) reg [1:0] __k;",
                  "always @(posedge clk or negedge rst_n) if (!rst_n) begin __s0 <= 2'd3; __s1 <= 2'd3; __k <= 2'd3; end else begin "
                  "__s0 <= {__sr && hcore, __sr && !hcore}; __s1 <= __s0; __k <= (dbg_we || mb_busy) ? 2'd0 : (__k == 2'd3) ? 2'd3 : __k + 2'd1; end"],
    "flat": {"use": {"u_core.ins": "{16{!{u_host.__s1}[0] || {u_core.inj_x}}}", "u_core1.ins": "{16{!{u_host.__s1}[1] || {u_core1.inj_x}}}", **_ld},
             "usemac": {"u_prog.u_sram": "!{u_host.__s0}[0]", "u_prog1.u_sram": "!{u_host.__s0}[1]"},
             "inv": {"s0": "{u_host.__s0} == 2'd0 || (({u_host.state} == 6'd7 || {u_host.state} == 6'd0) && "
                           "{u_mbist.st} == 3'd0 && {u_host.__k} != 2'd0 && " + _run0.replace("%s", "__s0") + ")",
                     "s1": "{u_host.__s1} == 2'd0 || ({u_mbist.st} == 3'd0 && {u_host.__k}[1] && " + _run0.replace("%s", "__s1") + ")",
                     "k1": "{u_host.__k} != 2'd1 || (({u_dbg.step} & ~" + _mine + ") == 4'd0 && (!{u_dbg.inj_v} || "
                           "({u_dbg.inj_h}[1] ? {u_core1.slot} : {u_core.slot}) != {u_dbg.inj_h}[0]))",
                     "k2": "!{u_host.__k}[1] || ({u_dbg.step} == 4'd0 && !{u_dbg.inj_v})",
                     "st2": "({u_dbg.step2} & " + _mine + ") == 4'd0", **_mb}}}
# shift unit
S["pe_pblock_059"] = {"pe_pblock": ["wire [15:0] __use_fb_wdata = {16{fb_we}};"]}
S["pe_pblock_122"] = {"pe_pblock": ["wire [3:0] __use_c_cnt = {4{c_data}};"]}
S["pe_pblock_138"] = {"pe_pblock": ["wire [2:0] __use_dlr = dlv;"]}
S["pe_pblock_363"] = {"pe_pblock": ["reg __s; always @(posedge clk or negedge rst_n) if (!rst_n) __s <= 1'b0; "
                                    "else if (!clear && (go_ok || (rx_start && fb_rx))) __s <= 1'b1;",
                                    "wire [31:0] __use_crc = {32{__s}};", "wire __inva = __s || (fst == 3'd0 && cac == 3'd0);"],
                      "flat": {"inv": {"rx": "{u_pblock.__s} || !({su_rxarm} || {su_rxdone})"}}}
_l = "{%s.act} && ({%s.need_st} || {%s.tleft} != 4'd0) && {%s.wkind}[1]"
S["pe_pblock_441"] = {"flat": {"val": {u + ".nx_rrep": "{%s.rrep}" % u for u in ("u_pblock", "u_pblock1")},
                               "use": {k: v for u in ("u_pblock", "u_pblock1") for k, v in
                                       ((u + ".nx_rrep", "{8{" + _l.replace("%s", u) + "}}"),
                                        (u + ".rrep", "{8{{%s.wkind}[1]}}" % u))}}}
S["pe_pblock_507"] = {"pe_pblock": ["reg __h; always @(posedge clk or negedge rst_n) if (!rst_n) __h <= 1'b0; else if (clear) __h <= 1'b0; else if (t_ini) __h <= 1'b1;",
                                    "wire [9:0] __use_hrem = {10{__h}};", "wire __invh = __h || (dlv == 3'd0 && !(act && mst_q));"]}
S["pe_pblock_164"] = {"pe_pblock": ["reg __c; always @(posedge clk or negedge rst_n) if (!rst_n) __c <= 1'b0; else __c <= clear;",
                                    "wire __use_tflush = !__c;"]}
# phase locked launcher: the pin number is loaded with the reservation and used when it fires
S["pe_pel_035"] = {"pe_pel": ["wire [2:0] __use_fire_pin = {3{pend || fire}};"]}
# launcher: after a first interval (__f) the correction is -1/256 clock instead of 0 until the next edge. That edge makes the same
# value of both, since the estimate is a whole number of clocks then, and nothing is launched before the lock, 32 edges later
S["pe_pel_018"] = {"pe_pel": ["reg __f; always @(posedge clk or negedge rst_n) if (!rst_n) __f <= 1'b0; else if (edge_hit) __f <= e_init || e_reinit || (__f && !e_norm && !e_gap);",
                              "wire [14:0] __val_dph = __f ? 15'h7FFF : dph;", "wire __invl = per_v || !locked;",
                              "wire __invf = !__f || (dph == 15'd0 && per[7:0] == 8'd0 && !locked);"],
                   "flat": {"inv": {"por": "!{rst_s} || {rst_m}"}}}       # the reset synchronizer: its second stage is never ahead
# symbol layer: the flag of a finished symbol is written in every clock, so only the first clock after a reset can read the old
# one (__r: a clock has passed), and the block reads it only with sym_rx on
S["pe_sym_146"] = {"pe_sym": ["reg __r; always @(posedge clk or negedge rst_n) if (!rst_n) __r <= 1'b0; else __r <= 1'b1;", "wire __use_sy_v = __r;"],
                   "flat": {"inv": {"off": "{u_sym.__r} || !{u_pblock.slnk}[1]"}}}
# data memory: the forwarding flag is looked at only in the clock after a load of the hart, which also writes it
S["pe_shm_056"] = {"flat": {"use": {"u_shm.hf_v": "{u_core.ldw_pend}", "u_shm1.hf_v": "{u_core1.ldw_pend}"}}}
# FIFO: entry 1 matters while it holds a byte (readers look at the data output only when the FIFO is not empty)
S["pe_fifo_000"] = {"pe_fifo": ["wire [1:0] __n = wptr - rptr;", "wire [1:0] __a = 2'd1 - rptr;", "wire [7:0] __use_mem1 = {8{full_q || (__a < __n)}};"]}
# self test of the memories: the collar of the memory under test runs in step with the controller, the others are at 0
B = {"start": "!({u_mbist.st} == 3'd1 || {u_mbist.st} == 3'd2) || ({u_mbist.el} == 3'd0 && {u_mbist.op} == 3'd0 && {u_mbist.addr} == 10'd0 && {u_mbist.bg} == 3'd0)",
     "end": "{u_mbist.st} != 3'd4 || ({u_mbist.el} == 3'd0 && {u_mbist.op} == 3'd0 && {u_mbist.addr} == 10'd0)",
     "big": "{u_mbist.st} == 3'd0 || {u_mbist.big} == ({u_mbist.mac} == 3'd0 || {u_mbist.mac} == 3'd3)"}
for i in range(5):
    B[f"en{i}"] = f"!{{u_mbist.bist_en}}[{i}] || ({{u_mbist.mac}} == 3'd{i} && ({{u_mbist.st}} == 3'd2 || {{u_mbist.st}} == 3'd3 || {{u_mbist.st}} == 3'd4))"
    B[f"lock{i}"] = f"!{{u_mbist.bist_en}}[{i}] || (" + " && ".join(f"{{u_mbc{i}.{r}}} == {{u_mbist.{r}}}" for r in ("el", "op", "addr", "bg")) + ")"
    B[f"off{i}"] = f"{{u_mbist.bist_en}}[{i}] || {{u_mbc{i}.el}} == 3'd0"
S["pe_mbist_012"] = {"flat": {"inv": B, "use": {"u_mbist.c_rd": "|{u_mbist.syn}"}}}
S["pe_mbist_col_021"] = {"flat": {"inv": B, "use": {f"u_mbc{i}.c_rd": "{u_mbist.c_rd}" for i in range(5)}}}
S["pe_mbist_col_028"] = {"flat": {"inv": B, "use": {k: v for i in range(5) for k, v in (
    (f"u_mbc{i}.bg", f"{{3{{{{u_mbist.bist_en}}[{i}] && ({{u_mbist.st}} == 3'd2 || {{u_mbist.st}} == 3'd3)}}}}"),
    (f"u_mbc{i}.o_bg", f"{{3{{{{u_mbc{i}.o_act}} && {{u_mbc{i}.o_w}}}}}}"), (f"u_mbc{i}.c_bg", f"{{3{{{{u_mbc{i}.c_rd}}}}}}"))}}}
# delay lines: the calibration's verdict is loaded in the 4th clock after the reset; the host needs eight clocks for its first
# byte, so no hart runs and no line is on before that
S["pe_dly_007"] = {"pe_dly": ["reg [2:0] __g; always @(posedge clk or negedge rst_n) if (!rst_n) __g <= 3'd0; else if (__g != 3'd7) __g <= __g + 3'd1;",
                              "wire __use_cal_ok = (__g >= 3'd4);", "wire __invc = (__g == 3'd7) || (cal_cnt == {3'd0, __g} && en_q == 8'd0);"],
                   "flat": {"inv": {"quiet": "{u_dly.__g} == 3'd7 || ({u_host.state} == 6'd0 && {u_host.bitcnt} <= {u_dly.__g} && !{u_host.byte_valid} && "
                                             "{u_host.run} == 4'd0 && !{u_core.inj_x} && !{u_core1.inj_x} && "
                                             "{u_dbg.step} == 4'd0 && {u_dbg.step2} == 4'd0 && !{u_dbg.inj_v})"}}}
# second output: controls that must not come out EQUAL. Two mutants that tests catch, with masks that hide the changed register for
# a while; mutants that tests catch, without masks; and mutants of the list above without the masks they need
C = {k: S.pop(k) for k in ("pe_pblock_164", "pe_pblock_441")}
C.update({k: {} for k in ("project_060", "project_075", "project_076", "pe_shm_000", "pe_shm_041", "pe_shm_060", "pe_core_022", "pe_mbist_col_013",
                          "pe_hostif_049", "pe_pad_001", "pe_pel_013", "project_074", "pe_capture_024", "pe_dbg_005", "pe_dly_027",
                          "pe_capture_010", "pe_pblock_122", "pe_hostif_037", "pe_fifo_000")})
json.dump(S, open(sys.argv[1], "w"), indent=1)
json.dump(C, open(sys.argv[2], "w"), indent=1)
