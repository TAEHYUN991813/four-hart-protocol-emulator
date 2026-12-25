# ZCU104 map 의 routed 설계에서 최상위 포트마다 출력 버퍼와 T(출력 enable) 구동원을 따라가 상수 Hi-Z, 항상 구동, enable 살아 있음, 입력 전용으로 가르는 검사 스크립트(초안)
# usage: vivado -mode batch -nojournal -nolog -source zcu_oe_check.tcl -tclargs <routed.dcp> <out file> [allowed ports ...]
#   allowed: ports that may be driven (live enable or always driven), e.g. j87_cantx j87_rd j87_3 j87_6 {j55_io[0]}
#   With no allowed list the script only reports (OE_CHECK_REPORT); with one it counts driven ports outside it (OE_CHECK PASS/FAIL).
# Classes: CONST_HIZ (T tied to VCC), ALWAYS (OBUF without T, or T tied to GND), LIVE (T from logic), INPUT (no output buffer)

proc t_driver {cell} {
  set tpin [get_pins -quiet $cell/T]
  if {$tpin eq ""} { return [list ALWAYS "no T pin"] }
  set tnet [get_nets -quiet -of $tpin]
  set ty [get_property TYPE $tnet]
  if {$ty eq "POWER"}  { return [list CONST_HIZ VCC] }
  if {$ty eq "GROUND"} { return [list ALWAYS GND] }
  set drv [get_pins -quiet -leaf -of $tnet -filter {DIRECTION == OUT}]
  if {$drv eq ""} { return [list LIVE "no driver ($tnet)"] }
  set ref [get_property REF_NAME [get_cells -of $drv]]
  if {$ref eq "VCC"} { return [list CONST_HIZ VCC] }
  if {$ref eq "GND"} { return [list ALWAYS GND] }
  return [list LIVE "$drv ($ref)"]
}

lassign $argv dcp outfile
set allowed [lrange $argv 2 end]
open_checkpoint $dcp
set fo [open $outfile w]
array set n {CONST_HIZ 0 ALWAYS 0 LIVE 0 INPUT 0}
set driven {}; set bad {}
foreach p [lsort -dictionary [get_ports -filter {DIRECTION != IN || NAME =~ j55_io* || NAME =~ j87*}]] {
  if {[string match clk_* $p]} { continue }
  set pin [get_property PACKAGE_PIN $p]
  set bufs [get_cells -quiet -of [get_nets -quiet -of $p] -filter {REF_NAME =~ IOBUF* || REF_NAME =~ OBUF*}]
  if {$bufs eq ""} {
    incr n(INPUT); puts $fo "$p $pin INPUT [get_property DIRECTION $p]"; continue
  }
  foreach c $bufs {
    lassign [t_driver $c] cls src
    incr n($cls)
    puts $fo "$p $pin $cls [get_property REF_NAME $c] $c T<-$src IOSTANDARD [get_property IOSTANDARD $p] DRIVE [get_property DRIVE $p] SLEW [get_property SLEW $p] PULL [get_property PULLTYPE $p]"
    if {$cls ne "CONST_HIZ"} {
      lappend driven $p
      if {[llength $allowed] && [get_property NAME $p] ni $allowed} { lappend bad $p }
    }
  }
}
set sum "ports CONST_HIZ $n(CONST_HIZ) ALWAYS $n(ALWAYS) LIVE $n(LIVE) INPUT $n(INPUT) driven {[lsort -unique $driven]}"
if {[llength $allowed]} {
  set msg "OE_CHECK [expr {[llength $bad] ? "FAIL" : "PASS"}] $sum outside allowed {$bad}"
} else {
  set msg "OE_CHECK_REPORT $sum"
}
puts $fo $msg; close $fo
puts $msg
close_design
