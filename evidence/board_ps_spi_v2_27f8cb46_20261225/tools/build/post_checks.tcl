# ps_hosts 비트의 적재 허용 목록용 확인: 뱅크 67/68 포트 수, UNUSEDPIN 설정, PS8 EMIO(SPI0/I2C0/CAN0) 넷이 INT 행 240 이상을 지나는 PIP 수를 배선된 DCP 에서 세는 스크립트
# usage: vivado -mode batch -source post_checks.tcl -tclargs <routed dcp> <out dir>
set dcp [lindex $argv 0]; set out [lindex $argv 1]
open_checkpoint $dcp
set n67 0; set n68 0; set lines {}
foreach p [get_ports] {
  set pin [get_property PACKAGE_PIN $p]; if {$pin eq ""} continue
  set bank [get_property BANK [get_package_pins $pin]]
  lappend lines "PORT $p $pin BANK $bank"
  if {$bank == 67} {incr n67}; if {$bank == 68} {incr n68}
}
set f [open $out/bank_ports.txt w]; puts $f "BANK67 $n67 BANK68 $n68"; puts $f [join $lines "\n"]; close $f
set f [open $out/bitgen_props.txt w]
foreach k {BITSTREAM.CONFIG.UNUSEDPIN BITSTREAM.GENERAL.COMPRESS} { puts $f "$k [get_property $k [current_design]]" }
close $f
set ps [get_cells -hier -filter {REF_NAME == PS8}]
set pins [get_pins -of $ps -filter {NAME =~ *EMIOSPI0* || NAME =~ *EMIOI2C0* || NAME =~ *EMIOCAN0*}]
set nets [lsort -unique [get_nets -quiet -of $pins -filter {TYPE != GROUND && TYPE != POWER}]]
set hi 0; set rows {}
foreach n $nets {
  foreach t [get_tiles -quiet -of [get_pips -quiet -of $n]] {
    if {[regexp {Y(\d+)$} $t - y]} { lappend rows $y; if {$y >= 240} {incr hi} }
  }
}
set rows [lsort -integer -unique $rows]
set f [open $out/emio_rows.txt w]
puts $f "EMIO_ROWS_GE240 $hi"
puts $f "EMIO_NETS [llength $nets] PS8_PINS [llength $pins] tile rows [lindex $rows 0]..[lindex $rows end]"
puts $f "UNROUTED [llength [get_nets -quiet -hier -filter {ROUTE_STATUS == UNROUTED || ROUTE_STATUS == CONFLICTS}]]"
close $f
puts "POST_CHECKS_DONE"
