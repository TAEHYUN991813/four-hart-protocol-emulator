## KD240 host bit: Pmod J2 pin 1 3 5 7 2 4 6 8 = chip P0 to P7 (same PACKAGE_PIN as kd240_peer.xdc)
set_property PACKAGE_PIN E9  [get_ports {pe_pin_io[0]}]
set_property PACKAGE_PIN F13 [get_ports {pe_pin_io[1]}]
set_property PACKAGE_PIN E12 [get_ports {pe_pin_io[2]}]
set_property PACKAGE_PIN D10 [get_ports {pe_pin_io[3]}]
set_property PACKAGE_PIN D9  [get_ports {pe_pin_io[4]}]
set_property PACKAGE_PIN D13 [get_ports {pe_pin_io[5]}]
set_property PACKAGE_PIN C13 [get_ports {pe_pin_io[6]}]
set_property PACKAGE_PIN C10 [get_ports {pe_pin_io[7]}]
set_property IOSTANDARD LVCMOS33 [get_ports {pe_pin_io[*]}]
set_property DRIVE 8 [get_ports {pe_pin_io[*]}]
set_property SLEW SLOW [get_ports {pe_pin_io[*]}]
set_property PULLUP true [get_ports {pe_pin_io[*]}]

set_false_path -from [get_ports {pe_pin_io[*]}]
set_false_path -to [get_ports {pe_pin_io[*]}]

## the 300 MHz sampling clock only observes the controller signals; ext_spi_clk is asynchronous to the AXI clock
set_clock_groups -asynchronous -group [get_clocks clk_pl_0] -group [get_clocks -of_objects [get_pins u_mmcm/CLKOUT0]] \
    -group [get_clocks -of_objects [get_pins u_mmcm/CLKOUT1]]
## the pads also feed the ILA sampler, so the Quad SPI IOB registers cannot sit in the IOB
set_property IOB FALSE [get_cells -hier -filter {NAME =~ u_bd/axi_quad_spi_0/* && IOB == TRUE}]
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]
