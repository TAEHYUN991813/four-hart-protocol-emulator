# ZCU104 칩을 device 모드로 띄우고 VIO 로 응답 지연 N 을 바꿔 가며 KD240 host 통신 성공 횟수를 기록하는 Vivado 배치 스크립트
# Usage: vivado -mode batch -notrace -source skew_sweep.tcl -tclargs <out_dir> <repeats> [{proto mode ...}]
#   default protocol list: {i2c 1 spi 2}; the launcher SPI device is {spi 3}
#   env PE_BIT_DIR selects another build folder (zcu104_pe.bit and .ltx); default zcu104_dev
set B [file join [expr {[info exists ::env(FPGA_BUILD)] ? $::env(FPGA_BUILD) : [file normalize [file join [file dirname [info script]] .. build]]}] zcu104_dev]
if {[info exists env(PE_BIT_DIR)]} { set B $env(PE_BIT_DIR) }
set OUT [lindex $argv 0]
set REPS [lindex $argv 1]
set PROTOS {i2c 1 spi 2}
if {[llength $argv] > 2} { set PROTOS [lindex $argv 2] }
file mkdir $OUT
set log [open $OUT/sweep.tsv w]
puts $log "proto\tN\tok\treps\tfirst_error"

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
proc vread {name} {
  global vio
  refresh_hw_vio $vio
  return [get_property INPUT_VALUE [lindex [get_hw_probes -of_objects $vio *$name*] 0]]
}

foreach {proto mode} $PROTOS {
  vset vio_run 0
  vset vio_gpi 00
  vset vio_mode $mode
  after 100
  vset vio_run 1
  after 1500
  puts "LOAD $proto pass=[vread pass_count] fail=[vread fail_count] section=[vread section]"
  for {set n 0} {$n < 32} {incr n} {
    vset vio_gpi [format %02X $n]
    after 50
    if {[catch {exec env -u LD_LIBRARY_PATH timeout 300 ssh kd240 "sudo python3 /tmp/pe_xfer.py $proto $REPS $n"} r]} { set r "XFER $proto ERR $r" }
    regexp {ok (\d+)/(\d+) ?(.*)} $r -> ok reps first
    if {![info exists ok]} { set ok -1; set reps $REPS; set first $r }
    puts "SWEEP $proto N=$n ok=$ok/$reps $first"
    puts $log "$proto\t$n\t$ok\t$reps\t$first"
    flush $log
    unset -nocomplain ok
  }
}
vset vio_run 0
close $log
puts "SWEEP_END"
