# Registration: the trace port and the audio port of an STM32G474 as senders to the chip

Written 2026-12-26 21:22 (KST), before the run. A time stamp (`PREREG_swo_i2s.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

The run of the morning (`board_g474_units_c16c4d8b_20261226`) put eleven protocols against hardware units of the microcontroller. Two more of the repository's programs read signals that such a microcontroller makes in hardware, and so far only our own test benches had sent them.

| Unit of the microcontroller | What it makes in its own hardware | The chip runs |
|---|---|---|
| ITM, DWT and TPIU, the trace units that a debugger normally uses: SWO on pin PB3 | the packets of the ITM protocol: synchronization, software packets of 1, 2 and 4 bytes, time stamps, samples of the program counter, and the overflow packet when more is to be sent than the line carries; as UART characters or in Manchester code | `swo.pe` of the repository, its receiving hart, with its pin number changed |
| SAI1, the audio unit, as I2S controller: bit clock, word select and data | the clock, the word select one clock before the first bit, and the data, in frames of 32 or 64 clocks | `i2s.pe` of the repository, its receiving hart, with two pin numbers changed |

No audio device takes part, and only the chip reads the trace: a program on the microcontroller switches the units on and gives them numbers from a seed. During the rows of the trace port the ST-LINK of the microcontroller's board keeps an SWD connection open. Pin PB3 carries the trace only while the debug port is in its SWD mode (RM0440, section 47.3); in JTAG mode the same pin is JTDO. The connection reads one identification register at its start and nothing else. The chip only listens. What it reports is compared with the same numbers on the computer of the FPGA board.

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, joined to the microcontroller by wires on a breadboard.

## The run

`PLAN=plan_main.tsv UNITS_GO=1 bash run_units.sh`, once: 21 rows, 7 of them controls. The seeds come from a hash, so nobody picks them. If a tool fails (the cable, the debugger, the board's network), the whole run is started again once, and both attempts are kept and told. A wrong count is not a tool failure: it stays a failure and is told as one.

## The rules

The judge is `judge_units.py`, which calls `judge_swo.py` for the rows of the trace port and `judge_i2s.py` for those of the audio port. It prints PASS only if every row passes, and a control passes when the planted error shows.

```
Rules (every number fixed before the run):
  swo_<nrz|man>_<rate>[_ts|_m2|_p2]
      The G474 wrote every stimulus packet (W_SEND sent = n, to = 0, both markers to = 0) and the set-up answered ok.
      The chip, in the window from the start to the end marker:
        - reported exactly the packets of the seed in order (board SWO_LIST: ok = all written, bad 0, missing 0, the end marker's
          k equal to the packets written);
        - counted stimulus packets = written + 1 (the end marker), no header error, no framing error (docs/swo.md, Host interface:
          0x16, 0x17), no extension packet (none is sent);
        - counted at least 2 synchronization packets (the second wsync, 1 s, CYCCNT bit 24 changes every 116.5 ms), at least 1
          overflow packet and at least 1 hardware packet (wovf: periodic PC samples far above the SWO rate);
        - timestamps: at least 1 with ts on, none with ts off.
      NRZ rows: hart 1 not late. Manchester rows: the late flag is written down, not ruled (a 4-byte packet gives 5 host bytes
      to a FIFO of 4; hart 1 waits after the frame's last byte and its next twait comes late; see README section 6).
      The G474's unit (ACPR + 1) / 144 MHz is within 2.5 % of the chip's unit (data memory 0x01 0x02, in 40 ns ticks): the row
      runs the rate its name says.
  ctl_swo_*  a wrong rate, a planted bug or the other line code: the row passes when the window is not whole by the rule above
      (a packet wrong or missing, a header or framing error, or no window at all), with every answer of the G474 there.

Rules, by the row's name (the numbers are below and are fixed before a registered run):
  i2s_f<n>          the G474 sent format n (g474_i2s_unit.c FMT) with FS low for the left word for the whole time: no underrun, no
                    wrong clock setting, the blocks stopped, and as many frames as fs x ms (within G474_FRAMES); the board read the
                    chip's ring at least USED_MIN times without a collision and checked at least FRAMES_MIN frames: every one right
                    (R = word_r(seed, L)), every left word one more than the frame before, and the newest left word moved by
                    SPAN_MIN to 1 times the frames the G474 sent; the chip wrote back RXW 16, RXA 0xA0, RXE 0x00 (0x100); no hart
                    late and no dropped host write. The steal flag is allowed: the board's reads of the data memory take the
                    port from the receiver's ld/st for one tick at times (docs/architecture.md, "Data memory": a hart refused at
                    its edge waits one tick and the sticky steal flag records it)
  ctl_i2s_bug_f0    the chip copy whose left word keeps 7 bits of its low byte: the G474 sent cleanly as above, and at least
                    BAD_MIN of the frames the board checked are wrong
  ctl_i2s_fspol_f0  the G474 sends the left word with FS high (FSPOL = 1): sent cleanly, and at least BAD_MIN of the frames wrong
  ctl_i2s_speed_f4  4 MHz, faster than the receiver (docs/i2s.md, Limits: 400 ns or longer): sent cleanly, and the board did not
                    see a right run (a wrong frame or left word, fewer than FRAMES_MIN frames, or the newest left word moved by
                    less than SPAN_MIN of the frames sent)
```

## What was measured before

- Development run of the SWO (TPIU) and I2S (SAI1) plan: all 21 rows of dev_all.tsv (14 measurement rows, 7 controls) were measured on the board, g474_swo_i2s_dev_c16c4d8b_20261226_2102 on 2026-12-26 from 21:02 KST (folder name) to 21:22 KST (last write of RESULT_lines.txt).
- A recount of the development folder with the kit's judge_units.py gives PASS for all 14 measurement rows (swo_nrz_250k, swo_nrz_250k_ts, swo_nrz_250k_m2, swo_nrz_250k_p2, swo_nrz_500k, swo_nrz_125k, swo_man_250k, swo_man_250k_ts, swo_man_250k_m2, swo_man_125k, i2s_f0, i2s_f1, i2s_f2, i2s_f3).
- All 7 controls pass by the judge's rule, that is, the planted error showed in each (ctl_swo_rate, ctl_swo_bug_nrz, ctl_swo_bug_man, ctl_swo_mode, ctl_i2s_speed_f4, ctl_i2s_bug_f0, ctl_i2s_fspol_f0).
- Changed after development (sha256 of the kit files against the copies in 05_scripts of the development folder): none.
- The development folder also records G474_RESTORE OK, RTL_REV 0x10.

In the first development run (2026-12-26, 20:29) the chip received nothing in any row, and both causes were in our program for the microcontroller and its runner. The trace port: no SWD connection was open, so the pin was JTDO and did not move; the microcontroller, reading its own pin, counted no edge without a connection and 162 edges in 2 ms with one. The audio port: the first of the two audio blocks does not run unless its bit clock has a pin, so the word select never moved. The runner now keeps the connection open and stops if it is lost, and the clock has a pin that is not wired. The chip's programs were not changed.

The development runs are kept beside the run. No number of theirs is used for a claim.

## What it cannot show

- An FPGA is not the chip. The microcontroller and the wires are one example each.
- The chip receives here and does not send. Its own SWO and I2S transmitters have been checked only in simulation.
- The program of the microcontroller is ours: it tells the units what to send. The form of the packets, the code of the line and the clocks are the units'.

## The files

| File | SHA-256 |
|---|---|
| plan_main.tsv | `f6ead61e244a77c2b8a65d8b04f3c6448cbcdc175030843172c60561044b6b16` |
| run_units.sh | `99be5f76d8254e4d0ec40a4069944e7b26d00c75cae598f8cc04fbe84eed15ff` |
| zcu104_demo_e3_strip.bit | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
| board/i2s_board.py | `094fb2e409f717e092f54f61549d0de1e48bd37784dda859fadddcd04e408880` |
| board/i2s_ring.py | `3caa05fbed664f9b91ad6ac0034c04ebe68beb93302710fbbe8917c09f94d09e` |
| board/swo_board.py | `82a3e97356a0a7acf15efb87310095b743ccf34887603dc4060ec1938be8f709` |
| board/swo_itm.py | `cea52616bc1ecbe456a418eabd3c97d8a88ac68de839e8aa1220ea24250e522e` |
| chip/i2s_rx_g474.pe | `665b4dbfca77d195cd21d8fa02b1dfc3305f01ae6f8423729604757a0661634a` |
| chip/i2s_rx_g474_bug_bits.pe | `925e475fb8a2272e8a49430cfb444fbbb727b62c44a58bbab2f3df7fe51d3ca8` |
| chip/swo_p3.pe | `677d59241ab7db33926fece680fbabe11e454e567446cfa8a611fadfd668a845` |
| chip/swo_p3_bug_ss3.pe | `cc753683bfc395b7943a6f1902e5eeb9ade70a8e9c1f5b3c02e9d6032a4aeaf2` |
| g474/build/g474_i2s_unit_flash.bin | `04d9a03d8fc85951ad156a8b1fc80e7d6d25e088f9b11f491175a643e31fdedf` |
| g474/build/g474_swo_unit_flash.bin | `db909cf4929cb817cb7acaace957777ac98daadc427b704085b82457353fe88f` |
| g474/common.h | `96393d9252b2e3d3e3edafb88a0a13174db5d979372666829d83a70e6c919b9e` |
| g474/g474_i2s_unit.c | `40f0d444cc20113d97ea720741a4c51522a16adee21a59231810b150fc22c9b9` |
| g474/g474_swo_unit.c | `aa9dd55159f8afce581595aaf01c384ded80e954c89344843ae36486306d9cc5` |
| g474/startup_flash.c | `b73ef977496bc0dbd38e5935c95a5610eb322a2029ae02c3ea894702dddfd55c` |
| images_i2s.json | `be6fc61ba4000cc614153d0203c7581cd2fe4d8568b792469475abbdb4914b50` |
| images_swo.json | `a6e59c6cc10c51c8ff4243720fb619fd52ce45a74c58ac757a5376ece04ef586` |
| judge_i2s.py | `a57152237428a2354f4cc5e7680e422e5fdb7b3f471967977e1e6de360265c0f` |
| judge_swo.py | `40c41d29908fa5d6e95c4db40d5c25b2f5a82820922cf18e164afe8a50ffdcf9` |
| judge_units.py | `06a7a2fc0928ba63004e47bd97d75ddfbc3458460e21436fc3a5dbd120a5c339` |
| pc/i2s_pc.py | `8b2fcdb96341b0b5d15e0227aebebb7bc416dec39ed97328ec384da5b6b607f0` |
| pc/swo_pc.py | `01145b5b5845be4851cde1be648cdb9e8ad11ab1639c4098832fdfe92570c28f` |
| swd_hold.cfg | `6fb93635b790cb29ec5de3b9b5526a9ea827e63a2da18271e1e0de82fb6ef369` |
