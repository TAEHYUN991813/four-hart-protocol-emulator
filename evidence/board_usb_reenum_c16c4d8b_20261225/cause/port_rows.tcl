# 설계의 모든 포트에 대해 입력·출력·출력 허가 배선이 손상된 INT 행의 PIP 를 쓰는지 한 줄씩 적는 스크립트
open_checkpoint [lindex $argv 0]
set bad {272 286 287 288 289 290 291 292 295 296 297 298 299 300 301 302 303 304 334 335}
proc rows {net} {
  global bad
  set hit {}; set all {}
  foreach pip [get_pips -quiet -of [get_nets -segments $net]] { if {[regexp {^INT_X(\d+)Y(\d+)$} [get_tiles -of $pip] - x y]} { lappend all $y; if {$y in $bad} { lappend hit "X${x}Y$y" } } }
  return "top row [lindex [lsort -integer -decreasing $all] 0], tiles in damaged rows: [lsort -unique $hit]"
}
foreach port [lsort -dictionary [get_ports]] {
  set o "PORT $port [get_property PACKAGE_PIN $port] [get_sites -quiet -of $port]"
  foreach c [get_cells -quiet -of [get_nets -quiet -segments -of $port]] {
    set ref [get_property REF_NAME $c]
    if {$ref in {INBUF IBUFCTRL DIFFINBUF}} {
      set n [get_nets -quiet -of [get_pins -quiet -of $c -filter {DIRECTION == OUT}]]
      foreach c2 [get_cells -quiet -of $n -filter {REF_NAME == IBUFCTRL}] { set n [get_nets -quiet -of [get_pins -of $c2 -filter {DIRECTION == OUT}]] }
      foreach x $n { append o " | IN [rows $x]" }
    } elseif {$ref in {OBUFT OBUF}} {
      foreach pn {I T} { set n [get_nets -quiet -of [get_pins -quiet $c/$pn]]; if {$n ne {}} { append o " | $pn [rows $n]" } }
    }
  }
  puts $o
}
exit
