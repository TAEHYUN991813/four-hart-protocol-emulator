# Microwire 93LC46B EEPROM

| File | Role | Words |
|---|---|---|
| `firmware/eeprom93.pe` | A Microchip 93LC46B (64 words of 16 bits, Microwire) seen from the bus: start bit, READ with the dummy 0 and sequential reading, EWEN/EWDS, WRITE, ERASE, ERAL, WRAL with the self-timed cycle from the CS fall, busy/ready on DO. Hart 0 decodes and drives DO only while reading, and its waits for each CLK edge of a read also end on CS low (`waitp2`); hart 1 shows the status at each CS rise, turns busy into ready with its own copy of the cycle timer, releases DO at each CS fall and counts CS falls. | 244 of 512 (hart 1 starts at word 216) |

This protocol was not part of the design when the RTL was written. It uses `waitp2` (a wait on two pins, `docs/architecture.md`), which the RTL in `src/` has. Checked in simulation, and on a board as said under Limits.

DO has one driver at a time, and each hart releases only what it drove itself, so the program does the same on the RTL where the two harts share one pin output/enable register (the earlier 512-word design) and where each hart has its own pair and a pin is the wired AND of the two (`docs/dual_role.md`), as in `src/`. The first version had hart 1 show busy and hart 0 switch DO to ready, and let hart 1's `rel` at the CS fall end hart 0's read data; with per-hart registers hart 1's low stayed on the pin and every status check timed out ("busy too long"). Before `waitp2` existed ([revisions](verification.md#revisions)) the version of `17f58c9` still missed TCZ at the end of a READ: hart 0 drove the read data and could not wait for the next CLK rise and for CS low at once, so it let go of DO only when its wait for CLK timed out (1000 to 1390 ns). With `waitp2` its waits for CLK end on CS low too (`ob8`).

Section numbers are those of the Microchip data sheet DS20001749K, "93AA46A/B/C, 93LC46A/B/C, 93C46A/B/C 1K Microwire Compatible Serial EEPROM" (2002-2013). The x16 organisation (B device) was chosen; the timing limits are those of the 2.5 V to 4.5 V column of Table 1-2.

| Spec item | Section | Firmware |
|---|---|---|
| Instructions for x16: start bit, 2 opcode bits, A5..A0, D15..D0 | Table 1-3 | `start` decodes after the opcode (READ) or the address |
| Data in at the CLK rise; DO changes at the CLK rise; DO high-Z except while reading or showing the status; high-Z at the CS fall | 2.0, 2.7, Figure 1-1 | `rb`, `ob8`; hart 1 `rel DO` at every CS fall; hart 0 waits for each CLK edge of a read with `waitp2 CLK, level, CS, 0` and on C = 1 (CS low) lets go of DO (`obx`) |
| Start bit: the first rise with CS and DI high; 0s before it are ignored | 2.1 | `sw` |
| An instruction runs only when all its bits came in | 2.1 | a CS fall inside an instruction goes to `idle` |
| READ: a dummy 0, then D15..D0, then the next words while CS stays high | 2.7, Figure 2-7 | `rbd` drives the dummy 0 right after the A0 rise; `rw` counts the address on, 63 wraps to 0 |
| EWDS at power up; WRITE, ERASE, ERAL, WRAL only after EWEN | 2.6 | `EWE`; refused instructions are counted |
| The self-timed cycle starts at the CS fall (93AA/93LC); CS high shows DO low (busy), then high (ready); a start bit and then CS low clear the status | 2.4 to 2.9, 3.4 | `csw` starts hart 0's timer at the CS fall and hart 1 starts its own copy there; hart 1 drives the status at each CS rise and switches it to ready when its timer runs out while CS is high; a start bit clears `ST`, and the ready level stays until CS falls (under the data of a READ in the same selection) |
| WRAL includes the erase; ERAL sets every word to FFFFh | 2.5, 2.9 | `all` |
| TPD 250 ns, TCZ 200 ns, TSV 300 ns, TCSL 250 ns | Table 1-2 | measured below |

Not implemented: the x8 organisation (A device, ORG pin), the 93C-device variant that starts the cycle on the last CLK rise, DI and DO tied together, power-on voltage detection.

## Pins

| Constant | Default | Use |
|---|---|---|
| `CS` | P0 | chip select, active high |
| `CLK` | P1 | clock from the host |
| `DI` | P2 | data in |
| `DO` | P3 | data out, push-pull while driven, released otherwise |

## Timing

Every CLK wait in hart 0 while it decodes (`rb`, `rbd`) times out after `TMO` = 32 ticks and then looks at CS; while it sends read data (`ob8`) the wait itself ends on CS low (`waitp2`). A CS low pulse shorter than that (TCSL is only 250 ns) is caught through hart 1's counter of CS falls (`CSC`), which hart 0 compares at every CLK rise and at every timeout of `rb`: the pulse ends the instruction or the sequential read, and when the rise that follows it has DI high it is taken as the next start bit. The path from that rise to the wait for the next CLK low is 11 ticks, which is what lets the start bit and the first opcode bit be told apart at 2 MHz (one CLK period is 18.75 ticks). The status levels are written to `ST` as 40h (busy) and 80h (ready), so hart 1 drives DO with one `shout` 5 ticks after it sees CS rise. Hart 1 loads its timer with the programming time at every CS fall except those of status checks during a cycle; when a CS rise finds `ST` = 40h, the timer is the one started at the CS fall that began the cycle, a tick after hart 0's, and `waitp.to CS, 0` ends either at the CS fall or when it runs out (then `high DO`).

## Host interface

| Address | Use |
|---|---|
| `0x00` | 1 while erase/write is enabled (EWEN) |
| `0x01` ST | status shown at the next CS rise: 0 none, 40h busy, 80h ready |
| `0x02`, `0x03` | programming time in ticks, high and low byte (0: 25000, 1 ms); the data sheet allows up to 6 ms (TWC) |
| `0x05` | CS falls counted by hart 1 |
| `0x08` | cycles started (WRITE, ERASE, ERAL, WRAL) |
| `0x09` | instructions refused (EWDS) |
| frame buffer `0x20..0x9F` | the array: word n at `0x20` + 2n, high byte first (`FRAME_W` to fill, `CAP_R` to read) |

## Words

| Part | Words |
|---|---|
| Setup | 12 |
| Idle, wait for the end of a cycle | 9 |
| Wait for the start bit | 6 |
| Cycle timer | 10 |
| Opcode, address, decode, EWEN/EWDS | 34 |
| READ, sequential read | 19 |
| WRITE, ERASE, ERAL, WRAL, counters | 55 |
| Enable check, CS fall, cycle start | 13 |
| One bit in, CS pulse check | 23 |
| A0 and the dummy 0 | 17 |
| Eight bits out, DO release after a read | 34 |
| Hart 1: programming time | 8 |
| Hart 1: status, busy to ready, DO release, CS fall count, cycle timer | 20 |
| Total | 260 |

## Tests

`test/test_eeprom93.py` (cocotb). The model and the host are written from the data sheet (sections in the module docstring): a 93LC46B model that runs each instruction from its bits, and a Microwire host that sets DI in the middle of CLK low and reads DO just before the next rise. Every DO change and DO enable change is recorded with its time; TPD is measured from each CLK rise to a DO change, TCZ from each CS fall to DO high-Z, TSV from each status check's CS rise to DO driven. Only the host interface above is taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_eeprom93

Results on the one-core RTL with `waitp2`, 2026-11-12:

| Test | What | This version | The version of `17f58c9` on the same RTL |
|---|---|---|---|
| `test_mw_ops` | 1 MHz, programming time 0.5 ms: READ of word 5; READ from 62 for 4 words with 3 leading 0s; WRITE and ERASE under EWDS; EWEN; WRITE 7 with the status polled; a start bit and a READ while CS is still high after ready; ERASE, WRAL (read back, 64 words), ERAL, WRITE 3, each with the status; EWDS and a refused WRITE; a WRITE cut after 12 data bits; the array compared with the model | PASS: every read equals the model, the dummy bit is 0, the sequential read wraps 63 to 0, refused and cut instructions start no cycle, busy 0.500 ms for each cycle, the array equals the model; TPD 140 to 160 ns over 951 edges, TSV 220 to 240 ns, counters (5, 3); TCZ 100 to 120 ns at the 6 CS falls that end no read, 140 to 160 ns at the 5 that end a read (TCZ 200 ns) | FAIL at TCZ (1080 ns), as before `waitp2` |
| `test_mw_2mhz` | 2 MHz (TCKH 250 ns): EWEN, WRITE 2, status, READ of 8 words | PASS: data right, busy 1.000 ms (default), TPD at most 160 ns, TSV at most 240 ns, TCZ 120 ns after the status and 150 ns after the read | FAIL at TCZ: DO still driven 300 ns after the last CS fall (an `IndexError` in `timing`), as before `waitp2` |

The release at the end of a read is two ticks after hart 0 sees CS low (the `waitp2` that ends and `jc obx`, then `rel DO`), about 40 ns more than hart 1's release after the status (`waitp CS, 0`, then `rel DO`). TPD did not change: the wait for the rise and the branch before `shout` take as many ticks as `waitp.to` and `jz` did.

Before this version, the same two tests were run with the file of `17f58c9` on the 512-word RTL (one shared pin register: 2/2 PASS, TCZ 100 to 120 ns) and on the per-hart-register RTL without `waitp2` (each test FAIL at TCZ, the numbers above); that version is kept in the history for those RTLs.

The CS low time between instructions in both tests is 600 ns, shorter than `TMO`; the CS fall counter catches such a pulse, so the next instruction is not misread.

## Controls

Each change was made in a copy of `eeprom93.pe` and run with `MW_FW` pointing at it, on the same RTL (2026-11-12). All fail:

| Change | Test | Caught by |
|---|---|---|
| No dummy 0 (`low DO` in `rbd` removed) | `test_mw_ops` | the first READ's dummy bit reads 1 and the word is shifted |
| WRITE/ERASE without the EWEN check | `test_mw_ops` | the status is shown after a WRITE sent under EWDS (a cycle started) |
| No busy period (hart 0's busy check always says ready, hart 1's timer runs for 1 tick) | `test_mw_ops` | the WRAL reads back as FFFFh: DO shows ready at once, and the host's READ comes while hart 0 is still filling the array, which the busy period covers (the busy times are checked later in the test) |
| Hart 1 does not let go of DO at the CS fall (both `rel DO` of hart 1 removed) | both | `test_mw_ops`: "a cut WRITE started a cycle" (DO is still driven when CS rises after the cut WRITE, checked before TCZ); `test_mw_2mhz`: DO never released (`IndexError` in `timing`) |
| Hart 0 waits for CLK only (the version of `17f58c9`) | both | TCZ 1080 ns at 1 MHz; DO still driven after the read at 2 MHz |
| `waitp2` without its second pin (RTL copy, `test/controls.sh` `w11_eeprom_no_pin2`) | `test_mw_2mhz` | DO still driven after the read: the wait for CLK does not end on CS low |

## Limits

- One organisation (x16). Programming times up to 65535 ticks (2.6 ms); the data sheet's maxima are 6 ms (TWC, TEC) and 15 ms (TWL), so the emulated cycle is always within them.
- CLK up to 2 MHz (the 93LC46B limit at 2.5 V and up) checked; the 93XX46C's 3 MHz is not.
- Needs `waitp2`, which the RTL in `src/` has. On an older RTL a `waitp2` word is a `waitp` on its first pin (the bits of the second were ignored), so a read would end only at the next CLK edge; use the version of commit `17f58c9` there.
- A CS fall in the tick or two after a CLK rise, before hart 0 has shifted out the bit, leaves DO driven until hart 0 is back in its wait (the shift, the CS fall counter check and `djnz`, about 6 ticks): estimated up to about 280 ns after the CS fall, not measured; a host keeps CS high at least half a clock after the last rise in practice (the tests: 500 ns at 1 MHz).
- A status check whose CS rise comes in the few ticks after hart 1's timer ran out but before hart 0 wrote ready to `ST` shows busy for about 200 ns, then ready.
- On the board (bit `0eeefc8d`, 2026-11-23) the emulated 93LC46B answered an STM32G474 SPI1 master driven as a Microwire master, 14 of 14 steps as predicted ([evidence](../evidence/board_mw_g474_0eeefc8d_20261123)); the G474 runs our firmware, no real 93LC46B. At gate level only on a netlist of the one-core RTL with `waitp2` synthesized with Yosys and the IHP typical library, not hardened: 2/2 with the same TPD, TCZ and TSV as at RTL.

## Sources

| Document | Edition | Used for |
|---|---|---|
| Microchip 93AA46A/B/C, 93LC46A/B/C, 93C46A/B/C data sheet | DS20001749K (2002-2013), sections 1 and 2, Tables 1-2 and 1-3, Figures 1-1 and 2-1 to 2-10 | everything above (original text) |
