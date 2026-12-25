# Blind round 4, pick hdq: result

**Result: pass.** All nine frozen tests of `test_hdq` pass in one run with the first version of the firmware. One of the eight planted bugs (D3) was not caught by the frozen test named for it before the first simulation; a boundary test catches it (below and `failures_r4_hdq.md`).

| | |
|---|---|
| Start | 2026-12-23 00:56:59 UTC |
| Pre-registration committed, before the first simulation | `3046c50f` |
| First simulation started | 01:00:33 UTC |
| First time all frozen tests had passed | 02:03:12 UTC, 1 h 6 min after the start; 1 h 3 min of it is the simulation of the one full run |
| Test commit | `48714e5310d13a85e2645b80d7396a88664d4c15` |
| Firmware | `hdq_host.pe` 62 words, `hdq_device.pe` 44 words, 106 together |
| Harts | one (hart 0 of core 0) in each role; no hart 1, no Protocol Block, no tick generator |
| Firmware versions simulated | 1 |

The task sheet names `firmware/hdq.pe`. The frozen test loads `hdq_host.pe` and `hdq_device.pe`, so those two were written and there is no `hdq.pe`.

RTL simulation only (Icarus 11, zero delay). Not run: gate level, core 1, a board, a real HDQ part.

## Frozen tests

`./run sim test_hdq`, 01:00:33 to 02:03:12 UTC: 9 tests, 9 passed. Times of the chip measured on the line by the models, in us:

| Test | Result | Measured (min, max) |
|---|---|---|
| test_hdq_host_write | pass | t(B) 250.16; t(BR) 60.2; t(HW1) 41.12; t(HW0) 122.12; t(CYCH) 200.32, 200.6 |
| test_hdq_host_read | pass | the same, t(HW0) 122.0, 122.12 |
| test_hdq_host_read_corners | pass | the same |
| test_hdq_host_no_response | pass | the same |
| test_hdq_device_read | pass | t(RSPS) 220.33, 220.35; t(DW1) 41.12; t(DW0) 113.16; t(CYCD) 220.36, 220.4 |
| test_hdq_device_write | pass | the same |
| test_hdq_device_host_corners | pass | the same |
| test_hdq_device_gaps | pass | the chip pulls nothing |
| test_hdq_device_break | pass | as test_hdq_device_read; also passed alone at 01:17:51 |

`test_hdq_model` (the two models against each other, the chip in reset; it says nothing about the chip): 3 tests, 3 passed, 38 of 38 model faults caught, 02:45 UTC.

## Boundary tests (`extra/test_hdq_ext.py`)

The models, limits and error checks are those of the frozen files; only the cases are new. Each was run alone, once, and passed.

| Test | What is at the end of its range | Result |
|---|---|---|
| test_hdq_ext_host_cross | 8 of the 16 combinations of t(RSPS) 190/320, t(DW1) 32/50, t(DW0) 80/145, t(CYCD) 190/260; any three of the four take all their combinations | pass |
| test_hdq_ext_host_queue | read, write, read, write queued in the FIFO, slowest device | pass; the break starts 280.6 us after the fall of the last data bit |
| test_hdq_ext_host_stops | device stops after 7, 1, 6, 2, 5, 4 bits, with no good read in between | pass |
| test_hdq_ext_host_line_low | line held low before a read and in the middle of a response (Open HDQ Signal, p. 5) | pass; 0x01 both times, no hang |
| test_hdq_ext_host_late_rise | line rises 4 us late (p. 6): device lows of 54 and 149 us | pass; t(BR) 56.2, t(HW1) 45.12, t(HW0) 126.0 us |
| test_hdq_ext_device_no_break | write, read, write, read after one break, t(CYCH) 190 us | pass |
| test_hdq_ext_device_break_bits | break of 190 us after each of 1 to 15 bits of a write, starting anywhere in the high part | pass |
| test_hdq_ext_device_break_sweep | break starting at 21 points, 1 to 219 us after the fall of the R/W bit, a 1, a 0 and the last bit; next command 40 us after it | pass |
| test_hdq_ext_device_long_gap | 12 ms high inside a command | pass |
| test_hdq_ext_device_late_rise | the chip's own lows end 4 us late | pass; t(DW1) 45.12, t(DW0) 117.16 us |

## Planted bugs (`extra/hdq_controls.py`)

One changed place each. Bug and test were named in the pre-registration, before the first simulation.

| Name | Change | Named test | Outcome |
|---|---|---|---|
| H1 | data bit sampled at 85 us | test_hdq_host_read_corners | fails: 0xFF for 0xB1 at "all minimum" |
| H2 | gives up 300 us after the R/W fall | test_hdq_host_read_corners | fails: 0x01 at "all maximum" |
| H3 | t(BR) 30 us | test_hdq_host_write | fails: t(BR) 30.28 us |
| H4 | a timeout reported as 0x00 | test_hdq_host_no_response | fails: 0x00 when no data bit was sent |
| D1 | host bit sampled at 105 us | test_hdq_device_host_corners | fails: no answer at "all minimum" |
| D2 | a line still low after an own low does not end the response | test_hdq_device_break | fails: line still low after the host's release |
| D3 | a break does not clear the bits of a command | test_hdq_device_break | **not caught**, the test passes |
| D4 | t(CYCD) and t(RSPS) 255 us | test_hdq_device_read | fails: t(CYCD) 255.44 us |

D3 was then run on `test_hdq_ext_device_break_bits`, which had been written before but not named for it: it fails there (no answer to the read at the end). Why the frozen test passes it is in `failures_r4_hdq.md`.

## Against the expectation

- As expected: all nine tests, one hart, under 150 words (106).
- The two points expected to need a second try, `waitp.to` at the end of a period and a break inside a low of the device, worked at once.
- Not expected: the miss of D3.

## Not done

- HDQ16, a 1 shorter than 32 us, spike filtering: the source leaves them to single parts, and they were not planned.
- A write to a line that is held low is not reported: the interface of the test returns nothing for a write.
- Lows between the limits of Table 1 (50 to 100 us and 145 to 190 us from a host, 50 to 80 us from a device) have no defined meaning and were not tested. The firmware splits them at 75 and 167 us (device) and 65 us (host).
