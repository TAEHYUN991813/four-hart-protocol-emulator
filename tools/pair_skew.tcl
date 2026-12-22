# 배선 끝난 odb 와 SPEF 로 출처 장치별 flip-flop 에서 출력 포트까지의 최대/최소 도착 시각을 corner 하나에서 재는 OpenROAD 스크립트
#
# Called by tools/pair_skew.sh. env: MCS_STA (post-PnR STA step folder), MCS_CORNER,
# MCS_LIBS (the run's libraries for the corner), MCS_ODB, MCS_SPEF, MCS_SDC, SCRIPTS_DIR,
# PS_SOURCES (space separated entries name=prefix[,prefix...]=instance[,instance...]),
# PS_PORTS (output ports, space separated).
# A source is the set of registers with an output pin on a net whose name starts with one of
# its prefixes (instances of the flat netlist are _NNNNN_, their Q nets keep the hierarchical
# name, e.g. _60134_ .Q(u_usb.b[1])) or named in its instance list (tools/pair_skew_src.py:
# the registers of the unit's file that lost the name). The registers are split by the clk
# edge that triggers them (all_registers -fall_clock) and paths are taken with -from those
# registers, never -through. Prints
#   SRC <corner> <name> <registers on the rising edge> <on the falling edge>
#   PS <corner> <name> <r|f> <port> <rise|fall> <max|min> <arrival ns or -> <startpoint or -> <Q net or ->
#   UN <corner> <port> <register> <Q net>
# one PS line per source, launch edge with at least one register, port, transition at the
# port and path delay ("-": no path), and one UN line per register in the fan-in of a port
# whose Q net has no name (_NNNNN_ or netNNN) and which no source holds. hard_gate.py item 7
# pairs the PS lines; a UN line makes the pair of its port MISSING.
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

# register name -> name of the net on its output pin (Q or Q_N)
set qnet [dict create]
foreach p [all_registers -output_pins] {
  set n [get_nets -quiet -of_objects $p]
  if { $n eq {} } { continue }
  set c [get_full_name [get_cells -of_objects $p]]
  set nn [get_full_name $n]
  if { ![dict exists $qnet $c] } { dict set qnet $c {} }
  dict lappend qnet $c $nn
}

set fall [dict create]
foreach c [all_registers -fall_clock [all_clocks] -cells] { dict set fall [get_full_name $c] 1 }

set held [dict create]
foreach src $::env(PS_SOURCES) {
  lassign [split $src =] name pres insts
  set listed [dict create]
  foreach c [split $insts ,] { dict set listed $c 1 }
  set regs [dict create r {} f {}]
  set rq [dict create]
  dict for {c nets} $qnet {
    set hit [dict exists $listed $c]
    foreach nn $nets {
      foreach pre [split $pres ,] { if { [string first $pre $nn] == 0 } { set hit 1 } }
    }
    if { $hit } {
      dict lappend regs [expr {[dict exists $fall $c] ? "f" : "r"}] $c
      dict set rq $c [lindex $nets 0]
      dict set held $c 1
    }
  }
  puts [format "SRC %s %s %d %d" $corner $name [llength [dict get $regs r]] [llength [dict get $regs f]]]
  foreach e {r f} {
    if { [dict get $regs $e] eq {} } { continue }
    set cells [get_cells [dict get $regs $e]]
    foreach port $::env(PS_PORTS) {
      foreach tr {rise fall} {
        foreach pd {max min} {
          set paths [find_timing_paths -from $cells -${tr}_to [get_ports $port] -path_delay $pd \
                       -group_path_count 20 -endpoint_path_count 20]
          set best {}
          foreach path $paths {
            # arrival at the port: the last point of the path (a path end has no arrival property)
            set a [get_property [lindex [get_property $path points] end] arrival]
            if { $best eq {} || ($pd eq "max" && $a > [lindex $best 0]) || ($pd eq "min" && $a < [lindex $best 0]) } {
              set sp [get_property $path startpoint]
              set best [list $a [get_full_name $sp] [get_full_name [get_cells -of_objects $sp]]]
            }
          }
          if { $best eq {} } {
            puts [format "PS %s %s %s %s %s %s - - -" $corner $name $e $port $tr $pd]
          } else {
            lassign $best a sp c
            set q [expr {[dict exists $rq $c] ? [dict get $rq $c] : "?"}]
            puts [format "PS %s %s %s %s %s %s %.6f %s %s" $corner $name $e $port $tr $pd $a $sp $q]
          }
        }
      }
    }
  }
}

# unnamed registers in the fan-in of the ports that no source holds
foreach port $::env(PS_PORTS) {
  foreach c [get_cells -quiet -of_objects [get_fanin -to [get_ports $port] -startpoints_only -flat]] {
    set c [get_full_name $c]
    if { ![dict exists $qnet $c] || [dict exists $held $c] } { continue }
    set nn [lindex [dict get $qnet $c] 0]
    if { [regexp {^(_[0-9]+_|net[0-9]+)$} $nn] } {
      puts [format "UN %s %s %s %s" $corner $port $c $nn]
    }
  }
}
exit
