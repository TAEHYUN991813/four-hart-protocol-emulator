# 시연 비트의 ILA 를 즉시 트리거해 uio_out(P0 등)과 패드를 CSV 로 받는 캡처 스크립트(usage: -tclargs <ltx> <csv>)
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
puts "ILA $ila"
run_hw_ila -trigger_now $ila
wait_on_hw_ila -timeout 1 $ila
set data [upload_hw_ila_data $ila]
write_hw_ila_data -csv_file -force [lindex $argv 1] $data
puts ILA_DONE
