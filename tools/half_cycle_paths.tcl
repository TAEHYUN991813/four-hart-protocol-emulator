# 배선 끝난 odb 와 SPEF 로 반주기(clk 상승-하강 edge 사이) 경로 수와 최악 slack 을 corner 하나에서 재는 OpenROAD 스크립트
#
# Called by tools/half_cycle_paths.sh. env: MCS_STA (post-PnR STA step folder), MCS_CORNER,
# MCS_LIBS (the run's libraries for the corner), MCS_ODB, MCS_SPEF, MCS_SDC, SCRIPTS_DIR.
# Prints one line per direction (rf: from a rising edge to a falling one, fr: the other way) and
# check (max setup, min hold):
#   HC <corner> <rf|fr> <max|min> <endpoints> <worst slack, ns, or - when there is none>
# The post-PnR STA reports keep only the 1000 worst paths per check type, so the half-cycle
# paths (the falling-edge flip-flops pin_x and the falling synchronizers) can be absent from
# them; hard_gate.py item 11 reads this file.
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
foreach {name a b} {rf -rise_from -fall_to fr -fall_from -rise_to} {
  foreach pd {max min} {
    set paths [find_timing_paths $a [all_clocks] $b [all_clocks] -path_delay $pd -group_path_count 1000000 -endpoint_path_count 1]
    set n [llength $paths]
    if { $n > 0 } { set w [format %.6f [get_property [lindex $paths 0] slack]] } else { set w - }
    puts [format "HC %s %s %s %d %s" $corner $name $pd $n $w]
  }
}
exit
