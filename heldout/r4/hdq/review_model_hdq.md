# Review of the tests and models of `hdq` (fourth blind round)

Reviewer: a session other than the one that wrote the tests (sub3), 2026-12-23. Files read: `test/hdq_model.py`, `test/test_hdq.py`, `test/test_hdq_model.py`, against `GATE/blind4_20261222/sources/hdq/`: `slua408a.pdf` (TI SLUA408A, the source of the pick) and `bq2019.pdf` (TI SLUS465E, used for the value of the R/W bit only). Figure 1 of SLUA408A was measured on a 600 dpi rendering.

## 1. Values against the source

| Item | Source | Source value | Tests | Verdict |
|---|---|---|---|---|
| Wire | SLUA408A p.1 | single wire, open drain, passive pull-up | `Bus` (released, never high); `_open_drain` watches the chip's `uio_oe`/`uio_out` | same |
| Command | p.1 | 7-bit address first, R/W bit last; LSB first for command and data | `command`, `lsb_first`; faults MSB first (host and device), last address bit ignored | same |
| R/W value | not in words in SLUA408A; SLUS465E p.14 "A 1 indicates a write command"; SLUA408A Figure 1 | read = 0, write = 1 | `Side.WRITE = 1` | same. Figure 1 measured: after the break (260 px wide) the lows are 55, 157, 157, 157, 150, 62, 62 px (narrow, four wide, two narrow: address 1 0 0 0 0 1 1 LSB first = 0x61), then 158 px (R/W, wide = 0), then wide lows for the data (0x00). SLUS465E Figure 3 (read of OFR, command 73h) also has bit 7 = 0 |
| Write / read | p.1 | write: store the next 8 bits; read: output 8 bits | `HdqDevice._low`, `_respond` | same |
| Response time | p.1 | t(RSPS) from the fall of the R/W bit to the fall of the first data bit | `_response` measures RSPS from `t_fall` of the R/W bit; `test_hdq_model_source` checks it on Figure 1 | same |
| Gaps between host bits | p.1, p.5 | the line may stay high indefinitely between bits (address, and data of a write) | `test_hdq_device_gaps` (3 ms inside the address, before and inside the data) | same |
| Break | p.2; Table 1 | engine reset when held low longer than t(B) min 190 us; next communication after t(BR) min 40 us | device takes a low >= 190 us as a break; host breaks of 190 us and t(BR) 40 us in the corner tests; faults 189 us and 39 us | same, see 2 |
| Break in a communication | p.2 | resets the engine, also in the middle | `test_hdq_device_break`: in a command, after 7 data bits of a write, before the first data bit, in the high and in the low part of a response bit; faults "break does not clear", "stores early", "answers on" | same |
| t(HW1) | Table 1 | min 32 (bq2019, bq262x0), 17 (bq26500), 0.5 (bq26501, bq270x0); max 50 (All) | 32 to 50 | chosen, see 2 |
| t(HW0) | Table 1, note 3 | min 100 (bq2019, bq262x0, bq26500) or 86 (bq26501, bq270x0); max 145 | 100 to 145 | chosen, see 2 |
| t(CYCH) | Table 1 | min 190 (All) | 190 or more; fault 189 | same (SLUS465E prints "190 ns", a misprint; SLUA408A has 190 us) |
| t(DW1), t(DW0) | Table 1 | 32 to 50, 80 to 145 (All) | same windows, both ends tested (corners and faults 31, 51, 79, 146) | same |
| t(CYCD) | Table 1, note 4 | 190 to 250 (All but bq2650x), 260 max for bq2650x | chip as device 190 to 250; chip as host waits up to 260 (corner "bq2650x cycle"); faults 189, 251, host giving up at 255 | same, see 2 |
| t(RSPS) | Table 1 | 190 to 320 | same; faults 189, 321 and a host giving up at 300 | same |
| UART host | p.5, p.6 | 57,600 baud, 11 bits = 190.9 us; 0xFE low 34.6 us = 1, 0xC0 low 121.5 us = 0; above 0xF8 is 1 | `UART_*`, `uart_rule`; default host bit times; `test_hdq_model_source` checks the numbers | same. Within the DW1 and DW0 windows `uart_rule` always agrees with the window, so it adds no limit of its own |

SLUS465E's timing table (p.5) has the same limits as the bq2019 column of SLUA408A Table 1.

## 2. The readings the test session asked to look at, and other choices

- R/W: read 0, write 1. Correct, from two places (SLUS465E text and Figure 3, and the widths in SLUA408A Figure 1).
- A low of exactly 190 us is a break. Correct: SLUA408A gives 190 us as the minimum break time t(B) (Table 1) and SLUS465E says a break is detected for "a time tB or greater". A device that needs more than 190 us would not meet t(B) min; the fault "break taken from 200 us on" is caught. Lows between 145 and 190 us are neither bit nor break in the source and are not sent by the tests.
- Limits that differ between parts: the chip as host must keep the limits that suit every part of Table 1 (t(HW1) min 32 us, the width note 1 recommends; t(HW0) min 100 us, which note 3 says suits the 86 us parts too); the chip as device must keep the "All" limits (t(CYCD) max 250, not 260); the chip as host must accept the widest device (bq2650x, 260 us per bit). These are the strictest for what the chip sends and the widest for what it receives, so a chip that passes works with every part of the table. What is left out (host lows below 32 us and spikes, notes 1 and 2; t(HW0) of 86 us received, note 3; HDQ16) is stated in the header with the reason.
- Every communication starts with a break (p.2 "most robust design practice"): asked of the chip as host, and the device model reports a host bit without a break before the communication. Stricter than "can", but it is the practice the source recommends, and it is stated.
- Host interface (FIFO bytes, 0x00/0x01 status, registers in core 0's data memory at 0x00 and 0xA0): chosen for the test, consistent.

## 3. "Passes when the chip ..." against the code

All docstrings match what the cases check: `host_write` (break, recovery, R/W 1, LSB first, every low and cycle in Table 1, no other low: a further low without a break is reported by the device model), `host_read`, `host_read_corners` (1 up to 50 us, 0 from 80 us, RSPS 190 to 320, 190 to 260 us per bit), `host_no_response` (0x01, then a break before the next read), `device_read`, `device_write` (`finish_device` compares all 128 registers), `device_host_corners` (32 to 50, 100 to 145, break of 190 us, ready 40 us after), `device_gaps`, `device_break`.

## 4. Runs

`test_hdq_model.py` was run on a copy of the tree (Icarus Verilog 11.0, cocotb 2.0.1): `test_hdq_model_source` PASS (Figure 1 drawn as nWWWWnn W WWWWWWWW, the UART numbers), `test_hdq_model_sides` PASS (every case of `test_hdq.py` with a model in the chip's place), `test_hdq_model_faults` PASS (38 of 38 planted faults caught).

Not a fix, a remark: `test_hdq_model_faults` counts a fault as caught when its case fails for any reason; the faults of the other picks also check the failure message. The 38 failures were not checked one by one for their reason in this review.

SHA-256 (first 16 hex digits) of the files reviewed: `test/hdq_model.py` dfe0eecd34b72af7, `test/test_hdq.py` 93e5e9c2322edb00, `test/test_hdq_model.py` 70f02c30bdcdc54b. (SLUS465E: the W/R definition is on p.14, Figure 3 with command 73h on p.13.)

REVIEW PASS
