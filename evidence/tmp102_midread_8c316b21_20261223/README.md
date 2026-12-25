# tmp102: a temperature read across a conversion end (2026-12-23)

The question: can a two-byte read of the temperature register (pointer 0, MSB then LSB) give the MSB of one conversion result and the LSB of the next? Hart 1 stores the two bytes at a conversion end; hart 0 loaded each byte only when it sent it. The test `test_tmp102_read_across_conversion_end` (scaled time, 8 Hz) alternates the input so that the register holds 7FF0h and 0010h in turn, and starts a pointer-0 read at 21 offsets from 150 us before to 30 us after the conversion end that takes the new value. Every read must be the old or the new result. All on the RTL of `src/` 8c316b21 (v4), Icarus Verilog, cocotb 2.0.1.

| run | where | firmware/tmp102.pe | test | result |
|---|---|---|---|---|
| 1_before_fix_expected_values_wrong.log | this PC | 0fb300d2 (before the fix) | first version: compared with the raw inputs 7FF0h and 0010h, but 0010h in the 13-bit input format is 0020h in the 12-bit result format | FAIL; most "MIX" labels are this mistake of the test; two reads are real mixes: -87 us 00F0h, -78 us 7F20h. Kept as the first run, with the wrong expected values |
| 2_before_fix.log | window-mini | 0fb300d2 | inputs 7FF0h and 0008h (results 7FF0h and 0010h, read once through the model first) | FAIL as it must: 19 of 21 one result; -87 us 00F0h and -78 us 7F10h mix |
| 3_after_fix.log | window-mini | 2b82343d (the fix) | as 2, and it marks the reads in which hart 1 stored the new MSB between the SCL falls that start the MSB and the LSB | PASS: 21 of 21 one result; 2 of 21 reads had the store between the two bytes (-87 and -78 us), both read the old result |

The `*_inputs.sha256` files are the SHA-256 of firmware/tmp102.pe and test/test_tmp102.py of each run. The fix loads the MSB and the LSB in two consecutive ticks when the MSB is sent (hart 1 stores them in two consecutive ticks); it holds while the host does not read the data memory during the transfer (docs/tmp102.md, docs/host_read_steal.md). The window-mini logs name the home folder of that machine; they are kept as written.
