# I2C target: a START or STOP from the controller while the target sends (2026-12-24)

Measured with the target firmware as it was before its fix of 2026-12-24. With the fixed firmware of the repository `test_i2c_midread` passes 9 of 9, `test_i2c_midsend_a` 6 of 6 and `test_i2c_midsend_b` 7 of 7 ([r4_rerun_20261224](../r4_rerun_20261224)).

Reproduced on the RTL of commit 88ddbe43 (`src/` 8c316b21, the v4 RTL) with the firmware as it is in this tree (`firmware/i2c_target_gen.pe`, sha256 bed94bcb...), in RTL simulation (Icarus Verilog 11, cocotb 2.0.1). Registration before any run: `registration/PREREG_repro.md` (03:09:07, the cases, expected values, judging and prediction; its hashes in `registration/SHA256_prereg_repro.txt`). The seven tests ran with the registered test file as it is (`registration/test_i2c_midread.registered.py`); a later change, which added a wait for the firmware's settings and a control test for the fix, is `registration/test_change_after_registration.diff` and was not used for this run.

Result (`repro_orig/run.txt`, `repro_orig/results.xml`, `repro_orig/log.txt.xz`):

| test | cases | cases right (`I2C midread ...` lines of the log) |
|---|---|---|
| `test_i2c_midread_start`: a START in place of a data bit the target sends | 26 | 0 of 26 |
| `test_i2c_midread_stop`: a STOP in place of a data bit | 26 | 0 of 26 |
| `test_i2c_midread_ack_slot`: a START or STOP in the controller's ACK slot | 10 | 3 of 10 |
| `test_i2c_midread_normal` (control: a read ended with NACK and STOP, and a 9-clock bus clear) | 15 | 15 of 15 |
| `test_i2c_midread_held_low` | 12 | 2 of 12 |
| `test_i2c_midread_other_address`: the new address is one that is not on the bus (0x42) | 16 | 6 of 16 |
| `test_i2c_midread_fmp_setup`: START in the ACK slot at Fast-mode Plus, tSU;STA swept | 80 | 18 of 80 |

What happens: the target keeps counting the bits of the byte it was sending and does not see the START or STOP. On the next address it then answers NACK to its own address, pulls SDA where the controller expects its ACK (a false ACK, after which the controller reads wrong data), or pulls SDA low while the controller sends a 1 (a collision the controller sees as a lost arbitration). With a new address that is not on the bus (0x42) the target gives a false ACK for it or corrupts its address bits, so other devices on the same bus are affected too.

A controller that ends every read with NACK and STOP does not meet this case (all cases of the control are right). The case arises when a controller abandons a read: a reset of the controller, or a transfer given up and restarted.

Other firmware: ten other I2C target firmware files send their data bits the same way (they wait on SCL only and do not look at SDA): `i2c_target`, `tmp102`, `eeprom24`, `eeprom256`, `edid`, `qsfp`, `pca9555`, `i2c_uart_bridge`, `pmbus`, `smbus_target`, and also `i2c_target_gen_m`. These were classified by reading the code; they were not simulated. `pmbus` and `smbus_target` see a START in the NACK slot; the others miss it too.

Added 2026-12-25: the fix went into the firmware of the repository later on 2026-12-24 (commits `6f83a6c3` and `e201f5b6`, the twelve target files); `src/` did not change. The files of this folder are the state before the fix.
