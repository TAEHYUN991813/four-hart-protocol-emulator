# Blind round 4, pick hdq: pre-registration

- Start time: 2026-12-23 00:56:59 UTC (`date -u`). Limit: 8 h.
- Test commit (`TEST_COMMIT`): `48714e5310d13a85e2645b80d7396a88664d4c15`
- Written before the first simulation, 2026-12-23 00:59 UTC.

## What was read

- `read/`: README.md, architecture.md, isa3.md, peasm_header.txt, Makefile, Bench_of_test.py, ws2812_uart_of_test_su_chip.py, tb.v. Not read: pblock.md and tickgen.md (the plan does not use those blocks).
- `source/`: SLUA408A (all), bq2019 SLUS465E (HDQ timing p. 5, communication p. 13 and 14).
- `frozen/`: test_hdq.py, hdq_model.py, test_hdq_model.py. Also `run` and `TEST_COMMIT`.
- The agent harness puts the user's instruction files and a one-line-per-entry memory index into the context at the start. They came unasked; no memory file was opened, and nothing in the index describes HDQ firmware.

## Plan

One hart (hart 0 of core 0) per role, core instructions and the hart timer only: no Protocol Block, no tick generator, no hart 1. Timer unit `tpre 2` = 160 ns, so 1 us = 6.25 units and a 12-bit `tset` reaches 655 us.

The task sheet names `firmware/hdq.pe`; the frozen test loads `firmware/hdq_host.pe` and `firmware/hdq_device.pe`. Those two files are written, since no test loads `hdq.pe`.

| Quantity | Limits (SLUA408A Table 1) | Planned value |
|---|---|---|
| t(B) | 190 us or more | 250 us |
| t(BR) | 40 us or more | 60 us |
| t(HW1), t(HW0) | 32 to 50, 100 to 145 us | 41, 122 us |
| t(CYCH) | 190 us or more; 5 kbit/s at most (p. 1) | 200 us |
| host samples a data bit | 1 up to 50, 0 from 80 us | 65 us after the fall |
| host gives up | t(RSPS) 320, t(CYCD) 260 us (note 4) | 340 us after the R/W fall, 280 us after a data fall |
| device samples a host bit | 1 up to 50, 0 from 100 us | 75 us after the fall |
| device takes a low as a break | 0 up to 145, break from 190 us | still low 167 us after the fall |
| t(DW1), t(DW0) | 32 to 50, 80 to 145 us | 41, 113 us |
| t(RSPS), t(CYCD) | 190 to 320, 190 to 250 us | 220 us both |

Device: while it answers it watches the line in every high part, and after each own low it checks that the line rises before 167 us; any low of the host ends the response, and the next command starts clean after the line is high again.

Host: a line that stays low during a response also ends in the 0x01 report, not in a hang.

## Boundary tests planned (extra/)

Host: all 16 combinations of the ends of t(RSPS), t(DW1), t(DW0), t(CYCD); commands queued in the FIFO without waiting; a device that stops after each of 0 to 7 bits; a line held low; a rise delayed by a few microseconds (p. 6). Device: communications without a break between them (p. 2 calls the break the robust practice, not a rule); a break after every number of bits; a sweep of the start of a break over a whole response bit; delayed rise.

## Planted bugs, named before the first simulation

Each is one changed place in a copy of the firmware; the named frozen test must fail with it.

| Name | File | Change | Must fail |
|---|---|---|---|
| H1 | hdq_host.pe | data bit sampled at 85 us instead of 65 | test_hdq_host_read_corners |
| H2 | hdq_host.pe | gives up 300 us after the R/W fall instead of 340 | test_hdq_host_read_corners |
| H3 | hdq_host.pe | t(BR) 30 us instead of 60 | test_hdq_host_write |
| H4 | hdq_host.pe | reports 0x00 on a timeout | test_hdq_host_no_response |
| D1 | hdq_device.pe | host bit sampled at 105 us instead of 75 | test_hdq_device_host_corners |
| D2 | hdq_device.pe | a line still low after an own low does not end the response | test_hdq_device_break |
| D3 | hdq_device.pe | a break inside a command does not clear the bits received | test_hdq_device_break |
| D4 | hdq_device.pe | t(CYCD) and t(RSPS) 255 us instead of 220 | test_hdq_device_read |

## Expectation

- Will work: all nine frozen tests, one hart, under 150 words for both files together. The bus is slow (5 kbit/s against 40 ns per instruction), so timing room is not a concern.
- Most likely to need a second try: the exact behaviour of `waitp.to` when a period has just ended, and the break that starts inside a low of the device (test_hdq_device_break).
- Not expected to work, and not planned: HDQ16, and hosts with a 1 shorter than 32 us as a specified feature (Table 1 notes 1 and 2 leave them to single parts); filtering of spikes.
