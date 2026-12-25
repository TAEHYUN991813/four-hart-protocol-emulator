# fw_v2_c1050123_20261223

Runs of the firmware merged into `v2/docs-wip-20261222` by c1050123 (src tree a3aca5e2).

## can/ : CAN, six modules, 35 of 35 (not run again)

- Run on the second PC (taehyun), core 11, one simulation at a time, RTL, Icarus Verilog 13.0, cocotb 2.0.1, 2026-12-23 (chain `can/chain3.sh`, summary `can/chain3.txt`).
- Tree: a copy of `fw/can-gen-ifs-20261223` at 9360aa2c. `can/tree_blobs_taehyun.txt` lists the git blob of every file of `firmware/ test/ src/ tools/` in that copy: all 578 files are the blobs of 9360aa2c; the copy has two more, `test/chain3.sh` and `test/variants/can_gen_old.pe`.
- Against c1050123 the copy differs in six files only: `test/README.md`, `test/test_core1.py`, `test/test_sdf.py`, `tools/ci_shards.py`, `tools/doclinks_historical.txt`, `tools/protocol_table.py`. None is read by the six CAN modules: they import `test.py`, `peasm`, `late_check`, `can_rules` and each other, and load `firmware/can_gen.pe` and `src/`, all the same blobs as in c1050123. So these runs stand for c1050123.

| Run | Module | Tests | Result |
|---|---|---|---|
| reg_can_fc | test_can_fc | 3 | 3 PASS |
| reg_can_j7 | test_can_j7 (TB_TOP=tb2) | 2 | 2 PASS |
| reg_can_dist | test_can_dist | 4 | 4 PASS |
| reg_inject_can | test_inject_can | 6 | 6 PASS |
| reg_can_gen | test_can_gen | 11 | 11 PASS |
| reg_can_b500 | test_can_b500 | 9 | 9 PASS |
| gap_final | test_can_gen, test_can_gen_sof_gap and test_can_gen_sof_third_bit | 2 | 2 PASS (also inside reg_can_gen) |
| third_old | test_can_gen_sof_third_bit on `can_gen.pe` before the fix | 1 | 1 FAIL, the control: the old firmware, `variants/can_gen_old.pe`, is the blob of `firmware/can_gen.pe` in 228a71bc |

The six modules: 35 tests, 35 pass, every make status 0. third_old is not a test of c1050123 and is not counted.

## modules/ : modbus256, dmx512, spi_device_mode, spi_master_mcs, 40 of 40 (run again on c1050123)

- No earlier log of these four modules was of the files of c1050123, so they were run again on 2026-12-23 07:18 to 08:3x: the second PC (taehyun), core 11, one simulation at a time, RTL, Icarus Verilog 13.0, cocotb 2.0.1, on `git archive c1050123` (chain `modules/evid_c1050123_c11_sub2.sh`). `modules/blobs_c1050123.txt` lists the git blobs of the firmware and test files of these modules in c1050123; the copy on that PC has the same blobs.

| Module | Tests | Result | Time |
|---|---|---|---|
| test_modbus256 | 22 | 22 PASS | 2,583 s |
| test_dmx512 | 12 | 12 PASS | 429 s |
| test_spi_device_mode | 4 | 4 PASS | 890 s |
| test_spi_master_mcs | 2 | 2 PASS | 366 s |

Every make status 0 (`modules/summary.txt`). With the CAN runs above: 10 modules, 75 tests, 75 pass.

## controls/ : the CAN controls, 2 of 2 tied to the fix and 17 of 17 of the rest caught

- `test/controls_can_tx.sh 'tx_blind_sof|rx_idle_gap'` on the same c1050123 copy, after the modules (core 11, 780 s). These two of its six cases change the bus idle and SOF code the fix touched (`tx_blind_sof`: `jnz sof` of `txw` to `twait`; `rx_idle_gap`: the first line of `idl` to `call state`); both sed patterns change the firmware of c1050123 (not NOT_APPLIED).
- Both caught: `test_can_b500` `test_b500_sof_race` FAILs on each changed firmware (`controls/summary.txt`, `CONTROLS_ALL PASS (2 of 2 caught)`). The other cases were run afterwards on linux-mini (cores 8, 9, 14 and 15, one script at a time, 2026-12-23 08:45 to 13:23), on a copy whose CAN firmware, CAN tests, control scripts and `src/` equal c1050123 (36 files by MD5): `controls_can_tx.sh` with the other four cases (`tx_no_lost_undo`, `tx_no_biterr_undo`, `tx_old_readback`, `rx_no_fast_ack`) 4 of 4 caught (3,605 s), `controls_can_fc.sh` 9 of 9 (6 of `test_can_fc`, 3 of `test_can_dist`, 7,147 s), `controls_can_j7.sh` 4 of 4 (5,925 s). With the two above, 19 of 19 CAN controls are caught on the c1050123 firmware (`controls/rest_summary.txt`; the full logs stay on the work machine, listed by SHA-256 in `controls/rest_original_files.sha256`).
