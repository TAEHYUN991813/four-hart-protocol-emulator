<!-- 원인 시험 묶음(cause)의 기대를 보드 실행 전에 적은 문서: 세 단계의 근거, 줄마다의 기대와 그 반대의 뜻 -->
# Why does S0 fall now and then? What we expect, written before the run

Written 2026-12-26 20:38 (KST), before any board run of this kit. Everything below was tried on an emulator only (section 5).

## 1. What was seen

- In the long run some echo rows had wrong characters, and nobody recorded the voltage.
- In the record of 19:35 (folder g474_scope_dev_c16c4d8b_20261226_1935, line LVL 28) echoes failed from t = 588.8 s to t = 592.0 s. S0 was measured once in this time: 0.851 V. S1 was at 3.27 V and S3 at 1.035 V.
- In the record of 20:04 (folder g474_scope_dev_c16c4d8b_20261226_2004) the F446 was put in SWD mode, then in JTAG mode. In each mode we sent 5 million characters and watched for 3 minutes more. There was no event in either mode. So if the F446 causes the events, they are rare in SWD mode too.
- The chip alone pulls S0 to 0.448 V. So 0.85 V means that something else pulled S0 down while the chip sent a 1.

## 2. The suspicion

The STM32F446 board is still on the lines: its SWCLK is S3 and its SWDIO is S0, behind 220 ohm.

1. It starts in JTAG mode. nTRST is held low, so its TAP stays in Test-Logic-Reset. In this state it accepts the 16-bit JTAG-to-SWD sequence.
2. Data on S0 contains this sequence by chance. Then the F446 is in SWD mode.
3. Nobody drives S3 in the echo rows. It rests near 1.03 V, and noise makes clock edges. Now and then a read request fits, and the F446 answers by pulling S0 low.

What Arm's document says about step 1 and 2 (IHI 0031G, B5.2.1 and B5.2.2): "Switching from one protocol to the other can only occur when the selected interface is in its reset state. The JTAG TAP state machine must be in its Test-Logic-Reset (TLR) state and the SWD interface must be in line-reset." The 50 ones before the sequence are only there to reach this state. With nTRST low the TAP is always in it, so the sequence should work anywhere in a stream. The way back needs a line reset, 50 ones, right before.

## 3. A correction, found while writing this kit

The sequence did not come from the SPI rows of the long run.

- S3 is the chip select there, not the clock (g474_spi_unit.c line 4: SCK PA5 = S2, NSS PA4 = S3). The F446 gets one clock edge a transfer, and it reads the last bit on S0.
- The rows spi_m* repeat the same three transfers, then the same two (spi_pc.py lines 25 to 27). The bits have a period of 3 or 2. The sequence 0111 1001 1110 0111 has neither.
- The rows pbspi_* read and write in turn, and the read frame never changes (spidpb_pc.py). So every second bit is constant. In the sequence neither the even nor the odd bits are constant.

Two ways remain. Noise edges on the floating S3 clocked in the data of other rows, about 65,536 edges on average for one switch. Or the F446 was in SWD mode already, left by an older test. We do not know its mode before 20:06 today: the first try through the chip at 20:01 got no answer (S3 did not reach a high level), and at 20:06 we switched it ourselves. So this kit can show what is possible. It cannot show what happened in that run.

## 4. The rows and what we expect

| Row | What it does | If the suspicion is right | If it is wrong |
|---|---|---|---|
| FOUND | asks the F446 for its mode, without a switch sequence | jtag (we left it so) | - |
| T1 rnd, 10 streams | 2^20 random bits on S0, 1.125 MHz clock on S3 | after = swd, 10 of 10. The sequence is in the ten streams 20, 15, 19, 17, 17, 12, 17, 18, 20 and 22 times | after = jtag: random data does not switch it |
| T1 avoid, 10 streams | the same bits; only the last bit of each sequence is turned over (as many bits as above) | after = jtag, 10 of 10 | swd: something else switches it |
| T1 ones, 10 streams | the same clock, data always 1 | after = jtag, 10 of 10 | swd: the clock alone does it |
| VTH | the lowest high level and the highest low level of SWCLK that still work | the data sheet (DS10693, table 56) allows a low level up to 0.99 to 1.115 V and asks for 1.785 V or more as a high level; typical distance 0.33 V | - |
| NOISE | counts the clock edges that the F446 sees while nobody clocks it, S3 free and at 7 levels, S1 quiet and busy | edges at the levels between the two values of VTH, more with S1 busy; S3 free (1.03 V): few or none | no edge at any level: noise cannot clock it |
| T2 swd, "after a line reset" | echo in bursts of 32 characters, each after a line reset, 5 s a level | events at the levels where NOISE (busy) counts edges, none elsewhere | no event anywhere |
| T2 jtag, "after a line reset" | the same, but each burst starts in JTAG mode | no event at any level | events: the F446's SWD answers are not the cause |
| T2 jtag, steady and gaps | plain echo, 2.5 s each | the mode afterwards is swd at the levels with many edges (step 2 by noise) | always jtag |
| T2, S3 free | the real condition | few or no events in 5 s, because they were rare in 8 hours | - |
| LOW, chip released | a read is stopped while the F446 sends a 0 | S0 between 0.45 and 0.52 V | above 3 V: the F446 did not answer |
| LOW, chip idle | the same while the chip sends a 1 | S0 near 0.85 V, the level of the record of 19:35 | another level: the record had another cause |
| T3 | samples of up to six events | runs of many samples between 0.6 and 1.0 V: the chip sends 1, the F446 sends 0 | only 0.448 V and 3.27 V: the chip itself sent the wrong level |
| END_MODE | the F446 asked at the end | jtag | - |

We will say that the F446 can cause such events only if T2 swd has events, T2 jtag "after a line reset" has none, and T3 or LOW shows the level 0.85 V. If S3 free gives no edge in NOISE, we will say that too: then the kit shows the mechanism at other levels, not at the real one.

Limits. The DAC holds S3 with about 8 kohm, the free line has about 24 kohm. The line reset before each burst is ours; in the long run it had to come by chance. In T3 the ADC also samples S3 and moves it a little (0.12 V in earlier records). T2 and NOISE run without the ADC.

What the kit sends to the F446: line resets, the two switch sequences and reads of DPIDR. Random data can form other requests by chance. Nothing is written on purpose, and its core stays in reset.

## 5. Tried before

- Emulator (dev/emu_cause.cpp with dev/test_cause.sh): the G474 program runs unchanged on a model of the lines and of the F446, with the PC script. Three cases: the suspicion right (yes), no target on the wire (no), a target that wants 50 ones before the sequence and a line without noise (ones). The numbers of the runs are in dev/test_cause_out.txt.
- The model's input levels, noise and pulls are assumptions. It checks the programs, not the board.
