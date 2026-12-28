# KD240 chip bits (ETH-K)

The chip RTL on a KD240 for the runs with a PC over Ethernet: the chip `src/` of a chip tree, the AXI host
`pe_demo_axi.v` driven through `jtag_axi`, a 50 MHz clock from the PS `pl_clk0` (100 MHz) divided
by two, an ILA on the chip pins and a VIO on CFGMCLK. The chip pins are on J2, one to one
(`kd240_chip_jtag.xdc` of each variant has the eight `PACKAGE_PIN`s; the pin comments at the top
of `kd240_chip_jtag_top.v` are those of the KR260 version it came from).

| Variant | Use | Difference |
|---|---|---|
| `rxpb` | ETH-K TX | |
| `rxsel` | ETH-K RX and E065 | a VIO output selects the RX source, J2-7 or J2-8 |
| `rxsq` | [ping, UDP and TCP with a PC](../../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md) | the RX source is J2-8 through `rx_squelch.v`, which gives 0 while the line is quiet; a VIO output can bypass it |

`common/` holds what both variants use: `pe_demo_axi.v`, `kr260_gray_count.v` (clock-alive
counters), `kr260_chip_dbg_hub.xdc` (debug hub on CFGMCLK) and `oe_check.tcl`.

## Build

```
vivado -mode batch -source fpga/kd240_chip/<variant>/build_kd240_chip_jtag_<variant>.tcl -tclargs <chip tree> <out dir>
```

The script writes `kd240_chip_jtag_<variant>.bit`, `.ltx` and `.bit.bin` (for `fpgautil -b` on
the KD240, because the PS `pl_clk0` must reach the PL) and ends with `BUILD_OK` and `BITBIN_OK`.
It stops on negative setup or hold slack and on the output-enable check: only `pmod[1]` and
`pmod[2]` (TD+ and TD-) may have a T that is not tied to VCC.

## Bit of the submitted RTL

`src/` `8c316b21`, built 2026-12-28:

| Variant | Bit MD5 | WNS (ns) | WHS (ns) | Output enable |
|---|---|---|---|---|
| `rxsq` | 8d3493e8 | 4.860 | 0.010 | 8 ports, 6 tied to VCC, live 2 (`pmod[1]`, `pmod[2]`) |

## Bits of an earlier version

Chip `7d503b23` (RTL_REV 0x0C), built 2026-12-06:

| Variant | Bit MD5 | WNS (ns) | WHS (ns) | Output enable |
|---|---|---|---|---|
| `rxpb` | d217f0a6 | 4.965 | 0.010 | 8 ports, 6 tied to VCC, live 2 (`pmod[1]`, `pmod[2]`) |
| `rxsel` | a4af2b4d | 5.265 | 0.010 | 8 ports, 6 tied to VCC, live 2 (`pmod[1]`, `pmod[2]`) |
