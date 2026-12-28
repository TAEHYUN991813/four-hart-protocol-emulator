# Static deadline check

The chip reports a missed period at run time: a `twait` that arrives after its period has run out sets the hart's sticky late flag ([architecture.md](architecture.md#timing)). `tools/petime.py` answers the same question before a program is loaded. It reads a `.pe` file, assembles it with `tools/peasm.py` and decides for every `twait` a hart can reach whether the flag can be set there.

```sh
python3 tools/petime.py firmware/uart.pe                     # one file: full report
python3 tools/petime.py firmware/apa102.pe --data 0=5        # with a setting the host writes (DATA_W)
python3 tools/petime.py --data-default 0 $(grep -L '^ *\.org' firmware/*.pe)   # several files: one line each and totals
```

The tool cannot read a file that uses `.org`; it stops with an `AssertionError`. Seven firmware files do ([below](#the-submitted-tree-2026-12-25)), so the third line leaves them out.

| Verdict | Meaning | Exit code |
|---|---|---|
| `PASS` | No `twait` the hart can reach can be late | 0 |
| `NO-DEADLINE` | The hart cannot reach a `twait`; there is nothing to check | 0 |
| `VIOLATION` | On some path a `twait` arrives after its period has surely run out | 1 |
| `UNDECIDED` | No such path was found, but for some `twait` the timer may or may not have run out; every reason is printed | 2 |

A program's verdict is the worst of its harts (hart 0 from word 0, hart 1 from the label `hart1` if there is one; `--harts 0,1` checks hart 1 from word 0 as well).

## The rule

The late flag has one cause in the RTL (`src/pe_core.v`, `SYS_TWAIT`): the `twait` ends in a tick in which the timer count is already 0. From there:

- `tset P` (or `tsetr`, or the end of the previous `twait`) loads the count with P. The count drops by one in every later tick in which the hart runs, whether it executes or stalls, and stays at 0.
- A `twait` that arrives while the count is 1 or more waits and is in time. A `twait` that arrives at count 0 is late.
- So with n one-tick instructions between the time anchor and the `twait`, the `twait` is in time when **n <= P - 1** and late when n >= P. With the prescaler (`tpre k`) the limit is n <= P x 2^k - 1, because the unit restarts at the anchor.

`test/test_petime.py` checks this rule against the RTL one instruction below and at the limit (see [Agreement with the RTL](#agreement-with-the-rtl)).

## How a program is checked

The tool explores every path of each hart with an abstract machine and keeps what it needs to bound the timer:

| Part of the state | Abstraction |
|---|---|
| r0 to r7 | a known constant, a range `lo..hi`, or unknown. Unknown after soft reset (the registers keep their contents), after `rxb`, `shin`, `rdp`, `gpi`, `tgeth`/`tgetl`, `rxbytes`, `crcgh`/`crcgl` and after arithmetic on unknown values |
| Z, C | 0, 1 or unknown. A branch on an unknown flag follows both sides; after `cmpi r,k`, `cmp r,constant` or `test r,r` each side narrows the range of `r` (so `cmpi r3, 33` / `jnc` bounds a loop count or a buffer pointer) |
| Timer | an interval `[lo, hi]` of the count, the period, the prescale and the position inside a prescaled unit, the frozen bit |
| PC, return address | exact |
| Data memory | a byte that some `st` of either hart can change is unknown. The others have the value given with `--data ADDR=VALUE` or `--data-default V`, or are unknown. The frame buffer is always unknown |

Instructions take one tick. The ones that can stall are handled as follows.

| Instruction | Effect on the timer interval |
|---|---|
| `twait` | checked as above, then the count is the period again |
| blocking `rxb`, `txb` | at least one tick, no upper bound: `lo` becomes 0 (reason `host-fifo`) |
| `waitp`, `waitp2` | the same (reason `pin-wait`) |
| `waitp.to`, `waitp2.to` | two outcomes: a match anywhere up to the end of the period (`lo` 0, reason `pin-wait-timeout`), or a timeout, after which the count is exactly 0 |
| `plaunch`, `plaunchr` | no upper bound (reason `launcher`): the launch may be pending for the other hart |
| `rxarm`, `txframe`, `rxwait` | no upper bound (reason `line-unit`) |
| `tsetr` with registers that are not constants | the period is the range the two registers allow, high byte times 256 plus low byte, each at its lowest and at its highest (`[0, 65535]` when nothing is known); a twait it leaves open is reported with reason `period-from-register` |

`--wait-max N` replaces "no upper bound" by N ticks for every stalling instruction. A `PASS` then holds only under that assumption.

At a `twait` the interval decides: `lo >= 1` is in time (the report gives `lo - 1` as the margin), `hi = 0` is late, and `lo = 0 < hi` is not decided.

### Loops and the size of the search

A loop with a constant count (`ldi r1, 8` ... `djnz r1, ...`) is simply followed. A `djnz` on an unknown register is followed for up to 256 iterations as a range. A loop that does not change any register and has no anchor (polling a pin with `shin`, or `jmp` to itself) would lower the count for ever: after 8 timer states at one program point the tool merges them into one interval, and after 16 changes of that interval it sets `lo` to 0 (reason `unbounded-loop`; merging alone is reported as `merged-paths`).

The search is tried at up to three levels and stops at the first that finishes: exact register states (150,000 states), register states joined into ranges at time anchors and stalling instructions once more than 64 differ (300,000), the same after 16 (400,000). If the last one runs out, the hart is `UNDECIDED` with reason `state-budget`, and the stores it was not seen to make are taken as "any byte".

## What the verdicts claim

**`PASS`** is a statement about every run: the abstract machine covers every value the registers, pins, FIFOs and unknown memory bytes can take and every length of every stall, so if no reachable `twait` can see count 0, the late flag of that hart stays 0 and every period is exactly as long as the firmware set it. It holds under these conditions, which the tool cannot see:

- The image in the program memory is the one that was checked (the JSON report carries its SHA-256), and the host does not rewrite it while the harts run.
- Data memory bytes given with `--data` or `--data-default` keep those values unless the firmware itself stores to them; the host does not stop the harts and rewrite them.
- With `--wait-max N`, no stall is longer than N ticks.

It says nothing about what the pins do in those periods: that the edges are the right ones is the business of the protocol tests.

**`VIOLATION`** has two kinds, printed with the verdict:

- `every-run`: no branch on unknown data or on a pin lies between the reset and the late `twait`. Every run that gets that far sets the flag (only stalls, such as waiting for a host byte, lie before it).
- `worst-path`: the path takes branches whose outcome depends on unknown data or pins. Each such branch can go either way as far as the tool knows, but it does not prove that the outcomes of one path can occur together. The report names the `twait`, the anchor, the instruction count and the period so that the path can be read in the source. This is the usual worst-case-path verdict: correct firmware may be rejected because of a path that cannot happen.

**`UNDECIDED`** is not a pass. Reasons and what they mean:

| Reason | The deadline depends on |
|---|---|
| `host-fifo` | how fast the host delivers or takes a byte between a time anchor and the `twait` |
| `pin-wait`, `pin-wait-timeout` | when the other device changes a pin |
| `launcher`, `line-unit` | the predictive launcher or the Ethernet/USB unit |
| `period-from-register` | a period that comes from registers whose range does not decide the `twait`: host bytes, measured times without a lower bound that the firmware checks, or a data memory byte that the firmware also stores to or that was not given |
| `unbounded-loop`, `merged-paths` | a loop without a time anchor whose exit depends on data, or more timer states at one point than are kept |
| `indirect-jump` | a `jtab` with an unknown index (all 256 targets are followed; this alone does not make a hart undecided) |
| `frozen-timer` | a `twait` while `waitp.frz` holds the count above 1, which would never end |
| `leaves-image` | the PC can run past the last assembled word |
| `state-budget` | the search did not finish |

## Agreement with the RTL

`test/test_petime.py` gets the verdict of the checker for a program, then runs the program on the RTL and reads the late flags from STATUS. `PASS` must leave the flag 0; `VIOLATION` must set it once the run has taken the reported path. One run of the module on 2026-11-13 (RTL of `92b38df`, Icarus Verilog 11.0, cocotb 2.0.1): **TESTS=7 PASS=7 FAIL=0**, 15.12 ms simulated, 75 s wall. Three of the tests run a copy of a firmware file with a late path put in, and then the file as shipped.

| Test | Programs | Static verdict | RTL late flag |
|---|---|---|---|
| `test_petime_edges` | 14 small programs at the edges of the rule: `tset` to the first `twait` (3 and 4 instructions in a period of 4), a loop (4 and 5 in 5), the prescaler (11 and 12 in 3 units of 4 ticks), a counted `djnz` loop (19 and 20 in 20), `tsetr` with a subroutine (7 and 8 in 8), `tsetr` with a period known only as a range from 5 up (4 instructions; added 2026-11-21), `twait` without `tset`, period 1 | 7 `PASS`, 7 `VIOLATION` (`every-run`) | 0 for each `PASS`, 1 for each `VIOLATION` |
| `test_petime_firmware_pass` | `uart.pe` (both harts, 4 bytes each way), `apa102.pe` at `HALF` 5 (3 LEDs) | `PASS` | 0, 0 and 0 |
| `test_petime_firmware_violations` | `apa102.pe` at `HALF` 4, `uart.pe` with `BIT` 2, `spi_master.pe` with `HALF` 3 | `VIOLATION` (`worst-path`, `every-run`, `every-run`) | 1 each |
| `test_petime_worst_path_spi_master` | a late-path copy of `spi_master.pe`, then as shipped | copy: `VIOLATION` (`worst-path`), the first `twait` of a second transfer; shipped: `PASS` | copy: 0 after one transfer whose bytes were in the FIFO before the start, 1 after the second transfer; shipped: 0 and 0 |
| `test_petime_worst_path_can_tx` | `can.pe`, hart 1, a late-path copy, then as shipped | copy: `VIOLATION` (`worst-path`), `tdrv: twait` after a `waitp.to` that timed out; shipped: `UNDECIDED` (`host-fifo`, `merged-paths`), no late `twait` | copy: 0 after three idle periods, 1 after the first frame is sent; shipped: 0 and 0 |
| `test_petime_worst_path_mil1553_mode_code` | `mil1553.pe`, hart 1 (RT), a late-path copy, then as shipped | copy: `VIOLATION` (`worst-path`), 50 instructions in the 50 ticks of `RTDLY`; shipped: `PASS` for both harts | copy: 0 after mode code 2 through subaddress 31, 1 after mode code 16; shipped: 0 and 0 |
| `test_petime_undecided_depends_on_pin` | `tset 50` / `twait` / `waitp 0, 0` in a loop | `UNDECIDED` (`pin-wait`); `PASS` with `--wait-max 10` | 0 while the pin answers at once, 1 after it stayed high for 150 ticks |

That is 26 programs or settings: 11 with a `PASS` and 10 with a `VIOLATION` compared with the flag directly, four where both sides of a conditional verdict were driven (the three late-path copies and the pin wait), and `can.pe` as shipped, `UNDECIDED`, whose flag stayed 0 with a host that keeps up.

Controls on the module itself: with an error planted in a copy of the checker (`PETIME_DIR=<folder>` makes the module import that copy), `test_petime_edges` must fail. It did for each of three: the anchor loading the count with P + 1 (the rule becomes n <= P), "late" taken as count 1 or less, and the prescaler ignored.

Three limits that the protocol pages had measured on the RTL come out the same statically:

| Firmware | Measured (protocol page) | `petime.py` |
|---|---|---|
| `apa102.pe` | `HALF` 5 keeps the late flag 0, 4 runs late ([led.md](led.md)) | `--data 0=5`: `PASS` with margin 0; `--data 0=4`: late at line 115, 4 instructions in a period of 4 |
| `mdio.pe`, hart 0 | `HALF` 5 is the fastest without the late flag, 4 and 3 set it ([mdio.md](mdio.md)) | `--harts 0 --data-default 0 --data 1=5`: `PASS` with margin 0; `1=4`: late at 3 `twait`; `1=3`: at 8 |
| `hdlc.pe`, hart 0 | NRZ never late down to `HALF` 23, NRZI down to 24 ([hdlc.md](hdlc.md)) | `-D HALF=24`: `PASS`; `23`: late at line 191 (the NRZI bit loop); `22`: also at lines 85 and 123 (NRZ) |

## Shipped firmware

### The submitted tree (2026-12-25)

The 183 firmware files of the submitted tree, each run alone ([evidence](../evidence/petime_v4_20261225/summary.md)):

| | Data memory unknown | Every setting 0 (`--data-default 0`) |
|---|---|---|
| `PASS` | 57 | 61 |
| `NO-DEADLINE` | 43 | 43 |
| `VIOLATION` | 3 | 5 |
| `UNDECIDED` | 73 | 67 |
| Not read (`.org`) | 7 | 7 |

The violations are the files of the table [below](#cases-from-the-shipped-firmware). The seven files that the tool cannot read are `can_gen.pe`, `eth_pb.pe`, `pocsag.pe`, `rmii_pb.pe`, `spw_pb.pe`, `usb_fs_pb.pe` and `usb_fs_pb_reenum.pe`. `eth_pb.pe`, `rmii_pb.pe` and `usb_fs_pb.pe` have no `twait`, since the Protocol Block keeps their time; the tests of the other four read the late flag in simulation.

### The tree of 2026-11-13, in detail

All 143 files of `firmware/` and `firmware/gen/` on 2026-11-13 (commit `27e6d78`), in two settings. A: nothing is known about the data memory (the host may have written anything). B: `--data-default 0`, every byte the firmware does not store to is 0, as after a hard reset with no settings written. The runs took 560 s and 504 s on one core of a loaded machine.

| | A: data memory unknown | B: `--data-default 0` |
|---|---|---|
| `PASS` | 39 | 43 |
| `NO-DEADLINE` | 34 | 34 |
| `VIOLATION` | 3 (all `worst-path`) | 5 (1 `every-run`, 4 `worst-path`) |
| `UNDECIDED` | 67 | 61 |
| Harts checked: `PASS` / `NO-DEADLINE` / `VIOLATION` / `UNDECIDED` | 65 / 72 / 3 / 83 of 223 | 70 / 74 / 5 / 74 of 223 |
| `twait` reached: in time / late / not decided | 525 / 3 / 424 of 952 | 570 / 8 / 347 of 925 |

`UNDECIDED` is not a pass: for 67 of the 143 files (61 with the settings at 0) the tool says only that it found no path that is late by itself. Undecided programs by reason (a program can have several):

| Reason | A | B |
|---|---|---|
| `period-from-register` | 47 | 41 |
| `host-fifo` | 13 | 12 |
| `state-budget` | 12 | 11 |
| `merged-paths` | 10 | 10 |
| `unbounded-loop` | 8 | 8 |
| `pin-wait` | 1 | 1 |
| `pin-wait-timeout` | 1 | 1 |

On branch `int5b` (2026-11-13, the tree after the merge of `mem512`, 144 files; output outside the repository) the 143 files above give the same result in both settings, field for field of the `--json` output, and the one new file, `spw.pe` of branch `int4`, is `UNDECIDED` in A (its `jtab` on a byte from the data memory is followed to all 256 targets, which runs past the image and into the state budget) and `PASS` in B. So the files are 39, 34, 3, 68 in A and 44, 34, 5, 61 in B. The table above and the counts below are those of `mem512`. The tool follows the 512-word program counter: the `ljmp`, `lcall`, `ldx` and `stx` instructions and the second segment of the 1024-word program of `int5` are not modelled; no firmware file uses them yet.

`dly_train.pe` (branch `int5` part D3, added after that run) is `PASS` in both settings. It is the first file with instructions on opcode `0xF` (`dlyw`, `dlyr.cal`). The tool steps over that opcode as over a `nop`; for `dlyw` that is right, for `dlyr` it leaves the destination register as it was, which is only safe where the tool already holds that register as unknown, as it does in this file ([dly.md](dly.md#training-firmware)).

Counted by `twait` in setting B: `period-from-register` 316, `host-fifo` 25, `merged-paths` 15, `unbounded-loop` 9, `pin-wait` 4, `pin-wait-timeout` 1. The large first group is firmware whose period is a setting or a measurement: it reads its bit time from the data memory and also stores into the data memory through a pointer (78 of the 143 programs in setting A and 75 in B have such a store that the tool cannot bound), or takes it from host bytes or from a measured pulse. For those the tool decides one setting at a time (`--data`), as in the table of measured limits above, and only where the pointer stores can be bounded.

The violations of setting B, one by one:

| Firmware | Late `twait` | Kind | What it is |
|---|---|---|---|
| `glitch.pe` | lines 35, 38, period 0 | `every-run` | Expected in setting B: the delay and width settings must be 1 or more, and B leaves them 0 |
| `can_dist.pe`, hart 1 | lines 120, 135, 145, period 0 | `worst-path` | As `glitch.pe`: periods from settings that are 0 in B |
| `cec.pe` | line 419, 1310 instructions in 1250 | `worst-path` | False alarm, see below |
| `dcc.pe`, hart 0 | line 121, 103 instructions after `tset 100` | `worst-path` | False alarm, see below |
| `usb_dev.pe` | line 293, 103 instructions in `TURN` = 100 | `worst-path` | Real and meant: a DATA answer of 3 bytes or more starts later than `TURN`, see below |

Setting A has the same list without `glitch.pe` and `can_dist.pe`, which are undecided there.

## Cases from the shipped firmware

The `worst-path` reports of the shipped firmware were taken to the RTL with tests that read the late flag:

| Firmware | Report | On the RTL | Outcome |
|---|---|---|---|
| `usb_dev.pe` | 103 instructions in `TURN`: a DATA answer to IN with 3 data bytes | late flag 0 for handshakes, ACKs and DATA answers of 0 to 2 bytes, 1 for 3 to 8 bytes; every answer inside 2 to 7.5 bit times | Real and meant: the page of the firmware says the flag marks an answer that needed more than `TURN`. The verdict stays `VIOLATION` |
| `cec.pe` | 1310 instructions in a step of 1250: the shift loop at `tb0`, 255 rounds | not reached: over a 16-block message with data bytes of all ones and all zeros the loop count `BITK`, read from the data memory every 20 us of the frame, took the values 0 to 9 only; late flag 0, every bit width exact (`test_cec_transmit_longest`) | False alarm. `BITK` is a data memory byte that only this hart writes, with 0 and with its old value plus 1 up to 9; the tool takes a byte the firmware stores to as unknown, so it follows the loop for any count |
| `dcc.pe`, hart 0 | 103 instructions after `tset 100`: a staged host packet copied before the first `twait` | not reached: with a packet already in the FIFO when the hart starts and three 5-byte packets back to back, the first packet on the track is an idle packet and the late flags are 0 (`test_dcc_station_longest`) | False alarm. `SFULL`, the "a packet is staged" byte, is stored as 0 five instructions before it is read there and is set only in `dbit`, which first runs after that `twait`. The tool does not keep the value of a stored byte |
| `glitch.pe`, `can_dist.pe` | period 0 | not run | Expected: the settings are 0 in setting B, and the pages of both say they must be 1 or more |

Both false alarms come from the same abstraction: a data memory byte that the firmware itself stores to is unknown to the tool, even where every store writes a small known value. A firmware can be written so that the tool sees the bound (the count in a register, or a `cmpi` and a branch before the loop, which narrows the range), at the price of an instruction or two; that was not done for these two.

## The period of `tsetr` as a range (2026-11-21)

A `tsetr` whose registers are not both constants gives the period the range the two registers allow: the high byte's range times 256 plus the low byte's, each at its lowest and at its highest, as the compares before it narrowed them. So a measured period can be decided when the firmware checks a lower bound just before. The bound is sound for any pair of values in the two ranges; it loses the relation between the two bytes, and the registers' ranges are those the search keeps (joined at an anchor after 64 register states).

On the 152 files of `firmware/` and `firmware/gen/` of the tree of 2026-11-21, settings A and B ([evidence](../evidence/petime_tsetr_range_20261121/changes.txt)): files `PASS` 43 and 48, `UNDECIDED` 69 and 62; `twait`s in time 564 and 605, not decided 422 and 348. `zacwire.pe` passes with a margin of 49 ticks (the start bit must be at least 50 ticks) and `i2s.pe` with margin 0 (the firmware raises `HALF` to at least 5, and its header says four instructions fit in each half period). The tables above are those of the 143 files of 2026-11-13.

`test_petime_edges` has a program for it, `tsetr_range_fit`: a pin value raised to at least 5 gives the low byte, and four instructions follow the `tsetr` before the `twait`; static `PASS`, and the late flag stays 0 on the RTL, where the pins are 0 and the period is 5. With the period taken as `[0, 65535]` the same test fails (`UNDECIDED`, expected `PASS`).

## Limits

- Only `twait` deadlines are checked. A firmware that keeps time with `waitp.to`, `tgetl` or by counting instructions has no deadline the tool knows; a hart without `twait` is `NO-DEADLINE`, not `PASS`.
- The check is per image and per setting. Firmware that takes its period from the data memory needs `--data` for the setting in question; most of the general firmware (`*_gen.pe`) is in that group.
- Registers are constants or ranges without relations between them. A pointer that walks a buffer in a loop counted by another register is bounded only while the search can follow the loop exactly; once register states are joined, a store through that pointer counts as a store to any byte and every setting read from the data memory becomes unknown.
- A `worst-path` violation may be infeasible ([two cases](#cases-from-the-shipped-firmware)), and a long loop can make the search give up (`state-budget`).
- The two harts are checked one at a time. They meet in the data memory (handled as above), the FIFOs, the pins and the launcher (handled as stalls of unknown length or unknown values).
- This is a check outside the chip. The chip does not refuse an image; the run-time late flag stays the last word.
