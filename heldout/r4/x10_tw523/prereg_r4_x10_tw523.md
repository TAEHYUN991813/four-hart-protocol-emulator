# Preregistration, fourth blind round, pick x10_tw523

Written before the first simulation and before the firmware file existed.

- Start: 2026-12-23 00:48:27 UTC. Limit: 8 h (08:48 UTC).
- TEST_COMMIT: `584e012e0cac0892d59c13572de9dcf795706843`
- Session: one Claude session that had not seen this chip before.

## Documents read before this file

- `run`, `TEST_COMMIT`
- `frozen/test_x10_tw523.py`, `frozen/x10_tw523_model.py` (whole)
- `read/isa3.md`, `read/peasm_header.txt`, `read/architecture.md` (whole), `read/README.md` (from
  "How to run" on, long lines cut), `read/Bench_of_test.py`, `read/tb.v`, `read/Makefile`,
  `read/ws2812_uart_of_test_su_chip.py`, `read/tickgen.md` (the first 14 kB), `read/pblock.md` (headings only)
- `source/technicalnote.pdf`, printed pages 2 to 11 as images (the PDF is a scan without text)

One reading went outside the folder by the tool's own doing: the first `cat` of README.md, isa3.md
and peasm_header.txt was too long and the harness stored its output in its own tool-results folder.
That stored copy was not opened; the files were read again from `read/`.

## Plan

One hart (hart 0), no Protocol Block, no tick generator, no launcher.

- Time base: `tset TICKS_10US` at each transition of the zero crossing detect (P0), then `twait` in
  counted loops, so every time is a whole number of 10 us units. No other time constant.
- Wait for the transition with `waitm.to` on P0 against a register whose bit 0 is the expected level and
  toggles once per half cycle, so both directions run through the same code. The time-out of the wait
  polls the host FIFO, so a request can still start at the next crossing.
- Half cycle: P1 = bit at 0, sample P2 at 550 us, P1 low at 1000 us, P1 = bit at 2780 us, low at 3780 us,
  P1 = bit at 5560 us, low at 6560 us, then the bookkeeping (receiver, next transmit bit) before the next
  transition. 550 us and not 600: the source wants 500 to 700 us after the zero crossing [TN p.3], and the
  detect is 0 to 100 us late [TN p.9], so 550 us after the detect is 550 to 650 us after the crossing.
- Transmit: the bit for the next half cycle is computed one half cycle ahead. The line keeps 6 silent
  half cycles after the last block of a request before the FIFO is read again.
- Receive: a shift register of the last samples; 1110 (which cannot occur inside a block, because the data
  never has three 1s in a row) starts a block at any time; each pair has to be a bit and its complement,
  otherwise the block is dropped. It runs in every half cycle, also while transmitting.
- Reports go out with `txb.nb` from a two-byte buffer, so a host that does not read cannot stall the
  envelopes.

## Expected to work

- All nine chip tests of the frozen file and the three model tests, probably within the first three
  firmware versions. The most likely first errors: an off-by-one in the gap between two requests
  (`test_x10_tx_pair_dim`), a wrong flag sense of `waitm.to` or `rxb.nb`, the bit order of the receiver.
- The late flag stays clear: at 1/25 scale a period is 10 instructions, and the plan has at most 7
  between two `twait`.
- Size: 90 to 130 words, one hart.

## Expected not to work, or not covered

- Nothing of the frozen test is expected to fail in the end.
- Not covered, as in the frozen test: line-free check, random delays and priorities, the bytes after
  Extended Code and Extended Data, 50 Hz mains.
- At 1/25 scale the instruction time is 25 times larger against the 50 us limit (50 ticks). A request that
  arrives just before a crossing is handled inside this limit; the target is a worst case of 30 ticks.
- A third report while the host has read nothing (output FIFO full and two bytes pending) is lost.

## Boundary tests planned (`extra/test_x10_tw523_edge.py`)

1. Detect 100 us late at its rising and 0 at its falling transitions (the frozen test has the other way
   round), transmitting.
2. The shortest receive pulse (200 us to 1 ms) with the detect late at one transition only, and a receive
   pulse that stays low for most of the half cycle (the source gives 1 ms as a minimum, no maximum).
3. Requests whose last byte arrives at stepped times around a zero crossing: envelope start stays inside
   0 to 50 us.
4. Exactly 3 cycles between requests, and both start directions; a long Dim run.
5. A host that does not read its FIFO during a transmission; remote codes at the smallest spacing.

## Planted-bug controls planned (firmware copy, one change, test named before the run)

| Copy | Change | Has to fail |
|---|---|---|
| `x10_tw523_bug_gap.pe` | one half cycle less of silence between requests | `test_x10_tx_pair_dim` |
| `x10_tw523_bug_sample.pe` | receive sample at 950 us instead of 550 us | `test_x10_rx_latest` |
| `x10_tw523_bug_early.pe` | receive sample at 150 us | `test_x10_rx_earliest` |
| `x10_tw523_bug_echo.pe` | receiver off while transmitting | `test_x10_echo_differs` |

## Addendum, before any control was run (2026-12-23, after the first two simulations were started)

- One more control: `x10_tw523_bug_block.pe`, the report written with the waiting `txb` instead of `txb.nb`,
  has to fail `test_x10_edge_silent_host` (extra). The other four are as planned; `bug_sample` and
  `bug_early` change the one constant `U_SAMPLE`.
- The boundary tests are in `extra/test_x10_tw523_edge.py`, the copies are made by
  `extra/make_controls_x10_tw523.py`, which names the test of each copy.

## Second addendum (2026-12-23 02:42 UTC, while the control `bug_block` was running)

Reading `test_x10_edge_silent_host` again: with three pairs the third report falls due after the last block,
so a firmware that waits there has no envelope left to spoil and the control is expected to pass, which
means that the test is too weak. The third request is now three blocks of Dim, whose report falls due
before the last block. The run of the control on the first version of the test goes on, to show it; then
the good firmware and the control are both run on the new version, where the control has to fail.
