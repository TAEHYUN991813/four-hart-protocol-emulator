# OpenOCD 명령 묶음(SWD 연결 한 번): 붙어서 포트 정보를 보이고, 난수 64 바이트를 MEM-AP 로 쓰고 다시 읽음
# environment: DAP_BIN (64 bytes to write), DAP_BACK (file for the 64 bytes read back)
init
echo [chip.dap info 0]
echo [load_image $::env(DAP_BIN) 0 bin]
echo [dump_image $::env(DAP_BACK) 0 64]
shutdown
