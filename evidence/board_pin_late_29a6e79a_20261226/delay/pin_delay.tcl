# 배선이 끝난 checkpoint 에서 USB D+ 와 D- 의 핀까지 가는 길(칩 레지스터 -> 핀, 핀 -> 첫 레지스터)의 지연을 재는 스크립트
# usage: vivado -mode batch -source pin_delay.tcl -tclargs <routed.dcp> <label> <port ...>
set dcp [lindex $argv 0]; set label [lindex $argv 1]; set ports [lrange $argv 2 end]
open_checkpoint $dcp
reset_timing                                        ;# no constraint left: every path is reported with its plain delay
foreach p $ports {
  set o [get_ports $p]; set loc [get_property PACKAGE_PIN $o]
  foreach {dir opt} [list out -to in -from] {
    foreach t {max min} {
      foreach path [get_timing_paths $opt $o -delay_type $t -max_paths 6 -nworst 1 -unique_pins] {
        puts "PATH $label $p $loc $dir $t [get_property DATAPATH_DELAY $path] ns logic [get_property DATAPATH_LOGIC_DELAY $path] net [get_property DATAPATH_NET_DELAY $path] levels [get_property LOGIC_LEVELS $path] from [get_property STARTPOINT_PIN $path] to [get_property ENDPOINT_PIN $path]"
      }
    }
  }
  set b [get_cells -of [get_nets -of $o] -filter {REF_NAME =~ OBUFT* || REF_NAME =~ IBUF* || REF_NAME =~ *BUF*}]
  foreach c $b { foreach pin [get_pins -of $c -filter {REF_PIN_NAME == I || REF_PIN_NAME == T || REF_PIN_NAME == O}] {
    set n [get_nets -quiet -of $pin]; if {$n eq ""} continue
    puts "BUF $label $p $loc $c [get_property REF_NAME $c] pin [get_property REF_PIN_NAME $pin] net $n" } }
}
puts "PIN_DELAY_DONE $label"
