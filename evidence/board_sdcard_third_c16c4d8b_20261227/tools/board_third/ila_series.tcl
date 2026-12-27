# 보드 시험이 도는 동안 요청 파일이 생길 때마다 칩의 핀을 한 번 캡처하는 스크립트 (케이블과 ILA 는 ila_cap2.tcl 과 같음, Vivado 는 한 번만 띄움)
# usage: vivado -mode batch -source ila_series.tcl -tclargs <ltx> <folder>
#   <folder>/ready       written when the ILA is found and set
#   <folder>/<row>.req   asks for <row>.csv; then it is renamed to <row>.done, or to <row>.failed if no trigger came in 5 s
#   <folder>/<row>_long.req   the same with another trigger, see below
#   <folder>/stop        ends the script; without it the script ends after one hour
# Trigger: CS of the card (P3, wire S3 = pad_in bit 4 of the board, not bit 3 of the chip) rises, which the host does behind every block. 16000 of the 16384 samples (20 ns each) lie before
# it: the last 320 us of the transfer. Behind the 512 data bytes come about 0.1 ms with the CRC16 and its check, so about 0.2 ms of data bytes are seen.
# Trigger of <row>_long: P7 of the chip (uio_out bit 7, which leads to no wire of the board) rises: the meter in hart 3 (fw/sd_card1_meter.pe) does that behind
# a pause of more than 1.9 us in the middle of a block. 8192 samples lie before it. One such pause is expected in 20 ms; a capture at any moment would show one in about 60 tries.
set ltx [lindex $argv 0]
set dir [lindex $argv 1]
open_hw_manager
connect_hw_server -url localhost:3121
set pat [expr {[info exists ::env(ZCU_CABLE)] ? $::env(ZCU_CABLE) : "*37829*"}]
if {[llength [get_hw_targets $pat]] != 1} { puts "CABLE_NOT_ONE pattern $pat matched [llength [get_hw_targets $pat]]"; exit 5 }
open_hw_target [get_hw_targets $pat]
set d [lindex [get_hw_devices xczu7*] 0]
current_hw_device $d
set_property PROBES.FILE $ltx $d
refresh_hw_device -update_hw_probes true $d
set ila [lindex [get_hw_ilas -of_objects $d] 0]
set hp [get_hw_probes pad_in -of_objects $ila]
set ho [get_hw_probes uio_out -of_objects $ila]
foreach p [list $hp $ho] { if {[llength $p] != 1 || [get_property WIDTH $p] != 8} { puts "ILA_PROBE_MISSING pad_in or uio_out"; exit 4 } }
catch {set_property CONTROL.TRIGGER_CONDITION AND $ila}
close [open $dir/ready w]
puts "SERIES_READY $ila depth [get_property CONTROL.DATA_DEPTH $ila]"
flush stdout

proc capture {ila csv} {
  set long [string match *_long.csv $csv]
  set_property CONTROL.TRIGGER_POSITION [expr {$long ? 8192 : 16000}] $ila
  set_property TRIGGER_COMPARE_VALUE [expr {$long ? "eq8'bXXXXXXXX" : "eq8'bXXXRXXXX"}] $::hp
  set_property TRIGGER_COMPARE_VALUE [expr {$long ? "eq8'bRXXXXXXX" : "eq8'bXXXXXXXX"}] $::ho
  run_hw_ila $ila
  set t0 [clock seconds]
  while {[get_property STATUS.CORE_STATUS $ila] in {"WAITING FOR TRIGGER" "PRE-TRIGGER"}} {
    if {[clock seconds] - $t0 > 5} { catch {run_hw_ila -trigger_now $ila; wait_on_hw_ila -timeout 1 $ila}; return 0 }     ;# do not leave it armed
    after 50
  }
  wait_on_hw_ila -timeout 1 $ila
  write_hw_ila_data -csv_file -force $csv [upload_hw_ila_data $ila]
  return 1
}
set begin [clock seconds]
while {![file exists $dir/stop] && [clock seconds] - $begin < 3600} {
  foreach req [lsort [glob -nocomplain -directory $dir *.req]] {
    set row [file rootname $req]
    if {[catch {capture $ila $row.csv} ok]} { puts "SERIES_ERROR $ok"; set ok 0 }
    set how [expr {$ok ? "done" : "failed"}]
    file rename -force $req $row.$how
    puts "SERIES [file tail $row] $how [clock format [clock seconds] -format %T]"
    flush stdout
  }
  after 100
}
puts SERIES_END
