# Third-party material

The repository is under the Apache License 2.0 (`LICENSE`), except the files below, which keep the license of their authors.

| Files | Origin | License | Notes |
|---|---|---|---|
| `.github/workflows/gds.yaml`, `test.yaml`, `docs.yaml` (template parts), `test/tb.v`, parts of `info.yaml` and `test/Makefile` | Tiny Tapeout IHP Verilog template, <https://github.com/TinyTapeout/ttihp-verilog-template> | Apache-2.0 | changed for this design |
| `macro/` (SRAM macro views: GDS, LEF, LIB, CDL, Verilog models) | IHP Open PDK, SG13G2 SRAM macros (`RM_IHPSG13_1P_*`), <https://github.com/IHP-GmbH/IHP-Open-PDK>, "Copyright 2024 IHP PDK Authors" | Apache-2.0 | unchanged (the competition rules do not allow changing the LEF) |
| `docs/demo/index.html`, `docs/demo/program.html`, `docs/demo/draw.html`, `docs/demo/protocols.html`, `docs/demo/gates.html`, `docs/demo/by_ear.html` (the part that models the SRAM macros) | the Verilog models of the SRAM macros above, translated into JavaScript by `tools/rtl2js.py` | Apache-2.0 | a translation, made for the demo in a browser; all five files name the origin at the top of that script |
| `src/pdn_cfg.tcl` | Loom, <https://github.com/thomasgilbert481/tt_um_loom> `src/pdn_cfg.tcl` | Apache-2.0 | credited in its header; the code below the header is unchanged. Loom made it from the default power grid script of LibreLane (Efabless Corporation and the LibreLane contributors, Apache-2.0) |
| `src/pe_dly.sdc`, `src/pe_dly_pnr.sdc` (the first part of each) | the default constraint file of LibreLane 3.1.0.dev3, `librelane/scripts/base.sdc`, Efabless Corporation and the LibreLane authors | Apache-2.0 | credited in the headers; every line of it is kept, one line of ours is added inside it (a hold uncertainty of 0.10 ns), and our constraints for the delay lines, and in `pe_dly_pnr.sdc` for the SRAM clock pins, follow it |
| `src/RM_IHPSG13_1P_512x16_c2_bm_bist.v`, `src/RM_IHPSG13_1P_1024x16_c2_bm_bist.v` | the port lists of the SRAM macros above | Apache-2.0 | ports only, without the model, for synthesis and lint |
| `evidence/board_spwloop_2d74296b_20261128/wrapper_src/vendor/spacewire_light/` | SpaceWire Light by Joris van Rantwijk, <https://opencores.org/projects/spacewire_light> | GNU LGPL 2.1 or later (`LGPL-2.1.txt`, `README.txt` in that folder) | unchanged; used only by the FPGA board test that checks the chip against a third-party SpaceWire link |
| `cosim/axi_quad_spi/spi-xilinx-rx-drain.patch` | a change to `drivers/spi/spi-xilinx.c` of the Linux kernel (linux-xlnx `xlnx_rebase_v5.15_LTS`) | GPL-2.0 (the license of the file it changes) | the patch is a derived work of the kernel file and is under GPL-2.0, not Apache-2.0 |
| `docs/sources/tcp_echo/` (RFC 791, 826, 862, 1071, 6298, 9293) | the RFC Editor, <https://www.rfc-editor.org> | the terms of the IETF Trust (BCP 78), not Apache-2.0: the texts may be passed on unmodified | unchanged; the specifications of `tcp_echo`, one of the protocols drawn by lot ([flexibility.md](docs/flexibility.md)), kept as they were read; no part of the design or of its documents |
| `evidence/board_*/tools/bm/shim/xstatus.h` (six copies) | AMD embeddedsw, standalone BSP v8_1, as installed with Vitis 2023.1 | MIT | unchanged; `VENDOR_COPIES.txt` beside each copy gives its SHA-256 |
| `ps_can_bm` and `ps_iic_bm` (four files) and `libps_spi_bm.so` (three files) under `evidence/board_ps_*` and `evidence/board_i2c_window_27f8cb46_20261225` | built from the C files with the build script, both in the same evidence folder | our files Apache-2.0; compiled in are AMD's CAN, I2C and SPI drivers of embeddedsw (MIT), and in the four programs the static C library, glibc 2.36 (GNU LGPL 2.1 or later) | the programs that ran on the processor of the FPGA board against the chip; no part of the design |

Not in the repository:

- `cosim/axi_quad_spi/kd240_host_bd_axi_quad_spi_0_0.vhd` (the Vivado-generated simulation wrapper of AXI Quad SPI) and `cosim/axi_quad_spi/glbl.v` are AMD proprietary files. `cosim/axi_quad_spi/regen_amd.sh` makes them again with Vivado 2023.1 and checks them against `cosim/axi_quad_spi/amd_files.md5`.
- The Python test packages (`test/requirements*.txt`, among them `cocotbext-uart`, `cocotbext-i2c`, `cocotbext-spi` under MIT, listed in `docs/thirdparty.md`) are installed by pip and not copied here.
