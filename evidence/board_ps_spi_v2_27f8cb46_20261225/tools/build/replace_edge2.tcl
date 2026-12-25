# y03 3차(지휘 health_y03/place_edge.tcl 방식): 코어는 pb_board1(Y0~Y3), PMOD IO 와 그 바로 옆 셀은 X3 오른쪽 INT 5 열 통로 pblock edge(CONTAIN_ROUTING)에 두고, X3Y4 SLICE 는 모두 PROHIBIT 한 뒤 다시 배치·배선해 비트를 쓰는 스크립트
# usage: vivado -mode batch -source replace_edge2.tcl -tclargs <build dir>
set N [lindex $argv 0]; cd $N
open_checkpoint [lindex [glob prj/prj.runs/impl_1/*_opt.dcp] 0]
set_param general.maxThreads 2
source source_scratch/zcu104_demo/scripts/pblock_dbg_hub.tcl
set pm [get_ports -filter {NAME =~ j55_io* || NAME =~ j87_*}]
set xs {}; foreach t [get_tiles -of [get_clock_regions X3Y4] -filter {TYPE==INT}] { lappend xs [get_property COLUMN $t] }; set xs [lsort -integer -unique $xs]; set cmin [lindex $xs end-4]
set io [get_cells -hier -filter {IS_PRIMITIVE && (REF_NAME =~ OBUF* || REF_NAME =~ IBUFCTRL* || REF_NAME == INBUF) && NAME !~ *clk*}]
set iosites [lsort -unique [get_sites -of [get_package_pins -of $pm]]]
set near [get_cells -quiet -of [get_pins -quiet -leaf -of [get_nets -quiet -of [get_pins -quiet -of $io]]] -filter {IS_PRIMITIVE && REF_NAME !~ *BUF* && REF_NAME != IBUFCTRL && REF_NAME != GND && REF_NAME != VCC}]
set es {}; foreach s [get_sites -of [get_clock_regions X3Y3] -filter {SITE_TYPE =~ SLICE*}] { regexp {Y(\d+)$} $s - y; if {[get_property COLUMN [get_tiles -of $s]] >= $cmin && $y<235} {lappend es $s} }
puts "EDGE cmin $cmin slices [llength $es] io [llength $io] iosites [llength $iosites] near [llength $near]"
remove_cells_from_pblock [get_pblocks pb_board1] [filter $near {PBLOCK == pb_board1}]
create_pblock edge; add_cells_to_pblock edge $near; add_cells_to_pblock edge $io
regexp {X(\d+)Y} [lindex $es 0] - x0; set xmax $x0; foreach s $es { regexp {X(\d+)Y} $s - x; if {$x<$x0} {set x0 $x}; if {$x>$xmax} {set xmax $x} }
resize_pblock edge -add "SLICE_X${x0}Y180:SLICE_X${xmax}Y299"
foreach s $iosites { resize_pblock edge -add "$s:$s" }
set_property CONTAIN_ROUTING true [get_pblocks edge]
set_property PROHIBIT true [get_sites -of [get_clock_regions X3Y4] -filter {SITE_TYPE =~ SLICE*}]
puts "EDGE pblock SLICE_X${x0}:X${xmax} Y180-299 + [llength $iosites] IOB; outside: [lsort -unique [get_property REF_NAME [get_cells -hier -quiet -filter {IS_PRIMITIVE && PBLOCK == "" && REF_NAME != VCC && REF_NAME != GND}]]]"
place_design; route_design
set_property BITSTREAM.GENERAL.COMPRESS FALSE [current_design]
set_property BITSTREAM.CONFIG.UNUSEDPIN Pullnone [current_design]
write_checkpoint -force y03e2_routed.dcp
write_bitstream -force zcu104_demo_e2.bit
write_debug_probes -force zcu104_demo_e2.ltx
report_timing_summary -file timing_summary_e2.rpt
report_utilization -file utilization_e2.rpt
puts "ROUTE [regexp -inline {routing errors[^\n]*} [report_route_status -return_string]]"
puts "TIMING WNS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]] WHS=[get_property SLACK [get_timing_paths -max_paths 1 -hold]]"
puts REPLACE_DONE
