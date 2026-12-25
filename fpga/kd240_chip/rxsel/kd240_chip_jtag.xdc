## KD240 J2: pmod[0..7] = J2 pin 1 3 5 7 2 4 6 8 (KD240_UART_PREP_20261125/build/kd240_host.xdc), same J2 index order as KR260
set_property PACKAGE_PIN E9 [get_ports {pmod[0]}]
set_property PACKAGE_PIN F13 [get_ports {pmod[1]}]
set_property PACKAGE_PIN E12 [get_ports {pmod[2]}]
set_property PACKAGE_PIN D10 [get_ports {pmod[3]}]
set_property PACKAGE_PIN D9 [get_ports {pmod[4]}]
set_property PACKAGE_PIN D13 [get_ports {pmod[5]}]
set_property PACKAGE_PIN C13 [get_ports {pmod[6]}]
set_property PACKAGE_PIN C10 [get_ports {pmod[7]}]
set_property IOSTANDARD LVCMOS33 [get_ports {pmod[*]}]
## KD240 ETH-K chip bit: clocks, TD pins, timing (pin locations: the PACKAGE_PIN lines at the top of this file)
# :31 som240_1_a6 iostandard LVCMOS18; kr260_som/1.1/part0_pins.xml:18 som240_1_a6 loc C3 (bank 66). Input only.
# STARTUPE3 CFGMCLK: 50 MHz typ, +-15 % (DS925 v1.30 Table 130); 17.0 ns covers 57.5 MHz
create_clock -period 17.000 -name cfgmclk [get_pins u_startup/CFGMCLK]

# PMOD: no FPGA pull on any of the 32 pins (inputs float as on the ZCU104 TD rows; the TD circuit is AC coupled)
set_property PULLTYPE NONE [get_ports {pmod[*]}]
# PMOD1 pin2 E10 (TD+) and pin3 D10 (TD-): the only pins that can be driven (PADS bit 24 && uio_oe[4/5])
# DRIVE 8 SLOW as J87-5/7 of the ZCU104 ETH-A bit
set_property DRIVE 8 [get_ports {pmod[1] pmod[2]}]
set_property SLEW SLOW [get_ports {pmod[1] pmod[2]}]
set_false_path -to [get_ports {pmod[1] pmod[2]}]

# clock crossings into clk_cfg
set_max_delay -datapath_only -from [get_cells -hier -filter {NAME =~ *u_cnt_*/gray_q_reg*}] -to [get_cells -hier -filter {NAME =~ *u_cnt_*/sync_m_reg*}] 17.000
set_false_path -to [get_cells {locked_sr_reg[0] eos_sr_reg[0]}]

set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]

# rxsel: static VIO select into the chip clock domain
set_false_path -from [get_cells -hier -filter {NAME =~ u_vio/*}] -to [get_clocks -of_objects [get_pins u_bufg/O]]
