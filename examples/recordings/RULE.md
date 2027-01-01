<!-- 실제 녹음을 칩에 읽히는 시험의 규칙: 고르는 법, 설정의 출처, 같다고 세는 법을 본 시험 전에 정해 둔 글 -->
# Rule of the test "recordings of real devices, read by the unchanged chip"

Written before any recording of the main run went into the chip. The time of writing and the checksums are at the end of this file.

## What is compared
- The circuit: `src/` of the repository at commit c4ae638c, simulated with Verilator at 50 MHz (`bench/`). The programs: `firmware/*.pe` of the same commit, unchanged; only constants that their headers or documents offer as settings (pins, bit time, format) are set.
- The recordings: all 1,018 `.sr` files of sigrok-dumps (git 0ad13477). Every change of a wire is played to a pin of the chip at its true time (sample number / sample rate). Before sample 0 the wires have the levels of sample 0 for 1 ms; after the last sample they keep the last levels for the time the program needs to finish.
- The reference: the decoders of `/usr/bin/sigrok-cli` 0.7.2 as installed (libsigrokdecode 0.5.3), reading the original `.sr` file with the same settings. (If a wire name contains a line break, which sigrok-cli cannot address, sigrok gets the same samples as a raw file.)

## Which recordings are selected
A recording is selected if none of these reasons applies, checked in this order (`census.py`, `settings.tsv`, `folders.tsv`; the result for all 1,018 is `census.tsv`):
1. It has no logic samples (analog only).
2. No program of the repository only listens to this protocol, or the reference sigrok has no decoder for it, or the folder holds no protocol (`folders.tsv` has the reason for each folder).
3. The settings the decoders need (baud rate and format, wires) stand neither in a README of the folder or its parent, nor in the file name, nor in the wire names inside the recording. Rates fixed by a standard count as known: DMX512 250 kbit/s, MIDI 31.25 kbit/s. Or a README or a document of ours says that the format is outside the program (9 data bits, CAN FD, RC-6 mode 6, Gray code of eight wires, a rate that changes inside the recording) or outside the fixed tolerance of the reference decoder.
4. No sample rate is stored.
5. The wires never change.
6. It is longer than Y: 2.05 s for uart, i2c and dmx512 (the classes with many recordings), 5.05 s for all others. One second of signal takes about a minute of computing; that is the only reason for Y.
7. It is faster than the documented limit of the program.
8. It has fewer than X = 3 samples per bit (buses with a clock wire: per clock period, the median).
9. sigrok decodes nothing that the program would report, so there is nothing to compare. (For this sigrok, not the chip, was run on the candidates before the freeze.)

One program per recording. Of the data wires of a UART recording the first two that ever change are read, one by each core of the chip.

## Settings
`settings.tsv`: pattern of the path, class, wires, settings, and where the settings stand. Two stop bits are read as one by both decoders (both check the first).

## What counts as the same
Both sides give a list of items for every wire or bus. A recording is "same" only if all lists are equal: every item, in order, none missing and none added.
- uart, dmx512: every character with its value, parity error and framing error; a frame of zeros without a stop bit is one "break". A framing or parity error in the recording must be reported on the same character by both. sigrok's "invalid start bit" has no value and is not an item; if the chip reports a character there, the recording is not the same.
- i2c: every START, repeated START, STOP, and every byte with its kind (address or data) and its ACK or NACK.
- can: identifier, kind, length, data of every frame. An error record of the chip is an item too. ir_nec: the 4 bytes, and repeat codes; where sigrok gives up a frame at the address check (extended NEC) only the two bytes it shows are compared. ir_rc5, ir_rc6: toggle, address, command. qi: the bytes of every packet with a right checksum, and every bad packet. i2s: every word from the first left word after WS has fallen, upper 16 bits (the program keeps 16). wiegand: every bit. ps2: every byte with its parity error; frames the chip reports as cut short are counted apart. graycode: every value of the count. rc: one code per transmission that sigrok reads three times in a row or more (the program uses the first word for its sync and reports a code when it has seen it twice, docs/ook.md).
- The end of a recording can cut a character. An item that the chip reports after the last sample and that sigrok does not have is not compared (at most one per wire); of a character whose stop bit is not in the recording only the value is compared. Both cases are counted in the column "cut". The last count of graycode is never in sigrok's list and is not compared.
- The number "the same" of a recording that is not the same is the longest common sequence.

## Order, stop, errors
Every selected recording that was not used for practice is played once, in this order: classes with at most 10 selected recordings first, then the others by increasing length. If the run is not over at 17:10 KST it is stopped; recordings not played by then are reported as "not run". No result is dropped and nothing is changed after a result was seen. If a script turns out to have a bug, the old result stays, a new script gets a new name, and both results are reported.

## Practice
Used to develop the harness, reported apart, not part of the main number (`practice.lst`): the first two selected recordings, in the order of the path, of each class with more than three selected recordings (can, dmx512, i2c, ir_nec, ir_rc5, uart). When the practice was played Y was 5.05 s for all classes, so one of them (display/ssd1306/ssd1306-i2c.sr, 2.97 s) is now out by Y. The classes with three or fewer (graycode, i2s, ir_rc6, ps2, qi, rc, wiegand) have no practice; their part of the harness was developed only with signals made by a script.

Known before the freeze from practice, hand-made signals and sigrok's source: the ps2 decoder of this sigrok needs 12 clock edges for a word of 11 bits, so it misreads words that follow each other without an extra clock edge; its graycode decoder crashes after its last output. Both stay selected.

## Controls
After the main run `controls.py` picks 40 recordings that were read the same (the first of each class, then evenly spaced ones of at most 1.3 s). In the middle item of each one edge is moved by one bit, one pulse is dropped, or one bit is inverted (in turn). The changed signal goes to the chip. (a) Compared with sigrok on the original: each change that alters sigrok's list must be noticed. (b) Compared with sigrok on the changed signal: should be the same again; the exceptions are reported.

## Time
This rule was written and frozen at: 2027. 01. 01. (금) 15:20:40 KST (output of `date`). No recording outside `practice.lst` had been played to the chip before.

Checksums of that moment (sha256; `sha256sum` prints the same for the files here):

```
e9cfc677a24ac61490b3e34cc98be3c84e790a3b62d79cd16b5bcaea66bbe0e0  settings.tsv
dca603940385f72b04df66ea8ddd1658f9f125bc3c3540660008721b4aed7dec  folders.tsv
db9c531b9e98dad96f18f9e1cada08c5990858e94e4bf75af313ca8340a0eb66  census.tsv
bd605fb76f6d4573fbe711b9feff945cabbfd96ff2bf815837c779c1c343754a  practice.lst
```

## Changes since then
The rule is the frozen text, word for word, except for these places:
- The first paragraph named a second file with the checksums; they stand here instead.
- "Order, stop, errors" named a file with the order of the run (`main.lst`); the words behind it describe that order.
- "Practice" named the script that made the signals (`selftest.py`); it is not part of this folder.
- "Controls" named the script that picks the recordings (`lists.py`); `controls.py` does this now.

The scripts were written again, shorter and without paths of our computer, and the whole test was run again with them. `run.py` starts with the longest recordings and has no stop by the clock. \
For one recording (rotary-ramp) the first scripts gave a smaller number "the same" than the rule asks for, 5,376 instead of 12,732, because they did not search for the longest common sequence in lists of this length; `run.py` does. The verdict did not change. \
The column "wires" of `census.tsv` lists at most the first nine wires of a recording. The selection does not use this column.
