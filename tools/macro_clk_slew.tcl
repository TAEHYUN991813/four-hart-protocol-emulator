# 배선 끝난 odb 와 SPEF 로 SRAM 매크로 clock 핀의 slew 를 corner 하나에서 직접 재는 OpenROAD 스크립트
#
# Called by tools/macro_clk_slew.sh. env: MCS_STA (post-PnR STA step folder), MCS_CORNER,
# MCS_LIBS (the run's libraries for the corner), MCS_ODB, MCS_SPEF, MCS_SDC, SCRIPTS_DIR.
# Prints one line per macro pin A_CLK and A_BIST_CLK:
#   MCLK <corner> <pin> <max of rise and fall slew, ns> <clocks at the pin, comma separated, or ->
# The post-PnR STA reports keep only the 1000 worst paths per check type, so a macro whose
# paths all have large slack is absent from max.rpt and min.rpt; hard_gate.py item 5 reads
# this file for every macro clock pin.
set corner $::env(MCS_CORNER)
set envs [glob -nocomplain $::env(MCS_STA)/$corner/_env*.tcl]
if { [llength $envs] != 1 } {
  puts "ERROR: [llength $envs] _env*.tcl files in $::env(MCS_STA)/$corner"
  exit 1
}
set ::env(_TCL_ENV_IN) [lindex $envs 0]
set scripts $::env(SCRIPTS_DIR)
source $::env(_TCL_ENV_IN)
set ::env(SCRIPTS_DIR) $scripts
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl

set ::env(_LIB_CORNER_0) [concat $corner $::env(MCS_LIBS)]
set ::env(_SDC_IN) $::env(MCS_SDC)
set ::env(_PNR_EXCLUDED_CELLS) ""
set ::env(CURRENT_ODB) $::env(MCS_ODB)
read_current_odb
read_spef $::env(MCS_SPEF)
set_propagated_clock [all_clocks]
foreach p [concat [get_pins -hierarchical */A_CLK] [get_pins -hierarchical */A_BIST_CLK]] {
  set s [expr {max([get_property $p slew_max_rise], [get_property $p slew_max_fall])}]
  set clks {}
  foreach k [get_property $p clocks] { lappend clks [get_full_name $k] }
  if { $clks eq {} } { set clks - } else { set clks [join $clks ,] }
  puts [format "MCLK %s %s %.6f %s" $corner [get_full_name $p] $s $clks]
}
exit
