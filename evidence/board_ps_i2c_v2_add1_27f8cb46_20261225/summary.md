# board_ps_i2c_v2_add1_27f8cb46_20261225

Addendum 1 of the PS I2C v2 board test. The first run (`evidence/board_ps_i2c_v2_27f8cb46_20261225`) passed, but its data was one byte value repeated 256 times (the generator made a new random generator for every byte), so a read from a wrong address would have given the same value and address mixing could not be seen. This run repeats the same test with a corrected generator that gives distinct values, and a check that the data can tell address errors apart. Everything else is the first run's: the submitted RTL (v4, `src/` `8c316b21`, bit md5 `27f8cb46`, an FPGA emulation on the ZCU104, not a chip) runs `firmware/eeprom24.pe` unchanged as a 24LC02B; the host is the I2C controller of the processing system inside the same device with the vendor's bare-metal driver (embeddedsw `iicps`, unmodified), in the order of the Linux at24 driver; the bus is inside the programmable logic (EMIO).

Registered in `registration/PREREG_ps_i2c_v2_ADD1.md` (OpenTimestamps proof of 2026-12-25 10:03:40); run folder `run/`, runner output written 2026-12-25 10:04:02 to 2026-12-25 10:07:43.

## Result

- **`I2C_ADD1_JUDGE PASS`** (`run/judge.txt`, made again by this tool byte for byte: `rerun/judge_i2c_v2_add1.txt`).
- `100k: I2C_BM BM_INIT OK ref 299999997 scl asked 100000 got 100267`
- `100k: I2C_DETECT 50: 50 51 52 53 54 55 56 57`
- `100k: I2C_READ1 256 bytes vs fill: equal`
- `100k: I2C_WRITE 256 bytes in 0.118 s (32 pages; NACKed polls 62)`
- `100k: I2C_READ2 256 bytes vs written: equal`
- `100k: I2C_CHIP array vs written: equal`
- `100k: I2C_POLLS NACKed polls in this test: 64`
- `400k: I2C_BM BM_INIT OK ref 299999997 scl asked 400000 got 389610`
- `400k: I2C_DETECT 50: 50 51 52 53 54 55 56 57`
- `400k: I2C_READ1 256 bytes vs fill: equal`
- `400k: I2C_WRITE 256 bytes in 0.092 s (32 pages; NACKed polls 62)`
- `400k: I2C_READ2 256 bytes vs written: equal`
- `400k: I2C_CHIP array vs written: equal`
- `400k: I2C_POLLS NACKed polls in this test: 64`
- `I2C_PG16 chip array vs the 8-byte page roll-over prediction: equal; vs a 16-byte write without roll-over: DIFFERENT at 16 bytes, first 0x10`
- `I2C_PG16_ROLL the last 8 bytes overwrote the first 8 at 0x10..0x17: yes (0x10..0x17 9523a9c552cdefb2, block[0:8] 3971919dcc3255ac, block[8:16] 9523a9c552cdefb2; 0x18..0x1F unchanged)`
- `I2C_HOLD SDA held low: detect 50: -- (BM_TIMEOUT); read failed: BM_DEAD`
- `CLK i2c0_ref 299999997 Hz`
- `CLK start -> end: CLK_SAME | NO_CLOCK_EXEMPT:  | lines 197 197`

Recount from the raw files (`evidence/board_ps_i2c_v2_add1_27f8cb46_20261225/tools/recount_ps_i2c_v2_add1.py`; no judge, no board program, the generator and the pattern check written out again):

- 100k: BM_INIT OK ref 299999997 scl asked 100000 got 100267
- 100k: detect 50..57 answered 8 of 8 (50 51 52 53 54 55 56 57)
- 100k: I2C_PATTERN fill seed 1: equal to fill(1); pattern check of fill(1): 164 distinct values, 25 alias images, 0 of them equal to the data
- 100k: I2C_PATTERN written seed 1001: equal to fill(1001); pattern check of fill(1001): 155 distinct values, 25 alias images, 0 of them equal to the data
- 100k: first read 256 bytes vs fill(seed 1): equal (NACKed tries 0)
- 100k: write: 32 pages acknowledged, 32 pages of 8 at 0x00..0xF8, data vs fill(seed 1001): equal; NACKed tries 62
- 100k: second read 256 bytes vs written: equal (NACKed tries 2)
- 100k: chip array (board program's line): I2C_CHIP array vs written: equal
- 100k: NACKed tries in the whole test (first read + write + second read): 64; the board program's write line (time from its clock): I2C_WRITE 256 bytes in 0.118 s (32 pages; NACKed polls 62)
- 400k: BM_INIT OK ref 299999997 scl asked 400000 got 389610
- 400k: detect 50..57 answered 8 of 8 (50 51 52 53 54 55 56 57)
- 400k: I2C_PATTERN fill seed 2: equal to fill(2); pattern check of fill(2): 157 distinct values, 25 alias images, 0 of them equal to the data
- 400k: I2C_PATTERN written seed 1002: equal to fill(1002); pattern check of fill(1002): 158 distinct values, 25 alias images, 0 of them equal to the data
- 400k: first read 256 bytes vs fill(seed 2): equal (NACKed tries 0)
- 400k: write: 32 pages acknowledged, 32 pages of 8 at 0x00..0xF8, data vs fill(seed 1002): equal; NACKed tries 62
- 400k: second read 256 bytes vs written: equal (NACKed tries 2)
- 400k: chip array (board program's line): I2C_CHIP array vs written: equal
- 400k: NACKed tries in the whole test (first read + write + second read): 64; the board program's write line (time from its clock): I2C_WRITE 256 bytes in 0.092 s (32 pages; NACKed polls 62)
- C1: the PS driver wrote 16 byte(s) in one message at 0x10, acknowledged: yes; data vs fill(3 + 2000)[:16]: equal; NACKed tries 0
- C1: chip array (board program's line): I2C_PG16 chip array vs the 8-byte page roll-over prediction: equal; vs a 16-byte write without roll-over: DIFFERENT at 16 bytes, first 0x10
- C1: block 16 distinct of 16, first 8 vs last 8 differ in all 8
- C1: board program's I2C_PG16_ROLL: chip 0x10..0x17 = 9523a9c552cdefb2, block[8:16] from the generator = 9523a9c552cdefb2, block[0:8] = 3971919dcc3255ac -> the last 8 overwrote the first 8; 0x18..0x1F unchanged
- C2: SDA held low: detect 50..57 answered 0 of 8 (--); BM_TIMEOUT driver did not return in 2 s; read commands sent 1, replies 0, acknowledged 0
- CURRENT 3.3 V mA: [750] (3 samples 2026-12-25 10:04:03 to 2026-12-25 10:06:05)
- CLK start vs end: file DIFFERENT; clock rows 197 197, rates same
- Pin gate: `2026-12-25 10:04:05 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before ps_i2c_v2_add1`
- Pin gate: `2026-12-25 10:06:40 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: after ps_i2c_v2_add1`

**Control C2 (SDA held low)**, as in the first run: at the first detect address the PS driver did not return within 2 s and the program's watchdog cut it (`BM_TIMEOUT`); the driver did NOT return an error. The read that followed failed (`BM_DEAD`). No address answered.

## What this shows and what it does not

- Shown: with data of 155 to 164 distinct values whose 25 alias images (each address bit stuck at 0, stuck at 1 or inverted, and a one-page shift) all differ from it, the I2C controller of the processing system and the vendor's driver (embeddedsw iicps, unmodified) read and wrote the unchanged `eeprom24.pe` at 100 and 400 kHz with every byte at its address; a 16-byte write wrapped in the 8-byte page, the last 8 bytes overwriting the first 8.
- Not shown: a Linux driver (at24, i2cdetect), an external EEPROM or device, board wiring, pull-ups and rise times, silicon.

## Files

- `registration/`: addendum 1 with its OpenTimestamps proof, byte for byte (registration v2, which it adds to, is in the first run's folder); `registration_check.txt`: its sha256 list against the files at build time.
- `run/`: the run folder (result lines, the chip side's lines, the PS driver's logs) and the runner's standard output. `rerun/`: the judge run again here. `recount/`: the recount's output.
- Archives (`tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner`, xz): `run/05_scripts.tar.xz` (23 files) (the scripts the runner copied); beside it, `<name>.tar.xz.sha256` lists its members.
- `tools/`: the files named in the addendum, the runner, the judge, the generator and pattern check, the board-side programs, the PS program and the shim around the vendor driver, the wrapper RTL, the bit gates, this tool. `bitstream.sha256`: the bit (not copied). `original_files.sha256`: the hash of every original copied.
- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.
- Paths of the work machine are written as `<work>` and `<home>`, other folders of the work disk as `<other work>`, the board's home as `<board home>`, account@address as `<account>@<address>`, private addresses as `<private address>`, the JTAG cable serial as `<JTAG cable serial>`, one account name as `linux-mini`, except in `registration/`; `redactions.tsv` gives the hash of each file before the change.
