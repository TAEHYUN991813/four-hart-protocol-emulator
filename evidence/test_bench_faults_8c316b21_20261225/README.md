# Three checks of our own tests

They were made on 2026-12-25, after most results of this version had been recorded. They are about the test bench, not about the chip. Each covers every test that it could concern.

| What was checked | Why it matters | Tests concerned | Result |
|---|---|---|---|
| Does the chip get a 50 MHz clock when a test starts the clock of the bench more than once? | with several clock generators the chip could run faster, and a test could pass that should fail | 93 | in one of the 91 measured tests, on the emulated PDM microphone, the last three rates ran at 150 MHz. The bench now keeps one generator, and the test and its page give the results at 50 MHz |
| Do the tests whose data is one repeated byte also pass with random data? | with one repeated byte a wrong address or a wrong order in a transfer is not seen | 10 | all 10 pass; a planted fault that the repeated byte hides is caught with random data |
| Do the tests of the whole chip that do not read its late flag also pass when they read it? | a program could run behind its own time without the test noticing | 63 | all 63 pass, so none of them hid a late program |

## The clock

`Bench.start()` in `test/test.py` starts the clock of the chip. Before commit `7db21906`, a test that restarted the bench called it again, and the old clock generator kept running beside the new one. Generators that change the signal at the same instants add nothing, and with two of them each period still has one rising edge. Three or more that change it at different instants can add edges.

In `test_pdm.test_pdm_mic_external` the chip got a 150 MHz clock in this way for the last three rates. At 50 MHz it gets some bits wrong at a microphone clock of 3.072 MHz.

The bench now stops the old generator before it starts a new one (commit `7db21906`), and the test and [pdm.md](../../docs/pdm.md) say what the chip does at 50 MHz (`e2efae78`). The last full regression ran every test with this bench. The check here is for the runs that were made before that commit: on the gates, with the delays of the layout, for coverage and for mutation.

A scan of the code (`clock/multi_clock_scan.py`) lists the tests in which the bench can start its clock more than once. Every loop, and every start that the scan cannot follow, counts as many. A monitor (`clock/clkmon.py`) then runs beside the test. For each start it writes down where in the 20 ns period it falls, and it measures the next 40 periods.

| The code can start | Tests | Measured | With a wrong clock |
|---|---|---|---|
| three or more generators | 93 | 91 | 1 |
| two | 56 | no: two cannot add a rising edge | |
| one | all others | no | |

In 84 of the 91 tests every start falls on the same point of the period, so the generators cannot disagree. In the other 6 they differ, and these ran on the old bench with the monitor:

| Test | Starts | Points of the period (ps) | Periods after a start |
|---|---|---|---|
| `test_pdm.test_pdm_mic_external` | 6 | 0, 5000, 12500 | 20 ns after the first three starts, 6.6 to 6.7 ns after the last three |
| `test_reset_release.test_first_clock_exposure` | 4 | 0, 1 | right |
| `test_reset_release.test_release_time_sweep_pins` | 81 | 0, 10000 | right in the 49 starts that were measured on the old bench; with one generator all 81 are right |
| `test_reset_release.test_staggered_release` | 17 | 0, 1, 10000, 10001 | right |
| `test_reset_sync.test_assert_without_clock` | 4 | 0, 13001, 16002 | right |
| `test_sdf.test_sdf_overclock_sweep` | 35 | 0, 1000, 2000, 4000, 5000, 6000, 7000, 10000 | right |

One of the measured tests has no clock at all (`test_amiga_kbd_model_examples` tests only the bench's model). Two tests were not measured, because each of them runs for one to two hours: `test_nmea.test_nmea_sentences` and `test_spec.test_spec_onewire`. Both pass in the last full regression, with the corrected bench.

## The data

Eleven lines in four test files make their test bytes like this one:

```python
win = [random.Random(4).randrange(256) for _ in range(64)]
```

A new generator is made for every byte, always from the same seed, so all 64 bytes are the same. A transfer of one repeated value shows its length and its timing, but not a wrong address or a wrong order.

Ten tests use these lines. We ran them again with really random bytes (`random.Random(4).randbytes(64)`; all changes are in `data/corrected_data.diff`):

| Module | Test | Time | Result |
|---|---|---|---|
| `test_su_lmod` | `test_su_lmod_feeder_late` | 331 s | TESTS=1 PASS=1 FAIL=0 SKIP=0 |
| `test_modbus256` | `test_m256_rtl_256_bytes` | 845 s | TESTS=1 PASS=1 FAIL=0 SKIP=0 |
| `test_modbus256` | `test_m256_rtl_257_bytes` | 831 s | TESTS=1 PASS=1 FAIL=0 SKIP=0 |
| `test_modbus256` | `test_m256_rtl_master_request_256` | 664 s | TESTS=1 PASS=1 FAIL=0 SKIP=0 |
| `test_modbus256` | `test_m256_rtl_master_reply_256` | 904 s | TESTS=1 PASS=1 FAIL=0 SKIP=0 |
| `test_modbus256` | `test_m256_slave_rates` | 119 s | TESTS=1 PASS=1 FAIL=0 SKIP=0 |
| `test_modbus256` | `test_m256_lowest_rate` | 50 s | TESTS=1 PASS=1 FAIL=0 SKIP=0 |
| `test_modbus256` | `test_m256_controls` | 21 s | TESTS=1 PASS=1 FAIL=0 SKIP=0 |
| `test_sdnative` | `test_sdn_identify_read` | 2179 s | TESTS=1 PASS=1 FAIL=0 SKIP=0 |
| `test_sdspi` | `test_sd_init_rw` | 5758 s | TESTS=1 PASS=1 FAIL=0 SKIP=0 |

To see that the data matters, we planted a fault in the shared memory: two different addresses of the frame buffer read the same word (`data/planted_fault.diff`). `test_su_lmod_feeder_late` passes with the old data and fails with the random data.

The files in `test/` still have the old lines. The last full regression ran on them as they are, and a change now would make that run void.

## The late flag

A program on this chip keeps time with `twait`, which waits until a timer ends its period. When the program gets there after the period has ended, the chip sets a late flag, because the timing on the pins may then be wrong. Every test should read this flag at its end or say why it does not (`test/late_check.py`). Of the 1,364 tests, 240 do neither: 177 of them simulate one block, in which no program runs, and 63 the whole chip.

In a copy of `test/` we added the read to these 63 (`late/add_read.py`; in the bench with two chips the read looks at both, `late/two_chips.diff`; nothing else was changed) and ran them on the RTL in `src/`. All 63 pass: none of them had hidden a program that runs late. One of the 63, `test_su_usb_rx.test_su_usb_rx_probe`, is a tool for experiments by hand that every regression skips.

As a control, `test_uart.test_uart_max_speed` got the same read. It drives a UART faster than its program can follow, so with the read it has to fail, and it does (`late/logs/`).

## Files

- `clock/tests.tsv`: one line for each test of the first two rows of the table: how many generators its code can start, the bench it was measured on (`as committed` is the old one; `one generator` and `corrected` stop the old generator first), the PC, the number of starts, where in the period they fall, the starts that were followed by a wrong period, and the result.
- `clock/clkmon.py`, `clock/one.sh`: the monitor, and how it was run beside a test. `clock/multi_clock_scan.py`: the scan.
- `clock/pdm_old_bench.log`, `clock/pdm_corrected_bench.log`: the PDM test on both benches, with the lines of the monitor.
- `data/corrected_data.diff`, `data/results.tsv`, `data/logs/`: the changed lines, the results, and the logs. `data/planted_fault.diff`: the fault of the control.
- `late/tests.tsv`: the 63 tests and the control, with the exit code, the time and the flag. `late/first_tries.tsv`: for five of the tests, an earlier run and what the copy or the added read still needed. `late/add_read.py`: the tool that adds the read. `late/two_chips.diff`: the read for the bench with two chips. `late/logs/`: the logs of the control and of every test in which the flag was set.
