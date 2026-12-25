# AVR serial programming (ISP)

| File | Role | Words |
|---|---|---|
| `firmware/avrisp.pe` | Hart 0: an ATtiny85 seen by an ISP programmer (Programming Enable with the echo, signature, fuses, lock bits, calibration byte, flash read, Load Program Memory Page, Write Program Memory Page, Chip Erase, fuse and lock writes, RDY/BSY with the tWD times). Hart 1: a programmer run by host commands (power-up RESET sequence, 20 ms, Programming Enable with retries, Chip Erase, page writes and reads, RDY/BSY polling, any four-byte instruction). | 435 of 512 (hart 1 starts at word 267) |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`shin` as a pin test, `shout`, `low`/`high`/`rel`, `tset`/`tsetr`/`twait`, `tgeth`/`tgetl`, the host FIFO, `ld`/`st` on the data memory and the frame buffer); the RTL is unchanged. The two harts use the same four pins, so the programmer can program the target on one chip. Checked in simulation only, not on a board.

Section and table numbers are those of the Atmel ATtiny25/45/85 data sheet (2586Q-AVR-08/2013).

| Spec item | Section | Firmware |
|---|---|---|
| Serial programming while RESET is low; data in at the SCK rise, out at the SCK fall, MSB first, four-byte instructions | 20.5, 20.5.1 | target `xb`; programmer `snd` |
| Power-up with RESET and SCK low, or a positive RESET pulse of tRST + 2 CPU clocks after SCK is low; at least 20 ms, then Programming Enable; 53h echoed while the third byte goes out; without the echo a RESET pulse and a new Programming Enable | 20.5.1 steps 1 to 3, Table 21-4 | programmer `pen` (20 us pulse, up to four tries); target `ins`: before Programming Enable it takes only ACh 53h, sends that 53h back during the third byte and 00h otherwise; once enabled each byte goes back out one byte later (`echo`) |
| Instruction set: Programming Enable, Chip Erase, Poll RDY/BSY, Load Program Memory Page high/low, Read Program Memory high/low, Read Signature, Read Fuse/High/Extended, Read Lock, Read Calibration, Write Program Memory Page, Write Fuse/High/Extended, Write Lock | Table 20-12 | target `ins`, `ex`..`ex8` |
| tWD_FLASH 4.5 ms, tWD_ERASE 9.0 ms, tWD_FUSE 4.5 ms; RDY/BSY bit 0 = 1 while busy | Table 20-11, Table 20-12 notes | target busy timer (`b45`, Chip Erase); programmer `pwait` polls |
| Low byte of a word loaded before its high byte; Write Page with the page address (word address bits 11..5); Chip Erase sets flash to FFh | 20.5.1 step 4, 20.4 Table 20-8 | target latches the low byte and writes the word on the high byte; programmer `pwp` |
| Signature 1Eh 93h 0Bh; fuses extended FFh, high DFh, low 62h; lock bits unprogrammed; SPIEN not accessible in SPI programming | 20.3.1 Table 20-7, 20.2 Tables 20-3 to 20-5, Table 20-1 | target start-up values, `ex7` |
| The temporary page buffer auto-erases after a page write; flash programming only turns bits to 0 | 19.2 | `wp1` (flash AND buffer, buffer to FFh) |
| SCK high and low longer than 2 CPU clocks; MOSI setup tCLCL, hold 2 tCLCL; MISO valid 100 ns after the SCK fall | 20.5, 21.8 Table 21-11 | programmer half period 125 ticks (100 kHz) for the 1 MHz CPU of the default fuses |

Not implemented: EEPROM (reads FFh, writes ignored), Load Extended Address (no flash above 4K words), lock bit protection of reads, high-voltage serial programming, the calibration byte from a real part (8Bh here).

## Pins

| Constant | Default | Use |
|---|---|---|
| `SCK` | P2 | from the programmer |
| `MOSI` | P3 | programmer to target |
| `MISO` | P4 | target to programmer, driven while RESET is low |
| `RST` | P5 | RESET, low for programming; driven by the programmer, high when it leaves |

## Timing

The target polls RESET and SCK with `shin` (four ticks per poll), so its timer runs the busy times. Busy times longer than the 16-bit timer (65535 ticks, 2.62 ms) are a first period plus whole 65535-tick periods, renewed in the SCK-low wait; a period that ends while SCK is high is renewed up to half an SCK period late. MISO follows the SCK fall within 0.30 us (15 clocks measured; tSLIV is 100 ns), so SCK may go up to about 1 MHz on the pins, more than the 250 kHz an ATtiny85 at 1 MHz accepts.

After Write Program Memory Page the target copies the 64-byte page buffer into flash (AND) and refills it with FFh, and after Chip Erase it fills 128 bytes: it does not watch SCK for about 26 us and 21 us. An instruction that starts within that time is lost and the framing with it; a programmer that polls RDY/BSY must leave that gap (this programmer waits 100 us before the first poll; one that waits tWD_FLASH needs nothing). Instructions other than RDY/BSY that arrive while busy are ignored and counted.

## Host interface

Programmer commands (FIFO) and answers: `01h` enter [status, echo] (status 0, or 1 when four tries got no echo); `02h a b c d` any instruction [fourth byte back]; `03h` Chip Erase and polls [status, polls] (status 2 after 255 busy polls); `04h p` and 64 bytes, page p written [status, polls]; `05h p` page p read [64 bytes, low then high per word]; `06h` leave [0].

| Address | Use |
|---|---|
| `0x03..0x05` | target signature |
| `0x06..0x0A` | target fuse low, high, extended, lock bits, calibration byte |
| `0x0B`, `0x0C`, `0x0D` | target counts: Programming Enables, instructions while busy, stored pages written |
| frame buffer `0x20..0x9F` | target flash words 0 to 63 (pages 0 and 1), low byte first |
| `0xA0..0xDF` | target page buffer |
| `0x10` | programmer SCK half period in ticks (0: 125, 100 kHz) |
| `0x11` | programmer wait after the RESET pulse in ms (0: 20) |
| `0x12` | programmer RDY/BSY poll interval in 100 us (0: 1) |

## Words

| Part | Words |
|---|---|
| Target: start-up values | 33 |
| instruction bytes, the fourth byte for reads | 91 |
| Programming Enable, loads, page write, erase, fuse and lock writes, busy start | 100 |
| the echo once enabled | 5 |
| busy test, page buffer fill, byte exchange with the busy periods | 38 |
| Programmer: defaults and command dispatch | 34 |
| enter, raw instruction, erase | 38 |
| page write, polls, page read, page address | 68 |
| delay, instruction | 28 |
| Total | 435 |

## Tests

`test/test_avrisp.py` (cocotb). The programmer model and the target model are written from the data sheet (sections in the module docstring). Only the host commands, the calibration value, the stored pages and the data memory addresses are taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_avrisp

| Test | What | Result (2026-11-12) |
|---|---|---|
| `test_avr_target_session` | The target against the programmer model at 200 kHz: power-up, 20 ms, Programming Enable, signature, fuses, lock, calibration, Chip Erase and page writes with RDY/BSY polls every 50 us, pages read back | PASS: echo 53h; signature 1E 93 0B; fuses 62 DF FF, lock FF, calibration 8B; Chip Erase busy at 9030 us and ready at 9240 us (tWD_ERASE 9.0 ms); page write busy at 4410 and ready at 4620 us (tWD_FLASH 4.5 ms); pages 0 and 1 read back, page 2 FFh; MISO changed only while SCK low, at most 15 clocks (0.30 us) after the fall; counters (1, 0, 2) |
| `test_avr_target_rules` | One stray SCK pulse (out of sync), RESET pulse and a new Programming Enable; high byte loaded first; a rewrite without erase; a load while busy; fuse and lock writes; RESET high | PASS: echo 00h out of sync, 53h after the RESET pulse; the word loaded high first took the previous low byte; the rewrite ANDed; the load while busy ignored and counted; fuse low 6Ah after 4620 us, fuse high stays DFh (SPIEN), lock FEh then FDh gives FCh; MISO released and programming mode left with RESET high |
| `test_avr_programmer` | The programmer against the target model, whose first session is out of sync: RESET pulses, 20 ms, retries, signature, Chip Erase, page 37 written and read | PASS: RESET pulses 20.1 us (tRST + 2 tCLCL is 4.5 us); RESET to Programming Enable 20.01 ms; retried once after no echo; low byte before high byte, Write Page address 04 A0; 33 RDY/BSY polls and no other instruction while busy; SCK high 250 and low 250 clocks, MOSI setup 234 and hold 254 clocks (minimums 100, 100, 50, 100 clocks at 1 MHz); RESET high at the end |
| `test_avr_loopback` | Both harts: the programmer writes pages 0 and 1 of the target and reads them back | PASS: pages read back; Chip Erase 22 polls, page writes 11 and 11 polls at 100 us; fuses 62 DF FF; target counters (1, 0, 2) |

## Controls

Each change was made in a copy of `avrisp.pe` and run with `AVR_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| Target never echoes 53h | `test_avr_target_session` | Programming Enable answered 00h in the third byte |
| Target page write replaces instead of AND | `test_avr_target_rules` | the second write without erase is not an AND |
| Target without the busy check | `test_avr_target_rules` | the load sent while busy is not counted (and not ignored) |
| Programmer loads the high byte before the low byte | `test_avr_programmer` | the page read back differs (each word took the previous low byte) |
| Programmer waits 5 ms after the RESET pulse | `test_avr_programmer` | RESET to the first SCK rise 250288 clocks, below 20 ms |
| Programmer tries Programming Enable once | `test_avr_programmer` | enter answers [1, FFh] after the model's first, unsynchronized session |

## Limits

- Flash words 0 to 63 (pages 0 and 1) are stored; other pages read FFh and their writes only take the busy time. No EEPROM.
- The target is deaf for about 26 us after a page write and 21 us after a Chip Erase (see Timing).
- MISO valid about 0.30 us after the SCK fall instead of 100 ns.
- A busy time keeps running only while the target sees RESET low (its SCK wait renews the timer).
- Simulation only: no board, no gate-level run.

## Sources

| Document | Edition | Used for |
|---|---|---|
| Atmel ATtiny25/45/85 data sheet | 2586Q-AVR-08/2013 (sections 19.2, 20.1 to 20.5, 21.5, 21.8) | everything above (original text) |
