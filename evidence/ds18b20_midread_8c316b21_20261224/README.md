# ds18b20: Read Scratchpad across a conversion end, measured (2026-12-24)

The limit in docs/ds18b20.md: a Read Scratchpad during a conversion can see the result being copied in. This run measures it at nine points. RTL of `src/` 8c316b21 (v4), firmware/ds18b20.pe of the submitted tree (sha256 709bb1e1...), Icarus Verilog and cocotb 2.0.1 on window-mini (WSL), 10,058 s.

The test is not in `test/`: the test files were frozen for the claims run of 2026-12-24, so it is kept here as `test_ds18b20_midread.patch` (a new test, `test_ds18b20_read_scratchpad_across_conversion_end`, added to test/test_ds18b20.py; with it the file has sha256 e7ba56b8..., `inputs.sha256`).

What it does: 12 bits, scaled time (time base / 100). The sensor input alternates between 07D0h and FC90h (results 07D0h and FC90h at 12 bits). For each of nine offsets d = 0.50 to 6.00 ms: Convert T without polling, wait d, Reset and Read Scratchpad (9 bytes); then wait until the conversion is surely over and read again, which must be the new result with a good CRC. Each first read is classed by its bytes 0 and 1 (old, new, or one byte of each) and by the CRC byte. The test fails only on a read whose bytes 0 and 1 are not one result and whose CRC is still good.

Result (`run.log`, line `DS18B20 midread`; TESTS=1 PASS=1):

| d after Convert T | bytes 0, 1 | CRC byte |
|---|---|---|
| 0.50, 1.19, 1.88, 2.56, 3.25 ms | the old result | does not match bytes 0 to 7 |
| 3.94, 4.62, 5.31, 6.00 ms | the new result | matches |

No read had bytes 0 and 1 from two results. The conversion end fell between 3.25 and 3.94 ms; that interval was not measured. Which byte made the CRC fail in the first five reads was not recorded (the log keeps bytes 0 and 1 only). `run.log` was written on window-mini and names that machine's home folder; it is kept as written.

**A calculation added afterwards** (`crc_order_check.py`, written by the director on 2026-12-24, output `crc_order_out.txt`, reproduced here). It follows the order in which hart 1 stores (byte 0, byte 1, then the CRC byte) and the order in which a read sends them, and counts the reads whose CRC byte matches bytes 0 to 7 while the temperature is neither the old nor the new result: 0 of 405,100 cases. The cases are 20,000 random pairs of old and new temperatures plus the 255 pairs whose CRC is the same, each with every point at which the three stores can fall between the reads of the bytes. As a control, the same count with the CRC cut to 2 bits finds 29,966 such reads. It is a sample of pairs, not every pair. The CRC routine is checked against the example of Maxim application note 27 before the count.
