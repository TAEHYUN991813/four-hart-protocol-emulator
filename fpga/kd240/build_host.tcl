# KD240 host 비트(PS HPM0 + Xilinx AXI IIC / AXI Quad SPI + Pmod 8핀 300 MHz ILA)와 dfx-mgr용 bit.bin, dtbo를 만드는 Vivado 배치 빌드 스크립트
#-- Address map (HPM0 FPD, 128 bit like the qspi-bridge app, AFI_FS set by the boot firmware):
#--   axi_iic_0      0xA000_0000 / 64 KB   irq pl_ps_irq0[0] = GIC SPI 89 (level high)
#--   axi_quad_spi_0 0xA001_0000 / 64 KB   irq pl_ps_irq0[1] = GIC SPI 90 (edge rising)
#-- Clock: PS pl_clk0 100 MHz (set by the boot firmware) for AXI and IIC. ext_spi_clk is a BD input driven by the top
#-- (MMCM 1200 MHz / 128 = 9.375 MHz), SCK = ext_spi_clk / 16 = 585.9 kHz (the IP allows ratio 2, 4, 8, 16 only).
set HERE [file normalize [file dirname [info script]]]
#-- OUT: build folder (KD240_OUT, else $FPGA_BUILD/kd240_host, default fpga/build/kd240_host)
#-- KD240_BOARDS: a folder with the KD240 board files (kd240_som, kd240_carrier of XilinxBoardStore);
#-- unset = the board stores Vivado already knows
set OUT [expr {[info exists ::env(KD240_OUT)] ? $::env(KD240_OUT) : [file join [expr {[info exists ::env(FPGA_BUILD)] ? $::env(FPGA_BUILD) : [file normalize [file join [file dirname [info script]] .. build]]}] kd240_host]}]
set DTC /tools/Xilinx/Vitis/2023.1/bin/dtc
set SPI_SCK_RATIO 16
file mkdir $OUT
if {[info exists ::env(KD240_BOARDS)]} { set_param board.repoPaths [list $::env(KD240_BOARDS)] }
create_project -force prj [file join $OUT prj] -part xck24-ubva530-2LV-c
set_property board_part xilinx.com:kd240_som:part0:1.0 [current_project]
set_property board_connections {som240_1_connector xilinx.com:kd240_carrier:som240_1_connector:1.0} [current_project]

#-- block design: PS + SmartConnect + AXI IIC + AXI Quad SPI + IRQ concat
create_bd_design kd240_host_bd
set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:zynq_ultra_ps_e zynq_ultra_ps_e_0]
apply_bd_automation -rule xilinx.com:bd_rule:zynq_ultra_ps_e -config {apply_board_preset "1"} $ps
set_property -dict [list \
    CONFIG.PSU__USE__M_AXI_GP0 {1} CONFIG.PSU__MAXIGP0__DATA_WIDTH {128} \
    CONFIG.PSU__USE__M_AXI_GP1 {0} CONFIG.PSU__USE__M_AXI_GP2 {0} \
    CONFIG.PSU__FPGA_PL0_ENABLE {1} CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ {100} \
    CONFIG.PSU__USE__IRQ0 {1} \
] $ps

set rst [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset proc_sys_reset_0]
set sc  [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect smartconnect_0]
set_property -dict [list CONFIG.NUM_SI {1} CONFIG.NUM_MI {2}] $sc
set iic [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_iic axi_iic_0]
set_property -dict [list CONFIG.IIC_BOARD_INTERFACE {Custom} CONFIG.IIC_FREQ_KHZ {100}] $iic
set spi [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_quad_spi axi_quad_spi_0]
set_property -dict [list CONFIG.QSPI_BOARD_INTERFACE {Custom} CONFIG.C_SPI_MODE {0} CONFIG.C_SPI_MEMORY {1} \
    CONFIG.C_NUM_SS_BITS {1} CONFIG.C_NUM_TRANSFER_BITS {8} CONFIG.C_FIFO_DEPTH {16} \
    CONFIG.C_SCK_RATIO $SPI_SCK_RATIO CONFIG.C_USE_STARTUP {0} CONFIG.C_USE_STARTUP_INT {0} \
    CONFIG.C_TYPE_OF_AXI4_INTERFACE {0} CONFIG.C_XIP_MODE {0}] $spi
set cat [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconcat xlconcat_0]
set_property CONFIG.NUM_PORTS {2} $cat

set clk [get_bd_pins $ps/pl_clk0]
connect_bd_net $clk [get_bd_pins $ps/maxihpm0_fpd_aclk] [get_bd_pins $rst/slowest_sync_clk] [get_bd_pins $sc/aclk] \
    [get_bd_pins $iic/s_axi_aclk] [get_bd_pins $spi/s_axi_aclk]
set spiclk [create_bd_port -dir I -type clk -freq_hz 9375000 ext_spi_clk]
connect_bd_net $spiclk [get_bd_pins $spi/ext_spi_clk]
connect_bd_net [get_bd_pins $ps/pl_resetn0] [get_bd_pins $rst/ext_reset_in]
connect_bd_net [get_bd_pins $rst/interconnect_aresetn] [get_bd_pins $sc/aresetn]
connect_bd_net [get_bd_pins $rst/peripheral_aresetn] [get_bd_pins $iic/s_axi_aresetn] [get_bd_pins $spi/s_axi_aresetn]
connect_bd_intf_net [get_bd_intf_pins $ps/M_AXI_HPM0_FPD] [get_bd_intf_pins $sc/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins $sc/M00_AXI] [get_bd_intf_pins $iic/S_AXI]
connect_bd_intf_net [get_bd_intf_pins $sc/M01_AXI] [get_bd_intf_pins $spi/AXI_LITE]
connect_bd_net [get_bd_pins $iic/iic2intc_irpt] [get_bd_pins $cat/In0]
connect_bd_net [get_bd_pins $spi/ip2intc_irpt]  [get_bd_pins $cat/In1]
connect_bd_net [get_bd_pins $cat/dout] [get_bd_pins $ps/pl_ps_irq0]

#-- controller pins leave the BD as plain _i/_o/_t ports; the top owns the IOBUFs (open drain for I2C)
create_bd_intf_port -mode Master -vlnv xilinx.com:interface:iic_rtl:1.0 IIC
connect_bd_intf_net [get_bd_intf_pins $iic/IIC] [get_bd_intf_ports IIC]
create_bd_intf_port -mode Master -vlnv xilinx.com:interface:spi_rtl:1.0 SPI
connect_bd_intf_net [get_bd_intf_pins $spi/SPI_0] [get_bd_intf_ports SPI]
create_bd_port -dir O -type clk pl_clk0
create_bd_port -dir O -type rst pl_resetn0
connect_bd_net $clk [get_bd_ports pl_clk0]
connect_bd_net [get_bd_pins $ps/pl_resetn0] [get_bd_ports pl_resetn0]
set_property CONFIG.FREQ_HZ [get_property CONFIG.FREQ_HZ $clk] [get_bd_ports pl_clk0]

assign_bd_address
foreach {cell base} [list axi_iic_0 0xA0000000 axi_quad_spi_0 0xA0010000] {
    set seg [get_bd_addr_segs -of_objects [get_bd_addr_spaces $ps/Data] -filter "NAME =~ *${cell}*"]
    set_property offset $base $seg
    set_property range 64K $seg
    puts "ADDR $cell [get_property offset $seg] [get_property range $seg]"
}
puts "PL0 FREQ_HZ = [get_property CONFIG.FREQ_HZ $clk]"
puts "SPI SCK_RATIO = [get_property CONFIG.C_SCK_RATIO $spi]"
puts "IRQ iic SENS = [get_property CONFIG.SENSITIVITY [get_bd_pins $iic/iic2intc_irpt]] spi SENS = [get_property CONFIG.SENSITIVITY [get_bd_pins $spi/ip2intc_irpt]]"
validate_bd_design
save_bd_design
set bd_file [get_files kd240_host_bd.bd]
generate_target all $bd_file
#-- KD240_GEN_ONLY=1: stop here (cosim/axi_quad_spi/regen_amd.sh takes the AXI Quad SPI sim wrapper)
if {[info exists ::env(KD240_GEN_ONLY)]} { puts GEN_ONLY_DONE; return }

add_files [file join $HERE kd240_host_top.v]
add_files -fileset constrs_1 [file join $HERE kd240_host.xdc]
set_property top kd240_host_top [current_fileset]

#-- ILA on the pads and the controller drive signals, sampled at 300 MHz (probe2 = free running timestamp)
create_ip -name ila -vendor xilinx.com -library ip -module_name ila_host
set_property -dict [list CONFIG.C_NUM_OF_PROBES {3} CONFIG.C_DATA_DEPTH {16384} CONFIG.C_EN_STRG_QUAL {1} \
    CONFIG.C_PROBE0_WIDTH {8} CONFIG.C_PROBE1_WIDTH {8} CONFIG.C_PROBE2_WIDTH {32}] [get_ips ila_host]
generate_target all [get_ips ila_host]
update_compile_order -fileset sources_1

launch_runs synth_1 -jobs 8
wait_on_run synth_1
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} { puts "SYNTH FAIL"; exit 1 }
launch_runs impl_1 -to_step write_bitstream -jobs 8
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} { puts "IMPL FAIL"; exit 1 }
open_run impl_1
report_timing_summary -file [file join $OUT timing_summary.rpt]
report_utilization -file [file join $OUT utilization.rpt]
write_debug_probes -force [file join $OUT kd240_host.ltx]
file copy -force [lindex [glob [file join $OUT prj prj.runs impl_1 *.bit]] 0] [file join $OUT kd240_host.bit]
set bif [file join $OUT kd240_host.bif]
set fh [open $bif w]
puts $fh "all: { [file join $OUT kd240_host.bit] }"
close $fh
exec bootgen -arch zynqmp -image $bif -process_bitstream bin -w on
file copy -force [file join $HERE pe_host.dts] [file join $OUT pe_host.dts]
exec $DTC -@ -I dts -O dtb -o [file join $OUT pe_host.dtbo] [file join $OUT pe_host.dts] 2>@1
set fh [open [file join $OUT shell.json] w]
puts $fh "{\n    \"shell_type\" : \"XRT_FLAT\",\n    \"num_slots\": \"1\"\n}"
close $fh
set wns [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
set whs [get_property SLACK [get_timing_paths -max_paths 1 -hold]]
puts "TIMING WNS=$wns WHS=$whs"
if {$wns < 0 || $whs < 0} { puts "IMPL FAIL timing"; exit 1 }
puts "BUILD_OK [file join $OUT kd240_host.bit]"
