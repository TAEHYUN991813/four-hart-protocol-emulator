# ZCU104 칩을 spi_device(N=8)로 띄우고 KD240 에서 spi-xilinx 원본/수정판 모듈의 잔류 회복 시험을 차례로 실행하는 Vivado 배치 스크립트
# Usage: vivado -mode batch -notrace -source drvfix_run.tcl -tclargs <out_dir> <module list, e.g. "stock /tmp/spi-xilinx-fix.ko stock">
#   or runs with full argument lists: "/tmp/spi-xilinx-fix.ko,soak,1500,3,1;stock,soak,1500,3,1"
set B [file join [expr {[info exists ::env(FPGA_BUILD)] ? $::env(FPGA_BUILD) : [file normalize [file join [file dirname [info script]] .. build]]}] zcu104_dev]
set OUT [lindex $argv 0]
set MODS [lindex $argv 1]
# "a,b,c;d,e" = runs separated by ";", arguments by ","; plain "x y z" = one module per word (5 8 seed added)
if {[string first ";" $MODS] >= 0 || [string first "," $MODS] >= 0} {
  set runs {}
  foreach r [split $MODS ";"] { if {[string trim $r] ne ""} { lappend runs [string map {"," " "} [string trim $r]] } }
  set MODS $runs
}
file mkdir $OUT
set log [open $OUT/drvfix.txt w]
open_hw_manager
connect_hw_server -url localhost:3121 -allow_non_jtag
set t [lsearch -inline [get_hw_targets] *37829*]
if {$t eq ""} { puts "NO_TARGET [get_hw_targets]"; exit 1 }
current_hw_target $t
set_property PARAM.FREQUENCY 5000000 $t
open_hw_target $t
set d [lindex [get_hw_devices xczu7*] 0]
current_hw_device $d
set_property PROBES.FILE $B/zcu104_pe.ltx $d
set_property FULL_PROBES.FILE $B/zcu104_pe.ltx $d
set_property PROGRAM.FILE $B/zcu104_pe.bit $d
program_hw_devices $d
refresh_hw_device $d
set vio [lindex [get_hw_vios -of_objects $d] 0]
proc vset {name v} {
  global vio
  set p [lindex [get_hw_probes -of_objects $vio *$name*] 0]
  set_property OUTPUT_VALUE $v $p
  commit_hw_vio $p
}
vset vio_run 0
vset vio_gpi 08
vset vio_mode 2
after 100
vset vio_run 1
after 1500
set i 0
foreach m $MODS {
  set envs {}
  set args {}
  foreach w $m { if {[string first "=" $w] > 0} { lappend envs $w } else { lappend args $w } }
  set m $args
  if {[catch {exec env -u LD_LIBRARY_PATH timeout 1200 ssh kd240 "sudo env $envs SOAK_BATCH=[expr {[info exists ::env(SOAK_BATCH)] ? $::env(SOAK_BATCH) : 0}] SOAK_TRACE=[expr {[info exists ::env(SOAK_TRACE)] ? $::env(SOAK_TRACE) : 0}] python3 /tmp/drvfix_test.py [expr {[llength $m] > 1 ? $m : "$m 5 8 [incr i]"}]"} r]} { set r "DRVFIX ERR $m $r" }
  puts "RUN [string map {"\n" " ;; "} $r]"
  puts $log $r
  flush $log
}
vset vio_run 0
close $log
puts "DRVFIX_END"
