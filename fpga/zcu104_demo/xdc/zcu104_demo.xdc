## ZCU104 demo: 300 MHz board clock and J55 (PMOD0) pins, UG1267 Table 3-23
set_property PACKAGE_PIN AH18 [get_ports clk_300_p_i]
set_property PACKAGE_PIN AH17 [get_ports clk_300_n_i]
set_property IOSTANDARD DIFF_SSTL12 [get_ports {clk_300_p_i clk_300_n_i}]
create_clock -period 3.333 -name clk_300 [get_ports clk_300_p_i]

set_property PACKAGE_PIN G8 [get_ports {j55_io[0]}]
set_property PACKAGE_PIN H8 [get_ports {j55_io[1]}]
set_property PACKAGE_PIN G7 [get_ports {j55_io[2]}]
set_property PACKAGE_PIN H7 [get_ports {j55_io[3]}]
set_property PACKAGE_PIN G6 [get_ports {j55_io[4]}]
set_property PACKAGE_PIN H6 [get_ports {j55_io[5]}]
set_property PACKAGE_PIN J6 [get_ports {j55_io[6]}]
set_property PACKAGE_PIN J7 [get_ports {j55_io[7]}]
set_property IOSTANDARD LVCMOS33 [get_ports {j55_io[*]}]
set_property DRIVE 8 [get_ports {j55_io[*]}]
set_property SLEW SLOW [get_ports {j55_io[*]}]
set_property PULLUP true [get_ports {j55_io[0] j55_io[1] j55_io[4] j55_io[5] j55_io[6] j55_io[7]}]
# USB D+ and D-: no FPGA pull-up. With it D+ rose against the host's 15 kOhm pull-down,
# both lines read high (SE1) and the hub saw no device; D- has its 1.5 kOhm on the board.
set_property PULLTYPE NONE [get_ports {j55_io[2] j55_io[3]}]

set_false_path -from [get_ports {j55_io[*]}]
set_false_path -to [get_ports {j55_io[*]}]
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]
