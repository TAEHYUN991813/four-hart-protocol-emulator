# ZCU104 칩 쪽 ILA(50 MHz, 16k 샘플)로 KD240 host 거래 동안 칩 핀(pin_in, pin_out, pin_oe)을 N 별로 저장하는 Vivado 배치 스크립트
# Usage: vivado -mode batch -notrace -source chip_ila.tcl -tclargs <out_dir> <mode> "<N list>" "<pe_xfer args>" [trigger_pos] [low|rise] [bg_delay_ms]
#   low = CS_N low (first transaction), rise = CS_N rising edge (end of a transaction), bg_delay_ms > 0 runs the transfer
#   in the background and arms the ILA that many ms later, so a transaction in the middle of a long run is caught
#   mode: VIO mode (1 I2C target, 2 SPI device, 3 SPI device with launcher)
#   trigger: CS_N (P5) low for SPI modes, SDA (P7) low for I2C
set B [file join [expr {[info exists ::env(FPGA_BUILD)] ? $::env(FPGA_BUILD) : [file normalize [file join [file dirname [info script]] .. build]]}] zcu104_dev]
set OUT [lindex $argv 0]
set MODE [lindex $argv 1]
set NLIST [lindex $argv 2]
set XFER [lindex $argv 3]
set TPOS 64
if {[llength $argv] > 4} { set TPOS [lindex $argv 4] }
set TMODE low
if {[llength $argv] > 5} { set TMODE [lindex $argv 5] }
set BG 0
if {[llength $argv] > 6} { set BG [lindex $argv 6] }
file mkdir $OUT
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
set ila [lindex [get_hw_ilas -of_objects $d] 0]
proc vset {name v} {
  global vio
  set p [lindex [get_hw_probes -of_objects $vio *$name*] 0]
  set_property OUTPUT_VALUE $v $p
  commit_hw_vio $p
}
vset vio_run 0
vset vio_gpi 00
vset vio_mode $MODE
after 100
vset vio_run 1
after 1500
set trig [expr {$MODE == 1 ? "eq8'b0XXXXXXX" : "eq8'bXX0XXXXX"}]
if {$TMODE eq "rise"} { set trig [expr {$MODE == 1 ? "eq8'bRXXXXXXX" : "eq8'bXXRXXXXX"}] }
foreach n $NLIST {
  vset vio_gpi [format %02X $n]
  after 200
  # warm-up transfer so that state left by the previous N does not decide this capture
  catch {exec env -u LD_LIBRARY_PATH timeout 60 ssh kd240 "sudo python3 /tmp/pe_xfer.py $XFER"} r0
  reset_hw_ila $ila
  set_property CONTROL.TRIGGER_POSITION $TPOS $ila
  foreach p [get_hw_probes -of_objects $ila] { set w [get_property WIDTH $p]; set_property TRIGGER_COMPARE_VALUE eq${w}'b[string repeat X $w] $p }
  set_property TRIGGER_COMPARE_VALUE $trig [get_hw_probes *pin_in* -of_objects $ila]
  if {$BG > 0} {
    set fh [open "|env -u LD_LIBRARY_PATH timeout 120 ssh kd240 \"sudo python3 /tmp/pe_xfer.py $XFER\"" r]
    after $BG
    run_hw_ila $ila
    wait_on_hw_ila -timeout 1 $ila
    set r [read $fh]
    catch {close $fh}
  } else {
    run_hw_ila $ila
    after 300
    if {[catch {exec env -u LD_LIBRARY_PATH timeout 60 ssh kd240 "sudo python3 /tmp/pe_xfer.py $XFER"} r]} { set r "ERR $r" }
    wait_on_hw_ila -timeout 1 $ila
  }
  if {[get_property STATUS.CORE_STATUS $ila] eq "WAITING FOR TRIGGER"} {
    puts "CAP N=$n NO_TRIGGER ([string range $r 0 120])"
  } else {
    write_hw_ila_data -csv_file -force $OUT/N$n.csv [upload_hw_ila_data $ila]
    puts "CAP N=$n saved ([string range [string map {"\n" " "} $r] 0 160])"
  }
}
vset vio_run 0
puts "CHIP_ILA_END"
