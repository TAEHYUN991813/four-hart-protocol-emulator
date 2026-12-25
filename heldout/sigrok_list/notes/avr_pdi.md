<!-- Source, judgement, speed and failure record of sigrok row avr_pdi (Atmel XMEGA PDI, chip = programmer) -->
# avr_pdi (plan section 5, row 45)

- Role of the chip: programmer (host). It always drives PDI_CLK, sends the bytes given by the host as PDI frames, receives the response frames of the target and returns them to the host. The test imitates the XMEGA target (device). Firmware `fw/avr_pdi.pe`, test `heldout/sigrok_list/test/test_avr_pdi.py`, planted bug `fw/avr_pdi_bug.pe`.
- Source: the chapter "PDI - Program and Debug Interface" of the Atmel AVR XMEGA AU manual (the original was not available in this session, written from memory): sample on the rising edge and change on the falling edge, frame = start 0 + 8 bits LSB first + even parity + 2 stop, IDLE allowed between frames, enabled after 16 or more clocks with PDI_DATA high, commands LDS/LD/STS/ST/LDCS/REPEAT/STCS/KEY and operand sizes, guard time of CTRL.GTVAL (0: 128 ~ 6·7: 2 bits), STATUS.NVMEN is turned on by the NVM key 0x1289AB45CDD888FF, and with a wrong parity or stop bit the target goes into an error state and accepts nothing until BREAK.
- What the test model looks at: the enable condition (16 clocks with DATA high), parity and two stop bits for each programmer frame, decoding of the commands, and a response after the guard time. Order: STCS CTRL 0x05 (guard 4 bits), LDCS STATUS (0x00), KEY, LDCS STATUS (0x02), LDS 0x01000090 (device ID 0x1E), STS 0x01002000 = 0x5A, read again with LDS (0x5A). The chip side also looks at the parity and stop bits of the received frames and leaves errors in data memory 0x10, and the test looks that it is 0.
- What the decoder does not look at: the second stop bit (the decoder looks at only one), the enable sequence and guard time, the direction change, the clock frequency. A frame with a parity error is not passed on as a byte, but there is no separate mark that the command concerned was wrong. The BREAK handling has a defect such as `bitval == '0'` (comparison with a character), so BREAK was not used.
- Words (peasm): 119 (planted bug 121).
- Speed: spec (PDI_CLK 1.04 MHz, half period 12 ticks = 480 ns; remembered as inside the PDI_CLK range of the manual).
- Planted bug: sends the parity of the transmitted frames as odd. The target model goes into the error state with a parity error at the first frame, and the test catches it.
- First failure and why: first run PASS (1.80 ms of simulation, wall clock 721 s), first judgement AGREES (7 of 7). This decoder does not use the sample rate, so it is not affected by the timescale problem of the shared judge_row.py.

## Check results

| Check | Result |
|---|---|
| `run_row.sh avr_pdi` | PASS (TESTS=1 PASS=1, late flag 0) |
| `judge_row.py avr_pdi` (both the shared judge before the fix and the one fixed at 01:23) | AGREES (7 of 7, the flipped record differs) |
| `FW=avr_pdi_bug.pe run_row.sh avr_pdi` | FAIL (rc 2, `AssertionError: parity error in frame 0xc2`: the target model catches it at the first frame) |

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
