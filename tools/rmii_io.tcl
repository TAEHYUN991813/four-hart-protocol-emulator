# 배선 끝난 odb 와 SPEF 로 RMII 출력 포트의 PHY setup/hold 창(출력 지연 max/min)을 corner 하나에서 재는 OpenROAD 스크립트
#
# Called by tools/rmii_io.sh. env: MCS_STA (post-PnR STA step folder), MCS_CORNER,
# MCS_LIBS (the run's libraries for the corner), MCS_ODB, MCS_SPEF, MCS_SDC, SCRIPTS_DIR,
# RIO_PORTS (output ports), RIO_MAX and RIO_MIN (output delay, ns, relative to clk).
# The signoff SDC gives every output one set_output_delay (max only); this replaces it on the
# RMII ports with the PHY window: max = setup of the PHY + board skew, min = -(hold + board
# skew) (TI DP83848C SNLS266E T2.26.2 setup 4 ns min, T2.26.3 hold 2 ns min; RMII Spec 1.2
# 7.4). Prints per port and check (max: setup, min: hold)
#   RIO <corner> <port> <max|min> <slack ns or -> <arrival ns or -> <startpoint or -> <Q net or ->
# hard_gate.py item 12 reads the lines.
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

set ports [get_ports $::env(RIO_PORTS)]
set_output_delay -clock [get_clocks $::env(CLOCK_PORT)] -max $::env(RIO_MAX) $ports
set_output_delay -clock [get_clocks $::env(CLOCK_PORT)] -min $::env(RIO_MIN) $ports
foreach port $::env(RIO_PORTS) {
  foreach pd {max min} {
    set path [find_timing_paths -to [get_ports $port] -path_delay $pd -group_path_count 1 -endpoint_path_count 1]
    if { $path eq {} } {
      puts [format "RIO %s %s %s - - - -" $corner $port $pd]
      continue
    }
    set sp [get_property $path startpoint]
    set q -
    # an input port as startpoint has no cell (catch); a register gives its output net
    if { ![catch {get_cells -of_objects $sp} c] && $c ne {} } {
      foreach op [get_pins -quiet -of_objects $c -filter "direction==output"] {
        set n [get_nets -quiet -of_objects $op]
        if { $n ne {} } { set q [get_full_name $n]; break }
      }
    }
    puts [format "RIO %s %s %s %.6f %.6f %s %s" $corner $port $pd [get_property $path slack] \
            [get_property [lindex [get_property $path points] end] arrival] [get_full_name $sp] $q]
  }
}
exit
