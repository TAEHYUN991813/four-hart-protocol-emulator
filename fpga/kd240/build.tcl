# KD240 시험 상대 비트(PS 클록, 상대 회로, VIO, ILA)와 dfx-mgr용 bit.bin을 만드는 Vivado 배치 빌드 스크립트
set HERE [file normalize [file dirname [info script]]]
set ROOT [file normalize [file join $HERE .. ..]]
set OUT  [file join [expr {[info exists ::env(FPGA_BUILD)] ? $::env(FPGA_BUILD) : [file normalize [file join [file dirname [info script]] .. build]]}] kd240]
file mkdir $OUT
if {[info exists ::env(FPGA_BOARDS)]} { set_param board.repoPaths [list $::env(FPGA_BOARDS)] }
create_project -force prj [file join $OUT prj] -part xck24-ubva530-2LV-c
set_property board_part xilinx.com:kd240_som:part0:1.0 [current_project]
set_property board_connections {som240_1_connector xilinx.com:kd240_carrier:som240_1_connector:1.0} [current_project]

create_bd_design ps_clk
set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:zynq_ultra_ps_e zynq_ultra_ps_e_0]
apply_bd_automation -rule xilinx.com:bd_rule:zynq_ultra_ps_e -config {apply_board_preset "1"} $ps
set_property -dict [list CONFIG.PSU__USE__M_AXI_GP0 {0} CONFIG.PSU__USE__M_AXI_GP1 {0} CONFIG.PSU__USE__M_AXI_GP2 {0} \
    CONFIG.PSU__FPGA_PL0_ENABLE {1} CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ {100}] $ps
create_bd_port -dir O -type clk pl_clk0
create_bd_port -dir O -type rst pl_resetn0
connect_bd_net [get_bd_pins $ps/pl_clk0]    [get_bd_ports pl_clk0]
connect_bd_net [get_bd_pins $ps/pl_resetn0] [get_bd_ports pl_resetn0]
set_property CONFIG.FREQ_HZ [get_property CONFIG.FREQ_HZ [get_bd_pins $ps/pl_clk0]] [get_bd_ports pl_clk0]
validate_bd_design
save_bd_design
set bd_file [get_files ps_clk.bd]
generate_target all $bd_file
add_files -norecurse [make_wrapper -files $bd_file -top]

add_files [file join $ROOT fpga common pe_peer.v]
add_files [file join $HERE kd240_peer_top.v]
add_files -fileset constrs_1 [file join $HERE kd240_peer.xdc]
set_property top kd240_peer_top [current_fileset]
set_property verilog_define "PEER_UART_DIV=$::env(PEER_UART_DIV)" [current_fileset]

create_ip -name vio -vendor xilinx.com -library ip -module_name vio_kd240
set_property -dict [list CONFIG.C_NUM_PROBE_IN {3} CONFIG.C_NUM_PROBE_OUT {1} \
    CONFIG.C_PROBE_IN0_WIDTH {16} CONFIG.C_PROBE_IN1_WIDTH {16} CONFIG.C_PROBE_IN2_WIDTH {16} \
    CONFIG.C_PROBE_OUT0_WIDTH {1} CONFIG.C_PROBE_OUT0_INIT_VAL {0x0}] [get_ips vio_kd240]
create_ip -name ila -vendor xilinx.com -library ip -module_name ila_kd240
set_property -dict [list CONFIG.C_NUM_OF_PROBES {4} CONFIG.C_DATA_DEPTH {16384} \
    CONFIG.C_PROBE0_WIDTH {8} CONFIG.C_PROBE1_WIDTH {8} CONFIG.C_PROBE2_WIDTH {8} CONFIG.C_PROBE3_WIDTH {4}] [get_ips ila_kd240]
generate_target all [get_ips {vio_kd240 ila_kd240}]

launch_runs synth_1 -jobs 8
wait_on_run synth_1
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} { puts "SYNTH FAIL"; exit 1 }
launch_runs impl_1 -to_step write_bitstream -jobs 8
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} { puts "IMPL FAIL"; exit 1 }
open_run impl_1
report_timing_summary -file [file join $OUT timing_summary.rpt]
report_utilization -file [file join $OUT utilization.rpt]
write_debug_probes -force [file join $OUT kd240_peer.ltx]
file copy -force [lindex [glob [file join $OUT prj prj.runs impl_1 *.bit]] 0] [file join $OUT kd240_peer.bit]
set bif [file join $OUT kd240_peer.bif]
set fh [open $bif w]
puts $fh "all: { [file join $OUT kd240_peer.bit] }"
close $fh
exec bootgen -arch zynqmp -image $bif -process_bitstream bin -w on
set wns [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
set whs [get_property SLACK [get_timing_paths -max_paths 1 -hold]]
puts "TIMING WNS=$wns WHS=$whs"
if {$wns < 0 || $whs < 0} { puts "IMPL FAIL timing"; exit 1 }
puts "BUILD_OK [file join $OUT kd240_peer.bit]"
