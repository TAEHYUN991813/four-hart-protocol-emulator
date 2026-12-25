# SRAM 매크로 핀을 지나는 경로의 setup, hold, slew 여유를 코너별로 뽑는 OpenSTA 스크립트
set corner $::env(CORNER)
set W /work
read_liberty /pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_$::env(SCLIB).lib
read_liberty $W/macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist_$::env(MLIB).lib
read_verilog $W/runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v
link_design tt_um_taehyun9999_protocol_emulator
read_spef $W/runs/wokwi/final/spef/nom/tt_um_taehyun9999_protocol_emulator.nom.spef
read_sdc $W/runs/wokwi/final/sdc/tt_um_taehyun9999_protocol_emulator.sdc
set s [get_cells {u_prog.u_sram}]
set inpins [get_pins -of_objects $s -filter "direction == input"]
set outpins [get_pins -of_objects $s -filter "direction == output"]
puts "=== $corner SRAM inputs: [llength $inpins] outputs: [llength $outpins]"
puts "=== SETUP into SRAM inputs (worst 3)"
report_checks -path_delay max -to $inpins -group_path_count 3 -format end
report_checks -path_delay max -to $inpins -fields {slew cap fanout} -digits 3
puts "=== HOLD into SRAM inputs (worst 3)"
report_checks -path_delay min -to $inpins -group_path_count 3 -format end
report_checks -path_delay min -to $inpins -digits 3
puts "=== SETUP from SRAM outputs (worst 3)"
report_checks -path_delay max -from $outpins -group_path_count 3 -format end
report_checks -path_delay max -from $outpins -fields {slew cap} -digits 3
puts "=== HOLD from SRAM outputs"
report_checks -path_delay min -from $outpins -group_path_count 3 -format end
puts "=== whole design WNS/WHS"
report_worst_slack -max -digits 3
report_worst_slack -min -digits 3
puts "=== SRAM pin slew (max over inputs)"
set worst 0; set wp ""
foreach p $inpins { set sl [get_property $p slew_max]; if {$sl ne "" && $sl > $worst} { set worst $sl; set wp [get_full_name $p] } }
puts "max input slew $worst at $wp"
report_check_types -max_slew -max_capacitance -violators
