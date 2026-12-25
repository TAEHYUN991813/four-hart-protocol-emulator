# Blind round 4, amiga_kbd: result

**Result: pass.** All 14 frozen tests pass (11 on the chip, 3 on the models alone), all on the same two firmware files.

| Time (UTC) | Event |
|---|---|
| 2026-12-23T00:48:26Z | start |
| 2026-12-23T00:53:16Z | preregistration committed (`b986a5b7`) |
| 2026-12-23T00:53:49Z | first simulation |
| 2026-12-23T01:04:41Z | second of two failures with one cause (`failures_r4_amiga_kbd.md`, F1) |
| 2026-12-23T01:05:45Z | last change of a firmware file |
| 2026-12-23T02:24:26Z | every frozen test has passed on the final files |
| 2026-12-23T03:50:39Z | last control finished |

Between the last change and the full pass lies simulation time only: the two tests with the real 143 ms take 50 to 59 minutes each on the shared machine.

## Firmware

| File | Role | Words | Harts |
|---|---|---|---|
| `firmware/amiga_kbd_keyboard.pe` | the chip is the keyboard | 80 | 1 (hart 0) |
| `firmware/amiga_kbd_computer.pe` | the chip is the computer | 18 | 1 (hart 0) |

No Protocol Block, no data memory, no second hart, no general output.

- Keyboard: one subroutine sends a code and returns after its handshake. The time-out is counted from the last rising edge of KCLK in periods of 1 ms. A handshake is taken from that edge on behind a last bit 0, and from the release of KDAT on behind a last bit 1. A counter holds the $F9 codes that are still owed, so a $F9 that is garbled itself is handled like any other code (p. 359).
- Computer: samples KDAT at the rising edge of KCLK, gives the byte to the host first and then the handshake, 90 us long, 25 us after the eighth edge. Clocks during its own pulse are not counted.

## Frozen tests

| Test | Result | Simulated |
|---|---|---|
| `test_amiga_kbd_keyboard_codes` | pass | 8.6 ms |
| `test_amiga_kbd_keyboard_handshake` | pass | 10.1 ms |
| `test_amiga_kbd_keyboard_late_handshake` | pass (failed on the first version, F1) | 8.0 ms |
| `test_amiga_kbd_keyboard_resync` | pass (failed on the first version, F1) | 9.6 ms |
| `test_amiga_kbd_keyboard_power_up` | pass | 11.6 ms |
| `test_amiga_kbd_keyboard_real_timeout` | pass | 147.3 ms |
| `test_amiga_kbd_computer_codes` | pass | 7.0 ms |
| `test_amiga_kbd_computer_timing` | pass | 5.4 ms |
| `test_amiga_kbd_computer_resync` | pass | 8.1 ms |
| `test_amiga_kbd_computer_power_up` | pass | 15.6 ms |
| `test_amiga_kbd_computer_real_timeout` | pass | 145.8 ms |
| `test_amiga_kbd_model_examples`, `_model_pair`, `_model_faults` | pass | no chip |

## Boundary tests (`extra/test_amiga_kbd_edge.py`)

| Test | What is at the edge | Result |
|---|---|---|
| `edge_short_pulses` | 18 handshakes of exactly 1 us: 0 to 1.17 us after KDAT is released behind a last bit 1, and 0.01 to 20.31 us after the last rising edge of KCLK behind a last bit 0 (p. 357) | pass |
| `edge_last_moment` | 1 us pulses that begin 2, 0.5 and 0.1 us before the end of the time-out (p. 359), time-out 1 ms | pass |
| `edge_long_boot` | a computer that hears nothing at first: 12 single 1 bits, then no $F9 (p. 360) | pass |
| `edge_lost_bits` | 1, 3, 7 and all 8 clocks of a code lost (p. 359) | pass |
| `edge_lost_f9` | the $F9 itself loses two clocks | pass |
| `edge_bit_cells` | bit cells of 10, 30 and up to 200 us per part, next code 1 us after the handshake; 85 us of every handshake visible behind a hold of 30 us (p. 251, p. 358) | pass |
| `edge_extra_bits` | 1, 2, 4 and 7 clocks too many before a code: in step again after at most one resync, 7 single 1 bits at most (p. 359, p. 360) | pass |
| `edge_slow_host` | a host that leaves the FIFO full for less and for more than the time-out: no code missing | pass |
| `edge_two_cores` | both files on one chip, core 0 the keyboard, core 1 the computer, on the same two pins | pass |
| `edge_model` | five of the scenarios on the frozen models, without the chip | pass |

They passed at the first run, on the first version of the test file that ran. That they can fail is shown by the six `ctl_e_` controls below.

## Controls (`extra/amiga_kbd_controls.py`)

One place changed in a copy of a firmware file; the named test must fail.

Named in the preregistration, against the frozen tests:

| Control | Change | Test | Failure |
|---|---|---|---|
| `ctl_k_order` | code not rotated | `keyboard_codes` | caught: "transmission 1 (FD) bit 4: KDAT kept after KCLK high: 80.04 us" |
| `ctl_k_nof9` | no $F9 owed after a time-out | `keyboard_resync` | caught: 51 of 59 clocks, the computer never gets $F9 |
| `ctl_k_early` | a handshake that began before the release is not looked for | `keyboard_handshake` | caught: the early handshake of $FE is missed, 1 bits follow (26 of 81 clocks at the limit) |
| `ctl_k_f9pwr` | power-up with a $F9 owed | `keyboard_power_up` | caught: 56 KCLK pulses, 48 expected |
| `ctl_c_short` | handshake constant 84 us | `computer_codes` | caught: "handshake of 84.08 us, under 85 us" |
| `ctl_c_seven` | a character after seven bits | `computer_codes` | caught: wrong bytes at the host |
| `ctl_c_level` | KDAT taken as active high | `computer_codes` | caught: every byte inverted |

Added with the boundary tests (written after the firmware, before any boundary test ran):

| Control | Change | Test | Failure |
|---|---|---|---|
| `ctl_e_hold` | no look at KDAT during the hold of a last bit 0 | `edge_short_pulses` | caught: the first pulse inside the hold is missed, 1 bits follow (97 of 137 clocks at the limit) |
| `ctl_e_rise` | 1.4 us instead of 0.9 us before a low line counts as a handshake | `edge_short_pulses` | caught: pulses that begin at the release are missed, 1 bits follow (82 of 137 clocks at the limit) |
| `ctl_e_tout` | time-out 2.4 us short of 1 ms | `edge_last_moment` | caught: the first late handshake is missed, 1 bits follow (43 of 65 clocks at the limit) |
| `ctl_e_f9` | one $F9 owed at most | `edge_lost_f9` | caught: one $F9 instead of two |
| `ctl_e_start` | handshake 20 us after the eighth edge | `edge_bit_cells` | caught: "only 80.52 us after the keyboard's release" |
| `ctl_e_nohold` | byte dropped when the FIFO is full | `edge_slow_host` | caught: "a handshake for a code the host has no room for" |

## Limits and what was not done

- A 1 us handshake that lies wholly inside the 20 us hold of a last bit 1 cannot be seen: the keyboard holds KDAT low itself. A line that rises more slowly than about 0.9 us behind a last bit 1 would be taken for a handshake; the source gives no rise time.
- One clock too many before a code: the keyboard's transmission ends inside the handshake of the computer and is taken as answered. The host gets one garbage byte in place of that code, and no $F9; the next code is right. The two wires do not let the computer tell this case from a good one.
- Clocks during the computer's own handshake pulse are not counted, as on the 8520 (shifting in happens in input mode, p. 345). The frozen judge asks for a handshake after every eighth pulse on the line; no frozen test clocks during a handshake. A keyboard in step never does.
- The host writes the codes of the held keys itself with bit 7 = 0; the firmware does not force it.
- The time-out of the file is 143 ms; the boundary tests ran with 1 or 2 ms, only the two frozen tests with 143.
- RTL simulation only, with ideal line edges. No gate level, no board.
- Not built, as in the frozen test: Reset Warning, Hard Reset, self-test and $FC, Caps Lock LED, key matrix, type-ahead buffer.
- No frozen test looked wrong.

## Rules

- Nothing outside the work folder was opened: no RTL, no other firmware, no other protocol's documents, no web. After the preregistration only `read/architecture.md` and `read/isa3.md` were searched again (for `.od`).
- Two things to know for the check of the read files: a process list taken at 01:05Z to find my own simulator showed the folder names of other running simulations (nothing in them was opened), and the output of my own background commands was read from the harness's task output files under `/tmp`.
- At most two simulations at a time. No frozen file was changed.
