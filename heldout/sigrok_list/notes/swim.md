<!-- Source, judgement, speed and failure record of sigrok row swim (STM8 SWIM, chip = debugger host) -->
# swim (plan section 5, row 46, predicted "maybe")

- Role of the chip: debugger (host). It sends the entry sequence, checks the synchronisation frame of the target, sends command and byte frames with low-speed bits, and receives ACK and read bytes. The test imitates the STM8 target. Firmware `fw/swim.pe`, test `heldout/sigrok_list/test/test_swim.py`, planted bug `fw/swim_bug.pe`.
- Source: ST UM0470 "STM8 SWIM communication protocol and debug module" (the original was not available in this session, written from memory): entry sequence = four 1 kHz pulses then four 2 kHz pulses, synchronisation frame of the target = 128 SWIM clocks low (16 us at HSI/2 = 8 MHz), low-speed bit = 22 SWIM clocks ("0" = low 20 + high 2, "1" = low 2 + high 20), frame = start bit (host 0, target 1) + 3 command bits or 8 byte bits MSB first + even parity + ACK(1)/NACK(0) from the receiver, ROTF = 001, after N and address E·H·L the target sends N bytes, WOTF = 010, after N, E·H·L the host sends N bytes.
- Places where the memory is not certain: the low at the very start of the entry sequence (the firmware starts with 16 us low) and the way the pulses are counted. The decoder looks for the spacing between rising edges as "four of length L, four of half of it", so after 16 us low the firmware sends (high 500 us, low 500 us) four times and (high 250 us, low 250 us) four times. The target model also recognises the entry by the rising edge spacing (four of 1 ms, four of 0.5 ms). This part was matched by looking at the decoder source, so it may differ from the figure of UM0470. The 16 us low falls inside the decoder's synchronisation frame length window (7.3 ~ 35.5 us), so the decoder also marks it as `synchronization frame` (the first line of the expected values).
- What the test model looks at: the spacing of the entry sequence (±2 %), the period of host bits 21 ~ 23 SWIM clocks and the low length (1 ~ 3 / 19 ~ 21 clocks), start bit and parity (NACK if wrong), byte count and address of ROTF/WOTF, the host's ACK for each target byte. The chip side also checks the synchronisation frame length (8 ~ 32 us), the start bit 1 and the parity of target frames and tells the host.
- What the decoder does not look at: parity (only marks the place), the absolute frequency of the entry sequence (only the ratio), the range of the bit period (follows the length of the first bit), sending again after NACK.
- Words (peasm): 209 (planted bug 211).
- Speed: spec (low-speed bit 2.76 us = 69 ticks: low 63 + high 6 / low 6 + high 63, 22.1 clocks at a SWIM clock of 8 MHz).
- Planted bug: sends the parity of byte frames inverted (command frames unchanged). The target model gives NACK and the test catches it at the ACK check.
- First failures and why:
  1. The waiting time of the test for the entry command was set to 1 ms (the entry sequence alone is 6 ms), so it failed with a timeout on the test side. Fixed to 10 ms.
  2. The second byte of ROTF was missed (`timeout, got [1, 90, 1]`). After the chip sent ACK for the first byte, it waited through all 63 ticks of high of that bit before waiting for the next start bit, and the target's start bit ("1" = 250 ns low) had already passed in that time, so the chip took the first data bit as the start bit. It was fixed to send ACK with only 6 ticks of low and wait for the next start bit right away.
- Judge problem: the swim decoder reads the sample rate in `start()`, and sigrok-cli 0.7.2 passes the sample rate of a VCD input after the session has started, so with judge_row.py (VCD) any record ends with an exception (second section of notes/batch_C.md). The result of turning the same VCD into srzip and running it with the same `-P`, `-A` is written separately.

## Check results

| Check | Result |
|---|---|
| `run_row.sh swim` | PASS (TESTS=1 PASS=1, late flag 0; 9.57 ms of simulation, wall clock 364 s; host bit period fixed at 2760 ns) |
| `judge_row.py swim` (the same with the shared judge fixed at 01:23) | Cannot judge: sigrok-cli ends with `Failed to start decode session.` (VCD input, second section of batch_C.md) |
| Same judgement, wrapper with integer timescale + decoding through srzip | AGREES (22 of 22: entry sequence, two synchronisation frames, command, byte count, address and data of two WOTF and two ROTF; the flipped record differs) |
| `FW=swim_bug.pe run_row.sh swim` | FAIL (rc 2, the target model rejects the first byte frame: `host frame [0, 0, 0, 0, 0, 0, 0, 0, 1, 0] rejected`) |

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
