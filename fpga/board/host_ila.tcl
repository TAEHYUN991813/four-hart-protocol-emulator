# ZCU104 칩 device 의 응답 지연 N 을 바꿔 가며 KD240 host 쪽 300 MHz ILA 로 한 transaction 의 핀 파형을 저장하는 Vivado 배치 스크립트
# Usage: vivado -mode batch -notrace -source host_ila.tcl -tclargs <out_dir>
set B [expr {[info exists ::env(FPGA_BUILD)] ? $::env(FPGA_BUILD) : [file normalize [file join [file dirname [info script]] .. build]]}]
set OUT [lindex $argv 0]
file mkdir $OUT
open_hw_manager
connect_hw_server -url localhost:3121 -allow_non_jtag

proc open_board {pat dev ltx {bit ""}} {
  set t [lsearch -inline [get_hw_targets] $pat]
  if {$t eq ""} { puts "NO_TARGET $pat [get_hw_targets]"; exit 1 }
  current_hw_target $t
  set_property PARAM.FREQUENCY 5000000 $t
  open_hw_target $t
  set d [lindex [get_hw_devices $dev*] 0]
  current_hw_device $d
  set_property PROBES.FILE $ltx $d
  set_property FULL_PROBES.FILE $ltx $d
  if {$bit ne ""} { set_property PROGRAM.FILE $bit $d; program_hw_devices $d }
  refresh_hw_device $d
  return $d
}
proc vset {d name v} {
  set vio [lindex [get_hw_vios -of_objects $d] 0]
  set p [lindex [get_hw_probes -of_objects $vio *$name*] 0]
  set_property OUTPUT_VALUE $v $p
  commit_hw_vio $p
}

# Program the chip once; mode and N are changed through VIO afterwards.
set zc [open_board *37829* xczu7 $B/zcu104_dev/zcu104_pe.ltx $B/zcu104_dev/zcu104_pe.bit]
close_hw_target

# proto mode trigger(pad, drv) and N list
foreach {proto mode pad drv cmd nlist} {
  spi 2 "eq8'bXX0XXXXX" "eq8'bXXXXXXXX" spiread {0 8 14 15 16 17}
  i2c 1 "eq8'b01XXXXXX" "eq8'b1XXXXXXX" i2cwrite {0 12 24 25 26}
} {
  open_board *37829* xczu7 $B/zcu104_dev/zcu104_pe.ltx
  set zc [current_hw_device]
  vset $zc vio_run 0
  vset $zc vio_gpi 00
  vset $zc vio_mode $mode
  after 100
  vset $zc vio_run 1
  after 1500
  close_hw_target
  foreach n $nlist {
    open_board *37829* xczu7 $B/zcu104_dev/zcu104_pe.ltx
    vset [current_hw_device] vio_gpi [format %02X $n]
    close_hw_target
    set kd [open_board *XFL1RPGCSE5T* xck24 $B/kd240_host/kd240_host.ltx]
    set ila [lindex [get_hw_ilas -of_objects $kd] 0]
    reset_hw_ila $ila
    set_property CONTROL.TRIGGER_POSITION 2048 $ila
    set_property TRIGGER_COMPARE_VALUE $pad [get_hw_probes *smp_pad_q* -of_objects $ila]
    set_property TRIGGER_COMPARE_VALUE $drv [get_hw_probes *smp_drv_q* -of_objects $ila]
    run_hw_ila $ila
    after 300
    if {[catch {exec env -u LD_LIBRARY_PATH timeout 30 ssh kd240 "sudo python3 /tmp/pe_xfer.py $cmd 1"} r]} { set r "ERR $r" }
    wait_on_hw_ila -timeout 1 $ila
    set st [get_property STATUS.CORE_STATUS $ila]
    if {$st eq "WAITING FOR TRIGGER"} {
      puts "CAP $proto N=$n NO_TRIGGER ($r)"
    } else {
      write_hw_ila_data -csv_file -force $OUT/${proto}_N$n.csv [upload_hw_ila_data $ila]
      puts "CAP $proto N=$n saved ($r)"
    }
    close_hw_target
  }
}
open_board *37829* xczu7 $B/zcu104_dev/zcu104_pe.ltx
vset [current_hw_device] vio_run 0
puts "HOST_ILA_END"
