# 구동 세기와 기울기만 바꾼 비트를 핀마다 만들어 설정 비트 위치를 드러내는 스크립트
set_param general.maxThreads 1
read_verilog top.v; synth_design -top top -part xczu7ev-ffvc1156-2-e
foreach {p k} {io[0] J6 io[1] M8} { set_property PACKAGE_PIN $k [get_ports $p]; set_property IOSTANDARD LVCMOS33 [get_ports $p]; set_property DRIVE 8 [get_ports $p]; set_property SLEW SLOW [get_ports $p] }
foreach p {i[0] i[1] t[0] t[1] o[0] o[1]} { set_property IOSTANDARD LVCMOS18 [get_ports $p] }
set_property SEVERITY Warning [get_drc_checks {NSTD-1 UCIO-1}]
set_property BITSTREAM.CONFIG.UNUSEDPIN Pullnone [current_design]
place_design -directive Quick; route_design -directive Quick
write_bitstream -force base.bit
foreach p {io[0] io[1]} n {J6 M8} {
  foreach d {4 12 16} { set_property DRIVE $d [get_ports $p]; write_bitstream -force ${n}_d$d.bit; set_property DRIVE 8 [get_ports $p] }
  set_property SLEW FAST [get_ports $p]; write_bitstream -force ${n}_fast.bit; set_property SLEW SLOW [get_ports $p]
}
puts DRV_DONE
