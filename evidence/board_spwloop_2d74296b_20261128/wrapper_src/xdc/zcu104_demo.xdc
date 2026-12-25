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
set_property PULLUP true [get_ports {j55_io[7]}]
# wrapper v2: S3 (pad 4) on J87-4 M10 with the pull-up it had on J55-2; J55-2 G6 input, no pull
set_property PACKAGE_PIN M10 [get_ports j87_4]
set_property IOSTANDARD LVCMOS33 [get_ports j87_4]
set_property DRIVE 8 [get_ports j87_4]
set_property SLEW SLOW [get_ports j87_4]
set_property PULLUP true [get_ports j87_4]
set_property PULLTYPE NONE [get_ports {j55_io[4]}]
set_false_path -from [get_ports j87_4]
set_false_path -to [get_ports j87_4]
# wrapper (BENCH 14-0b): USB D+/D- are now J55-4/6 (j55_io[5], [6]): no FPGA pull (see the USB note below)
set_property PULLTYPE NONE [get_ports {j55_io[5] j55_io[6]}]
# scratch (BENCH 14-2): J55-1/3 input only, no pull; TD+/TD- on J87-6/8 (UG1267 Table 3-23: PMOD1_6 M8, PMOD1_7 M9)
set_property PULLTYPE NONE [get_ports {j55_io[0] j55_io[1]}]
set_property PACKAGE_PIN M8 [get_ports j87_6]
set_property PACKAGE_PIN M9 [get_ports j87_8]
set_property IOSTANDARD LVCMOS33 [get_ports {j87_6 j87_8}]
# map1c_f446_b1pb_s1m9u (11-27): J87-6 is USB D+ (pad 5, preset 1), as J55-4 was: DRIVE 8, SLOW, no FPGA pull (R36 1.5 kOhm D+ pull-up)
set_property DRIVE 8 [get_ports j87_6]
set_property SLEW SLOW [get_ports j87_6]
set_property PULLTYPE NONE [get_ports j87_6]
set_false_path -to [get_ports j87_6]
set_false_path -from [get_ports j87_6]
# map1c_f446_b1pb_s1m9 (11-27): J87-8 is S1, an input only (R5 1.5 kOhm pull-up on the breadboard row, so no FPGA pull)
set_property PULLTYPE NONE [get_ports j87_8]
set_false_path -from [get_ports j87_8]
# scratch (BENCH 14-0, 11-25): CAN TXD J87-5 K8, CAN RXD J87-7 L8, 10BASE-T RD J87-2 L10 (BENCH line 9: J87.5 K8, J87.7 L8, J87.2 L10)
set_property PACKAGE_PIN K8 [get_ports j87_cantx]
set_property PACKAGE_PIN L8 [get_ports j87_canrx]
set_property PACKAGE_PIN L10 [get_ports j87_rd]
set_property IOSTANDARD LVCMOS33 [get_ports {j87_cantx j87_canrx j87_rd}]
set_property DRIVE 8 [get_ports j87_cantx]
set_property SLEW SLOW [get_ports j87_cantx]
set_property PULLUP true [get_ports j87_canrx]
# map1c: J87-2 is S0 (bidirectional, chip P0), pull-up as S0 had on J55-5
set_property PULLUP true [get_ports j87_rd]
set_property DRIVE 8 [get_ports j87_rd]
set_property SLEW SLOW [get_ports j87_rd]
set_false_path -to [get_ports j87_rd]
set_false_path -to [get_ports j87_cantx]
set_false_path -from [get_ports {j87_canrx j87_rd}]
# USB D+ and D-: no FPGA pull-up. With it D+ rose against the host's 15 kOhm pull-down,
# both lines read high (SE1) and the hub saw no device; D- has its 1.5 kOhm on the board.
set_property PULLTYPE NONE [get_ports {j55_io[2] j55_io[3]}]

set_false_path -from [get_ports {j55_io[*]}]
set_false_path -to [get_ports {j55_io[*]}]
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]

# wrapper (BENCH 14-0b): J87-1 J9, J87-3 K9 (BENCH line 9)
set_property PACKAGE_PIN J9 [get_ports j87_1]
set_property PACKAGE_PIN K9 [get_ports j87_3]
set_property IOSTANDARD LVCMOS33 [get_ports {j87_1 j87_3}]
set_property DRIVE 8 [get_ports j87_3]
set_property SLEW SLOW [get_ports j87_3]
set_property PULLUP true [get_ports j87_1]
set_property PULLTYPE NONE [get_ports j87_3]
set_false_path -from [get_ports {j87_1 j87_3}]
set_false_path -to [get_ports j87_3]

# spwloop (2026-11-28): the SpaceWire Light peer runs on MMCM CLKOUT1 (60 MHz), asynchronous to the chip clock
# (CLKOUT0, 50 MHz); its crossings go through XPM FIFOs and synchronizers, and the line signals are
# asynchronous by design (the codec and the chip both synchronize their D/S inputs)
set_clock_groups -asynchronous -group [get_clocks -of_objects [get_pins u_mmcm/CLKOUT0]] -group [get_clocks -of_objects [get_pins u_mmcm/CLKOUT1]]
