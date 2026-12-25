# board_ps_i2c_v2_27f8cb46_20261225

The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, bit md5 `27f8cb46`, not a chip) runs `firmware/eeprom24.pe` unchanged as a 24LC02B EEPROM. The host is the I2C controller of the Zynq UltraScale+ processing system inside the same device (I2C0), driven by the vendor's bare-metal driver (embeddedsw `iicps`, unmodified, built into the user program `ps_iic_bm`) in the order the Linux at24 driver uses: page writes of 8 bytes, NACK polling during the write cycle, random reads with a repeated START in pieces of 128 bytes. The bus is two wires inside the programmable logic (EMIO).

Registered in `registration/PREREG_ps_i2c_v2.md` (OpenTimestamps proof of 2026-12-25 09:47:12); run folder `run/`, runner output written 2026-12-25 09:47:16 to 2026-12-25 09:50:44.

## Result

- **`I2C_JUDGE PASS`** (`run/judge.txt`, made again by this tool byte for byte: `rerun/judge_i2c_v2.txt`).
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
- `400k: I2C_WRITE 256 bytes in 0.091 s (32 pages; NACKed polls 62)`
- `400k: I2C_READ2 256 bytes vs written: equal`
- `400k: I2C_CHIP array vs written: equal`
- `400k: I2C_POLLS NACKed polls in this test: 64`
- `I2C_PG16 chip array vs the 8-byte page roll-over prediction: equal; vs a 16-byte write without roll-over: DIFFERENT at 8 bytes, first 0x18`
- `I2C_HOLD SDA held low: detect 50: -- (BM_TIMEOUT); read failed: BM_DEAD`
- `CLK i2c0_ref 299999997 Hz`
- `CLK start -> end: CLK_SAME | NO_CLOCK_EXEMPT:  | lines 197 197`

Recount from the PS driver's own log (`evidence/board_ps_i2c_v2_27f8cb46_20261225/tools/recount_ps_i2c_v2.py`, no judge, no board program):

- 100k: BM_INIT OK ref 299999997 scl asked 100000 got 100267
- 100k: detect 50..57 answered 8 of 8 (50 51 52 53 54 55 56 57)
- 100k: fill(seed 1) = 0x44 x 256, fill(seed 1001) = 0x1e x 256 (one value repeated, as the registered generator makes it)
- 100k: first read 256 bytes vs fill(seed 1): equal (NACKed tries 0)
- 100k: write: 32 pages acknowledged, 32 pages of 8 at 0x00..0xF8, data vs fill(seed 1001): equal; NACKed tries 62
- 100k: second read 256 bytes vs written: equal (NACKed tries 2)
- 100k: chip array (board program's line): I2C_CHIP array vs written: equal
- 100k: NACKed tries in the whole test (first read + write + second read): 64; the board program's write line (time from its clock): I2C_WRITE 256 bytes in 0.118 s (32 pages; NACKed polls 62)
- 400k: BM_INIT OK ref 299999997 scl asked 400000 got 389610
- 400k: detect 50..57 answered 8 of 8 (50 51 52 53 54 55 56 57)
- 400k: fill(seed 2) = 0x1c x 256, fill(seed 1002) = 0xd7 x 256 (one value repeated, as the registered generator makes it)
- 400k: first read 256 bytes vs fill(seed 2): equal (NACKed tries 0)
- 400k: write: 32 pages acknowledged, 32 pages of 8 at 0x00..0xF8, data vs fill(seed 1002): equal; NACKed tries 62
- 400k: second read 256 bytes vs written: equal (NACKed tries 2)
- 400k: chip array (board program's line): I2C_CHIP array vs written: equal
- 400k: NACKed tries in the whole test (first read + write + second read): 64; the board program's write line (time from its clock): I2C_WRITE 256 bytes in 0.091 s (32 pages; NACKed polls 62)
- C1: the PS driver wrote 16 byte(s) in one message at 0x10, acknowledged: yes; data vs fill(3 + 2000)[:16]: equal; NACKed tries 0
- C1: chip array (board program's line): I2C_PG16 chip array vs the 8-byte page roll-over prediction: equal; vs a 16-byte write without roll-over: DIFFERENT at 8 bytes, first 0x18
- C2: SDA held low: detect 50..57 answered 0 of 8 (--); BM_TIMEOUT driver did not return in 2 s; read commands sent 1, replies 0, acknowledged 0
- CURRENT 3.3 V mA: [750] (2 samples 2026-12-25 09:47:17 to 2026-12-25 09:48:18)
- CLK start vs end: file byte for byte the same; clock rows 197 197, rates same
- Pin gate: `2026-12-25 09:47:18 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before ps_i2c_v2`
- Pin gate: `2026-12-25 09:49:47 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: after ps_i2c_v2`

**Note on the data pattern.** The registered fill (`evidence/board_ps_i2c_v2_27f8cb46_20261225/tools/board/ps_i2c_board.py`, `fill`) makes a new random generator for every byte, so each fill is one byte value repeated 256 times: 100k first fill 0x44 (seed 1), written 0x1e (seed 1001); 400k first fill 0x1c (seed 2), written 0xd7 (seed 1002). The reads and writes show that the values got across both ways and that every page write was acknowledged after NACK polling; an address mix-up inside one test would not show in them. Addressing inside a page is shown by control C1 (the 16-byte write rolls over at the 8-byte page boundary as predicted).

**Control C2 (SDA held low).** At the first detect address the PS driver did not return within 2 s: the program's watchdog cut it (`BM_TIMEOUT driver did not return in 2 s` in `run/03_logs/c2_bm.txt`); the driver did NOT return an error. The read that followed failed because the program no longer answered (`read failed: BM_DEAD`). No address answered, which is what the registered rule asks.

## Before the run

- The first version of the plan (`registration/PREREG_ps_i2c.md`, final, never stamped, never run) used the Linux driver (i2c-cadence, at24) and a device-tree overlay; on the same board the overlays of CAN0 and SPI0 had been refused because the boot image's PMU firmware has no access entry for them, so v2 uses the vendor's bare-metal driver and writes no clock register.
- A development measurement before the stamp (`devmeas_0856/`, chip stopped, no device on the bus, no verdict): `DEVI2C scl 100000: ps_iic_bm BM_INIT OK ref 299999997 scl asked 100000 got 100267 | BM_R fail 1 | BM_W fail 1 | BM_SCLK 100267 | BM_QUIT; capture entries 232, SCL rises 20, period clocks min 498 median 499 max 2130 (100200 Hz at the median); after: chip reads SCL 1 SDA 1; uio_oe 0x00`; `DEVI2C scl 400000: ps_iic_bm BM_INIT OK ref 299999997 scl asked 400000 got 389610 | BM_R fail 1 | BM_W fail 1 | BM_SCLK 389610 | BM_QUIT; capture entries 203, SCL rises 20, period clocks min 128 median 128 max 1249 (390625 Hz at the median); after: chip reads SCL 1 SDA 1; uio_oe 0x00`.

## What this shows and what it does not (registration v2, section 7)

- Shown: the I2C controller of the processing system inside the same device and the vendor's driver (embeddedsw iicps, unmodified) read and wrote the unchanged `eeprom24.pe` in the order at24 uses, at 100 and 400 kHz; the controls (a 16-byte write rolls over in the 8-byte page; SDA held low: nothing answers) behave as a 24LC02B must.
- Not shown: a Linux driver (at24, i2cdetect), an external EEPROM or device, board wiring, pull-ups and rise times, silicon.

## Files

- `registration/`: registration v2 with its OpenTimestamps proof, and the first version (never stamped), byte for byte; `registration_check.txt`: their sha256 lists against the files at build time.
- `run/`, `devmeas_0856/`: the run folders (result lines, the chip side's lines, the PS driver's logs) and each runner's standard output. `rerun/`: the judge run again here. `recount/`: the recount's output.
- Archives (`tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner`, xz): `run/05_scripts.tar.xz` (22 files), `devmeas_0856/05_scripts.tar.xz` (6 files) (the scripts each runner copied); beside each, `<name>.tar.xz.sha256` lists its members.
- `tools/`: the files named in the registrations, the runners, the judge, the board-side programs, the PS program and the shim around the vendor driver, the wrapper RTL, the bit gates, the simulations (`evidence/board_ps_i2c_v2_27f8cb46_20261225/tools/sim/`), this tool. `bitstream.sha256`: the bit (not copied). `original_files.sha256`: the hash of every original copied.
- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.
- Paths of the work machine are written as `<work>` and `<home>`, other folders of the work disk as `<other work>`, the board's home as `<board home>`, account@address as `<account>@<address>`, private addresses as `<private address>`, the JTAG cable serial as `<JTAG cable serial>`, one account name as `linux-mini`, except in `registration/`; `redactions.tsv` gives the hash of each file before the change.
