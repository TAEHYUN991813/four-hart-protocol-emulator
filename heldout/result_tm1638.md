# Result: blind-3 task 6, tm1638 (firmware firmware/tm1638.pe)

Pre-registration: heldout/prereg_tm1638.md (commit 70d42a2d, before the first simulation).
Evidence: evidence/blind3_tm1638_20261214/ (logs, results.xml, pin VCDs gzipped, judge command lines and outputs).

| Column | Value |
|---|---|
| Started (UTC) | 2026-12-13T15:54:51Z |
| First passing test (UTC) | 2026-12-13T15:59:13Z or earlier (`test_tm1638_display` passed in run 1, the first simulation; log mtime); whole module 6/6 at 16:00:56Z |
| Ended (UTC) | 2026-12-13T16:14Z (this file) |
| Time taken | about 20 min (4 min to the first pass, the first firmware version passed every test) |
| Firmware words | 122 (`tools/peasm.py firmware/tm1638.pe`); one hart |
| Setting bytes | 0 (no Protocol Block register; hart pins and timer only) |
| External judge | sigrok-cli 0.7.2, libsigrokdecode 71f4514 `spi` (clk = P1 CLK, mosi = P2 DIO, cs = P0 STB active low, CPOL 1, CPHA 1, LSB first, 8 bits) on the pins of the simulation VCD (`fst2vcd tb.fst` filtered to p0..p2 by `vcd_pins.py`, read with `vcd:downsample=1000`). Run 1 (test_tm1638): 36 STB periods, 100 bytes, equal to the transfers the host requests must give (`judge.py`): MATCH. Boundary run (test_tm1638_bound): 10 periods, 38 bytes: MATCH. No warning annotation. |
| Negative control of the judge | 1 clean: MATCH (above). 2 changed signal: DIO inverted for one 1.2 us bit cell at 1,038,280 ns (bit 6 of the first 40h): decoded 00h instead of 40h, DIFF (`flip_note.txt`, `judge_flip.*`). 3 planted-bug firmware `write_msb_first`: 17 periods, first 02h instead of 40h, DIFF (`judge_ctl_msb.*`). Judge accepted. |
| Tests / firmware controls | test_tm1638: 6/6 pass (model, display, fixed_and_control, keys, slow_dio, stb_idle). Boundary module test/test_tm1638_bound.py: 2/2 pass (addr + n = 16 at 14+2 and 15+1, n = 17, addr + n past 255, unknown request byte all E1h with no transfer and the parser in step; 16-byte write after them; all 24 keys = 77h x 4 at tPLZ 300 ns; no key). Controls (test/fw_controls/tm1638.json, copies in evidence/.../controls): `write_msb_first` fails display, fixed_and_control, stb_idle (keys and slow_dio pass: 42h is the same MSB or LSB first); `twait_1200ns` fails keys, slow_dio, stb_idle (IX Twait 1200 ns < 2000); `key_bit_read_after_fall` fails keys, slow_dio, stb_idle. Each fails the test named for it; the clean copy passes them. |
| Measured timing | CLK period 1.2 us (phases 600 ns), Twait 2.4 us, last rise to STB high 1.8 us, STB high >= 1.2 us; no late flag. |
| What the chip could not do | Nothing found within the data sheet features the tests cover. Not done (out of the test contract): reading fewer than four key bytes, the test-mode bit B3 (internal use). |
| Model vs source | No disagreement found; heldout/failures_tm1638.md not needed. The model takes Twait 2 us (IX note 1) over the table's 1 us; the firmware waits 2.4 us, so it meets both. |
| Outcome | pass |

`git diff --shortstat rtl-freeze-v1..HEAD -- src macro info.yaml`: empty at every commit of this task.
Document rule: docs/su.md of the pre-registered reading list was renamed docs/pblock.md before the freeze; pblock.md was not needed (plan A, no setting register).
