# AXI IIC co-simulation (English summary)

Unmodified Xilinx AXI IIC (the Vivado 2023.1 precompiled library `axi_iic_v2_1_4`, VHDL source) is the I2C controller. The chip RTL (`src/*.v`) is loaded with `firmware/i2c_target.pe` by the FPGA test host sequencer (`fpga/common/pe_fpga_host.v`, mode 1), and xsim runs the transfer of the board tool `fpga/board/pe_xfer.py`: write 4 bytes to address 0x42 and read them back.

- `tb_v2.v`: a separate 50 MHz chip clock (plusargs `PHASE_PS`, `PPM`), an AXI-Lite bus model, SCL and SDA pull-ups, and the verdict (`RESULT` lines).
- `run.sh build`, then `run.sh sim <tag> +N=.. +PHASE_PS=.. +PPM=.. +REPS=..`.
- `sweep.py --tag p0 --ppm 0 --reps 1 --jobs 28`: N 0 to 31 against the clock phase 0 to 18 ns in 2 ns steps, 320 runs; the pass rate per N as CSV.
- `host_script.hex`: output of `python3 fpga/gen_script.py cosim/axi_iic` for the current firmwares.

Result on the final RTL (commit `02469ed2`): with the chip at 50 MHz, N 0 to 25 pass and N 26 to 31 get an address NACK (boundary 25/26); at the equivalent of 48 MHz (`+PPM=41667`) the boundary is 24/25. The board (48 MHz bit) gave 25/26. The cocotb model (`test/test_device.py`) predicted 22 because it assumed an SCL low time of 4.52 us, where AXI IIC's is 5.01 us. AXI IIC samples SDA at the SCL rise (`axi_iic_v2_1_vh_rfs.vhd`, `SDA_SMPL`). The 50 MHz board result (27/28) and why it differs from the co-simulation by two steps (the board's SCL rise time) are in [`fpga/board/predictions/sweep50_20261105.en.md`](../../fpga/board/predictions/sweep50_20261105.en.md).

The notes below are the original, in Korean.

# AXI IIC 공동 시뮬레이션 (V2)

수정하지 않은 Xilinx AXI IIC(Vivado 2023.1 사전 컴파일 라이브러리 axi_iic_v2_1_4, VHDL 평문)를 host 로 두고,
칩 RTL(src/*.v)을 FPGA 시험용 host 시퀀서(fpga/common/pe_fpga_host.v, mode 1)로 i2c_target.pe 를 적재한 뒤
0x42 에 4 byte 를 쓰고 되읽는 거래를 xsim 으로 돌립니다. 거래 모양은 보드 도구 fpga/board/pe_xfer.py 와 같습니다.

- `tb_v2.v`: 칩 clock 50 MHz 별도 발생기(plusarg PHASE_PS, PPM), AXI-Lite BFM, SCL/SDA pull-up 결선, 판정(RESULT 줄).
- `run.sh build` 뒤 `run.sh sim <tag> +N=.. +PHASE_PS=.. +PPM=.. +REPS=..`.
- `sweep.py --tag p0 --ppm 0 --reps 1 --jobs 28`: N 0~31 x 위상 0~18 ns(2 ns 간격) 320 회, N 별 통과 확률 CSV.
- `host_script.hex`: `python3 fpga/gen_script.py cosim/axi_iic` 산출물(현재 펌웨어).

최종 RTL(02469ed2) 결과: 칩 50 MHz 에서 N 0~25 통과, 26~31 주소 NACK(경계 25/26).
48 MHz 상당(PPM +41667)에서는 24/25. 보드(48 MHz 비트)는 25/26 이었습니다.
cocotb 모델(test_device.py)이 22 를 예측했던 차이는 SCL low 시간 가정(4.52 us 대 AXI IIC 실제 5.01 us) 때문입니다.
AXI IIC 는 SDA 를 SCL 상승 edge 에서 표본화합니다(axi_iic_v2_1_vh_rfs.vhd SDA_SMPL).
