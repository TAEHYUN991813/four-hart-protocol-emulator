# The chip as SPI device: shift unit in external clock mode against an STM32G474 master

Prepared and simulated on 2026-11-22, then run on the board the same night with bit `0eeefc8d` built from `e28ae09` ([evidence](../../../evidence/board_su_spi_device_0eeefc8d_20261122)).
The chip's shift unit (int8_su, `src/` `333edc3a`) is an SPI device (mode 3) for SPI1 of a
NUCLEO-G474RE as master ([g474_spi_master](../g474_spi_master/README.md)).
The wiring is that of the SPI master runs ([g474_spi_slave](../g474_spi_slave/README.md#wiring)) with the directions of SCK and CS reversed.

## Wiring and the FPGA wrapper

| G474 | J55 | FPGA pad | Chip |
|---|---|---|---|
| PA7 MOSI (out) | 5 | 2 | P0, MOSI in |
| PA6 MISO (in) | 7 | 3 | P1, MISO out |
| PA5 SCK (out) | 8 | 7 | P2, SCK in |
| PA4 CS (GPIO out) | 2 | 4 | P3, CS in (active low) |

Without a change, the wrapper reads chip P2 to P7 from its pad model, not from J55, so pads 7 and 4 never reached the chip.
PADS bit 18 (`spi_slave` in `rtl/zcu104_demo_top.v`, `Pins.spi_slave(True)` in `host/pe_demo.py`) now gives P2 the input of pad 7 and P3 the input of pad 4, and the FPGA does not drive those two pads.
It is off with CAN routing, loop mode or USB detach, and it takes precedence over bit 17 (the SPI master demonstration).
`rtl/pe_demo_axi.v` keeps 19 bits of PADS; `scripts/build.tcl` makes the block design ports from the module's pins, so it needs no change.

## Chip firmware

`su_spi_slave.pe`: hart 0 sets the unit to external clock mode, one lane, 8 bits, MISO out on P1, MOSI in on P0, clock in on P2, select on P3.
It pushes two MISO bytes before the master's CS, then for each byte pushes the next one and pops the MOSI byte, and halts after the 32nd.
Data memory: `0x00` CLKC (`0xF0`: mode 3 with `early`), `0x03` n = 32, the MISO bytes at `0xA0` (`SU SPI device: PE chip to G474..`), the MOSI bytes stored from `0xC0`.
`asm_su_spi_slave.py` makes `images_su_spi_slave.json` with `early` (`su_spi_slave_early`) and, as a control, without (`su_spi_slave_std`).

## Simulation (`run_sim.sh <out dir>`)

1. `test_su_spi_slave.py`, the chip bench of `test/` (`test/tb.v`, run with `test/Makefile`, build and results in the out dir): a master modelled on the G474 in mode 3, MOSI changed at the falling edge, MISO read 5 ns before the rising edge, CS low 1 us before the first edge, bytes back to back, SCK not locked to the chip clock.
2. `tb_pads_spi_slave.v` with `xilinx_stubs.v` (Icarus): the wrapper with PADS bit 18, bit 17 as a control, and bit 18 with CAN routing.

Results of 2026-11-22 (`src/` `333edc3a`, before the pin input retiming of `21645a1d`):

| Case | Result |
|---|---|
| 9 MHz (144 MHz / 16), `early` | MISO 32 of 32 bytes right at the master, MOSI 32 of 32 right in the chip, hart halted; MISO changes 62.0 to 80.0 ns after the master's rising edge, in a period of 111.1 ns |
| 9 MHz without `early` (control) | MISO wrong (each bit one period late), MOSI right: the test fails |
| 18 MHz (144 MHz / 8), `early` | MOSI 32 of 32 right; MISO 0 of 32 bytes right, every bit one period late (the first bit read twice): the next bit comes 61 to 79 ns after the sample edge, more than the 55.6 ns period |
| wrapper, bit 18 | P2 = pad 7 and P3 = pad 4 for all four levels, pads 7 and 4 not driven while the chip drives every pin, P0 and P1 on pads 2 and 3 as before: 13 of 13 checks |
| wrapper of the commit before (control) | 3 of the 13 checks fail: P2 and P3 read the pad model |

18 MHz is therefore beyond the device mode in the chip: two synchronizer clocks, the output flip-flop and the pad register (about 3 to 4 clocks at 50 MHz) from the master's edge to the next bit.
The RTL is not changed for it; 9 MHz with `early` leaves 26 ns or more of the period after the 5 ns setup, which the board's pad and wire delays take from.

From `21645a1d` (2026-11-27) the chip retimes the Protocol Block pin inputs one more rising clock (`su_pin_s`, `su_pin_m`, `su_pin_fs` in `src/project.v`, for the slow-corner setup of the half-clock `pins_fs` path), so the device answers one clock later. The 9 MHz board run of 2026-11-22 above was on the RTL before that stage and with the J55 wiring of the table (no series resistor).

Results of 2026-11-30 (`b8d62230` and later):
- Simulation (top level `project.v`, this bench, 50 MHz, no board delay): at 9 MHz MISO changes 82.0 to 100.0 ns after the master's rising edge; bisect `d0fa31fc` 62.0 to 80.0 ns, `21645a1d` 82.0 to 100.0 ns. 100 ns is the largest value seen in this simulation, with the master started at five phases against the chip clock (0, 4, 8, 12, 16 ns: largest 100.0, 98.2, 98.7, 99.1, 99.5 ns; the first bit, shown at select, settles 84 to 100 ns after CS falls), not a bound over process corners.
- Board 1 (bit `19280631` of `b8d62230`, MISO through J87-8 and R33 220 ohm, `early`): 9 MHz MOSI 10 of 10, MISO 0 of 10 (each bit one period late: `53 55 20` read as `29 aa 90`), and MOSI 5 of 5, MISO 0 of 5 in a second run; 4.5 MHz (144 MHz / 32) MOSI 5 of 5, MISO 5 of 5, and 10 of 10 both ways in a second run; 2.25 MHz 5 of 5 both ways. The parts of the board path (pad, wire, R33) were not measured apart.
- Rule: the usable time between the edge at which the device changes MISO and the edge at which the master samples it must cover the chip delay, the delay out and back on the board, the master's setup and an uncertainty margin. With `early` and this master (mode 3, sample one period after the device's edge, 5 ns setup) that is a period of at least 105 ns plus the board delay; other SPI modes are not covered by this budget. 4.5 MHz is the rate checked on board 1 as wired now.
- `test_su_spi_slave_9mhz` asserts the 100 ns bound at the chip pins (added 2026-11-30, `SU_SPI_MISO_MAX_NS`; `SU_SPI_PHASE_PS` moves the master against the chip clock).

## Board run (2026-11-22, bit `0eeefc8d`)

Counts from [counts.txt](../../../evidence/board_su_spi_device_0eeefc8d_20261122/counts.txt): MOSI is what the chip stored, MISO what the G474 printed.

| G474 pins | Setting | Transfers | MOSI right | MISO right |
|---|---|---:|---:|---:|
| very high speed | 9 MHz, `early` | 60 | 59 | 57 |
| very high speed | 18 MHz, `early` | 20 | 0 | 0 |
| very high speed | 9 MHz without `early` (control) | 10 | 0 | 0 |
| medium speed (`main_med.c`) | 9 MHz, `early` | 260 | 260 | 260 |
| medium speed | 18 MHz, `early` | 20 | 0 | 0 |
| medium speed | 9 MHz without `early` (control) | 10 | 0 | 0 |

- The hart halted after the 32nd MOSI byte in every transfer.
- Very high speed, 9 MHz `early`: one transfer with MOSI and MISO both shifted by about two bits after the first byte, and two with MOSI right and one MISO byte left out (the rest moved forward, `ff` at the end).
- A Vivado ILA capture of one right transfer (very high speed, 9 MHz `early`, [decode](../../../evidence/board_su_spi_device_0eeefc8d_20261122/ila/decode.txt)): 256 SCK rises 5 or 6 samples apart, inside CS low; the pads read both 32-byte strings; one one-sample (20 ns) high pulse on CS at a falling SCK edge. The two captures of the NSS test, where the chip drives SCK, have no one-sample pulse on any line.
- As simulated, MISO is right only at 9 MHz with `early`. Unlike the simulation, MOSI is wrong as well at 18 MHz and without `early`.

### Why MOSI fails where MISO is late (simulation, `test_su_spi_slave_glitch.py`)

The firmware and the RTL give right MOSI bytes at 9 and 18 MHz, with and without `early`, on clean lines (`test_su_spi_slave.py`). What differs between the settings that fail and the one that works is when MISO changes: with `early` at 9 MHz, 62 to 80 ns after a rising SCK edge, after the falling edge at 55.6 ns, while SCK is low; without `early`, and with `early` at 18 MHz, 6 to 24 ns after a rising edge, while SCK is high.
A model of crosstalk from MISO onto SCK pulls SCK low for a moment at each MISO change while SCK is high ([sim/glitch.txt](../../../evidence/board_su_spi_device_0eeefc8d_20261122/sim/glitch.txt)):

- 9 MHz `early`: 2 dips in a transfer (5 at 25 ns), both directions right up to 16 ns; a 25 ns dip breaks it.
- 9 MHz without `early`: 135 dips; MOSI right up to 16 ns, wrong at 25 ns (a dip the synchronizer takes adds a bit).
- 18 MHz `early`: 135 dips at 4 ns; MOSI wrong from 8 ns on.

The model gives the board's pattern: MOSI right where MISO changes while SCK is low, MOSI wrong where it changes while SCK is high. That points to the breadboard (crosstalk, and edges fast enough to couple), not to the firmware or the RTL; the firmware is unchanged. The model is not a measurement of the board's coupling, and the dip widths there are not known.
A short CS pulse (the ILA's one-sample pulse) that the synchronizer takes restarts the bit counters and breaks both directions from that byte on; the transfer the ILA saw was right, so the chip did not take that one. No model here gives the board's other failure, MOSI right with one MISO byte left out; its cause is not found.

## Board run (procedure)

1. Build the bit with `scripts/build.tcl` on this tree.
2. Flash `../g474_spi_master/g474_spi_master.bin`; open the VCP at 115200 (banner line).
3. ZCU104: `sudo python3 su_spi_slave_run.py images_su_spi_slave.json early --repeat N`; at each `ARMED`, send `1` (9 MHz) or `2` (18 MHz) to the VCP.
4. Expected: the G474 prints `MASTER 9 MHz MISO:` and the bytes of `SU SPI device: PE chip to G474..`; the ZCU104 prints `halted MOSI ... OK` (`G474 SPI1 master to the PE chip.`).
