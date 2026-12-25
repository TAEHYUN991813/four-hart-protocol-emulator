# PROFIBUS DP slave

| File | Role | Words |
|---|---|---|
| `firmware/profibus.pe` | One hart: a minimal PROFIBUS DP slave at the logic pins of an RS-485 transceiver: 8E1 characters, SD1 and SD2 telegrams with FCS and end delimiter, the 33-bit idle before a request, the answer after min TSDR, FDL status, Slave_Diag, Set_Prm (ident check, min TSDR, master address), Chk_Cfg (one configuration byte), Data_Exchange with outputs to the data memory and inputs from the host, the frame count bit (a repeated request answered again without applying it). | 388 of 512 |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`shin`, `shin.lsb`, `shout`, `shout.lsb`, `high`/`low`, `waitp.to`, `tsetr`/`twait`/`tgeth`/`tgetl`, the CRC unit as a parity counter, the host FIFO, the data memory and the frame buffer); the RTL is unchanged. Checked in simulation only, not on a board.

IEC 61158 and EN 50170 are sold and were not read. Everything below is taken from two public secondary sources that agree: Wikipedia, "PROFIBUS", and the open-source DP master profirust (source files named in the table). Where only profirust gives a value it says so.

| Spec item | Source | Firmware |
|---|---|---|
| Characters: start bit, 8 data bits LSB first, even parity, stop bit (11 bits); the bus idles at 1 | Wikipedia; profirust `fdl/telegram.rs` | `rch`/`nch` receive, `send` |
| SD1 `10h DA SA FC FCS 16h`; SD2 `68h LE LEr 68h DA SA FC [DSAP SSAP] data FCS 16h`, LE counting DA to the end of the data; SC `E5h`; FCS = the 8-bit sum from DA to the data | Wikipedia; `fdl/telegram.rs` (test vectors such as `10 22 02 49 6D 16` and its answer `10 02 22 00 24 16`) | `hunt`, `body`, `r1x`, `sd2r`, `sc` |
| DA/SA bit 7: a SAP byte follows; FC bit 6 request, bit 5 FCB, bit 4 FCV; request function 9 FDL status, 12/13 SRD low/high; response 0 OK, 3 SAP not enabled (RS), 8 data low (DL) | `fdl/telegram.rs` | `tel` |
| A master leaves at least 33 idle bit times (TSYN) before a request; min TSDR 11 bit times by default | Wikipedia (SYN pause); `fdl/active.rs` (33 bits), `fdl/parameters.rs` (min TSDR 11) | the slave hunts after 22 idle bits; answers min TSDR bit times after the request's last stop bit |
| SAP 60 Slave_Diag, 61 Set_Prm, 62 Chk_Cfg; Data_Exchange without SAPs; the master side SSAP 62 | Wikipedia; `dp/peripheral.rs` | `diag`, `prm`, `cfg`, `dx` |
| Set_Prm data: station status, WD factors 1 and 2, min TSDR, ident (big endian), group | `dp/peripheral.rs` | ident must match; min TSDR taken (at least 11) |
| Slave_Diag: status 1 (bit 1 not ready, bit 2 configuration fault, bit 6 parameter fault), status 2 (bit 0 parameters required, bit 2 always 1), status 3, master address (255 none), ident | `dp/peripheral.rs` | `diag` |
| FCB toggles for each new request with FCV 1; a repeated FCB means the answer was lost and the request is repeated | Wikipedia (frame count bit); `fdl/telegram.rs` | answer again, outputs not applied (counted) |

Not implemented: SD3 and SD4 telegrams, token passing (the slave is passive), Global_Control (SYNC/FREEZE), the watchdog, extended diagnostics, configurations of more than one byte, DPV1, baud rate detection (the bit time is set in the data memory), the physical layer (RS-485 levels, termination).

## Pins

| Constant | Default | Use |
|---|---|---|
| `TX` | P3 | to the RS-485 driver input |
| `RX` | P4 | from the RS-485 receiver output |
| `DE` | P5 | driver enable, high while the slave sends |

## Timing

The receiver samples each bit in its middle (half a bit time after the start bit's fall, then a bit time apart) and checks the parity with the CRC unit (polynomial 80h, a one-bit parity). A telegram is taken only after 22 idle bit times (two characters; a master leaves 33), so the slave falls back in step after any garbage. After a request the slave waits half a bit (the rest of the last stop bit) and then min TSDR bit times; it sets DE one bit time before the first start bit and clears it at the end of the last stop bit. Bit time 133 ticks (5.32 us, 187.97 kbit/s, +0.25 %) by default; 1302 ticks for 19.2 kbit/s.

## Host interface

Input bytes come as FIFO frames of `NIN` bytes and replace the inputs at the next idle; outputs stay in the data memory.

| Address | Use |
|---|---|
| `0x00` | station address (0: 5) |
| `0x01`, `0x02` | ident number (0: 0F42h) |
| `0x03`, `0x04` | bit time in ticks (0: 133) |
| `0x05` | state: 0 wait for parameters, 1 wait for the configuration, 2 data exchange |
| `0x06`, `0x07` | min TSDR in bit times, master address (255 none) |
| `0x09` | diagnosis status 1 |
| `0x0A`, `0x0B` | input and output bytes (0 to 8) |
| `0x0C` | the configuration byte Chk_Cfg must carry |
| `0x0D`, `0x0E`, `0x0F` | counts: data exchanges, telegrams dropped, repeated requests |
| `0x10..0x17`, `0x18..0x1F` | inputs, outputs |

## Words

| Part | Words |
|---|---|
| Defaults | 42 |
| Idle hunt, start delimiter, header, body, FCS | 64 |
| Host input frames | 15 |
| Telegram decode, FCB | 44 |
| SD1 answers, SC | 24 |
| Set_Prm, Chk_Cfg | 44 |
| Slave_Diag | 23 |
| Data_Exchange | 31 |
| SD2 answer | 28 |
| Send | 37 |
| Character receive | 36 |
| Total | 388 |

## Tests

`test/test_profibus.py` (cocotb). The master model is written from the sources above. Only the pins, the defaults and the data memory addresses are taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_profibus

| Test | What | Result (2026-11-12) |
|---|---|---|
| `test_pb_slave` | 187.5 kbit/s: FDL status, Slave_Diag, Data_Exchange before parameters, Set_Prm with a wrong ident, Set_Prm with min TSDR 20, Chk_Cfg wrong and right, Data_Exchange, a repeated FCB, new inputs from the host; every character decoded with its parity and stop bit | PASS: Slave_Diag `02 05 00 FF 0F 42`; RS before Set_Prm; parameter fault 42h; configuration fault 06h; ready `00 04`; outputs `11 22 33`, inputs `A1 B2`; the repeated FCB answered without applying `44 55 66`; inputs `C3 D4` from the host; TSDR 11.50 to 12.20 bit times before Set_Prm, 20.67 to 21.20 from its own SC on; characters every 2926 to 2928 clocks (11 bits of 266); DE 264 clocks before the first start bit, off within 2 clocks of the last stop bit |
| `test_pb_errors` | 19.2 kbit/s: a wrong FCS, a parity error, a wrong end delimiter, LE and LEr apart, another station's address; then FDL status | PASS: none answered (4 dropped, the other station ignored); FDL status answered after them |

Since 2026-11-13 (a gap of [test_gaps.md](test_gaps.md)) `test_pb_errors` also has the case its description named: after a telegram dropped for its FCS a good request follows 11 idle bit times later, without the SYN pause; it is not answered, and the next request after 33 idle bit times is. Control: with the idle hunt shortened to 5 bit times the request without the SYN pause is answered and the test fails there.

## Controls

Each change was made in a copy of `profibus.pe` and run with `PB_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| min TSDR counted from the middle of the last stop bit (no half-bit wait) | `test_pb_slave` | TSDR 10.98 bit times for FDL status (11 minimum) |
| A repeated FCB treated as a new request | `test_pb_slave` | the repetition applied its outputs |
| No FCS check | `test_pb_errors` | the telegram with a wrong FCS answered |

## Limits

- Secondary sources only (the IEC and EN texts were not read).
- One configuration byte, at most 8 input and 8 output bytes, no Global_Control, no watchdog, no SD3/SD4.
- The slave never sends unless asked; it does not check the master address after Set_Prm.
- Simulation only: no board, no gate-level run.

## Sources

| Document | Edition | Used for |
|---|---|---|
| Wikipedia, "PROFIBUS" | read on 2026-11-12 | characters, start delimiters, FCS, SYN pause, SAPs 60 to 62, frame count bit (secondary) |
| profirust (open-source PROFIBUS DP master in Rust), `src/fdl/telegram.rs`, `src/fdl/active.rs`, `src/fdl/parameters.rs`, `src/dp/peripheral.rs`, `src/consts.rs` | main branch, read on 2026-11-12 | telegram layout and test vectors, FC bits, 33 idle bits, min TSDR 11, Set_Prm and Slave_Diag layouts (secondary) |
