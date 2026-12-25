# ZCU104 외부 host 비트(칩, J55 host 핀, J87 칩 핀, VIO, ILA)를 만드는 Vivado 배치 빌드 스크립트
# vivado -mode batch -notrace -nojournal -log <out>/vivado.log -source build_ext.tcl -tclargs <out>
set HERE [file normalize [file dirname [info script]]]
set ROOT [file normalize [file join $HERE .. ..]]
set OUT  [file join [expr {[info exists ::env(FPGA_BUILD)] ? $::env(FPGA_BUILD) : [file normalize [file join [file dirname [info script]] .. build]]}] zcu104_ext]
if {[llength $argv] > 0} { set OUT [file normalize [lindex $argv 0]] }
file mkdir $OUT

create_project -force prj [file join $OUT prj] -part xczu7ev-ffvc1156-2-e
# src/RM_IHPSG13_*.v is the port-only blackbox of the chip's SRAM macro; the FPGA uses a
# RAM model with the same ports and write bit mask instead.
add_files [lsearch -all -inline -not [glob [file join $ROOT src *.v]] *RM_IHPSG13_*]
add_files [file join $ROOT fpga common RM_IHPSG13_1P_512x16_c2_bm_bist_fpga.v]
add_files [file join $ROOT fpga common RM_IHPSG13_1P_1024x16_c2_bm_bist_fpga.v]
add_files [file join $HERE zcu104_pe_ext_top.v]
add_files -fileset constrs_1 [file join $HERE zcu104_pe_ext.xdc]
set_property top zcu104_pe_ext_top [current_fileset]

create_ip -name vio -vendor xilinx.com -library ip -module_name vio_zcu104_ext
set_property -dict [list CONFIG.C_NUM_PROBE_IN {4} CONFIG.C_NUM_PROBE_OUT {1} \
    CONFIG.C_PROBE_IN0_WIDTH {8} CONFIG.C_PROBE_IN1_WIDTH {6} CONFIG.C_PROBE_IN2_WIDTH {8} \
    CONFIG.C_PROBE_IN3_WIDTH {16} \
    CONFIG.C_PROBE_OUT0_WIDTH {1} CONFIG.C_PROBE_OUT0_INIT_VAL {0x0}] [get_ips vio_zcu104_ext]
create_ip -name ila -vendor xilinx.com -library ip -module_name ila_zcu104_ext
set_property -dict [list CONFIG.C_NUM_OF_PROBES {5} CONFIG.C_DATA_DEPTH {16384} \
    CONFIG.C_PROBE0_WIDTH {8} CONFIG.C_PROBE1_WIDTH {8} CONFIG.C_PROBE2_WIDTH {8} \
    CONFIG.C_PROBE3_WIDTH {7} CONFIG.C_PROBE4_WIDTH {8}] [get_ips ila_zcu104_ext]
generate_target all [get_ips {vio_zcu104_ext ila_zcu104_ext}]

launch_runs synth_1 -jobs 4
wait_on_run synth_1
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} { puts "SYNTH FAIL"; exit 1 }
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} { puts "IMPL FAIL"; exit 1 }
open_run impl_1
report_timing_summary -file [file join $OUT timing_summary.rpt]
report_utilization -file [file join $OUT utilization.rpt]
report_io -file [file join $OUT io.rpt]
write_debug_probes -force [file join $OUT zcu104_pe_ext.ltx]
file copy -force [lindex [glob [file join $OUT prj prj.runs impl_1 *.bit]] 0] [file join $OUT zcu104_pe_ext.bit]
set wns [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
set whs [get_property SLACK [get_timing_paths -max_paths 1 -hold]]
puts "TIMING WNS=$wns WHS=$whs"
if {$wns < 0 || $whs < 0} { puts "IMPL FAIL timing"; exit 1 }
puts "BUILD_OK [file join $OUT zcu104_pe_ext.bit]"
