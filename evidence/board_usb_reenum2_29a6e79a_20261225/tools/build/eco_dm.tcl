# v4k3b 비트(c16c4d8b)의 배선된 설계에서 J55-6(USB D-)의 입력·출력 데이터 배선 둘만, 손상된 INT 행(272, 286~304, 334~335)을 지나지 않게 다시 배선해 비트를 쓰는 스크립트
# usage: vivado -mode batch -source eco_dm.tcl -tclargs <y03e3_routed.dcp> <out dir>
lassign $argv dcp out; cd $out
open_checkpoint $dcp
set_param general.maxThreads 2
set bad {272 286 287 288 289 290 291 292 295 296 297 298 299 300 301 302 303 304 334 335}
proc hits {net} { global bad; set h {}; foreach pip [get_pips -quiet -of [get_nets -segments $net]] { if {[regexp {^INT_X(\d+)Y(\d+)$} [get_tiles -of $pip] - x y] && $y in $bad} { lappend h "X${x}Y$y" } }; return [lsort -unique $h] }
set c {g_pad[6].g_j55.u_iobuf}
set nin [get_nets -of [get_pins -of [get_cells $c/IBUFCTRL_INST] -filter {DIRECTION == OUT}]]
set nout [get_nets -of [get_pins $c/OBUFT/I]]
puts "BEFORE in $nin [hits $nin] | out $nout [hits $nout]"
set locs0 [lsort [get_property LOC [get_cells -hier -filter {IS_PRIMITIVE && LOC != ""}]]]
set pb [get_pblocks edge]; set gr [get_property GRID_RANGES $pb]; puts "EDGE ranges $gr"
regexp {SLICE_X(\d+)Y\d+:SLICE_X(\d+)Y\d+} $gr - x0 x1
route_design -unroute -nets [get_nets [list $nin $nout]]
resize_pblock $pb -remove "SLICE_X${x0}Y285:SLICE_X${x1}Y299"
resize_pblock $pb -remove "SLICE_X${x0}Y272:SLICE_X${x1}Y272"
set_property CONTAIN_ROUTING true $pb
puts "EDGE for the two nets [get_property GRID_RANGES $pb]"
foreach n [list $nin $nout] {
  route_design -nets [get_nets $n]
  puts "NET $n status [get_property ROUTE_STATUS [get_nets $n]] damaged rows: [hits $n]"
}
resize_pblock $pb -add "SLICE_X${x0}Y285:SLICE_X${x1}Y299 SLICE_X${x0}Y272:SLICE_X${x1}Y272"
puts "PLACEMENT [expr {$locs0 eq [lsort [get_property LOC [get_cells -hier -filter {IS_PRIMITIVE && LOC != ""}]]] ? {unchanged} : {CHANGED}}]"
puts "ROUTE [regexp -inline {routing errors[^\n]*} [report_route_status -return_string]]"
set_property BITSTREAM.GENERAL.COMPRESS FALSE [current_design]
set_property BITSTREAM.CONFIG.UNUSEDPIN Pullnone [current_design]
write_checkpoint -force dm_routed.dcp
write_bitstream -force zcu104_demo_dm.bit
write_debug_probes -force zcu104_demo_dm.ltx
report_timing_summary -file timing_summary_dm.rpt
puts "TIMING WNS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]] WHS=[get_property SLACK [get_timing_paths -max_paths 1 -hold]]"
puts ECO_DM_DONE
exit
