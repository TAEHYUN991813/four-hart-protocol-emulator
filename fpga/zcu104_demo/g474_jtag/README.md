# The chip reads the two JTAG TAPs of the STM32G474 (prepared 2026-11-23, not run on the board)

## What runs

The chip runs `firmware/jtag.pe`, unchanged, assembled by `asm_jtag.py` with four defines that override its `.equ` pins (`tools/peasm.py` `assemble(text, defines)`):

| Define | `jtag.pe` default | Here | J55 | G474 (NUCLEO-G474RE) |
|---|---|---|---|---|
| `TCK` | 0 | 0 (P0) | J55-5 | PA14 JTCK (CN7-15) |
| `TMS` | 1 | 2 (P2) | J55-8 | PA13 JTMS (CN7-13) |
| `TDI` | 2 | 3 (P3) | J55-2 | PA15 JTDI (CN7-17 [assumed position]) |
| `TDO` (input) | 3 | 1 (P1) | J55-7 | PB3 JTDO (D3) |

`HALF` is not a define: it is written to the data memory before each run. `images_jtag.json` holds 81 words (7 differ from the default pins). The ZCU104 runs with PADS bit 17 (`spi_out`).

The G474 needs no firmware. Its JTAG pins are in their reset state (RM0440 47.4.2, Table 446, "Full SWJ (JTAG-DP + SW-DP) - Reset State"), and the JTAG-DP is the default port (47.3.1).

### Wiring check against the pin directions

| Line | Direction it needs | Chip side | FPGA pad (`rtl/zcu104_demo_top.v`, `xdc/zcu104_demo.xdc`) |
|---|---|---|---|
| TCK | chip to G474 | `jtag.pe` drives it (`high`/`low TCK`) | J55-5 is P0, two-way, driven while the chip enables it, no FPGA pull-up |
| TMS | chip to G474 | driven | J55-8 is P2, an output with PADS bit 17, FPGA pull-up |
| TDI | chip to G474 | driven | J55-2 is P3, an output with PADS bit 17, FPGA pull-up |
| TDO | G474 to chip | only input of `jtag.pe` (`shin.lsb r4, TDO`) | J55-7 is P1, two-way: P1 reads the pad (`p01_ext`) |

The only input sits on the only free two-way pad left (P1); the two bit-17 pads, which can only drive, carry TMS and TDI. With bit 17, P2 and P3 read the model inside the FPGA, not the pads, which `jtag.pe` never reads. The wiring of bundle B in `BOARD_BREADTH_PLAN_20261123.md` 1-4 fits.

While the chip is stopped or loading, TCK is released. The G474's TCK pull-down holds it low (47.4.3), and the FPGA pull-ups hold TMS and TDI high. So no TCK edge reaches the TAPs during a load.

## Sources (RM0440 Rev 9, `docs/st_docs_1119/rm0440.txt` of the integration tree)

| Fact | Section (line of the text) | Status |
|---|---|---|
| Two TAPs in series: boundary scan (IR 5 bits) and Cortex-M4 with FPU (IR 4 bits). An IR scan is 9 bits. A TAP in BYPASS adds 1 bit to a data scan | 47.5 (142444 to 142452) | confirmed |
| Chain order: JTDI to the boundary scan TAP, its TDO to the Cortex-M4 TAP, its TDO to JTDO | Figure 688 (142459 to 142490, figure text left to right) | confirmed from the figure layout of the text |
| Boundary scan IDCODE `0x16469041` (category 3) | 47.6.2 (142543 to 142547) | confirmed. This G474 is category 3: DEV_ID 0x469 read at 0xE0042000 in the SWD run (`docs/overview.md`) |
| Cortex-M4 TAP IDCODE `0x4BA00477` | 47.6.3 (142550 to 142563) | confirmed |
| Once SW-DP is selected, the boundary scan TAP is disabled (JTMS forced high) | 47.5 note (142453 to 142454) | confirmed |
| TCK pull-down, TMS, TDI, NJTRST pull-up, JTDO floating | 47.4.3 (142389 to 142405), 9.3.1 (21303 to 21309) | confirmed |
| NJTRST (PB4) also carries the UCPD dead-battery 5.1 kΩ pull-down, controlled by the voltage on PA10. It must be removed to use JTAG | 47.4.3 (142411 to 142415) | confirmed |
| Test-Logic-Reset selects IDCODE in both TAPs | not in RM0440 | **[assumed]** from IEEE 1149.1 (the sources of `test/test_jtag_tap.py`) and the Arm JTAG-DP |
| IR capture values beyond the two LSBs `01`: boundary scan `00001`, Cortex-M4 `0001` | not in RM0440 | **[assumed]**; not judged |

So, with the TAP next to JTDO shifting out first, a 64-bit DR scan after reset gives `0x4BA00477` in bits 0 to 31 and `0x16469041` in bits 32 to 63.

## Host sequence (`jtag_seq.py`)

Each of the two runs loads `jtag.pe` with one `HALF` and makes three scans:

| Step | TMS before | Shift (`0x02`) | Expected TDO |
|---|---|---|---|
| `idcode` | 1 eight times (Test-Logic-Reset), then Run-Test/Idle and Shift-DR | 72 bits, TDI `0x5A` then 64 ones | bits 0 to 63 are the two IDCODEs, bits 64 to 71 return `0x5A`, so the DR path is 64 bits |
| `ir` | reset again, then Shift-IR | 9 ones: BYPASS in both TAPs | the two IR capture values |
| `bypass` | Update-IR, Run-Test/Idle, Shift-DR | 32 bits, TDI `0xC35AFFFF` | TDI shifted by 2, bits 0 and 1 = 0 |

The runs use `HALF` 10 and 100. One tick is 2 clocks of the 50 MHz chip clock, so TCK is 1.25 MHz and 125 kHz. After the scans the host reads `ERR` (data memory 2), which must be 0.

## Prediction

`run_sim.sh <out>` runs `test_jtag_board.py` under `nice -n 19`. It uses `test/Makefile` and `tb.v`, with `SIM_BUILD` in `<out>`. The chip RTL runs the same `jtag_seq.py` through pehost on host_cocotb. The G474 is two TAP models in the order of Figure 688, driving TDO onto P1 on the falling edge of TCK in Shift-xR only. P0 has a pull-down, as on the G474. The simulation fails if the IDCODEs, the tail or the BYPASS length differ from the RM0440 values. It writes `jtag_prediction_20261123.json`.

Simulation of 2026-11-23: PASS in 54 s. Both runs give the same TDO:

| HALF | TDO bits 0 to 31 | bits 32 to 63 | bits 64 to 71 | IR TDO (9 bits) | BYPASS TDO | DR length in BYPASS | TCK rising edges |
|---|---|---|---|---|---|---|---|
| 10 | `0x4BA00477` | `0x16469041` | `0x5A` | `0x011` | `0x0D6BFFFC` | 2 | 147 |
| 100 | `0x4BA00477` | `0x16469041` | `0x5A` | `0x011` | `0x0D6BFFFC` | 2 | 147 |

Control of the simulation: `JTAG_CONTROL=swap JTAG_WRITE=0 ./run_sim.sh <out>` reverses the chain in the model. It FAILS, with the IDCODEs in the other order (`0x16469041` first) and IR TDO `0x021`.

## Judgement

`judge_jtag.py <jtag.jsonl>` agrees only when every check below holds for both runs:

- **Against the prediction:**
  - the `idcode` and `bypass` TDO bytes are equal;
  - the `ir` TDO is equal under mask `0x033`, that is the two LSBs of each TAP;
  - `ERR` is 0.
- **Against RM0440 alone:**
  - bits 0 to 31 are `0x4BA00477` and bits 32 to 63 are `0x16469041`;
  - bits 64 to 71 are `0x5A`;
  - the BYPASS DR length is 2 and both captured bits are 0;
  - both IR captures end in `01`.
- **Record:** the first line has a drand round.

Controls on records made from the prediction (2026-11-23):

| Record | Verdict | Exit |
|---|---|---|
| the prediction unchanged | AGREES | 0 |
| one bit of the boundary scan IDCODE (bit 40) flipped | DIFFERS | 1 |
| one bit of the Cortex-M4 IDCODE (bit 7) flipped, second run | DIFFERS | 1 |
| BYPASS TDO shifted by 3 instead of 2 | DIFFERS (length 3) | 1 |
| an IR capture LSB flipped | DIFFERS | 1 |
| IR bit 2 flipped (outside mask `0x033`, not judged) | AGREES | 0 |
| the two IDCODEs swapped | DIFFERS | 1 |
| no drand round | DIFFERS | 1 |
| one run missing | DIFFERS | 1 |
| `ERR` 5 | DIFFERS | 1 |
| no argument, or three | usage | 2 |

## Board run (the director)

1. Rewire to bundle B (table above), with GND shared. If the J55 lines also stay on PA4 to PA7 (the ABZ and SPI wiring), the G474 firmware must not drive those pins: the SPI master firmwares of `../g474_spi_master/` make PA4 an output and PA5 and PA7 SPI outputs, which would fight TMS, TDI and TCK. Either unplug those jumpers or keep a firmware that leaves PA4 to PA7 as inputs (the ABZ firmware sets PA5 to PA7 as timer inputs) **[assumed safe; not tried]**.
2. Power-cycle the NUCLEO, or check that no debugger has switched it to SW-DP (see the notes).
3. Load bit `0eeefc8d`.
4. Copy `jtag_board.py`, `jtag_seq.py` and `images_jtag.json` to `~/pe_spis` on the ZCU104.
5. On the PC run `python3 drive_jtag.py <out>`.
6. Run `python3 judge_jtag.py <out>/jtag.jsonl`.

To rebuild the image, run `python3 asm_jtag.py`. To rebuild the prediction, run `./run_sim.sh <out>`.

## Notes

- **G474 firmware:** whatever firmware the G474 holds must not change PA13, PA14, PA15 or PB3 (or PB4). Once software takes these pins as GPIOs, or the debug port is switched, the TAPs no longer answer (47.4.4). The firmwares of `fpga/zcu104_demo/g474_*` change `GPIOA_MODER` only for PA2 to PA7 and do not touch GPIOB or `PWR_CR3`. Their effect on the debug pins was not tried on the board.
- **ST-LINK:** the NUCLEO's ST-LINK is wired to PA13 and PA14, the same nets as TMS and TCK (`BOARD_BREADTH_PLAN_20261123.md` 1-4). The SWD run worked with the chip driving these two pins with the ST-LINK attached (`docs/overview.md`). Nothing may open a debug session (STM32CubeProgrammer, OpenOCD) during the run. That ST-LINK's idle pins do not load a 1.25 MHz TCK was not checked **[assumed]**.
- **SW-DP:** if a debugger last left the G474 in SW-DP, the boundary scan TAP is disabled (47.5 note). Then the 64-bit scan cannot give both IDCODEs. A power cycle brings back the JTAG-DP default (47.3.1).
- **NJTRST (PB4, D5):** it is not wired to the chip. RM0440 gives it an internal pull-up after reset (47.4.3, 9.3.1). But on this device it also carries the UCPD dead-battery 5.1 kΩ pull-down, which follows the voltage on PA10 (D2). Only software can turn that pull-down off (`PWR_CR3.UCPD1_DBDIS`, 47.4.3), and the G474 runs no such firmware here. `PB4_PUPEN` in the option bytes exists only on category 4 devices. Before the run, measure PB4. If it is not near 3.3 V, tie D5 to 3V3 through one of the 1.5 kΩ resistors. A low NJTRST holds both TAPs in reset, and every scan then returns what the floating JTDO gives. Whether the pull-down is active on this NUCLEO is **[assumed unknown]**.
- The CN7-17 position of PA15 is taken from the plan **[assumed]**. D3 = PB3 and D5 = PB4 are in `docs/bringup.md`.

## Not done

- Nothing was run on the ZCU104 or the G474, and nothing was flashed.
- No IR instruction other than BYPASS was used. The JTAG-DP and boundary scan registers were not read.
- The TCK limit of the G474 was not checked. Both speeds are within what `jtag.pe` supports (`docs/jtag.md`).
