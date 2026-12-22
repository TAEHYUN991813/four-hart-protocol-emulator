# Constraints for the hardening flow with the delay lines of P0 to P3 (src/pe_dly.v).
#
# Not used by src/config.json as it stands. To use it, set PNR_SDC_FILE and
# SIGNOFF_SDC_FILE to "dir::pe_dly.sdc" there (see the comment in that file and
# docs/dly.md, Hardening).
#
# The first part is the default constraint file of LibreLane 3.1.0.dev3
# (librelane/scripts/base.sdc, Apache-2.0, Efabless Corporation and the LibreLane
# authors), unchanged, because a user SDC replaces it. The second part takes the paths
# through the delay lines out of the timing analysis.

set clock_port __VIRTUAL_CLK__
if { [info exists ::env(CLOCK_PORT)] } {
    set port_count [llength $::env(CLOCK_PORT)]

    if { $port_count == "0" } {
        puts "\[WARNING] No CLOCK_PORT found. A dummy clock will be used."
    } elseif { $port_count != "1" } {
        puts "\[WARNING] Multi-clock files are not currently supported by the base SDC file. Only the first clock will be constrained."
    }

    if { $port_count > "0" } {
        set ::clock_port [lindex $::env(CLOCK_PORT) 0]
    }
}
set port_args [get_ports $clock_port]
puts "\[INFO] Using clock $clock_port…"
create_clock {*}$port_args -name $clock_port -period $::env(CLOCK_PERIOD)

set input_delay_value [expr $::env(CLOCK_PERIOD) * $::env(IO_DELAY_CONSTRAINT) / 100]
set output_delay_value [expr $::env(CLOCK_PERIOD) * $::env(IO_DELAY_CONSTRAINT) / 100]
puts "\[INFO] Setting output delay to: $output_delay_value"
puts "\[INFO] Setting input delay to: $input_delay_value"

set_max_fanout $::env(MAX_FANOUT_CONSTRAINT) [current_design]
if { [info exists ::env(MAX_TRANSITION_CONSTRAINT)] } {
    set_max_transition $::env(MAX_TRANSITION_CONSTRAINT) [current_design]
}
if { [info exists ::env(MAX_CAPACITANCE_CONSTRAINT)] } {
    set_max_capacitance $::env(MAX_CAPACITANCE_CONSTRAINT) [current_design]
} 

set clk_input [get_port $clock_port]
set clk_indx [lsearch [all_inputs] $clk_input]
set all_inputs_wo_clk [lreplace [all_inputs] $clk_indx $clk_indx ""]

#set rst_input [get_port resetn]
#set rst_indx [lsearch [all_inputs] $rst_input]
#set all_inputs_wo_clk_rst [lreplace $all_inputs_wo_clk $rst_indx $rst_indx ""]
set all_inputs_wo_clk_rst $all_inputs_wo_clk

# correct resetn
set clocks [get_clocks $clock_port]

set_input_delay $input_delay_value -clock $clocks $all_inputs_wo_clk_rst
set_output_delay $output_delay_value -clock $clocks [all_outputs]

if { ![info exists ::env(SYNTH_CLK_DRIVING_CELL)] } {
    set ::env(SYNTH_CLK_DRIVING_CELL) $::env(SYNTH_DRIVING_CELL)
}

set_driving_cell \
    -lib_cell [lindex [split $::env(SYNTH_DRIVING_CELL) "/"] 0] \
    -pin [lindex [split $::env(SYNTH_DRIVING_CELL) "/"] 1] \
    $all_inputs_wo_clk_rst

set_driving_cell \
    -lib_cell [lindex [split $::env(SYNTH_CLK_DRIVING_CELL) "/"] 0] \
    -pin [lindex [split $::env(SYNTH_CLK_DRIVING_CELL) "/"] 1] \
    $clk_input

set cap_load [expr $::env(OUTPUT_CAP_LOAD) / 1000.0]
puts "\[INFO] Setting load to: $cap_load"
set_load $cap_load [all_outputs]

puts "\[INFO] Setting clock uncertainty to: $::env(CLOCK_UNCERTAINTY_CONSTRAINT)"
set_clock_uncertainty $::env(CLOCK_UNCERTAINTY_CONSTRAINT) $clocks
# H7: hold uncertainty below the setup value. Hold compares launch and capture on the same edge,
# so cycle jitter cancels; skew is in the propagated clocks and OCV in the 5 % derate.
# 0.25 ns on every path left about 3,600 hold endpoints below 0.1 ns after CTS (fast corner census).
set_clock_uncertainty -hold 0.10 $clocks

puts "\[INFO] Setting clock transition to: $::env(CLOCK_TRANSITION_CONSTRAINT)"
set_clock_transition $::env(CLOCK_TRANSITION_CONSTRAINT) $clocks

puts "\[INFO] Setting timing derate to: $::env(TIME_DERATING_CONSTRAINT)%"
set_timing_derate -early [expr 1-[expr $::env(TIME_DERATING_CONSTRAINT) / 100.0]]
set_timing_derate -late [expr 1+[expr $::env(TIME_DERATING_CONSTRAINT) / 100.0]]

if { [info exists ::env(OPENLANE_SDC_IDEAL_CLOCKS)] && $::env(OPENLANE_SDC_IDEAL_CLOCKS) } {
    unset_propagated_clock [all_clocks]
} else {
    set_propagated_clock [all_clocks]
}


# ---- delay lines of P0 to P3 (src/pe_dly.v) ----
# A line that is switched on delays its pin on purpose, by up to 46 taps: more than a
# clock in every corner. Every such path enters the bypass multiplexer of its line
# (instance ...u_byp.dlyb) at A1; the bypassed path enters at A0 and stays constrained.
set_false_path -through [get_pins {*u_byp.dlyb/A1}]
# The calibration flip-flops sample the taps of their own chain one clock after an edge
# went in; the taps the edge has not reached are late by design.
set_false_path -through [get_pins {*u_dly.u_cal.*.dlyc1/X}]

# H6c-beta (panel A4, P-3): place-and-route only. The SRAM macros take their clock on long
# leaf nets whose routed RC moves their hold time by up to about 0.36 ns after routing
# (H6a), which the estimate before routing does not see. A hold guard on the macro clock
# pins alone makes the repair steps keep that much margin there, instead of a margin on
# every flip-flop. Signoff reads pe_dly.sdc without this guard.
# L4c: 0.45 -> 0.20. Since L3j each SRAM takes its clock from its own buf_16 sram_clkb placed
# at the A_CLK pin, so the long leaf net this guard covered is gone (L3j SRAM clock slew
# 0.038 ns). At 0.45 the PnR hold repair put about 5,300 delay cells in, part of them on the
# u_prog address path (about 2 ns of setup) and around the core 1 macros (congestion).
set_clock_uncertainty -hold 0.20 [get_pins -hierarchical {*u_sram*/A_CLK *u_sram*/A_BIST_CLK}]
# FX150DT6 (probe): u_capmem only, 0.20 -> 0.30. On fx150dt its A_CLK arrived 0.109 ns later after CTS
# (fast corner 1.109 -> 1.218 ns) and seven A_DIN holds ended at -0.047..-0.002 ns; the other macros kept positive hold.
set_clock_uncertainty -hold 0.30 [get_pins {u_capmem.u_sram/A_CLK u_capmem.u_sram/A_BIST_CLK}]
