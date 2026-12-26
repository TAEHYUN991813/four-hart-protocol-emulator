# Registration: a card that finds out when its host reads

Draft of 2026-12-26 (KST), written before a card program of this kit had run on a board; only the title, the three lines below and the table of files were filled in after the development run. After the stamp neither this text nor a file of the table at the end is changed.

Filled in by the director before the stamp:

- Time of the registration (from `date`): 2026-12-26 22:24:15 KST
- Development run before it: `sdcard_dev_c16c4d8b_20261226_2215`, the 6 rows of `plan_dev2.tsv`. What was seen, all of it: `truth_1328`: right from -21 to 12, set to -5, bit 37.64; right from -21 to 12, set to -5, bit 37.65; 0 of 500 reads wrong; `truth_2656`: right from -11 to 3, set to -4, bit 18.82; right from -11 to 3, set to -4, bit 18.83; 0 of 500 reads wrong; `find_1328`: files right, 129536 bytes compared, 0 differ; "Bad data CRC" 6 (by command 0 0 0 6 0 0 0), card: 6 of 1011 launched blocks wrong, 0 ordinary ones wrong; state middle, range -21..11, last block at -5, bit 37.63, search 22 blocks, 6 wrong; truth -21..12; `once_1328`: files right, 129536 bytes compared, 0 differ; "Bad data CRC" 1 (by command 0 0 0 1 0), card: 0 of 0 launched blocks wrong, 1 ordinary ones wrong; state none, range 0..0, last block at 0, bit 0.00, search 0 blocks, 0 wrong; `find_2656`: files right, 129536 bytes compared, 0 differ; "Bad data CRC" 6 (by command 0 0 0 6 0 0 0), card: 6 of 1011 launched blocks wrong, 0 ordinary ones wrong; state middle, range -11..3, last block at -4, bit 18.80, search 19 blocks, 6 wrong; truth -11..3; `plain_2656`: files NOT right, 0 bytes compared, 0 differ; "Bad data CRC" 1 (by command 1 0 0 0), card: 0 of 0 launched blocks wrong, 0 ordinary ones wrong; state none, range 0..0, last block at 0, bit 0.00, search 0 blocks, 0 wrong; fs mount fat /SD: NOT as expected: Error mounting FAT fs: -5. No row missed its rule. Earlier development runs, kept in the same place: `sdcard_dev_c16c4d8b_20261226_2142`.
- What was changed because of it: nothing. The files that the development run used are those of the table at the end. After the earlier ones: After the first development run (six rows, 21:42 to 21:52), which gave the expected result in every row that ran to its end, these things were changed. (1) The program that measures the moment itself stopped at its first transfer in both rows, because the first write to the DMA request multiplexer after its clock was switched on was lost; it now writes until it reads the value back. (2) The script that talks to that program flushes its output. (3) The judge accepts a console line in which the host printed its prompt twice. (4) The card program leaves out a wait after a repeated block, found in simulation. (5) The second development run (this one) added the row in which the card searches at 2.656 MHz. No limit and no expected result was changed.

## The question

A public SD host that nobody changed reads files from a card. Can the card find out from when to when this host reads a bit, only by watching which blocks the host asks for again, while the commands of the host's user work and every byte is right?

## What runs

The submitted circuit (`src/` 8c316b21, bit c16c4d8b) in the FPGA at 50 MHz plays an SD card in SPI mode with a FAT16 volume of 4 MB and two files, `HELLO.TXT` and `DATA.BIN` (129,536 bytes). The host is an STM32G474 with Zephyr v4.5.1: its SD driver, its FAT file system and its file system shell, not one line changed; a configuration file and an overlay choose the pins and the clock (`host/`). The PC types the commands of the shell. In the rows `truth` the microcontroller runs our own program instead, over the same wires at the same SPI clocks.

| Name | Program in the chip | What it does |
|---|---|---|
| `find` | `sd_card0.pe`, `sd_card1.pe`, setting 1 | sends blocks of `DATA.BIN` with all changes of the reply line moved by a trial offset. The host says for each block whether it read it right: CMD13 comes next, or CMD12 and the same CMD17. The repeat is sent the ordinary way. After one search every block of the file goes out in the middle of the range that was found |
| `plain` | the same files, built with `RISE=0`, setting 2 | an ordinary card: every answer changes after the chip has seen the clock fall. No search |
| `forced` | the same files, built with `PLANT=16`, setting 1 | control: `find`, but every moved block goes out 16 clocks (320 ns) later than the program believes |
| `once` | the files of `find`, setting 3 | control: no search; sector 100 goes out once with a wrong check sum |
| `truth` | `spi_device_selftune.pe` | finds the range in another way: our host program sends back what it has read |

## Predictions

From the simulation of the submitted Verilog with the delays of these wires: a falling reply edge reaches the host 32 ns after the chip's pin, a rising one after 95 or 103 ns (two earlier measurements on this bench differ), and the host reads 24 ns before its own rising edge. Unit of the offsets: chip clocks of 20 ns, counted from the falling clock edge; negative is before it.

| Row | SPI clock, MHz | First to last right offset: 103 ns | 95 ns | Lines "Bad data CRC" of the host |
|---|---|---|---|---|
| `truth_664` | 0.664 | -39 to 30 or 31 | -39 to 31 | - |
| `truth_1328` | 1.328 | -21 to 12 | -21 to 12 | - |
| `truth_2656` | 2.656 | -11 to 2 or 3 | -11 to 3 | - |
| `find_664` | 0.664 | -39 to 30 | -39 to 30 | 6, all in the first `fs read_test` |
| `find_1328` | 1.328 | -21 to 11 | -21 to 12 | 6 to 9, the same |
| `find_2656` | 2.656 | -11 to 2 | -11 to 3 | 6, the same |
| `plain_664`, `plain_1328` | 0.664, 1.328 | - | - | 0 |
| `plain_2656` | 2.656 | - | - | 1, at the register SCR, the first data after the change to the fast clock; the mount ends with error -5 |
| `forced_1328` | 1.328 | none | none | 2: the first place is refused twice, then the program gives up and sends the ordinary way |
| `once_1328` | 1.328 | - | - | 1 |

A search takes 18 to 29 blocks, so it is over within the first of the three `fs read_test` of a row (253 blocks each). These numbers are predictions and do not decide, except where the next section says so.

## The run

`SDCARD_GO=1 bash board/run_sdcard.sh`, once: the 11 rows of `plan_main.tsv` in their order, about 20 minutes. For each row of a card: load the chip, reset the microcontroller, then `fs mount fat /SD:`, `fs ls /SD:`, `fs cat /SD:/HELLO.TXT`, `fs read_test /SD:/DATA.BIN 1` (in the rows `find` until two answers in a row have no line "Bad data CRC", at most eight times), `fs read /SD:/DATA.BIN`, which prints every byte. At the end the record is read out of the chip's memory, twice.

## What decides

The verdict is PASS only if all of this holds; one row that misses is a FAIL of the whole run and is told as one.

1. `find` at 0.664, 1.328 and 2.656 MHz: the mount, the listing and both files are right, all 129,536 printed bytes of `DATA.BIN` follow the rule that makes the file; the card found a first and a last right offset, both within 2 clocks (40 ns) of the `truth` row at the same clock; the measured bit length is right within 0.15 clocks; the last block went out in the middle of the range; after the search at least 256 blocks went out with moved edges and none of them was asked for again, by the card's count and by the host's lines (the last three commands have none).
2. `plain` at 0.664 and 1.328 MHz: everything right, no block refused. `plain` at 2.656 MHz: the driver says "Bad data CRC" and the mount, the listing or a file fails, although the same card answered at the slow start clock.
3. Two witnesses: in every row of a card except `plain_2656` the number of lines "Bad data CRC" of the host equals the number of wrong blocks that the card counted, and the host's log has no other line of the level "error" (for example "Failed to read from SDMMC"). In `plain_2656` the host refuses a register, and the card counts blocks of the volume only; both numbers are told.
4. Controls: in `forced_1328` at least 2 blocks went out moved and the host refused every one; in `once_1328` exactly one line "Bad data CRC", counted by the card as one, and all files right.
5. `truth` rows: the ends follow from what the host read, the host sent back what it had read, 500 pairs of write and read without a wrong one, no pause between bytes, and the clock registers of the microcontroller say 85 MHz divided by 128, 64 and 32.
6. The second count (`recount_sdcard.pl`, another language, no shared code; it counts in the bytes as they came from the port) has no trouble and gives the same numbers as the judge (`judge_sdcard.py`), and the circuit reports `RTL_REV` 0x10.

## Reported, not deciding

The number of blocks of each search and its wrong ones, the time of each command, and whether an end is the predicted one.

## How the result is told

If the verdict is PASS: a public SD host that nobody changed read files from the card without an error of a command and without a wrong byte, and from the host's repeats alone the card found from when to when this host reads a bit, within 40 ns of the range that was found in another way. After that it answered in the middle and no block was asked for again. An ordinary card that answers after the falling clock edge worked at 1.328 MHz and could not be used at 2.656 MHz.

Two limits belong in the same place. The driver of the host writes a line "Bad data CRC" on the console for each repeat, so a user who reads the log of errors does see the search; what he does not see is a wrong byte or a command that fails. And the searching card can be mounted at 2.656 MHz because its ordinary answers come after the rising edge there, by the bit length that it measures, not because of the search: the search moves only the 512 data bytes of blocks of `DATA.BIN`.

## Stop rules

- The runner stops before it reaches any device if the board has an owner, a file differs from this registration, or the bit is not c16c4d8b; and before it writes anything if the flash of the G474 is not the original.
- It stops if the pins of the G474 are not as expected after an image is written (our program: all shared pins analog; the public host: as its devicetree says, trace output off), if J87-8 is driven while no program runs, or if the board is not ready twice.
- However it ends, it stops the chip, gives the board back, writes the original flash of the G474 back and checks it.
- If a tool fails (cable, debugger, network), the whole run is started again once, and both attempts are kept and told. A wrong count is not a tool failure.

## What this run does not show

One host, one driver, one set of wires, one room temperature; a host that switches the check sums on (CMD59) and repeats a wrong block. A host without them would give the card no answer. The card is read only, no write was tried. The two ends come from blocks of one file with pseudo-random contents. The offset of the other answers (commands, registers, tokens, check sums) is not searched. The highest clock of each program is a result of the simulation; the board gives only the clocks of the table.

## Files

`PRINT_HASHES=1 bash board/run_sdcard.sh` prints this table; the runner compares it.

```
138a9fff98363f9cc3fda7c7cbc03aecc71a21165653cf1e7e18a0a90577aed1  board/plan_main.tsv
4052ec03960f53ada12732f725a239c2e9e78da2be877ccadd77e7bc1e133f96  board/run_sdcard.sh
f528dd3f055e1d16ad0cb6b165965e058289dca87df9d30c253326b9f1cf25f5  board/sdcard_board.py
d0dee8c86dd7bcb43557305b882557c615a11fc7ff3babce3c51d3d2345cb56e  board/sdcard_pc.py
351cc9cc2dc49c95c7a2d7bbd560db742618a84796133bb49d665ca208c63c1f  board/truth_pc.py
65bac9cfa50850712675920dc4eb446df384f5fa1f4f560b9fed4f83293f7559  board/judge_sdcard.py
9f68e0ca89cf4d3e54de24750b8c9a1d89d3259e0b3205ea76b8ec36b4455846  board/recount_sdcard.pl
bd7a86175050198039b82dd15bafe061f216c39a451711cbd29fee3c02377850  board/card_layout.tsv
06ecb9986434cce53daef1830940e6bc3e20d19926705a25c0a90d3e3aeef0ea  board/images_sdcard.json
4f632f93ecea1f21c84d40adee390ca9043afedb4847c4575d1eecaa135f5f75  board/make_images_sdcard.py
6b26d1b8cd4c2d72ba4a5ff7b8a4d1b96509078ed780d6c81b4b5597e1aab159  board/make_plan_sdcard.py
35d7c4f5e8f3899a3a01a4f2b6735ff66a73ea36c22dd2193309af27822050e6  board/check_pins.py
97196ac175b0c274bb348002c89a6a67f730d46e77e87dbcad354f12f27ad42b  board/expected_pins.json
48e5916f798f063126cff2d1b13c1854758e21eeffa354beaa4c109c5f233477  board/g474/main_truth.c
351da7bb1eaaefa71548e391d5605609f17d991d6ba9f56c510baacc0df82391  board/g474/startup.c
f397fd179a9a52ff81e7069ae5f2e30ca6a5db6917e343091fc2fd470a75b797  board/g474/g474.ld
d128b6f01253aeda5823ab750092d96fceaeedbd8e86eac62060a488c0dcf053  board/g474/build_truth.sh
a76af97764cf083d627b950609eec55003c5ea62a4f1a1238c3d27cc0551ce89  board/fw/sd_card0.pe
7fdb7352c7d47eb351dd586485d6528f86dc3f20f7e7cf6ea41844a8a2dbc605  board/fw/sd_card1.pe
c72cd3f86d85d79b95b1c98c1c0c73e318f1479469b1856bc6339f29888d5fad  board/fw/spi_device_selftune.pe
33844fe853e334523ac75f9eca84649ada79ade4bb3f24532b8d9efd7253a699  board/g474/build/g474_truth.bin
24a011ed32045d6d13fef1cef679c21322e652343a8634a5180b8cc90a16feab  host/images/max_700000/zephyr.bin
6a0b2eed2a61527e9d05a6ffa5aedb6d817b10f51589172f127eca0777ecf4cd  host/images/max_1400000/zephyr.bin
50abbd57606a7d6422eb1ebcfa6c6fcc6e4d2ebb0b74a6889fa5c2b11647f329  host/images/max_2700000/zephyr.bin
5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9  zcu104_demo_e3_strip.bit
```
