# PIC low-voltage ICSP

| File | Role | Words |
|---|---|---|
| `firmware/picicsp.pe` | Hart 0: a PIC16F1847 in Program/Verify mode (LVP key 'MCHP', six-bit commands, 14-bit data words, 32 row latches, internally timed programming, bulk and row erase, configuration space with the device ID). Hart 1: a programmer run by host commands (key entry, any command with or without a data word, reads, row writes and reads, timed waits). | 512 of 512 (hart 1 starts at word 350) |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`shin` as a pin test, `shin.lsb`, `shout.lsb`, `high`/`low`/`rel`, `tset`/`tsetr`/`twait`, `tgeth`/`tgetl`, the host FIFO, `ld`/`st` on the data memory and the frame buffer); the RTL is unchanged. The two harts use the same three pins in turn (ICSPDAT is driven by the programmer for commands and data and by the target during reads), so the programmer can program the target on one chip. Checked in simulation only, not on a board.

Section and table numbers are those of the Microchip PIC16F/LF1847/PIC12F/LF1840 Memory Programming Specification (DS41439A, 2010).

| Spec item | Section | Firmware |
|---|---|---|
| LVP entry: MCLR at VIL, the 32-bit key 0100 1101 0100 0011 0100 1000 0101 0000 ('MCHP') LSb first while clocking ICSPCLK, 33 clocks; exit by releasing MCLR; entry clears the address | 4.2, 4.0, Figures 8-8, 8-9 | target `kst`..`kb4`; programmer `pen` |
| Commands and data LSb first; data changes on the ICSPCLK rise and is latched on the fall | 4.0 | target `pv`, `cld`, `crd`; programmer `pbd`, `prd` |
| Six-bit commands (Table 4-1); TDLY between a command and its data and between commands; 16 data clocks: start bit, 14 bits, stop bit | 4.3, Table 4-1 | target dispatch at `pv2`; programmer TDLY of two half periods |
| Load Configuration (address 8000h, loads a latch), Load Data for Program Memory, Read Data from Program Memory (ICSPDAT driven from the first fall, data from the second rise, high impedance after the 16th fall), Increment Address (7FFFh to 0000h, FFFFh to 8000h), Reset Address | 4.3.1 to 4.3.7 | `clc`, `cld`, `crd`, `cinc`, `crst` |
| Begin Internally Timed Programming: program memory not erased first; TPINT 2.5 ms (program memory), 5 ms (Configuration Words) | 4.3.8, Table 8-1 | `cbeg` (flash AND latch), busy timer |
| Bulk Erase Program Memory: program memory and Configuration Words, and the user IDs when the address is 8000h..8008h; TERAB 5 ms. Row Erase; TERAR 2.5 ms | 4.3.11, 4.3.13, Table 8-1 | `cbe`, `crow` |
| 32 latches aligned with the address LSbs; the address at Begin Programming picks the row; writes cannot cross a row (0002h..0021h ends up in 0020h..003Fh) | 5.0, Table 4-2 | latch index = address bits 4..0, row = address bits 15..5 |
| Device ID at 8006h, DEV 01 0100 100 for the PIC16F1847, read only; user IDs 8000h..8003h; Configuration Words 8007h, 8008h; calibration words 8009h, 800Ah not erased | 3.0 to 3.4, Table 3-1 | configuration space in the data memory |
| TENTH 250 us; TCKL, TCKH, TDS, TDH 100 ns; TDLY 1.0 us; TCO 80 ns | Table 8-1 | programmer: 500 us, 2 us half periods, TDLY 4 us |

Not implemented: high-voltage entry, the data memory (EEPROM: Load Data for Data Memory is clocked and ignored, Read Data from Data Memory returns 00FFh, Bulk Erase Data Memory only takes 5 ms), externally timed programming (18h, 0Ah: ignored), code protection, and program memory above 003Fh (reads 3FFFh, writes are dropped).

## Pins

| Constant | Default | Use |
|---|---|---|
| `CLK` | P2 | ICSPCLK from the programmer |
| `DAT` | P3 | ICSPDAT: programmer to target, target to programmer during reads |
| `MCLR` | P5 | low for Program/Verify mode |

## Timing

The target polls MCLR and ICSPCLK with `shin` (four ticks per poll); while it waits for a rise it also runs the busy timer (65535-tick periods for the 5 ms cycles). It drives read data at most 20 clocks (0.40 us) after an ICSPCLK rise (TCO is 80 ns), so the high phase must be longer than that: 2 us at the programmer's 250 kHz. A command arriving during TPINT, TERAB or TERAR is counted and has no effect (its data clocks are still taken). The programmer leaves two half periods (4 us at 250 kHz) as TDLY; the target's command decode fits in the 1 us minimum TDLY at 250 kHz.

## Host interface

Programmer commands (FIFO) and answers: `01h` enter [0]; `02h c` command c [0]; `03h c lo hi` command c with a data word [0]; `04h c` command c and a read [lo, hi]; `05h c n` command c, then n x 100 us [0]; `06h r` and 64 bytes, row r (Reset Address, r x 32 Increment Address, 32 Load Data for Program Memory with an Increment Address between them, Begin Internally Timed Programming, 2.5 ms) [0]; `07h r` row r read [64 bytes]; `08h` exit [0].

| Address | Use |
|---|---|
| `0x00`, `0x01` | target address, high and low byte |
| `0x03`, `0x04`, `0x05` | target counts: key entries, commands while busy, rows written |
| `0x06..0x1B` | target configuration space 8000h..800Ah, low byte first |
| frame buffer `0x20..0x9F` | target program memory 0000h..003Fh, low byte first |
| `0xA0..0xDF` | target latches |
| `0x1C` | programmer ICSPCLK half period in ticks (0: 50, 250 kHz) |

## Words

| Part | Words |
|---|---|
| Target: start-up values | 33 |
| key | 36 |
| command and dispatch | 43 |
| Increment, Reset Address, Load Configuration | 22 |
| loads, reads | 62 |
| Begin Programming, Bulk and Row Erase | 94 |
| address, erase fill, busy, clock waits | 60 |
| Programmer: dispatch, enter, raw commands | 64 |
| row write and read | 45 |
| waits, command, data word, read | 53 |
| Total | 512 |

## Tests

`test/test_picicsp.py` (cocotb). The programmer model and the target model are written from the programming specification (sections in the module docstring). Only the host commands, the revision and calibration values, the stored part of program memory and the data memory addresses are taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_picicsp

| Test | What | Result (2026-11-12) |
|---|---|---|
| `test_pic_target_session` | 250 kHz, TDLY 1 us: LVP entry; configuration space read (device ID, user IDs, Configuration Words, calibration words); Bulk Erase, row programming and configuration programming timed by a command just inside and just after TERAB/TPINT; row 0 written and read; loads 0022h..0041h (Begin in row 0040h) and 0002h..0021h (Begin in row 0020h); user ID 8001h and Configuration Word 1 in one row write | PASS: device ID 1483h (DEV 010100100); a command 4.8 ms after Bulk Erase ignored and counted, 5.1 ms after taken; 2.4 ms ignored and 2.6 ms taken after Begin Programming; 4.8 and 5.1 ms likewise after a configuration write; 0020h..003Fh untouched by the write ending in row 0040h, and holding 0002h..0021h's data after the other; ICSPDAT driven from the first fall of a read, data changed at most 20 clocks (0.40 us) after a rise; counters (1, 3, 2) |
| `test_pic_target_rules` | The key sent MSb first; MCLR high and a new entry; programming over programmed words; Row Erase; Bulk Erase with the address at 8000h | PASS: no entry and ICSPDAT never driven for the wrong key; 2AAAh programmed over with 3555h reads 2000h; the row erased; user ID 8000h erased, calibration words 2C5Ah and 1F3Eh kept |
| `test_pic_programmer` | The programmer against the target model: entry, device ID through raw commands, Bulk Erase with its wait, row 1 write and read, exit | PASS: TENTH 25026 clocks (501 us, 250 us min); key accepted after 33 clocks; device ID 1483h; 5069 us after Bulk Erase and 2568 us after Begin Programming before the next command; 32 loads with 31 increments between them; TDLY at least 314 clocks (6.3 us); clock high and low at least 92 clocks, TDS 90, TDH 108 clocks (100 ns = 5 clocks); no command while the model was busy |
| `test_pic_loopback` | Both harts: device ID, Bulk Erase, rows 0 and 1, a user ID, read back | PASS: device ID 1483h, both rows read back, user ID 8000h = 1234h, target counters (1, 0, 2) |

## Controls

Each change was made in a copy of `picicsp.pe` and run with `PIC_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| Target expects the key MSB byte first | `test_pic_target_session` | no entry: the device ID reads 3FFFh (ICSPDAT not driven) |
| Target without the busy check | `test_pic_target_session` | the command 4.8 ms after Bulk Erase is taken (count 0) |
| Target programming replaces instead of AND | `test_pic_target_rules` | 2AAAh programmed over with 3555h reads 3555h |
| Programmer TENTH 160 us | `test_pic_programmer` | TENTH 8026 clocks, below 250 us |
| Programmer TPINT wait 2.0 ms | `test_pic_programmer` | commands while the model is busy |

A copy without the two TDLY half periods passes `test_pic_programmer`: the code between a command and its data alone leaves 116 clocks (2.3 us, 1 us required) at 250 kHz, so the explicit TDLY is a margin, not a need, at this clock.

## Limits

- Program memory 0000h..003Fh only; no data memory; no externally timed programming; no high-voltage entry.
- The key is matched bit by bit from the first clock after MCLR falls; after a wrong bit the match starts again at the next bit, so a key preceded by stray bits that look like its start can be missed (the programmer sends it right after MCLR falls).
- Read data is valid 0.40 us after the ICSPCLK rise (TCO 80 ns), so the high phase must be longer.
- Simulation only: no board, no gate-level run.

## Sources

| Document | Edition | Used for |
|---|---|---|
| Microchip PIC16F/LF1847/PIC12F/LF1840 Memory Programming Specification | DS41439A, 2010 (sections 3.0 to 5.0, 8.0) | everything above (original text) |
