## KR260 chip bit, implementation only: debug hub on CFGMCLK (VIO stays readable without the 25 MHz carrier clock)
## JTAG TCK must stay at or below CFGMCLK / 2.5 (42.5 MHz worst case / 2.5 = 17 MHz); the default 15 MHz is inside
set_property C_CLK_INPUT_FREQ_HZ 50000000 [get_debug_cores dbg_hub]
set_property C_ENABLE_CLK_DIVIDER false [get_debug_cores dbg_hub]
set_property C_USER_SCAN_CHAIN 1 [get_debug_cores dbg_hub]
connect_debug_port dbg_hub/clk [get_nets clk_cfg]
