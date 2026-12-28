# 여분 KD240 의 PS-PL 격리를 풀어 pl_clk0 를 PL 로 보내는 준비 단계(PMU 의 PL 전원 요청 두 번 쓰기, PS 리셋 없음)
connect -url tcp:127.0.0.1:3121
targets -set -nocase -filter {name =~ "PSU" && jtag_cable_serial =~ "<JTAG cable serial>*"}
puts "TARGET [targets -filter {is_current}]"
foreach a {0xFF5E00C0 0xFFD80110} { puts "BEFORE [mrd -force $a]" }
mwr -force 0xFFD80118 0x00800000
mwr -force 0xFFD80120 0x00800000
after 300
foreach a {0xFF5E00C0 0xFFD80110} { puts "AFTER [mrd -force $a]" }
disconnect
exit
