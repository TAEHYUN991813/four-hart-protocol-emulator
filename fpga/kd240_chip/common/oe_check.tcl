# 열린 구현 설계에서 PMOD 포트마다 출력 버퍼 T 핀의 구동원을 따라가 상수 Hi-Z 인 핀과 enable 이 살아 있는 핀을 가르는 검사 프로시저
# usage (inside Vivado, design open): source oe_check.tcl; kr260_oe_check <list of ports allowed a live enable> <out file>
# Returns the number of ports outside the allowed list whose T is not tied to VCC.
proc kr260_oe_check {allowed outfile} {
  set fo [open $outfile w]
  set bad 0; set live {}; set const 0; set nobuf {}
  foreach p [lsort -dictionary [get_ports pmod*]] {
    set bufs [get_cells -quiet -of [get_nets -quiet -of $p] -filter {REF_NAME == IOBUF || REF_NAME =~ OBUF*}]
    if {$bufs eq ""} { lappend nobuf $p; puts $fo "$p no output buffer (input only)"; continue }
    foreach c $bufs {
      set tnet [get_nets -quiet -of [get_pins -quiet $c/T]]
      set tdrv [get_pins -quiet -leaf -of $tnet -filter {DIRECTION == OUT}]
      set tref [expr {$tdrv eq "" ? "none" : [get_property REF_NAME [get_cells -of $tdrv]]}]
      puts $fo "$p buffer $c ([get_property REF_NAME $c]) T net $tnet driver $tdrv ($tref)"
      if {$tref eq "VCC"} { incr const } else {
        lappend live "$p:$tdrv"
        if {[get_property NAME $p] ni $allowed} { incr bad }
      }
    }
  }
  set msg "OE_CHECK ports: [llength [get_ports pmod*]], T tied to VCC: $const, input only: [llength $nobuf], live enable: [llength $live] {$live}, live outside {$allowed}: $bad"
  puts $fo $msg; close $fo
  puts $msg
  return $bad
}
