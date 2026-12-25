# I3C SDR target and controller

| File | Role | Words |
|---|---|---|
| `firmware/i3c_target.pe` | An I3C SDR target: 7E/W always ACKed; ENTDAA arbitration with PID, BCR, DCR in open drain and the dynamic address with its parity; RSTDAA, ENEC, DISEC; private write with T parity; private read with T = 1 between words and T = 0 after the last, ended early by the controller's Sr. | 185 of 512 |
| `firmware/i3c_ctrl.pe` | An I3C SDR controller run by host commands: ENTDAA from a first address (records PID, BCR, DCR, address), broadcast CCC with or without a data byte, private write and read after S 7E/W Sr; the read ends at T = 0 or after n words by Sr. | 212 of 512 |

This protocol was not part of the design when the RTL was written. Both files use only existing instructions (`low`/`high`/`rel`, `shout`/`shout.od`, `shin`, `waitp`/`waitp.to`, `tset`/`tsetr`/`twait`, the CRC unit as a parity counter, `ld`/`st`, host FIFO); the RTL is unchanged. One hart each. Checked in simulation only, not on a board.

The MIPI I3C Basic specification was not read: MIPI hands it out through a request form. The rules below come from secondary sources (see Sources): chapter 37 of a Microchip PIC18 data sheet whose I3C target module follows the specification, and the Linux I3C subsystem. SCL is lowered to 500 kHz (SDR allows 12.5 MHz), and the SCL and SDA timing limits of the specification are not checked.

| Rule | Source | Firmware |
|---|---|---|
| START, Sr, STOP as in I2C; tolerated inside a header or a word | Microchip 37.2.4.1 | target `rxb`: SDA falling while SCL high is Sr, rising is STOP, checked again on SCL after SDA changed |
| The header after START is arbitrable and open drain, after Sr push-pull; ACK always open drain; 7E/W always ACKed | Microchip 37.2.4.2, Table 37-6 | target ACKs 7E/W, its address and, in ENTDAA, 7E/R; controller sends 7E/W in open drain, Sr headers push-pull |
| Data word: 8 bits and T; on a write T is odd parity (XOR of the data bits with 1) | Microchip 37.2.4.3.1 | both: the CRC unit with x + 1 counts the parity |
| On a read T is End-of-Data: 1 more data (the target sends on only if SDA is still high at the next SCL fall), 0 last word; SDA low there is the controller's Sr | Microchip 37.2.4.3.1 | target `prd`: T = 1 driven high, then SDA let go while SCL is high; controller `pab` pulls SDA low while SCL is high after n words |
| ENTDAA (07h): targets without an address send PID[47:0], BCR, DCR in open drain, the lowest wins; a target that lets go for a 1 and reads 0 has lost; the winner takes 7 address bits and a parity bit, ACKs when it is right; DAA is open drain except Sr + 7E/R | Microchip 37.2.6.2 | target `bcr` .. `lost`; controller `daa` |
| The address parity bit is ~XOR(addr[6:0]) | Linux `i3c-master-cdns.c` | both |
| Broadcast CCC: S/Sr, 7E/W, CCC and T, optional data and T; ENEC 00h, DISEC 01h, RSTDAA 06h, ENTDAA 07h | Microchip 37.2.7, Table 37-11; Linux `ccc.h` | target: EVT \|= data (ENEC), EVT &= ~data (DISEC) |

Not implemented: direct CCCs (GETPID, SETNEWDA, ...), IBI, Hot-Join, HDR modes, I2C static address mode, SETMWL/SETMRL limits, error types TE0..TE6 beyond the write parity.

## Pins

Both files use P6 = SCL and P7 = SDA. The target releases SCL; it drives SDA low for ACK and ENTDAA zeros, push-pull for read data and T. The controller drives SCL push-pull and SDA as listed above.

## Host interface

Target data memory: `0x00` PID (6 bytes, bits 47..40 first), `0x06` BCR, `0x07` DCR (host); `0x08` dynamic address (0: none), `0x09` EVT, `0x0A` bytes of the last private write (at `0xA0`), `0x0B` parity errors, `0x0C` private writes, `0x0D` private reads, `0x0E` bytes to send on a private read (at `0xC0`; 0: NACK), `0x0F` last CCC, `0x10` in an ENTDAA frame.

Controller host commands (FIFO), answer in brackets: `01h a` ENTDAA from address a on [number of devices; PID, BCR, DCR, address at `0xA0` + 9k]; `02h c` broadcast CCC [0 ACK, 1 no ACK of 7E]; `03h c d` broadcast CCC with a data byte [same]; `04h a n d..` private write [0, 1 no ACK of 7E, 2 no ACK of a]; `05h a n` private read of at most n words [status, words read; data at `0xA0`]. `0x00` HALF sets the SCL half period in ticks (0: 25, 500 kHz).

## Words

| `i3c_target.pe` | Words |
|---|---|
| Setup | 6 |
| Idle, START | 7 |
| Address header, decision | 22 |
| Private write, parity error, skip to STOP/Sr | 19 |
| Private read with T | 32 |
| Broadcast CCC: ENTDAA, RSTDAA, ENEC, DISEC | 37 |
| ENTDAA arbitration and address | 35 |
| ACK | 5 |
| Bits in with START/STOP | 22 |
| Total | 185 |

| `i3c_ctrl.pe` | Words |
|---|---|
| Setup | 10 |
| Host command and parameters | 22 |
| START, Sr, private header, private write | 30 |
| Private read, T, Sr after n words | 26 |
| Broadcast CCC | 8 |
| ENTDAA | 40 |
| Answers | 6 |
| START and 7E/W in open drain | 19 |
| Sr, STOP | 15 |
| 8 bits out | 12 |
| Data word with T | 17 |
| One bit in | 7 |
| Total | 212 |

## Tests

`test/test_i3c.py` (cocotb). A controller model and a target model written from the sources above, on a wired SDA where every model pulls low or lets go (and may drive high in push-pull phases); every change of SCL, SDA and the chip's SDA enable is recorded. Only the host interface above is taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_i3c

| Test | What | Result (2026-11-11) |
|---|---|---|
| `test_i3c_target` | The chip target (PID 0123456789ABh, BCR 06h, DCR 63h) with two target models (one with a lower and one with a higher 64-bit value) and the controller model at 500 kHz: ENTDAA from 08h; RSTDAA; ENTDAA from 20h with a wrong parity on the first address; DISEC 09h, ENEC 01h; private write of 5 words; a write with a wrong T on the second word; private reads of at most 8 words (4 available) and of 2 words; a read from a free address | PASS: order lo 08h, chip 09h, hi 0Ah; after RSTDAA the chip has no address; the wrong parity NACKed and the same device given 20h in the next round, the chip 21h; EVT 02h then 03h; 5 words stored; 1 word stored and one parity error; read of 4 ended by T = 0, read of 2 ended by the controller's Sr; the free address NACKed; the chip never drove SDA high during ENTDAA and never changed SDA while SCL was high; counters (1, 2, 2) |
| `test_i3c_ctrl` | The chip controller with three target models: ENTDAA from 30h; RSTDAA; ENTDAA from 40h; DISEC 01h; private write of 6 words to one model (the model checks every T); private read of at most 8 words from a model with 3, and of 4 words from a model with 10; a write to a free address | PASS: 3 records in PID+BCR+DCR order with 30h..32h, the models hold the same addresses; RSTDAA clears them, the second ENTDAA assigns 3 again; DISEC reaches all; the model received the 6 words with right T bits; the read ended by T = 0 after 3, the other cut by Sr after 4 (the model logged the abort); the free address answered 2; SCL half periods of 42 to 54 clocks (HALF = 50 clocks; a phase is up to 4 ticks shorter or longer where a bit is sampled before SCL falls), longer ones around START and STOP; 28 SDA changes while SCL was high, at START, Sr and STOP; in the 16 open-drain phases found on the pins (the header and its ACK after each of the 8 STARTs, and in ENTDAA from the ACK of 7E/R to the ACK of the address, 8 times) the chip never drove SDA high |

## Controls

Each change was made in a copy and run with `I3C_TARGET_FW` or `I3C_CTRL_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| The target does not stop when it loses (`jnz lost` removed) | `test_i3c_target` | the chip takes 08h ahead of the model with the lower PID+BCR+DCR (the bus carries the AND of both IDs) |
| The target does not check T on private writes | `test_i3c_target` | the write with a wrong T stores 3 words and counts no parity error |
| The controller sends even parity in T | `test_i3c_ctrl` | the target models report a wrong T on the first CCC |
| The controller never ends a read by Sr | `test_i3c_ctrl` | the read of 4 words from the model with 10 returns all 10 |

## Limits

- SCL lowered to 500 kHz (controller), and the target is checked at that rate; the specification's SDR timing (12.5 MHz, tHIGH 24 ns in push-pull) is far beyond a 40 ns tick.
- Broadcast CCCs only, no direct CCC, no IBI or Hot-Join; the target never starts a transfer.
- The target's write buffer is 32 bytes; a longer write is accepted and dropped.
- The controller takes all parameters of a command before the START, at most 32 data bytes.
- The development found two edge cases worth knowing: the target first took an SDA change 50 ns after SCL fell for a START (its two looks at SCL and SDA are 2 ticks apart; it now looks at SCL again), and the controller model first raised SDA for Sr in the same instant SCL fell, which the target models read as a STOP; it now waits 50 ns.
- Simulation only: no board, no gate-level run.

## Sources

| Document | Edition | Used for |
|---|---|---|
| Microchip PIC18F04/05/14/15Q20 data sheet, chapter 37 "I3C Improved Inter-Integrated Circuit Module" | online edition, read 2026-11-11 (37.2.4.1, 37.2.4.2, 37.2.4.3.1, 37.2.6.2, 37.2.7, Tables 37-6 and 37-11) | bus conditions, headers, T bit, ENTDAA, CCC codes (secondary: a vendor's description of MIPI I3C) |
| Linux kernel `drivers/i3c/master/i3c-master-cdns.c`, `include/linux/i3c/ccc.h` | master branch, read 2026-11-11 | address parity ~XOR(addr[6:0]), CCC codes and event bits (secondary) |
| MIPI I3C Basic | not read | available only through MIPI's request form |
