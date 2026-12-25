# 두 보드의 시험을 시작하고 VIO 합격 횟수와 프로토콜별 ILA 파형을 저장하는 Vivado 배치 스크립트
set B [expr {[info exists ::env(FPGA_BUILD)] ? $::env(FPGA_BUILD) : [file normalize [file join [file dirname [info script]] .. build]]}]
set OUT $B/ila_results
file mkdir $OUT
open_hw_manager
connect_hw_server -url localhost:3121 -allow_non_jtag

proc open_board {pat dev ltx} {
  set t [lsearch -inline [get_hw_targets] $pat]
  if {$t eq ""} { puts "NO_TARGET $pat [get_hw_targets]"; exit 1 }
  current_hw_target $t
  set_property PARAM.FREQUENCY 5000000 $t
  open_hw_target $t
  set d [lindex [get_hw_devices $dev*] 0]
  current_hw_device $d
  set_property PROBES.FILE $ltx $d
  set_property FULL_PROBES.FILE $ltx $d
  refresh_hw_device $d
  set ::last_open [list $pat $dev $ltx]
  return $d
}
proc vio_of {d} { return [lindex [get_hw_vios -of_objects $d] 0] }
proc set_run {d v} {
  # The debug-core read sometimes returns the VIO without probes (KD240, 2026-11-10,
  # about 1 in 3 opens); a fresh open of the target reads it correctly.
  for {set i 0} {$i < 3} {incr i} {
    set p [lindex [get_hw_probes -quiet -of_objects [vio_of $d] *vio_run*] 0]
    if {$p ne ""} break
    puts "VIO_REOPEN $d"
    close_hw_target
    after 3000
    set d [open_board {*}$::last_open]
  }
  if {$p eq ""} { puts "NO_VIO_PROBES $d"; exit 1 }
  set_property OUTPUT_VALUE $v $p
  commit_hw_vio $p
}
proc read_all {d name} {
  set vio [vio_of $d]
  refresh_hw_vio $vio
  foreach p [get_hw_probes -of_objects $vio] {
    if {[get_property TYPE $p] eq "vio_input"} {
      puts "VIO $name [get_property NAME $p] = [get_property INPUT_VALUE $p]"
    }
  }
}

set kd [open_board *XFL1RPGCSE5T* xck24 $B/kd240/kd240_peer.ltx]
set_run $kd 1
close_hw_target
set zc [open_board *37829* xczu7 $B/zcu104/zcu104_pe.ltx]
set_property PROGRAM.FILE $B/zcu104/zcu104_pe.bit $zc
program_hw_devices $zc
refresh_hw_device $zc
set_run $zc 0
after 100
set_run $zc 1
after 3000
read_all $zc zcu
after 2000
read_all $zc zcu

set ila [lindex [get_hw_ilas -of_objects $zc] 0]
foreach {name sec bit} {uart 02 0 spi 03 5 i2c 04 7} {
  reset_hw_ila $ila
  set pat [string repeat X [expr {7-$bit}]]0[string repeat X $bit]
  set_property CONTROL.TRIGGER_POSITION 512 $ila
  set_property TRIGGER_COMPARE_VALUE "eq8'h$sec" [get_hw_probes *section* -of_objects $ila]
  set_property TRIGGER_COMPARE_VALUE "eq8'b$pat" [get_hw_probes *pin_in* -of_objects $ila]
  run_hw_ila $ila
  wait_on_hw_ila -timeout 1 $ila
  set data [upload_hw_ila_data $ila]
  write_hw_ila_data -csv_file -force $OUT/zcu_$name.csv $data
  puts "ILA_OK zcu $name"
}
close_hw_target

set kd [open_board *XFL1RPGCSE5T* xck24 $B/kd240/kd240_peer.ltx]
read_all $kd kd240
set ila [lindex [get_hw_ilas -of_objects $kd] 0]
reset_hw_ila $ila
set_property CONTROL.TRIGGER_POSITION 512 $ila
set_property TRIGGER_COMPARE_VALUE "eq8'b0XXXXXXX" [get_hw_probes *pin_in* -of_objects $ila]
run_hw_ila $ila
wait_on_hw_ila -timeout 1 $ila
write_hw_ila_data -csv_file -force $OUT/kd240_i2c.csv [upload_hw_ila_data $ila]
puts "ILA_OK kd240 i2c"
close_hw_target
close_hw_manager
puts "ILA_TEST_DONE"
