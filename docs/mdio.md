# MDIO (Clause 22 management interface)

| File | Role | Words |
|---|---|---|
| `firmware/mdio.pe` | MDIO station management entity (STA) on hart 0 and PHY on hart 1, on the same two pins. The STA sends read and write frames for the host and reports a PHY that does not answer. The PHY answers frames for its address from a file of 32 registers in the data memory. | 210 of 512 (hart 1 starts at word 117) |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`low`/`high`/`rel`, `shout`, `shin`, `waitp`, `tset`/`tsetr`/`twait`, `ld`/`st`, host FIFO); the RTL is unchanged. Checked in simulation only, not on a board.

## Source

The original text of IEEE 802.3 Clause 22 (22.2.2.13 MDC, 22.2.2.14 MDIO, 22.2.4.5 management frame structure, 22.3.4 MDIO timing) was not available: the standard is not public, and the public IEEE 802 documents found by search did not quote these subclauses. The models and the firmware follow the Clause 22 management interface as one PHY datasheet describes it:

- Texas Instruments, DP83848C/I/VYB/YB PHYTER datasheet, SNLS266E (May 2007, revised March 2015): 6.4.3.2 Serial Management Access Protocol, Table 6-4, Figures 6-2 and 6-3, 6.4.3.3 Preamble Suppression, and the MII serial management timing table (T2.3.1 to T2.3.4).

The Clause 22 figures that are often quoted (MDC period at least 400 ns, MDC high and low at least 160 ns, PHY output delay up to 300 ns) were not checked against the standard and are not used as pass criteria.

| Item | DP83848C | Firmware |
|---|---|---|
| Frame `<idle><01><op><AAAAA><RRRRR><turnaround><16 data><idle>`, MSB first, sampled on the rising edge of MDC | 6.4.3.2, Table 6-4 | STA and PHY |
| Read: op `10`, turnaround `<Z0>`; write: op `01`, turnaround `<10>` | Table 6-4 | STA and PHY |
| Preamble: 32 ones with 32 MDC cycles before a transaction, driven or from the pull-up while MDC runs; the PHY waits for it before responding | 6.4.3.2 | STA drives 32 ones; PHY needs 32 ones in a row before every frame (no preamble suppression) |
| Invalid start, opcode or turnaround: 32 ones needed again | 6.4.3.2 | PHY: `<00>` start, op `00`/`11`, write turnaround other than `10` |
| First turnaround bit of a read: no device drives MDIO; the PHY drives 0 in the second, then the data | 6.4.3.2, Figure 6-2 | STA releases MDIO at the falling edge that starts the first turnaround bit; PHY drives after the next rising edge |
| MDIO pull-up (1.5 kOhm); idle and turnaround read 1 | 6.4.3.2 | STA: second turnaround bit 1 = no PHY (status 1) |
| MDIO setup and hold at the PHY input: 10 ns each | T2.3.2, T2.3.3 | STA: measured below |
| PHY output after the rising edge of MDC: 0 to 30 ns | T2.3.1 | PHY: 100 to 120 ns measured (not met, see Limits) |
| MDC 2.5 MHz typical, 25 MHz maximum, no minimum | T2.3.4, 6.4.3.2 | STA: HALF setting; PHY: measured below |
| Preamble suppression (status register bit 1.6) | 6.4.3.3 | not supported |

## Pins

| Pin | Use |
|---|---|
| `uio[2]` (P2) | MDC: driven by the STA (low between frames), read by the PHY |
| `uio[3]` (P3) | MDIO, three-state: driven by the STA or the PHY, released otherwise. Needs a pull-up. |

Both harts use the same two pins, so the chip is an STA and a PHY on one management bus. `pin_out` and `pin_oe` in `src/pe_core.v` are shared, but every pin instruction changes only the bit of the pin it names, and only one side drives MDIO at a time: the STA releases MDIO once, at the start of the first turnaround bit of a read, and does not touch it again until its next frame; the PHY drives only from the second turnaround bit through data bit 0 of a read for its own address. MDC is written by the STA alone. Other PHYs and STAs (the test models) share the same wires outside the chip.

## Timing

One tick is 40 ns.

STA: MDC comes from a `twait` grid of HALF ticks (data memory `0x01`). For bits the STA sends, MDC is low and high HALF ticks each and MDIO changes one tick after the falling edge. For bits it reads, the sample takes the tick before the rise, so MDC is low HALF + 1 and high HALF - 1 ticks, and MDIO is sampled at the end of the low phase. HALF = 5 gives 2.5 MHz.

PHY: each bit is read one tick after the rising edge is seen (`waitp MDC, 1` then `shin`). On a read the PHY changes MDIO one tick after it sees a rising edge.

Measured in simulation (`test_mdio_sta_speed`, `test_mdio_phy_speed`; the MDC times are the shortest seen on the bus over each run):

STA against the PHY model, whose MDIO output follows each rising edge of MDC by the given delay (the DP83848C's own maximum is 30 ns, T2.3.1):

| HALF | MDC | MDC high / low / period (shortest) | PHY delay 10 ns | 30 ns | 150 ns | 250 ns | Late flag |
|---|---|---|---|---|---|---|---|
| 8 | 1.56 MHz | 280 / 320 / 640 ns | pass | pass | pass | pass | 0 |
| 6 | 2.08 MHz | 200 / 240 / 480 ns | pass | pass | pass | pass | 0 |
| 5 | 2.50 MHz | 160 / 200 / 400 ns | pass | pass | pass | pass | 0 |
| 4 | 3.13 MHz | 120 / 160 / 320 ns | pass | pass | pass | FAIL | 1 |
| 3 | 4.17 MHz | 80 / 120 / 240 ns | pass | pass | pass | FAIL | 1 |

HALF 5 (2.5 MHz, the DP83848C's typical MDC) is the fastest setting that keeps the `twait` grid (late flag 0): at HALF 4 and 3 the few instructions at a field boundary (loop count, `call`/`ret`) take a whole half period, the `twait` comes late and that MDC phase is stretched, which a PHY does not mind; the frames still pass. At 250 ns of PHY delay the STA samples before the PHY's bit has arrived once the period is 320 ns or less. MDIO driven by the STA at HALF 5: setup at least 160 ns and hold at least 240 ns around every rising edge (`test_mdio_sta`; DP83848C T2.3.2/T2.3.3 ask 10 ns each).

PHY against the STA model (MDIO changed at the falling edge unless stated):

| MDC | High / low | Result |
|---|---|---|
| 2.50 MHz | 200 / 200, 160 / 240, 240 / 160 ns | pass |
| 2.78 MHz | 180 / 180 ns | pass |
| 3.13 MHz | 160 / 160 ns | pass |
| 3.57 MHz | 140 / 140 ns | pass |
| 4.17 MHz | 120 / 120 ns | FAIL |
| 5.00 MHz | 100 / 100 ns | FAIL |
| 2.50 MHz, MDIO changed 80, 100, 120 ns after the rising edge | 200 / 200 ns | pass |
| 2.50 MHz, MDIO changed 40, 50, 60, 70 ns after the rising edge | 200 / 200 ns | FAIL |

Fastest MDC for the PHY: **3.57 MHz** (tested steps). The PHY reads MDIO one tick after it sees the rising edge, behind the two synchronizer flip-flops, so it needs MDIO held **80 ns** after the rising edge; an STA that changes MDIO at the falling edge, as the STA model and the chip's own STA do, holds it for half a period. The DP83848C asks only 10 ns of hold (T2.3.3); an STA that changes MDIO 40 to 70 ns after the rise failed here, and shorter holds were not tried. The PHY's MDIO output changes **100 to 120 ns** after the rising edge (all read frames of `test_mdio_phy`; 100 ns in the loopback), against 0 to 30 ns for the DP83848C (T2.3.1).

## Host interface and settings

### Settings (data memory, `DATA_W` before the run)

| Address | Name | Use |
|---|---|---|
| `0x00` | PHYAD | Address of the PHY on hart 1, 0 to 31 |
| `0x01` | HALF | MDC half period of the STA on hart 0, in ticks (5: 2.5 MHz; 4 and below set the late flag, see Timing) |
| `0xA0` + r | | PHY register r, bits 15..8 |
| `0xC0` + r | | PHY register r, bits 7..0 |

The registers are plain storage: the host presets them with `DATA_W` and reads them with `DATA_R` at any time; a write frame changes them. There are no read-only bits and no side effects. Data memory `0x02` to `0x1F`, `0xE0` to `0xFF` is not used.

### STA (hart 0)

| Direction | Bytes |
|---|---|
| Host to chip | `1 phy reg`: read; `2 phy reg hi lo`: write. Any other first byte is dropped. |
| Chip to host | read: `status hi lo`; write: `status` |

Status 0: done. Status 1: no PHY answered: the second turnaround bit of the read was 1 (the pull-up), and the data is what the line showed, `FFFFh`. A write cannot be checked on the bus (nothing comes back), so its status is always 0. The STA takes the whole command from the FIFO before the preamble, so the MDC timing does not depend on the host.

### PHY (hart 1)

The PHY reads PHYAD once at the start. It answers reads and takes writes for that address only. Address 0 has no special meaning.

## Words

Counted by the assembler (`tools/peasm.py`) from the label addresses.

| Part | Words |
|---|---|
| STA: command from the FIFO, frame bytes | 30 |
| STA: read (address bits, turnaround, data, answer) | 37 |
| STA: write (address bits, turnaround, data, answer) | 32 |
| STA: preamble and first byte `head` | 18 |
| PHY: preamble, start, op, PHYAD compare, REGAD | 47 |
| PHY: read answer | 20 |
| PHY: write | 22 |
| PHY: frames for other addresses | 4 |
| Total | 210 |

The register address costs no instruction: the five REGAD bits are shifted into a register that starts at 5, so after five shifts it holds `0xA0 + REGAD`, the address of the high byte.

## Tests

`test/test_mdio.py` (cocotb). The models are written from the DP83848C description of the Clause 22 interface (see Source), not from the firmware: a bus recorder that decodes frames the way a PHY without preamble suppression reads them (32 or more ones, then start, op, addresses, turnaround, data, each bit the level just before a rising edge of MDC) and records who drives MDIO at every bit, the chip (`uio_oe`) or a model; a PHY model with a register file and a settable output delay; an STA model with settable MDC high and low times, preamble length, turnaround, idle cycles and the point where it changes MDIO. A conflict (the chip and a model driving MDIO at once) fails every test. With `drive=False` the PHY model only predicts which frames a correct PHY takes; `test_mdio_phy` compares the chip with that prediction. Only the FIFO bytes and the data memory addresses come from this document. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_mdio

One run of the whole module on 2026-11-11: TESTS=5 PASS=5 FAIL=0, 81.4 ms of simulated time, 883 s of wall time on a loaded machine (`COCOTB_TEST_FILTER` runs one test).

| Test | What | Result (2026-11-11) |
|---|---|---|
| `test_mdio_sta` | Hart 0 alone, HALF 5, PHY models at addresses 5 and 17 (output 10 ns after the rise). Reads of registers 0, 1, 2, 3, 10h, 1Fh of each; writes of four registers of each, each read back; reads and writes to addresses 6, 0 and 31 where no PHY is. Every frame decoded from the bus and compared with the commands. | PASS (64 s): 34 frames, all as commanded, preamble 32, write turnaround `10` driven by the STA, read turnaround bit 1 driven by nobody; absent addresses gave status 1 and FFFFh and changed no model; MDC high at least 160 ns, low 200 ns, period 400 ns; MDIO setup at least 160 ns, hold 240 ns; late flags 0, no conflict |
| `test_mdio_sta_speed` | HALF 8, 6, 5, 4, 3 against a PHY model with output delays 10, 30, 150 and 250 ns: three reads, three writes and a read of an absent address each | PASS (443 s): see the STA table in Timing |
| `test_mdio_phy` | Hart 1 alone, PHYAD 0Bh, STA model at 2.5 MHz. A first frame with 31 ones; reads of 7 registers; writes of 5 registers, each read back; reads and writes for addresses 0Ah, 1Bh, 00h, 0Fh; 31 ones after a frame that ended in a 0, read and write; 31 ones after one idle MDC cycle (32 ones on the line); a write with turnaround `11`; op `00` and `11`. The PHY model in prediction mode decides which frames a correct PHY takes. | PASS (49 s): 23 frames taken, each read answered with the register (turnaround 2 = 0) and each write stored; every 31-one frame, other address, bad turnaround and bad op ignored (no MDIO drive, registers unchanged, turnaround 2 read 1 and data FFFFh); 31 ones plus the idle cycle taken; MDIO never driven in a first turnaround bit; output 100 to 120 ns after the rise; no conflict |
| `test_mdio_phy_speed` | MDC 2.5 MHz with high/low 200/200, 160/240, 240/160 ns; symmetric 2.78 to 5 MHz; 2.5 MHz with MDIO changed 40 to 120 ns after the rise. Three reads, three writes, one read of another address each | PASS (284 s): see the PHY table in Timing |
| `test_mdio_loopback` | Both harts on P2/P3, PHYAD 3, HALF 5, a PHY model at address 28 (output 20 ns after the rise) on the same wires. Reads of registers 0, 1, 2, 13h, 1Fh of both PHYs, three writes to each with read back, a read of address 4 | PASS (43 s): 20 frames on the bus, all right; the chip PHY drove MDIO only in its own read frames, never in a first turnaround bit, 100 ns after the rise; status 1 and FFFFh for address 4; the chip PHY's registers equal the expected file at the end; late flags 0, no conflict |

## Controls

Each change is a text substitution of `mdio.pe` made by the test itself when `MDIO_MUTANT` names it (the `MUTANTS` table in `test_mdio.py`); `firmware/` is not touched. Run 2026-11-11, all five fail:

| Control | Change | Test | Caught by |
|---|---|---|---|
| `m1_phy_any_address` | PHY: the PHYAD compare does not branch away | `test_mdio_phy` | reads for addresses 0Ah, 1Bh, 00h, 0Fh answered (turnaround 2 = 0, register data instead of FFFFh) and their writes stored |
| `m2_phy_preamble_31` | PHY: 31 ones are enough | `test_mdio_phy` | the first 31-one read, the 31-one read after a frame ending in 0, and the 31-one write were all taken |
| `m3_phy_drives_ta1` | PHY: drives the 0 one bit early, in the first turnaround bit | `test_mdio_phy` | the bus record: chip drove MDIO in the first turnaround bit of every read it answered (the data itself still arrived right) |
| `m4_sta_no_answer_check` | STA: the second turnaround bit is not sampled | `test_mdio_sta` | reads of absent addresses 6, 0, 31 report status 0 with FFFFh |
| `m5_sta_preamble_31` | STA: 31 ones of preamble | `test_mdio_sta` | the PHY models take no frame: every read gives status 1 and FFFFh |

## Limits

- PHY input hold: MDIO must stay 80 ns after the rising edge of MDC (DP83848C asks 10 ns). STAs that change MDIO at the falling edge give half a period.
- PHY output delay 100 to 120 ns after the rising edge (DP83848C 0 to 30 ns); the STA then has the rest of the period to sample.
- After data bit 0 of a write the PHY spends 8 ticks storing the register before it counts preamble ones again (counted from the code, not measured). With an MDC period of 8 ticks or less (3.1 MHz and above) a frame that follows at once could lose one preamble one; the tests leave MDC idle after a write. The DP83848C text (6.4.3.3) says one idle bit between transactions is required.
- No preamble suppression: every frame needs 32 ones (DP83848C supports suppression, 6.4.3.3; it is optional).
- Address 0 is an ordinary address: no broadcast and no isolate meaning (on the DP83848C, strapping address 0 selects MII isolate mode, 6.4.5.1).
- Ones before a 31-one preamble: the PHY starts counting ones after the end of the previous frame (its own or one for another address), so data bits of an earlier frame never count as preamble. Whether a real PHY counts data bits of a frame for another address is not stated in the DP83848C text; the tests only use 31-one preambles that follow a 0 or the start.
- The registers have no bit behaviour (reset bit 0.15, read-only status bits, latched link status); they are memory for the host.
- The STA reports a missing PHY on reads only; a write has nothing to check on the bus.
- HALF must be 3 or more; HALF 3 and 4 work but set the late flag (stretched MDC phases at field boundaries).
- Not tested: a real PHY, a board, gate-level simulation.
