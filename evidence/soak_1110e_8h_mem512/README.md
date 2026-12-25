# mem512 bit (1110e) two-board soak, 8 hours, 2026-11-11

- Bit: 02_FPGA_BUILD/zcu104_mem_1110e (hashes in bitstream.sha256), KD240 peer bit as in board_1110e_selftest.
- Run: soak_board_e.sh 8 -> soak_e.tcl, self test sections 1 to 15 in a loop, VIO read every 10 minutes.
- Result: 09:51 to 17:51, pass_count 1,252,406, fail_count 0, both boards answered ping at every sample.
- After the run the QSPI bridge bit and both daemons were restored (board_run.log, end).
