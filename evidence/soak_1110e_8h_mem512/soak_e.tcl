# 1110e 비트(mem512, 섹션 1~15)로 두 보드 self test 를 몇 시간 계속 돌리며 10분마다 VIO 판정 값과 두 보드 ping 을 기록하는 밤샘 회귀 스크립트
set B /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/02_FPGA_BUILD
set Z $B/zcu104_mem_1110e
set HOURS [lindex $argv 0]
set STEP_S 600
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
puts "KD_PEER_RUN"
close_hw_target

set zc [open_board *37829* xczu7 $Z/zcu104_pe.ltx]
set_property PROGRAM.FILE $Z/zcu104_pe.bit $zc
program_hw_devices $zc
refresh_hw_device $zc
puts "PROGRAMMED $Z/zcu104_pe.bit"
set_run $zc 0
after 100
set_run $zc 1
after 3000
read_all $zc zcu
after 2000
read_all $zc zcu

proc vio_val {d name} {
  set vio [vio_of $d]
  refresh_hw_vio $vio
  return [get_property INPUT_VALUE [lindex [get_hw_probes -of_objects $vio *$name*] 0]]
}
proc ping_ok {ip} { return [expr {[catch {exec ping -c1 -W2 $ip}] == 0}] }
set t_end [expr {[clock seconds] + int($HOURS * 3600)}]
set prev 0
while {[clock seconds] < $t_end} {
  after [expr {$STEP_S * 1000}]
  if {[catch {
    set p [scan [vio_val $zc pass_count] %x]
    set f [scan [vio_val $zc fail_count] %x]
    set s [vio_val $zc section]
    set fs [vio_val $zc fail_section]; set fg [vio_val $zc fail_got]; set fw [vio_val $zc fail_want]
  } err]} { puts "SOAK [clock format [clock seconds] -format %H:%M] READ_ERR $err"; continue }
  puts "SOAK [clock format [clock seconds] -format %H:%M] pass=$p (+[expr {$p - $prev}]) fail=$f section=$s fail_section=$fs got=$fg want=$fw zcu_ping=[ping_ok <private address>] kd_ping=[ping_ok <address of kd240>]"
  flush stdout
  set prev $p
}
read_all $zc zcu
set_run $zc 0
close_hw_target
set kd [open_board *XFL1RPGCSE5T* xck24 $B/kd240/kd240_peer.ltx]
read_all $kd kd240
close_hw_target
close_hw_manager
puts "SOAK_DONE"
