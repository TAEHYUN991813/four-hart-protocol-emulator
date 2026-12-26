# Public code used in this run

Not copied here. Get it with `git clone https://<repository>.git third_party/<name> && git -C third_party/<name> checkout <commit>`; the SHA-256 of each file that the run used is in the table.

| Name | Repository | Commit (date of the commit) | License | Files used, SHA-256 | Where it ran |
|---|---|---|---|---|---|
| libmbus | `https://github.com/rscada/libmbus` | `94352715928182d9e1761959f887c6a66e70de93` (2026-11-21) | BSD-3-Clause | `mbus/mbus-protocol.c` `dddfb43c266a29e2ecd6af773f9b7b0d8c3c68cf5b4a333101c72d122e06012c` (the kit's copy: same)<br>`mbus/mbus-protocol.h` `18d6cc6897b05620ed2836aaa091179cde9a79a2a887a27041e0d3f4ede07ade` (the kit's copy: same) | on the PC: makes every M-Bus request and parses every answer (linked into `mbus_tool` with our `pc/mbus_tool.c`) |
| arduino-ds1302 | `https://github.com/msparks/arduino-ds1302` | `5650f7d13cfb2c5a28958a62a64c80a07f58a947` (2018-03-18) | BSD-2-Clause | `DS1302.cpp` `749ff2dc30d5b95d3cb64e8d583b1284e2757977e1fb8fc218a7827cadb00b0f` (the kit's copy: same)<br>`DS1302.h` `b8739f8519feee542b74c49fd977aedd50ddb4a8c25fb260aceeec1c04d65482` (the kit's copy: same) | on the G474: the DS1302 driver, compiled unchanged into `g474_ds1302_unit_flash.bin`; our `ds1302_glue.cpp` gives it four pin functions |
| hdq_python | `https://github.com/zerog2k/hdq_python` | `5db24ab63951ebe285f8ca865cb96333a1b52c1c` (2022-11-07) | MIT | `hdq.py` `571aeb12feeb509344e3d35334801089a3f00b5610503b5f9473679b7f2c3bf5` (the kit's copy: same) | on the PC: `hdq.py`, run unchanged; our `pc/hdq_pc.py` gives it the G474 as its serial port |

Files of the run that are not copied, with their SHA-256 as they ran:

- `hdq.py` `571aeb12feeb509344e3d35334801089a3f00b5610503b5f9473679b7f2c3bf5`: hdq.py of hdq_python, public code, run unchanged on the PC
- `mbus_tool` `68394e68c57f170399fbf42a0a569204caebd6236cb53ecdb333b77e9be296b4`: the PC tool built from pc/mbus_tool.c and libmbus (public code inside); pc/build_mbus_tool.sh builds it again


The binary `g474_ds1302_unit_flash.bin` in the tools folder contains arduino-ds1302. Its notice, from the head of `DS1302.h`:

```
// Interface for the DS1302 timekeeping chip.
//
// Copyright (c) 2009, Matt Sparks
// All rights reserved.
//
// Distributed under the 2-clause BSD license.
```
