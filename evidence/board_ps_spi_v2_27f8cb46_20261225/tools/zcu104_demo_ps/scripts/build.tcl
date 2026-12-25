# 대회 칩 RTL + PS AXI host(pe_demo_axi) + J55 시연 핀 배정으로 ZCU104 시연 비트를 만드는 Vivado 배치 빌드 스크립트 (ps_hosts 판: PS SPI0/I2C0/CAN0 EMIO 핀을 BD 포트로 냄)
# usage: vivado -mode batch -source build.tcl -tclargs <chip worktree> <out dir>
set HERE [file normalize [file join [file dirname [info script]] ..]]
set WT   [file normalize [lindex $argv 0]]
set_param general.maxThreads 2   ;# ps_hosts: cores 8,9 only (director 12-25)
set OUT  [file normalize [lindex $argv 1]]
file mkdir $OUT

set_param board.repoPaths [list <home>/11_QSPI_debug/00_COMMON/02_BOARD_FILES]
create_project -force prj [file join $OUT prj] -part xczu7ev-ffvc1156-2-e
set_property board_part xilinx.com:zcu104:part0:1.1 [current_project]

add_files [lsearch -all -inline -not [glob [file join $WT src *.v]] *RM_IHPSG13_*]
add_files [glob [file join $WT fpga common RM_IHPSG13_*_fpga.v]]
add_files [glob [file join $HERE rtl *.v]]
# chip configuration: VERILOG_DEFINES of src/config.json, without PE_DLY_CELLS (it selects
# IHP standard cells for the delay lines; the FPGA build takes their behavioural branch)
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
update_compile_order -fileset sources_1

#-- block design: PS HPM0 -> SmartConnect -> pe_demo_axi (module reference), 50 MHz aclk from the top
create_bd_design zcu104_demo_ps
set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:zynq_ultra_ps_e zynq_ultra_ps_e_0]
apply_bd_automation -rule xilinx.com:bd_rule:zynq_ultra_ps_e -config {apply_board_preset "1"} $ps
set_property -dict [list \
    CONFIG.PSU__USE__M_AXI_GP0 {1} CONFIG.PSU__MAXIGP0__DATA_WIDTH {128} \
    CONFIG.PSU__USE__M_AXI_GP1 {0} CONFIG.PSU__USE__M_AXI_GP2 {0} \
    CONFIG.PSU__FPGA_PL0_ENABLE {1} CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ {100} \
] $ps
# ps_hosts (sub2 12-25): SPI0, I2C0 and CAN0 of the PS on EMIO (only the PS8 EMIO pins appear; the
# board's PS set-up comes from PYNQ's boot, not from this psu_init)
set_property -dict [list \
    CONFIG.PSU__SPI0__PERIPHERAL__ENABLE {1} CONFIG.PSU__SPI0__PERIPHERAL__IO {EMIO} \
    CONFIG.PSU__I2C0__PERIPHERAL__ENABLE {1} CONFIG.PSU__I2C0__PERIPHERAL__IO {EMIO} \
    CONFIG.PSU__CAN0__PERIPHERAL__ENABLE {1} CONFIG.PSU__CAN0__PERIPHERAL__IO {EMIO} \
] $ps
set sc [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect smartconnect_0]
set_property -dict [list CONFIG.NUM_SI {1} CONFIG.NUM_MI {1}] $sc
set q [create_bd_cell -type module -reference pe_demo_axi pe_host]
set clk [create_bd_port -dir I -type clk -freq_hz 50000000 aclk]
set aresetn [create_bd_port -dir I -type rst aresetn]
set_property CONFIG.POLARITY {ACTIVE_LOW} $aresetn
connect_bd_net $clk [get_bd_pins $ps/maxihpm0_fpd_aclk] [get_bd_pins $sc/aclk] [get_bd_pins $q/clk_i]
connect_bd_net $aresetn [get_bd_pins $sc/aresetn] [get_bd_pins $q/rstn_i]
connect_bd_intf_net [get_bd_intf_pins $ps/M_AXI_HPM0_FPD] [get_bd_intf_pins $sc/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins $sc/M00_AXI] [get_bd_intf_pins $q/S_AXI]
foreach pin [get_bd_pins -of_objects $q] {
    set name [get_property NAME $pin]
    if {$name in {clk_i rstn_i} || [string match s_axi_* $name]} { continue }
    set left [get_property LEFT $pin]
    if {$left ne ""} {
        set port [create_bd_port -dir [get_property DIR $pin] -from $left -to [get_property RIGHT $pin] $name]
    } else {
        set port [create_bd_port -dir [get_property DIR $pin] $name]
    }
    connect_bd_net $port $pin
}
foreach name {emio_spi0_sclk_o emio_spi0_sclk_t emio_spi0_sclk_i emio_spi0_m_o emio_spi0_mo_t emio_spi0_m_i
              emio_spi0_ss_o_n emio_spi0_ss_n_t emio_spi0_ss_i_n emio_spi0_s_i
              emio_i2c0_scl_o emio_i2c0_scl_t emio_i2c0_scl_i emio_i2c0_sda_o emio_i2c0_sda_t emio_i2c0_sda_i
              emio_can0_phy_tx emio_can0_phy_rx} {
    set pin [get_bd_pins $ps/$name]
    if {$pin eq ""} { puts "EMIO PIN MISSING $name"; exit 1 }
    connect_bd_net [create_bd_port -dir [get_property DIR $pin] $name] $pin
}
assign_bd_address
set seg [get_bd_addr_segs -of_objects [get_bd_addr_spaces $ps/Data]]
set_property offset 0xA0000000 $seg
set_property range 4K $seg
puts "S_AXI SEG [get_property NAME $seg] offset [get_property offset $seg]"
validate_bd_design
save_bd_design
set bd_file [get_files zcu104_demo_ps.bd]
# the chip sources set default_nettype none; synthesize the block design in its own run
set_property synth_checkpoint_mode Singular $bd_file
generate_target all $bd_file
set wrap_gen [make_wrapper -files $bd_file -top]
set fi [open $wrap_gen r]; set wrap_txt [read $fi]; close $fi
set wrap_own [file join $OUT zcu104_demo_ps_wrapper.v]
set fo [open $wrap_own w]; puts $fo "`default_nettype wire\n$wrap_txt"; close $fo
add_files -norecurse $wrap_own

create_ip -name ila -vendor xilinx.com -library ip -module_name ila_demo
set_property -dict [list CONFIG.C_NUM_OF_PROBES {4} CONFIG.C_DATA_DEPTH {16384} \
    CONFIG.C_PROBE0_WIDTH {8} CONFIG.C_PROBE1_WIDTH {8} CONFIG.C_PROBE2_WIDTH {8} CONFIG.C_PROBE3_WIDTH {8}] [get_ips ila_demo]
generate_target all [get_ips ila_demo]

add_files -fileset constrs_1 [file join $HERE xdc zcu104_demo.xdc]
# map1c_f446_b1pb (11-26 night, board 1 standard): u_chip, u_ila and dbg_hub in CLOCKREGION_X1Y0:X3Y3
add_files -fileset constrs_1 [file join $HERE xdc pblock_board1.xdc]
set_property USED_IN {implementation} [get_files pblock_board1.xdc]
set_property top zcu104_demo_top [current_fileset]
update_compile_order -fileset sources_1

launch_runs synth_1 -jobs 2
wait_on_run synth_1
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} { puts "SYNTH FAIL"; exit 1 }
set_property STEPS.PLACE_DESIGN.TCL.PRE [file join $HERE scripts pblock_dbg_hub.tcl] [get_runs impl_1]
launch_runs impl_1 -to_step write_bitstream -jobs 2
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} { puts "IMPL FAIL"; exit 1 }
open_run impl_1
report_timing_summary -file [file join $OUT timing_summary.rpt]
report_utilization    -file [file join $OUT utilization.rpt]
write_debug_probes -force [file join $OUT zcu104_demo.ltx]
file copy -force [lindex [glob [file join $OUT prj prj.runs impl_1 *.bit]] 0] [file join $OUT zcu104_demo.bit]
write_hw_platform -fixed -include_bit -force [file join $OUT zcu104_demo.xsa]
set wns [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
set whs [get_property SLACK [get_timing_paths -max_paths 1 -hold]]
puts "TIMING WNS=$wns WHS=$whs"
if {$wns < 0 || $whs < 0} { puts "IMPL FAIL timing"; exit 1 }
puts "BUILD_OK [file join $OUT zcu104_demo.bit]"

# board 1 standard: report where the chip, the ILA and the hub were placed (impl_1 is open)
foreach pat {u_chip/* u_ila/* dbg_hub/*} {
  array unset cr
  foreach c [get_cells -hier -quiet -filter "IS_PRIMITIVE && NAME=~$pat && LOC!=\"\""] { incr cr([get_clock_regions -quiet -of [get_sites -quiet [get_property LOC $c]]]) }
  set l "PLACED_REGIONS $pat:"; foreach k [lsort [array names cr]] { append l " $k=$cr($k)" }; puts $l
}
