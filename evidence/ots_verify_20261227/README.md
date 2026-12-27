# OpenTimestamps proofs of this repository, checked against their files and against Bitcoin

336 proofs (`*.ots`) stamp 298 different files: registrations, predictions, hash lists of scripts and tests, and the held-out commitments. (A file whose copy stands in more than one evidence folder counts once.) `ots_check.py` read them all from this repository's tree:

- **295 of the 298 files are here with the stamped bytes.** 3 were changed later for other work and their stamped bytes are kept in `evidence/ots_verify_20261210/stamped_originals/`. Three of them are here with something taken out, so the proof fits only the original: `evidence/board_k3b_v2_504654b1_20261223/registration/PREREG_k3b_v2_sub2.md` (the serial number of a debug probe), `evidence/gl_sdf_official_4ea9936d_20261225/registration/PREREG_sdf_official_v4.md` (the name of an account and the address of a PC) and `evidence/mutation_v4_042dc351_20261227/registration/PREREG_mut_v4_ADD2.md.txt` (the name of an account).
- **298 of the 298 reach a Bitcoin block whose merkle root is the one the blockstream.info explorer gives** (175 blocks, `blocks.json`). 268 proofs in the tree still hold only the promise of the calendar servers; the copies that reach a block are in `upgraded/`, named by the first 16 digits of the file's SHA-256, and the proofs in the tree are unchanged.

## What a proof shows, and what it does not

It shows that the file existed before the time of its block. The block comes some time after the stamp was asked for, here usually within three hours. So for a run that began minutes after its registration, the outside proof is later than the start, or even than the end, of the run; there the order rests on our own logs and git times. For the main registered runs (times in KST, UTC+9):

| Run | Block of its registration | First run | Last run | The outside proof puts the registration before |
|---|---|---|---|---|
| The third blind draw, 8 protocols | 12-10 14:40 | 12-13 12:00 | - | the first run, by 2.9 days |
| The fourth blind draw, 6 protocols | 12-22 23:26 | 12-23 09:00 | - | the first run, by 9.6 hours |
| Full regression r3, 208 runs | 12-23 22:40 | 12-23 21:22 | 12-24 05:18 | the end of the runs, not their start (79 minutes after it) |
| Board replay of the v4 rows, second attempt | 12-23 08:46 | 12-23 08:32 | 12-23 08:51 | the end of the runs, not their start (14 minutes after it) |
| Eight hours on the board | 12-23 17:46 | 12-23 17:20 | 12-24 01:28 | the end of the runs, not their start (27 minutes after it) |
| Five blind protocols on the board | 12-23 18:35 | 12-24 01:58 | - | the first run, by 7.4 hours |
| Blind M-Bus on the board | 12-23 22:40 | 12-24 02:42 | - | the first run, by 4.0 hours |
| New firmware on the board | 12-23 19:39 | 12-24 01:28 | - | the first run, by 5.8 hours |
| Window search with the submitted RTL | 12-24 12:40 | 12-24 11:05 | 12-24 11:23 | neither: the runs were over |
| Sealed trials, first run | 12-25 02:52 | 12-25 00:27 | 12-25 00:35 | neither: the runs were over |
| Sealed trials, second run | 12-25 02:52 | 12-25 01:23 | 12-25 01:27 | neither: the runs were over |
| Following the clock of another chip, corrected run | 12-24 23:24 | 12-24 22:59 | 12-24 23:30 | the end of the runs, not their start (25 minutes after it) |
| Searches for the read window, eight hours in all | 12-24 22:33 | 12-24 21:05 | 12-25 07:44 | the end of the runs, not their start (88 minutes after it) |
| The same, with addition 1 | 12-25 02:52 | 12-24 23:29 | 12-25 07:44 | the end of the runs, not their start (3.4 hours after it) |
| Tests on the layout of the GitHub run, with its delays | 12-25 04:41 | 12-25 03:09 | 12-25 07:37 | the end of the runs, not their start (1.5 hours after it) |
| The window search with and without the launcher | 12-25 06:43 | 12-25 05:40 | 12-25 05:53 | neither: the runs were over |
| SPI controller of the Zynq, second version | 12-25 08:50 | 12-25 08:09 | 12-25 08:15 | neither: the runs were over |
| CAN controller of the Zynq, second version | 12-25 08:50 | 12-25 08:22 | 12-25 08:54 | the end of the runs, not their start (28 minutes after it) |
| CAN controller, addition 1 | 12-25 09:11 | 12-25 09:00 | 12-25 09:04 | neither: the runs were over |
| I2C controller of the Zynq, second version | 12-25 10:04 | 12-25 09:47 | 12-25 09:50 | neither: the runs were over |
| I2C controller, addition 1 | 12-25 10:23 | 12-25 10:04 | 12-25 10:07 | neither: the runs were over |
| Last full regression r7, 239 runs and 73 blind tests | 12-25 08:50 | 12-25 08:43 | 12-25 15:31 | the end of the runs, not their start (7 minutes after it) |
| Regression r7, addition 1 (eight runs cut off by a PC that shut down, made again) | 12-25 13:12 | 12-25 12:22 | 12-25 15:31 | the end of the runs, not their start (51 minutes after it) |
| Claims A on the commit of the last regression | 12-25 08:50 | 12-25 08:44 | 12-25 09:54 | the end of the runs, not their start (6 minutes after it) |
| When an I2C controller reads, 72 SCL rates | 12-25 16:27 | 12-25 15:55 | 12-25 16:08 | neither: the runs were over |
| When a CAN controller reads, 72 settings | 12-25 18:00 | 12-25 17:25 | 12-25 17:41 | neither: the runs were over |
| Claims B on the commit with the last regression | 12-25 16:02 | 12-25 15:49 | 12-25 17:41 | the end of the runs, not their start (14 minutes after it) |
| Claims B, six rows on the coverage commit | 12-25 19:05 | 12-25 18:20 | 12-25 18:27 | neither: the runs were over |
| USB with a PC, the submitted RTL | 12-25 19:05 | 12-25 18:59 | 12-25 19:04 | neither: the runs were over |
| The board self test of the submitted RTL | 12-25 22:26 | 12-25 20:42 | 12-25 20:44 | neither: the runs were over |
| USB with a PC, second run | 12-25 19:52 | 12-25 21:11 | 12-25 21:14 | the first run, by 79 minutes |
| Replay of simulation runs on the board, first part | 12-25 22:26 | 12-25 21:18 | 12-25 22:32 | the end of the runs, not their start (69 minutes after it) |
| Replay of simulation runs on the board, second part | 12-25 23:15 | 12-25 22:39 | 12-26 01:52 | the end of the runs, not their start (37 minutes after it) |
| A pin of the damaged part of the FPGA against two good pins | 12-26 00:46 | 12-26 01:56 | 12-26 01:59 | the first run, by 70 minutes |
| Replay of simulation runs on the board, third part | 12-26 02:08 | 12-26 02:13 | 12-26 02:58 | the first run, by 5 minutes |
| All 60 wire-level decoders of sigrok, the new rows | 12-26 00:46 | 12-26 00:28 | 12-26 02:53 | the end of the runs, not their start (18 minutes after it) |
| The I2C search over wires against an STM32G474 | 12-26 03:19 | 12-26 03:14 | 12-26 03:41 | the end of the runs, not their start (5 minutes after it) |
| The twelve bus units of an STM32G474 against the chip | 12-26 10:58 | 12-26 10:26 | 12-26 11:13 | the end of the runs, not their start (33 minutes after it) |
| Eight hours against the STM32G474, second run | 12-26 22:32 | 12-26 23:47 | 12-27 08:29 | the first run, by 75 minutes |
| Eight protocols that did not exist, over real wires | 12-27 10:20 | 12-27 10:08 | 12-27 10:23 | the end of the runs, not their start (12 minutes after it) |
| When a UART receiver reads | 12-27 10:20 | 12-27 10:23 | 12-27 10:43 | the first run, by 3 minutes |
| OpenOCD and ARM's probe code against the chip | 12-27 14:11 | 12-27 16:33 | 12-27 16:42 | the first run, by 2.4 hours |
| An SPI host that reads at the other clock edge | 12-27 16:42 | 12-27 16:42 | 12-27 16:53 | the end of the runs, not their start (1 minutes after it) |
| A web page for Chrome, second registration | 12-27 19:42 | 12-27 19:15 | 12-27 19:28 | neither: the runs were over |

In the sealed trials the order inside a run does not rest on the time stamp: the host printed the SHA-256 of its numbers before the chip answered, and the log holds every seal, answer and opened envelope.

## Check one yourself

```sh
pip install opentimestamps-client
ots --no-bitcoin verify -f heldout/commitment_v4.json heldout/commitment_v4.json.ots
python3 evidence/ots_verify_20261227/ots_check.py . /tmp/ots --upgraded evidence/ots_verify_20261227/upgraded   # all of them; asks blockstream.info for the blocks
```

`ots verify` without `--no-bitcoin` needs a Bitcoin node. Some stamped Markdown files are kept as `X.md.txt`; give the file with `-f`.
