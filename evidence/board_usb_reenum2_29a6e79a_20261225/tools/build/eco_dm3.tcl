# eco_dm.tcl 의 결과에서 J55-6 의 출력 데이터 배선만, 손상 행을 지나지 않고 행 4(INT Y240 이상)에서는 가장자리 열(INT X61 이상)만 쓰는 길을 지연 하한을 바꿔 가며 찾아 비트를 쓰는 스크립트
# usage: vivado -mode batch -source eco_dm2.tcl -tclargs <out dir>
cd [lindex $argv 0]
open_checkpoint dm_routed.dcp
set_param general.maxThreads 2
set bad {272 286 287 288 289 290 291 292 295 296 297 298 299 300 301 302 303 304 334 335}
proc hits {net} { global bad; set h {}; foreach pip [get_pips -quiet -of [get_nets -segments $net]] { if {[regexp {^INT_X(\d+)Y(\d+)$} [get_tiles -of $pip] - x y] && $y in $bad} { lappend h "X${x}Y$y" } }; return [lsort -unique $h] }
proc outside {net} { set h {}; foreach pip [get_pips -quiet -of [get_nets -segments $net]] { if {[regexp {^INT_X(\d+)Y(\d+)$} [get_tiles -of $pip] - x y] && $y >= 240 && $x < 61} { lappend h "X${x}Y$y" } }; return [lsort -unique $h] }
set pin [get_pins {g_pad[6].g_j55.u_iobuf/OBUFT/I}]
set net [get_nets -of $pin]
set locs0 [lsort [get_property LOC [get_cells -hier -filter {IS_PRIMITIVE && LOC != ""}]]]
set pb [get_pblocks edge]
set ok 0
foreach contain {true false} {
if {$ok} break
set_property CONTAIN_ROUTING $contain $pb
foreach md {0 800 1000 1100 1200 1300 1400 1500 1600 1700 1800 1900 2000 2100 2200 2300 2400 2600 2800 3000 3300 3600 4000 4500 5000} {
  route_design -unroute -nets $net
  if {$md == 0} { route_design -nets $net } else { route_design -pins $pin -min_delay $md }
  set h [concat [hits $net] [outside $net]]; puts "TRY contain $contain min_delay $md status [get_property ROUTE_STATUS $net] damaged rows: [hits $net] | row 4 outside the edge: [outside $net]"
  if {$h eq {} && [get_property ROUTE_STATUS $net] eq "ROUTED"} { set ok 1; break }
}
}
set_property CONTAIN_ROUTING true $pb
puts "FOUND $ok"
foreach n [list [get_nets -of [get_pins {g_pad[6].g_j55.u_iobuf/IBUFCTRL_INST/O}]] $net [get_nets -of [get_pins {g_pad[6].g_j55.u_iobuf/OBUFT/T}]]] { puts "NET $n status [get_property ROUTE_STATUS $n] damaged rows: [hits $n] | row 4 outside the edge: [outside $n]" }
puts "PLACEMENT [expr {$locs0 eq [lsort [get_property LOC [get_cells -hier -filter {IS_PRIMITIVE && LOC != ""}]]] ? {unchanged} : {CHANGED}}]"
puts "ROUTE [regexp -inline {routing errors[^\n]*} [report_route_status -return_string]]"
if {!$ok} { puts ECO_DM2_FAILED; exit 2 }
set_property BITSTREAM.GENERAL.COMPRESS FALSE [current_design]
set_property BITSTREAM.CONFIG.UNUSEDPIN Pullnone [current_design]
write_checkpoint -force dm2_routed.dcp
write_bitstream -force zcu104_demo_dm.bit
write_debug_probes -force zcu104_demo_dm.ltx
report_timing_summary -file timing_summary_dm.rpt
puts "TIMING WNS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]] WHS=[get_property SLACK [get_timing_paths -max_paths 1 -hold]]"
puts "BANKS [lsort -unique [get_property BANK [get_package_pins -of [get_ports]]]] UNUSEDPIN [get_property BITSTREAM.CONFIG.UNUSEDPIN [current_design]]"
puts ECO_DM2_DONE
exit
