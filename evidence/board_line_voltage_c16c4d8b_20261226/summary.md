# board_line_voltage_c16c4d8b_20261226

**Result.** Most likely the five errors of the [8-hour run](../board_g474_soak_c16c4d8b_20261226/summary.md#the-rows-that-failed) came from our test bench, not from the chip. This is not proved.

- A second microcontroller board was still wired to the same lines. Nobody drove one of these lines, so it picked up the signals of its neighbour, and the board took them for the clock of its debug port.
- In a separate test this board pulled the chip's output line down to 0.86 V while the chip sent a 1. A record of an error, made earlier that evening, shows 0.85 V.
- One of the five rows, `spic_m1_500`, has another likely cause: our own program on the microcontroller gave up a transfer after 3 ms without a byte.

**What this cannot say.** The 8-hour run did not record the voltage, so nothing here shows that the board really did this in that run. In the test we also sent the "line reset" that wakes the port before each burst; in the 8-hour run it would have had to come by chance.

## The cause test, first

Folder `g474_cause_dev_c16c4d8b_20261226_2050` ([record](cause_test/run_20261226_2050/run_main/cause.txt)); what was expected was written and time-stamped before the run ([EXPECTED_cause.md](cause_test/kit/EXPECTED_cause.md), with its `.ots`); the result as written by the kit: [RESULT_cause.md](cause_test/kit/RESULT_cause.md).

The lines: S0 carries what the chip sends (its pin P0); S1 is its other line (P1); S3 is a line that nobody drives in most rows. The second board (NUCLEO-F446RE) has its debug clock (SWCLK) on S3 and its debug data pin (SWDIO) on S0, behind a 220 Ohm resistor (R30).

| What was done | What came out | What it means |
|---|---|---|
| Random bits on the data line (S0) with a clock on S3, 10 streams of 2^20 bits, the debug port of the second board in JTAG mode at the start | SWD mode afterwards in 10 of 10 streams | random data can switch the second board's debug port on by itself |
| Control: the same bits with only the last bit of each switch pattern turned over | SWD mode afterwards in 0 of 10 | it is the switch pattern that does it |
| Control: the same clock, the data always 1 | SWD mode afterwards in 0 of 10 | the clock alone does not do it |
| S3 left to itself (nobody drives it, as in the echo rows): voltage, and clock edges counted by the second board | S3 at 1034 mV. S1 quiet: 198 edges in all over 20 trials (about 10 a trial), and about 8 a trial even when S3 was let go for 5 ms only, so they come right after S3 is let go, not from a resting line. S1 busy: 33 edges or more (more than we can count) in 20 of 20 trials | a resting line gives few edges, a busy neighbour line gives more than we can count |
| Plain echo of characters with the debug port in JTAG mode and S3 left to itself | 240000 + 4000 characters, then the port was in swd mode | it switched itself on during ordinary traffic |
| Echo in bursts of 32 characters, each after a line reset, port in SWD mode, S3 free | 7765 bursts: 144 with events (3108 wrong characters) | in SWD mode the second board pulls the chip's line down |
| The same with the port in JTAG mode | 7164 bursts: 0 with events | in JTAG mode it does not |
| A read stopped while the second board sends 0: the chip sends 1 / the chip lets go | S0 = 856 mV / 460 mV (the chip's own low: 448 mV) | 856 mV is the level measured at the error of 19:35 (851 mV) |
| Echo with the samples kept around each event (S3 free) | 11940 trials: 182 events; kept windows show runs of about 200 us between 0.6 and 1.0 V | the chip sends 1 while the second board sends 0 |
| The port's mode asked at the start and at the end | FOUND mode=jtag / END_MODE jtag | it was left in JTAG mode |

With the port started in JTAG mode, events also came in the plain echo at S3 = 1200 mV, in rows where the port had switched itself to SWD during that echo (`SUM T2 f446=jtag`).

The rows with the port in SWD mode at S3 = 1350, 1500, 1650, 1300mid mV gave no event, but they are no evidence either way: the port had left SWD mode in the plain echo before them and the bursts did not switch it back, a fault of the test kit (RESULT_cause.md, note 5).

In `scope_20261226_2004` the microcontroller put the second board's debug port in SWD mode on purpose (DPIDR read 100 of 100 times, 0x2BA01477): 0 event(s) followed in that mode; after it switched the port back to JTAG (DPIDR then 0 of 100), 0 event(s) followed in 8.3 min (the SWD part lasted 9.4 min). With no event in either mode, this switching test neither proves nor rules out the cause. 

`spic_m1_500` lost its last byte, not a clock edge and not a wrong bit; it is most likely our receiving program's own time limit, not the chip and not the second board (not proven): the registered `g474_spic_unit.c` gives up a transfer when no byte comes for 3 ms (`#define PARTIAL_US  3000u`, line 76, used on line 220). In that row 1,999 of 2,000 transfers arrived whole, 1 was broken, no byte was wrong (`xfers=1999 partial=1 rx_bytes=31999 rx_bad=0`), and the longest pause inside a transfer was 4509 us; the board's Linux paused longer than 3 ms in 35 of the 140 spic rows of the 8-hour run (longest 7279 us).

The chip's own counters in the wrong rows of the 8-hour run: `spic_m0_1042` no error, `uart_115200_8O1` no error, `uart_1000000_8N1` no error, `uart_1000000_8O1` no error, `spic_m1_500` no error.


## The five wrong rows of the 8-hour run

| Round folder | Row | The judge's line |
|---|---|---|
| `g474_soak_c16c4d8b_20261226_1436` | `spic_m0_1042` | 2000 transfers of 16 bytes sent, 2000 arrived whole, 0 broken, wrong bytes 210, framing, noise and overrun flags 0; wrong bytes of the answers at the chip 0; longest pause inside a transfer 1640 us; late 0 0 |
| `g474_soak_c16c4d8b_20261226_1616` | `uart_115200_8O1` | sent=100000 got=100000 bad=1 pe=0 fe=0 ne=0 ore=0 | chip ovr=0 framing=0 parity=0 both=0 break=0 late=0000 |
| `g474_soak_c16c4d8b_20261226_1616` | `uart_1000000_8N1` | sent=3000000 got=2999995 bad=530970 pe=0 fe=2 ne=0 ore=0 | chip ovr=0 framing=0 parity=0 both=0 break=0 late=0000 |
| `g474_soak_c16c4d8b_20261226_1616` | `uart_1000000_8O1` | sent=3000000 got=2999966 bad=1001010 pe=13 fe=15 ne=0 ore=0 | chip ovr=0 framing=0 parity=0 both=0 break=0 late=0000 |
| `g474_soak_c16c4d8b_20261226_1616` | `spic_m1_500` | 2000 transfers of 16 bytes sent, 1999 arrived whole, 1 broken, wrong bytes 0, framing, noise and overrun flags 0; wrong bytes of the answers at the chip 0; longest pause inside a transfer 4509 us; late 0 0 |

ECHO answers: the time of the last character received, against the time of the clean echoes of the same row in all rounds ([soak/echo_times.txt](soak/echo_times.txt)): `uart_1000000_8N1` 5.4 ms late; `uart_1000000_8O1` 8.8 ms late; `uart_1000000_8O1` 1.5 ms late; ended at the usual time: `uart_115200_8O1`.

## What was measured

- The microcontroller's ADC sampled the two lines at the pins PA7 (S0, the line of the chip's P0) and PA6 (S1, P1); its program is [g474_uart_scope3_unit.c](tools/g474_uart_scope3_unit.c) ([README](tools/README_line_scope.md)).
- Wetting watch: the chip ran its echo program, so P0 kept its '1' on S0; after a burst of characters the lines rested and every sample was compared with 2.5 V.
- Echo: characters both ways with the samples kept around every error.

Events caught by the quick probes and the rest-level lines between the parts (PROBE and LVL lines; mV at the LVL nearest in time, within 10 s;
12 late answers of long echoes were given back to their commands first):

| Run | t (s) | Time | Kind | What broke | S0 mV | S1 mV | S3 mV | Class |
|---|---|---|---|---|---|---|---|---|
| scope_20261226_1935 | 588.8 | 19:47:15 | probe | 16 sent, 6 back, first wrong 5, pe 0 fe 1 ne 1 | 851 | 3273 | 1035 | p-F446 |
| scope_20261226_1935 | 589.9 | 19:47:16 | probe | 16 sent, 2 back, first wrong 0, pe 0 fe 2 ne 0 | 851 | 3273 | 1035 | p-F446 |
| scope_20261226_1935 | 590.9 | 19:47:17 | lvl | rest levels | 851 | 3273 | 1035 | p-F446 |
| scope_20261226_1935 | 591.0 | 19:47:17 | probe | 16 sent, 2 back, first wrong 1, pe 0 fe 0 ne 0 | 851 | 3273 | 1035 | p-F446 |

Verdict lines of the other runs (the debug port check of the second board):

| Run | Line |
|---|---|
| f446dbg_dev_c16c4d8b_20261226_2001 | `F446_ANSWERS found_jtag    jraw jtag                     125.0 kHz     0 of 5 right  -> COUNTED` |
| f446dbg_dev_c16c4d8b_20261226_2001 | `F446_ANSWERS alive_jtag    jid  jtag                     125.0 kHz     0 of 5 right  -> COUNTED` |
| f446dbg_dev_c16c4d8b_20261226_2001 | `F446_ANSWERS alive_swd     swid swd_host_gen             125.0 kHz     0 of 5 right  -> COUNTED` |
| f446dbg_dev_c16c4d8b_20261226_2001 | `F446_FOUND not in JTAG mode, or it does not answer: 0 of 5 scans before any select sequence read its IDCODE` |
| f446dbg_dev_c16c4d8b_20261226_2001 | `F446_STATE NOT SHOWN: 0 of 20 scans with nTRST high read its IDCODE, 20 of 20 with nTRST low read only ones` |

Events (0 kept): mode, file, kind, microseconds after the last character (wetting watch only).

| Mode | File | Kind | us after the last character |
|---|---|---|---|
| - | - | - | - |

Classes from [classify_scope.py](tools/classify_scope.py) ([classify/](classify/)): p-F446 4.

| Minute | S0 mean | S0 lowest | S0 samples below | S1 mean | S1 lowest | events |
|---|---|---|---|---|---|---|
| 1 | 3186 mV | 2916 mV | 0 | 3233 mV | 3057 mV | 0 |
| 2 | 3192 mV | 2896 mV | 0 | 3238 mV | 3062 mV | 0 |
| 3 | 3190 mV | 2907 mV | 0 | 3237 mV | 3073 mV | 0 |
| 4 | 3190 mV | 2919 mV | 0 | 3237 mV | 3060 mV | 0 |
| 5 | 3191 mV | 2908 mV | 0 | 3238 mV | 3062 mV | 0 |
| 6 | 3190 mV | 2894 mV | 0 | 3236 mV | 3060 mV | 0 |
| 7 | 3190 mV | 2907 mV | 0 | 3236 mV | 3073 mV | 0 |
| 8 | 3194 mV | 2897 mV | 0 | 3240 mV | 3077 mV | 0 |
| 9 | 3190 mV | 2919 mV | 0 | 3236 mV | 3060 mV | 0 |
| 10 | 3190 mV | 2894 mV | 0 | 3236 mV | 3060 mV | 0 |
| 11 | 3192 mV | 2896 mV | 0 | 3238 mV | 3062 mV | 0 |
| 12 | 3186 mV | 2878 mV | 0 | 3233 mV | 3057 mV | 0 |
| 13 | 3188 mV | 2879 mV | 0 | 3235 mV | 3071 mV | 0 |
| 14 | 3188 mV | 2892 mV | 0 | 3234 mV | 3071 mV | 0 |
| 15 | 3188 mV | 2892 mV | 0 | 3234 mV | 3058 mV | 0 |
| 16 | 3192 mV | 2908 mV | 0 | 3238 mV | 3075 mV | 0 |

`figure.png`: no event was recorded; the lowest and the mean S0 voltage of each minute of the watch while the line rested.

![the two lines](figure.png)

## Files

| File | What |
|---|---|
| `measured/` | the runs: the lines of the microcontroller and the PC tools (`run_main/`, one file per kept event), of the board (`03_logs/`) |
| `classify/` | classify_scope.py on every record |
| `soak/` | the wrong rows of the 8-hour run and the ECHO times, taken from its folders |
| `tools/` | the programs of both sides as they ran, and this tool |
| `SHA256SUMS`, `original_files.sha256`, `redactions.tsv` | the SHA-256 of every file here; of every file before the replacements; addresses, home folders and serial numbers that were replaced |

Classify again, in the folder tools: `python3 classify_scope.py ../measured/<run>/run_main/<record>.txt`.
