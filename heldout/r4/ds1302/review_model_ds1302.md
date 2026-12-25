# Review of the ds1302 model and tests (blind round 4, pick 6)

Reviewer: a session other than the one that wrote the tests (sub2), 2026-12-23.
Files: `test/ds1302_model.py` (sha256 8c74a18bbdd4e978...), `test/test_ds1302.py` (b70b4f94e50dbd45...), uncommitted.
Source: Maxim / Analog Devices, DS1302 data sheet, REV 3/15, 13 pages (sources/ds1302/DS1302.pdf). Text taken with `pdftotext -layout`; Figures 6 and 7 (p. 12) were read from the rendered page.
Task row: DS1302 real-time clock three-wire interface (CE, SCLK, bidirectional I/O, burst mode); the chip is the device.

Model runs on a copy of the tree (linux-mini, Icarus Verilog 13.0, cocotb 2.0.1, one at a time):
- `DS1302_SIDE=model`, all 12 tests: 12 pass, 60 s.
- Each of the 28 planted faults of `FAULTS` with the test named for it: 28 of 28 fail that test.

## 1. Values against the source

AC characteristics, p. 11, column VCC = 2.0 V (the column the tests judge) and 5 V:

| Symbol | Source 2.0 V / 5 V | Model AC | Who keeps it | Verdict |
|---|---|---|---|---|
| tDC data to CLK setup, min | 200 / 50 ns | 200 / 50 | host | match |
| tCDH CLK to data hold, min | 280 / 70 ns | 280 / 70 | host | match |
| tCDD CLK to data delay, max | 800 / 200 ns | 800 / 200 | device, judged | match |
| tCL CLK low, min | 1000 / 250 ns | 1000 / 250 | host | match |
| tCH CLK high, min | 1000 / 250 ns | 1000 / 250 | host | match |
| tCLK frequency, max | 0.5 / 2.0 MHz (min DC) | period 2000 / 500 ns; slow_clock goes down to 25 kHz and 400 us pauses | host | match |
| tCC CE to CLK setup, min | 4 / 1 us | 4000 / 1000 ns | host | match |
| tCCH CLK to CE hold, min | 240 / 60 ns | 240 / 60, from the last rising edge | host | match, Figure 7 |
| tCWH CE inactive, min | 4 / 1 us | 4000 / 1000 ns | host | match |
| tCDZ CE to I/O high-Z, max | 280 / 70 ns | 280 / 70, from the CE fall | device, judged | match, Figure 6 |
| tCCZ SCLK to I/O high-Z, max | 280 / 70 ns | 280 / 70, from the SCLK rise | device, judged | match, Figure 6 |

Protocol and registers:

| Item | Source | Test / model | Verdict |
|---|---|---|---|
| Command byte | p. 5, Fig. 3: bit 7 = 1 (0 disables writes), bit 6 RAM/CK, bits 1 to 5 address, bit 0 RD/WR, LSB first | (a); writes with bit 7 = 0 change nothing (clock, RAM, both bursts) | match |
| Input timing | p. 6: data valid at the rising edge | taken at rising edges (planted `sample_on_fall` caught) | match |
| Output timing | p. 6: output on the falling edge; first bit on the first falling edge after the last command bit; tri-stated on each rising edge | D0 on the 8th falling edge, tCDD, tCCZ (planted `data_on_rise`, `no_release_on_rise`, `late_data` caught) | match |
| SCLK at CE rise | p. 6: SCLK 0 when CE goes high | host always does | match |
| CE low | p. 6: all transfer ends, I/O high-Z | cut commands and reads, idle SCLK with CE low, tCDZ (planted `ce_not_reset`, `late_release_ce` caught) | match |
| Data input | p. 6: eight cycles after the command, extra cycles ignored, bit 0 first | `extra_clocks` (planted `extra_write` caught) | match |
| Data output, extra cycles | p. 6: "Additional SCLK cycles retransmit the data bytes ... so long as CE remains high" | the same byte again | see 2 |
| Clock burst | p. 6, 8: address 31 (BEh/BFh), eight registers from address 0, all eight must be written; trickle not in the burst | seven bytes transfer nothing, a ninth byte is ignored and 90h is unchanged | match |
| RAM burst | p. 6, 8: FEh/FFh, 31 bytes, each written byte is transferred | five-byte burst changes five bytes | match |
| Registers | p. 9, Table 3: 80h to 90h, C0h to FCh, BCD ranges | nine registers and 31 RAM bytes, each at its own address (planted `ram_a4` caught) | match |
| Read buffers | p. 6, 8: user buffers synchronized at the CE rise | a burst read begun before a change gives the old time in all eight bytes (planted `no_buffer` caught) | match |
| Seconds write | p. 6: countdown chain reset at a seconds write; write transfers at the CE fall | next second one second after the CE fall, also after a second write in the middle of a second (planted `chain_not_reset`, `commit_needs_low` caught) | match |
| CH | p. 7: seconds bit 7 = 1 stops, 0 starts | time stands still for 2.5 s with CH = 1 (planted `ch_ignored` caught) | match |
| 12/24 hours | p. 6: hours bit 7 = 1 12-hour, bit 5 PM | noon, 1 PM, midnight; 23 h, 12 AM, 11 PM written and read | match |
| Day of week | p. 6: increments at midnight | 7 to 1 at midnight (planted `no_midnight_day` caught) | match |
| Calendar | p. 1/2 (features), Table 3 | months of 28, 29, 30 days; leap year 2024; 99 to 00 | match |
| WP | p. 7, 8: bits 0 to 6 forced 0; WP prevents writes to any other register; a clock burst under WP transfers nothing, the control register included | (h) and `write_protect` (planted `ctrl_bits`, `wp_ignored`, `wp_not_trickle`, `wp_burst_ctrl` caught) | match |
| Power-on | p. 7, Table 2: trickle 0101 1100 = 5Ch; CH and WP not defined; time and RAM not given | only 5Ch is checked before a write (planted `trickle_zero` caught) | match |
| Pins | p. 4 (pin list): CE and SCLK inputs | the chip must not drive P0 or P1 (`link.foreign`) | match |

## 2. The readings the writer asked about

- **Second tolerance 1 % (no figure in the source).** p. 5 makes the accuracy a matter of the crystal and gives no number. 1 % of the shortened second (20 us at SECOND_MS = 2) is the test's own allowance, stated next to `second_of`. It is applied symmetrically, and it accumulates to 4 % over four seconds as the check of the fourth second expects. Accepted.
- **Extra cycles after a single read give the same byte.** The source says the additional cycles "retransmit the data bytes". "Retransmit" means sending again what was sent; reading it as continuing to the next register would be new data, not a retransmission. The following sentence ("permits continuous burst mode read capability") is about keeping the clock running, not about the address. The test's reading is the one the wording supports, and the head says so. Accepted.
- **tCCH from the last rising edge.** Figure 7 (p. 12, rendered) draws tCCH from the last rising edge of SCLK to the CE fall, with SCLK still high. Accepted, it is the figure.
- **Single read with 15 SCLK cycles; the judge session with 16.** The first data bit comes on the falling edge of the 8th cycle (p. 6), so D7 comes on the 15th falling edge and stays until CE falls. That is the 15 cycles of Figure 4. The 16th cycle of the judge session only lets a decoder that samples on rising edges see D7. Its falling edge starts the retransmission, which the judge does not look at. Accepted.
- **Only 5Ch of the power-on values.** Table 2 gives 5Ch for the trickle register; p. 7 calls CH and WP "not defined"; the time and the RAM have no stated value. Nothing else can be checked. Accepted.

Other notes (no change needed):
- Looser than it could be: a read command with bit 7 = 0 is not tested. The source says only that writes are disabled, so this is right.
- Not tested, outside the row: trickle-charger electrical behaviour, VCC switching, the 5 V column (available with DS1302_VCC=5V and stated as not counting).
- The host drives the opposite level on I/O outside tDC to tCDH (the hatched parts of Figures 6 and 7). This is the hardest host the table allows.

## 3. "Passes when" sentences against the code

The sentences of all 12 tests describe what their bodies check, with the right numbers:
- figure4: 15 cycles, 800 ns valid, released 280 ns after each rise and after the CE fall;
- registers: 5Ch first, control bit 7 only, BCD in both hour modes, with CH = 1 and CH = 0;
- ram, write_protect, clock_burst (seven bytes no transfer, ninth ignored, 3.5 ms later unchanged), ram_burst (cut at 27 bits);
- extra_clocks, ce (1 to 7 command bits, reads cut after 1, 2, 5 and 8 bits, tCCH 240 ns), slow_clock (25 kHz, 9:1 ratios, 400 us pauses);
- second (2.5 s halted; one second after the CE fall; the fourth after four), calendar, judge.

The module head says "the two tests of the running clock use 2 and 3 ms; every other test uses 1000", which matches `second_of(2)`, `second_of(3)` and `boot(dut)`.

## 4. Late flag

`test/README.md` (line 34) says: "A new test takes `@no_late_at_end`". The two other decorators of `late_check.py` (`@late_only_by_wait`, `@late_on_purpose`) are for firmware that is known to be late by design, each with a stated reason, listed in docs/verification.md ("Static deadline check", the decorator table). No firmware existed when these tests were written, so `@no_late_at_end` on all 12 tests follows the rule. The device tests of the repository whose clock comes from the host do the same: test_eeprom93 has 3 and test_device 9 `@no_late_at_end`, and neither has another decorator.

One consequence: a firmware that lets its period timer run on while it waits for SCLK edges would fail on the flag and not on the wires. The rule then needs a stated reason before the decorator changes, which is a decision for after the firmware, not a fault of the tests.

REVIEW PASS
