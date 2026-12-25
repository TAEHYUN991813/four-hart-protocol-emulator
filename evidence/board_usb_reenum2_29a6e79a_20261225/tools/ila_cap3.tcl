# [ila_cap3: ila_cap2 와 같고 CSV 옆에 ILA 원본(.ila)도 남김, 11-27 게시용 그림] Jane 시연 비트 ILA 캡처(ila_cap.tcl 사본, 37829 케이블만 열고, 트리거 위치를 ILA_POS 환경 변수로 받음)
# usage: vivado -mode batch -source ila_cap.tcl -tclargs <ltx> <csv> <mode> [probe value ...]
#   mode = list : probe 이름과 폭만 출력
#   mode = now  : 즉시 트리거
#   mode = trig : 뒤의 probe/value 쌍을 AND 트리거로 걸고 ARMED 를 찍은 뒤 최대 10 분 기다림
set ltx  [lindex $argv 0]
set csv  [lindex $argv 1]
set mode [lindex $argv 2]
open_hw_manager
connect_hw_server -url localhost:3121
set d ""
# ZCU_CABLE: hw_target pattern (default *37829*, the first ZCU104); exactly one target must match,
# so with two boards plugged in nothing is ever opened on the wrong one
set pat [expr {[info exists ::env(ZCU_CABLE)] ? $::env(ZCU_CABLE) : "*37829*"}]
puts "JTAG_TARGETS [get_hw_targets]"
if {[llength [get_hw_targets $pat]] != 1} { puts "CABLE_NOT_ONE pattern $pat matched [llength [get_hw_targets $pat]]"; exit 5 }
foreach t [get_hw_targets $pat] {
  open_hw_target $t
  set d [lindex [get_hw_devices xczu7*] 0]
  if {$d ne ""} { break }
  close_hw_target $t
}
current_hw_device $d
set_property PROBES.FILE $ltx $d
refresh_hw_device -update_hw_probes true $d
set ila [lindex [get_hw_ilas -of_objects $d] 0]
puts "ILA $ila DEPTH [get_property CONTROL.DATA_DEPTH $ila]"
if {$mode eq "list"} {
  foreach p [get_hw_probes -of_objects $ila] { puts "PROBE [get_property NAME $p] WIDTH [get_property WIDTH $p]" }
  puts ILA_LIST_DONE
  exit 0
}
if {$mode eq "now"} {
  run_hw_ila -trigger_now $ila
} else {
  set_property CONTROL.TRIGGER_POSITION [expr {[info exists ::env(ILA_POS)] ? $::env(ILA_POS) : 256}] $ila
  foreach {pn pv} [lrange $argv 3 end] {
    # name + width: a value of another width means the probe is not the one meant (the ilax bit
    # renamed the J55 pads to pad_in_1; pad_in is one bit there), so stop instead of arming it
    set hp [get_hw_probes $pn -of_objects $ila]
    if {[llength $hp] != 1} { puts "ILA_PROBE_MISSING $pn"; exit 4 }
    if {[regexp {^[a-z]+([0-9]+)'} $pv -> vw] && $vw != [get_property WIDTH $hp]} {
      puts "ILA_PROBE_WIDTH_MISMATCH $pn width [get_property WIDTH $hp], value $pv"; exit 4
    }
    set_property TRIGGER_COMPARE_VALUE $pv $hp
  }
  catch {set_property CONTROL.TRIGGER_CONDITION AND $ila}
  run_hw_ila $ila
}
puts ARMED
flush stdout
set t0 [clock seconds]
while {[clock seconds] - $t0 < 600} {
  if {[get_property STATUS.CORE_STATUS $ila] ne "WAITING FOR TRIGGER" && [get_property STATUS.CORE_STATUS $ila] ne "PRE-TRIGGER"} { break }
  after 500
}
puts "STATUS [get_property STATUS.CORE_STATUS $ila]"
if {[string match "*WAITING*" [get_property STATUS.CORE_STATUS $ila]]} { puts ILA_NO_TRIGGER; exit 3 }
wait_on_hw_ila -timeout 1 $ila
set data [upload_hw_ila_data $ila]
write_hw_ila_data -csv_file -force $csv $data
# ila_cap3 (11-27, sub2): also the native ILA archive beside the CSV, opened later in the Vivado GUI for the board figures
write_hw_ila_data -force [file rootname $csv].ila $data
puts "ILA_ARCHIVE [file rootname $csv].ila"
puts ILA_DONE
