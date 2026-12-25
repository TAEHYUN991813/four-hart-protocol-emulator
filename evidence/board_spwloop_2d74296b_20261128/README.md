# Board 1, 2026-11-28: 4a, SpaceWire on the Protocol Block in a loop with a third-party codec inside the FPGA

Bit `2d74296b`: map `map1c_f446_b1pb_s1m9u_spwloop`, chip tree `66bc7ba3` (int9_line; `src/` is the same in `a615e800`, which adds
the firmware, its tests and documents). Firmware `firmware/spw_pb.pe` with fix A (the `.pe` of `a615e800`, sha256 `b72295f0…`; the loaded
`.mem` sha256 `ab63bd70…`, 644 words, hart 1 at 512), loaded over the host SPI at run time.

## The loop

- Pin preset 7 of the wrapper (`wrapper_src/rtl/zcu104_demo_top.v`): the chip's P4/P5 (D/S out of `spw_pb.pe`) go to the
  peer's D/S in, the peer's D/S out go to the chip's P6/P7. No pad of the board is driven in preset 7, and no wire was changed.
- The peer is test equipment outside the chip boundary: the stream path of SpaceWire Light (Joris van Rantwijk, LGPL-2.1-or-later,
  `wrapper_src/vendor/spacewire_light`, unmodified, with its README and licence texts), at 60 MHz from the board clock (a multiple of
  10 MHz as the codec needs, asynchronous to the chip's 50 MHz), 10 Mbit/s. `wrapper_src/rtl/spw_peer_bridge.v` connects it to
  the PS (XPM asynchronous FIFOs and synchronisers) and injects the errors of E1 and E1b on the peer's lines.
- **Limits:** the loop is inside one FPGA, the peer is a third-party codec and not a separate device, and there are no LVDS
  drivers, cables or line delays.

## Judgement (run `spwloop_2d74296b_20261128_0157`)

The judgements and predictions were fixed before the run: `judgement/PREDICTION_PATH1_fixA.md` (2026-11-27 18:10:08, xsim of
the same loop, `judgement/tb_spwloop.sv`) and `judgement/PREDICTION_E1B_960b421b.md` (17:54:08, E1b). The board's differences
from the simulation were written before any board run (`judgement/BOARD_DIFFERENCES_spwloop.md`).

| Check | Prediction | Board | |
|---|---|---|---|
| L1 link | both in Run | Run in all four tests | same |
| C1 packets, both ways | MATCH | MATCH 208 of 208 characters, 8 of 8 EOP, chip NERR 0, peer errors 0 | same |
| F1 credit (the peer stops reading) | held, then MATCH | held with no credit error, then MATCH 201 of 201 | same |
| E1 (100 ns inversion of D, not bit-aligned) | DIFF, LERR 0x02 | DIFF, LERR 0x10 (escape error); the link came back to Run and C1 matched | same verdict; the LERR depends on the phase of the inversion (noted before the run) |
| E1b (one data bit flipped, bit-aligned) | PARITY_SEEN_RELINKED, LERR 0x20 | PARITY_SEEN_RELINKED, LERR 0x20; C1 matched after | same |

- **Open:** the peer's own error count was the opposite of the simulation in both injections (E1: board disconnect, simulation
  parity; E1b: board parity, simulation disconnect). The cause is not known.
- Fix A of `spw_pb.pe` is an improvement outside the reset judgement: the pre-fix firmware also passes that judgement in the
  simulation (`a615e800`); fix A shortens the time from the stop to the first reset fall from 660 to 460 ns.
- Board state: PL 65.5 to 66.0 C, no stop of the board, pin gate before and after unchanged except the masked pins, exit
  handler `RESTORE_NO_MMIO` and the idle bit.

## Figures (runs `spwloop_ila_2d74296b_20261128_0201` and `spwloop_ila1_2d74296b_20261128_0211`, for figures only)

`figures/`: link start, C1 data and E1b injection with the relink, the saved ILA data reopened in Vivado 2023.1 without the
board (`figures/README.md`, in Korean, lists the probe bits). Their result lines are recorded as they came and agree with the
judgement run. The first link-start capture did not trigger ('started' is shorter than one ILA sample at 50 MHz) and was taken
again on 'running' (run `0211`).

CSVs are compressed with xz; `.ila` files are the native ILA archives.
