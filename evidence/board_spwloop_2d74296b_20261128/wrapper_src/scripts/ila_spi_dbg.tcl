# 시연 비트의 ILA 를 CS_N Low 에 걸고 SPI 선과 칩 출력을 CSV 로 받는 캡처 스크립트(usage: -tclargs <ltx> <csv>; 같은 hw_server 에서 con_loop.tcl 을 함께 돌린다)
open_hw_manager
connect_hw_server -url localhost:3121
foreach t [get_hw_targets] {
  open_hw_target $t
  set d [lindex [get_hw_devices xczu7*] 0]
  if {$d ne ""} { break }
  close_hw_target $t
}
current_hw_device $d
set_property PROBES.FILE [lindex $argv 0] $d
refresh_hw_device -update_hw_probes true $d
set ila [lindex [get_hw_ilas -of_objects $d] 0]
puts "ILA $ila probes [get_hw_probes -of_objects $ila]"
set_property CONTROL.TRIGGER_POSITION 64 $ila
set_property TRIGGER_COMPARE_VALUE eq1'b0 [get_hw_probes cs_n -of_objects $ila]
run_hw_ila $ila
puts ARMED
wait_on_hw_ila -timeout 3 $ila
set data [upload_hw_ila_data $ila]
write_hw_ila_data -csv_file -force [lindex $argv 1] $data
puts ILA_DONE
