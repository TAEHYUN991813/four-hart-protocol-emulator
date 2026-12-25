# SystemVerilog benches (XSim, Vivado 2023.1)

One class-based bench that judges the chip apart from the cocotb tests: another simulator
(XSim instead of Icarus), another language and other models of the lines. The run first
builds the bench with an always-failing assertion (`SVA_CONTROL`) and stops if it does not
fire, so a PASS means the assertions were evaluated. (The 10BASE-T receive bench of the tree
before step 4, last commit `b8d62230`, checked the internal signals of the dedicated receiver
and left with it; [revisions.md](../docs/revisions.md).)

| Bench | Script | What it judges |
|---|---|---|
| `tb_uart.sv` + `uart_env_pkg.sv` | `run_xsim_uart.sh [TEST] [SEED]` | `firmware/uart.pe` (UART bridge, 500 kbaud 8N1, P0 TX on hart 0, P1 RX on hart 1) from the host FIFOs and the pins |

## `tb_uart`: a UVM-shaped environment without the UVM library

- **Host agent** (`host_agent`): the SPI host of `pe_tb_pkg` polls STATUS byte 4 and moves bytes
  through FIFO_W (0x20) and FIFO_R (0x21), four entries each way.
- **Line monitor** (`line_monitor`, P0): finds the falling edge of a start bit, samples the
  middle of each bit on the nominal 2 us bit, checks the stop bit, and keeps the largest
  distance of any edge interval inside a frame from a whole number of bits.
- **Line driver** (`line_driver_uart`, P1): 8N1 frames at a bit time of 2 us / (1 + rate).
- **Scoreboard**: what went in on one side against what came out of the other, in order
  (counts matched, mismatched, missing).
- **Coverage**: a covergroup of direction, data value (0x00, 0xFF, 0x55/0xAA, the rest low and
  high), rate offset (-3 to +3 %), back to back or with a gap, and direction x value.
- **SVA**: once the bridge runs, P0 stays driven and no level on it is shorter than one bit
  (98 clocks of `$stable` after each change); the control asserts that P0 never changes.

The line side is written from the usual UART frame, not from the firmware or from
`test/test_uart.py`. Random data comes from the package's own xorshift generator, because
XSim 2023.1 makes `$urandom` ignore the seed once concurrent assertions are present.
The script assembles `firmware/uart.pe` (or `FW=<absolute path>`) with `tools/peasm.py` into
`uart_fw.memh` and `uart_fw.svh` in the build folder.

| Test | What |
|---|---|
| `tx_bytes` | 64 bytes (0x00, 0xFF, 0x55, 0xAA, then random) from the host, decoded on P0 |
| `rx_rates` | 12 bytes at each rate offset -3, -2, -1, 0, +1, +2, +3 %, every second one back to back, read from the host FIFO |
| `full_duplex` | 32 bytes each way at once |

Results (2026-11-18, RTL of int6 `8574ae4`, XSim 2023.1) [measured]:

| Run | Result |
|---|---|
| `run_xsim_uart.sh all 2026` | TESTS=3 PASS=3, SVA fails 0 (control fired 344 times), scoreboard 212 matched, 0 mismatched, 0 missing, coverage 100.0 %, every TX edge interval a whole number of bits (0.0 ns off) |
| `run_xsim_uart.sh all 7` | the same with other data: 3 of 3, 212 matched, 532 P0 edges (516 with seed 2026) |
| control `BIT 51` (bit time one tick long) | FAIL: TX edge intervals 360 ns off whole bits; RX bytes wrong at +3 % |
| control `shout` instead of `shout.lsb` (MSB first) | FAIL: 87 TX bytes mismatched |
| control `BIT15 50` (RX samples at the bit edge) | FAIL: 19 RX bytes mismatched |

Cross-check against cocotb: `test/test_uart.py` judges the same firmware with its own models
on Icarus; the two benches share no code.
