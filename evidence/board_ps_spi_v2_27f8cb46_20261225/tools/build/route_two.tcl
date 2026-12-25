# y03 3차 보완: replace_edge2 결과(y03e2_routed.dcp)에서 미배선 2 net(S2·S3 입력 O)만 edge 의 CONTAIN_ROUTING 을 잠시 풀고 배선해 비트를 쓰는 스크립트
set N [lindex $argv 0]; cd $N
open_checkpoint y03e2_routed.dcp
set_param general.maxThreads 2
# k3b_v2: every net that replace_edge2 left unrouted (the 12-22 build had the two S2/S3 input nets; the J87-8 output may add one)
set ns [get_nets -hier -filter {ROUTE_STATUS == UNROUTED || ROUTE_STATUS == CONFLICTS}]
puts "UNROUTED_NETS [llength $ns] $ns"
foreach n $ns { puts "NETINFO $n loads [llength [get_pins -leaf -of $n -filter {DIRECTION==IN}]] pblocks [lsort -unique [get_property PBLOCK [get_cells -of [get_pins -leaf -of $n]]]] locs [lsort -unique [get_property LOC [get_cells -of [get_pins -leaf -of $n]]]]" }
set_property CONTAIN_ROUTING false [get_pblocks edge]
route_design -nets $ns
set_property CONTAIN_ROUTING true [get_pblocks edge]
set_property BITSTREAM.GENERAL.COMPRESS FALSE [current_design]
set_property BITSTREAM.CONFIG.UNUSEDPIN Pullnone [current_design]
puts "ROUTE [regexp -inline {routing errors[^\n]*} [report_route_status -return_string]]"
write_checkpoint -force y03e3_routed.dcp
write_bitstream -force zcu104_demo_e3.bit
write_debug_probes -force zcu104_demo_e3.ltx
report_timing_summary -file timing_summary_e3.rpt
puts "TIMING WNS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]] WHS=[get_property SLACK [get_timing_paths -max_paths 1 -hold]]"
puts ROUTE_TWO_DONE
