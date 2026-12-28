# 여분 KD240 ETH-K 칩 비트 rxsq 판(J2-8 수신에 squelch, VIO 로 켬/끔) 빌드 스크립트
# usage: vivado -mode batch -source build_kd240_chip_jtag_rxsq.tcl -tclargs <chip worktree> <out dir>
# No hardware access: this script never opens the hardware manager.
set DIR  [file normalize [file dirname [info script]]]
set HERE [file normalize [file join $DIR .. common]]
set WT   [file normalize [lindex $argv 0]]
set OUT  [file normalize [lindex $argv 1]]
set NAME kd240_chip_jtag_rxsq
file mkdir $OUT

create_project -force prj [file join $OUT prj] -part xck24-ubva530-2LV-c
set_property target_language Verilog [current_project]

# chip sources, same selection as the ZCU104 build.tcl (fpga/zcu104_demo/maps/map1c_f446_b1pb_s1m9u/scripts/build.tcl)
add_files [lsearch -all -inline -not [glob [file join $WT src *.v]] *RM_IHPSG13_*]
add_files [glob [file join $WT fpga common RM_IHPSG13_*_fpga.v]]
set fi [open [file join $WT src config.json] r]; set cfg [read $fi]; close $fi
set defs {}
if {[regexp {"VERILOG_DEFINES"\s*:\s*\[([^\]]*)\]} $cfg -> lst]} {
    foreach d [regexp -all -inline {"[^"]+"} $lst] {
        set d [string trim $d \"]
        if {$d ne "PE_DLY_CELLS"} { lappend defs $d }
    }
}
puts "CHIP DEFINES {$defs}"
if {[llength $defs]} { set_property verilog_define $defs [current_fileset] }

add_files [file join $DIR kd240_chip_jtag_top.v]
add_files [file join $DIR rx_squelch.v]
add_files [file join $HERE pe_demo_axi.v]
add_files [file join $HERE kr260_gray_count.v]
add_files -fileset constrs_1 [file join $DIR kd240_chip_jtag.xdc]
add_files -fileset constrs_1 [file join $HERE kr260_chip_dbg_hub.xdc]
set_property USED_IN {implementation} [get_files kr260_chip_dbg_hub.xdc]

create_ip -name jtag_axi -vendor xilinx.com -library ip -module_name jtag_axi_kr260
set_property -dict [list CONFIG.PROTOCOL {2} CONFIG.M_AXI_DATA_WIDTH {32} CONFIG.M_AXI_ADDR_WIDTH {32}] [get_ips jtag_axi_kr260]
create_ip -name ila -vendor xilinx.com -library ip -module_name ila_demo
set_property -dict [list CONFIG.C_NUM_OF_PROBES {4} CONFIG.C_DATA_DEPTH {16384} \
    CONFIG.C_PROBE0_WIDTH {8} CONFIG.C_PROBE1_WIDTH {8} CONFIG.C_PROBE2_WIDTH {8} CONFIG.C_PROBE3_WIDTH {8}] [get_ips ila_demo]
create_ip -name vio -vendor xilinx.com -library ip -module_name vio_chip
set_property -dict [list CONFIG.C_NUM_PROBE_IN {6} CONFIG.C_NUM_PROBE_OUT {1} CONFIG.C_PROBE_OUT0_WIDTH {1} CONFIG.C_PROBE_OUT0_INIT_VAL {0x0} \
    CONFIG.C_PROBE_IN0_WIDTH {1} CONFIG.C_PROBE_IN1_WIDTH {32} CONFIG.C_PROBE_IN2_WIDTH {32} \
    CONFIG.C_PROBE_IN3_WIDTH {32} CONFIG.C_PROBE_IN4_WIDTH {32} CONFIG.C_PROBE_IN5_WIDTH {1}] [get_ips vio_chip]
create_ip -name zynq_ultra_ps_e -vendor xilinx.com -library ip -module_name ps_min
set_property -dict [list CONFIG.PSU__USE__M_AXI_GP0 {0} CONFIG.PSU__USE__M_AXI_GP1 {0} CONFIG.PSU__USE__M_AXI_GP2 {0} CONFIG.PSU__FPGA_PL0_ENABLE {1} CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ {100} CONFIG.PSU__FPGA_PL1_ENABLE {0} CONFIG.PSU__FPGA_PL2_ENABLE {0} CONFIG.PSU__FPGA_PL3_ENABLE {0}] [get_ips ps_min]
generate_target all [get_ips {jtag_axi_kr260 ila_demo vio_chip ps_min}]
set_property top kd240_chip_jtag_top [current_fileset]
update_compile_order -fileset sources_1

launch_runs synth_1 -jobs 8
wait_on_run synth_1
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} { puts "SYNTH FAIL"; exit 1 }
launch_runs impl_1 -to_step write_bitstream -jobs 8
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} { puts "IMPL FAIL"; exit 1 }
open_run impl_1

report_timing_summary -file [file join $OUT timing_summary.rpt]
report_utilization    -file [file join $OUT utilization.rpt]
report_utilization -hierarchical -hierarchical_depth 1 -file [file join $OUT utilization_hier.rpt]
report_io             -file [file join $OUT io.rpt]
report_clocks         -file [file join $OUT clocks.rpt]
report_clock_interaction -file [file join $OUT clock_interaction.rpt]
write_debug_probes -force [file join $OUT $NAME.ltx]
file copy -force [lindex [glob [file join $OUT prj prj.runs impl_1 *.bit]] 0] [file join $OUT $NAME.bit]

# debug hub clock
set hubclk [get_nets -quiet -of [get_pins -quiet -hier -filter {NAME =~ dbg_hub/clk}]]
puts "HUB_CLK net [get_property NAME $hubclk]"

# Output-enable check (scripts/oe_check.tcl): only pmod[1] and pmod[2] may have a T that is not tied to VCC
# (11-30 fix: the first version matched only OBUF* cells and missed the IOBUF macros, so it checked nothing)
source [file join $HERE oe_check.tcl]
set bad [kr260_oe_check {pmod[1] pmod[2]} [file join $OUT oe_check.txt]]

set wns [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
set whs [get_property SLACK [get_timing_paths -max_paths 1 -hold]]
puts "TIMING WNS=$wns WHS=$whs"
if {$wns < 0 || $whs < 0} { puts "IMPL FAIL timing"; exit 1 }
if {$bad} { puts "OE_CHECK FAIL"; exit 1 }
puts "BUILD_OK [file join $OUT $NAME.bit]"
# KD240: PS pl_clk0 must reach the PL, so the bit is loaded by Linux (fpgautil -b <bit.bin>), not by JTAG
set bif [file join $OUT $NAME.bif]
set fb [open $bif w]; puts $fb "all:\n{\n\t[file join $OUT $NAME.bit]\n}"; close $fb
cd $OUT
exec bootgen -arch zynqmp -image $bif -process_bitstream bin -w on
puts "BITBIN_OK [file join $OUT $NAME.bit.bin]"
