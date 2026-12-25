# ZCU104 demonstration maps

A map is the board side of a ZCU104 demonstration bit: the top (`zcu104_demo_top.v`), the PS AXI
host (`pe_demo_axi.v`), the pin assignment and placement constraints, and the build script. The
chip itself is always `src/` of a chip tree given on the command line, so the same map builds any
chip revision.

| Map | Pins | Build |
|---|---|---|
| `map1c_f446_b1pb_s1m9u` | J55 and J87 as in `xdc/zcu104_demo.xdc`, Protocol Block placement `xdc/pblock_board1.xdc` | `scripts/build.tcl` |

File MD5 (first 8 hex digits): `rtl/zcu104_demo_top.v` 3f061453, `rtl/pe_demo_axi.v` 8b60aca3,
`xdc/zcu104_demo.xdc` 891f3f46, `xdc/pblock_board1.xdc` 46610900, `scripts/build.tcl` cccce6f1.

## Build

```
vivado -mode batch -source fpga/zcu104_demo/maps/map1c_f446_b1pb_s1m9u/scripts/build.tcl -tclargs <chip tree> <out dir>
```

The script writes `zcu104_demo.bit`, `.ltx` and `.xsa` to the output folder and ends with
`BUILD_OK`; it stops on negative setup or hold slack. `board.repoPaths` in the script is the
folder of the ZCU104 board files on the build PC, as in `fpga/zcu104_demo/scripts/build.tcl`.

## Output-enable check

`fpga/zcu104_demo/scripts/zcu_oe_check.tcl` opens the routed checkpoint and sorts every J55 and
J87 port by what drives the T (output enable) of its buffer: CONST_HIZ (T tied to VCC), ALWAYS
(no T, or T tied to GND), LIVE (T from logic) and INPUT (no output buffer). With a list of allowed
ports it prints `OE_CHECK PASS` only if no other port is driven.

```
vivado -mode batch -nojournal -nolog -source fpga/zcu104_demo/scripts/zcu_oe_check.tcl \
  -tclargs <out dir>/prj/prj.runs/impl_1/zcu104_demo_top_routed.dcp <out dir>/oe_check.txt \
  {j55_io[6]} {j55_io[7]} j87_3 j87_4 j87_6 j87_cantx j87_rd
```

## Host

`PE_PRESET=<n>` selects the pin layer preset of the map top (PADS[23:20], `wire preset = pads[23:20]`
in `rtl/zcu104_demo_top.v`). Board demonstrations of the RTL_REV 0x0D chip use
`fpga/zcu104_demo/host/pe_demo_preset.py`, directly (`from pe_demo_preset import open_chip`) or through
`fpga/zcu104_demo/host/pe_demo_pb.py`. The `open_chip` of `pe_demo_preset.py` writes the preset before the chip
leaves reset, and its pad writes keep it. `fpga/zcu104_demo/host/pe_demo.py` and `fpga/zcu104_demo/usb_fs_board/usbfs_board.py` stay the board evidence scripts
of the chips up to RTL_REV 0x0A and do not write the preset.

## Current bit

Chip `7d503b23` (RTL_REV 0x0C), built 2026-12-06: bit MD5 e3744909, WNS 4.906 ns, WHS 0.010 ns.
OE check PASS with the list above: CONST_HIZ 6, ALWAYS 1, LIVE 6, INPUT 3, no driven port outside
the list. The same check without `j87_rd` in the list gives FAIL with `j87_rd` outside, so the
check does see a driven port.
