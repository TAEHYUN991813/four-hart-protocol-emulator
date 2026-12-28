# KD240 USB 시험용 사본(sub2 12-26): 원본 kd240_chip/runners/axi_server.tcl 에서 ILA 트리거를 여러 프로브의 AND 로 걸 수 있게 한 것만 다름
# 여분 KD240 용 사본(xck24, 케이블 <JTAG cable serial>). 원본: kr260/axi_server.tcl
# KR260 칩 비트의 jtag_axi 를 TCP 소켓(localhost)으로 내주는 Vivado batch 서버: 'rd <off>' / 'wr <off> <val>' / 'quit' 한 줄씩 받아 AXI 읽기·쓰기를 하고 결과를 돌려줌(비트는 이미 올라 있어야 함, 적재하지 않음)
# usage: vivado -mode batch -source axi_server.tcl -tclargs <ltx> [port, default 45790]
#   env KR260_CABLE: full cable serial (default <JTAG cable serial>); exactly one target must match and hold an xck26
set ltx [lindex $argv 0]
set port [expr {[llength $argv] > 1 ? [lindex $argv 1] : 45790}]
set ser [expr {[info exists ::env(KR260_CABLE)] ? $::env(KR260_CABLE) : "<JTAG cable serial>"}]
open_hw_manager
connect_hw_server -url localhost:3121
set ts [get_hw_targets "*/xilinx_tcf/Xilinx/$ser*"]
if {[llength $ts] != 1} { puts "KR260_CABLE_NOT_ONE serial $ser matched [llength $ts]"; exit 5 }
open_hw_target [lindex $ts 0]
set d [lindex [get_hw_devices xck24*] 0]
if {$d eq ""} { puts "KR260_NO_XCK26"; exit 6 }
current_hw_device $d
set_property PROBES.FILE $ltx $d
refresh_hw_device $d
set ::axi [lindex [get_hw_axis -of_objects $d] 0]
if {$::axi eq ""} { puts "KR260_NO_AXI"; exit 8 }
reset_hw_axi $::axi
create_hw_axi_txn txr $::axi -type read -address 0x0 -len 1
create_hw_axi_txn txw $::axi -type write -address 0x0 -len 1 -data 00000000
proc axi_rd {off} {
  set_property CMD.ADDR [format 0x%08X $off] [get_hw_axi_txns txr]
  run_hw_axi -quiet [get_hw_axi_txns txr]
  return [get_property DATA [get_hw_axi_txns txr]]
}
proc axi_wr {off val} {
  set_property CMD.ADDR [format 0x%08X $off] [get_hw_axi_txns txw]
  set_property DATA [format %08X [expr {$val & 0xFFFFFFFF}]] [get_hw_axi_txns txw]
  run_hw_axi -quiet [get_hw_axi_txns txw]
  return ok
}
set ::ila [lindex [get_hw_ilas -of_objects $d] 0]
proc ila_arm {pos args} {
  set_property CONTROL.TRIGGER_POSITION $pos $::ila
  foreach p [get_hw_probes -of_objects $::ila] { catch {set_property TRIGGER_COMPARE_VALUE eq[get_property WIDTH $p]'h[string repeat X [expr {([get_property WIDTH $p]+3)/4}]] $p} }
  foreach {probe val} $args {
    set hp [get_hw_probes $probe -of_objects $::ila]
    if {[llength $hp] != 1} { return "err no probe $probe" }
    set_property TRIGGER_COMPARE_VALUE $val $hp
  }
  catch {set_property CONTROL.TRIGGER_CONDITION AND $::ila}
  run_hw_ila $::ila
  return "armed [get_property STATUS.CORE_STATUS $::ila]"
}
proc ila_get {csv} {
  set t0 [clock seconds]
  while {[clock seconds] - $t0 < 20 && [string match "*WAITING*" [get_property STATUS.CORE_STATUS $::ila]]} { after 200 }
  if {[string match "*WAITING*" [get_property STATUS.CORE_STATUS $::ila]]} { return "ILA_NO_TRIGGER" }
  wait_on_hw_ila -timeout 1 $::ila
  set data [upload_hw_ila_data $::ila]
  write_hw_ila_data -csv_file -force $csv $data
  write_hw_ila_data -force [file rootname $csv].ila $data
  return ILA_DONE
}
proc serve {ch addr p} { fconfigure $ch -buffering line -translation lf; fileevent $ch readable [list onread $ch] }
proc onread {ch} {
  if {[gets $ch line] < 0} { close $ch; return }
  set w [split [string trim $line]]
  if {[catch {
    switch -- [lindex $w 0] {
      rd   { puts $ch [axi_rd [lindex $w 1]] }
      wr   { puts $ch [axi_wr [lindex $w 1] [lindex $w 2]] }
      arm  { puts $ch [ila_arm [lindex $w 1] {*}[lrange $w 2 end]] }
      ilaget { puts $ch [ila_get [lindex $w 1]] }
      quit { puts $ch bye; close $ch; set ::done 1 }
      default { puts $ch "err unknown" }
    }
  } e]} { catch {puts $ch "err $e"} }
}
socket -server serve -myaddr 127.0.0.1 $port
puts "AXI_SERVER_READY port $port target $ts id [axi_rd 0x0C]"
flush stdout
vwait ::done
puts AXI_SERVER_END
