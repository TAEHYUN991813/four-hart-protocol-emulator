# OpenOCD 명령 묶음(JTAG 연결 한 번): 사슬 검사(IDCODE, IR 길이), BYPASS, USER 레지스터를 양방향으로 읽고 씀
# environment: DAP_USER (values for the USER register), DAP_LONG (hex, 60 bits for the BYPASS scan)
init
echo [scan_chain]
irscan chip.tap 1
echo "IDCODE [drscan chip.tap 32 0]"
irscan chip.tap 15
echo "BYPASS [drscan chip.tap 60 0x$::env(DAP_LONG)]"
irscan chip.tap 2
foreach v $::env(DAP_USER) {
    set seen {}
    for {set i 0} {$i < 60} {incr i} {
        lappend seen [drscan chip.tap 8 $v]
        set was 0x[lindex $seen 0]
        set now 0x[lindex $seen end]
        if {($was & 15) != ($now & 15)} break
        sleep 4
    }
    echo "USER $v $seen"
}
shutdown
