# Preregistration, blind round 4, pick mbus

Written before the first simulation.

- Start: 2026-12-23 00:52:25 UTC (`date -u`).
- Tests: commit `e942ea3d7ef93a5f88e3437c577f036fd57e4a9c` (`TEST_COMMIT`), `frozen/test_mbus.py` and `frozen/mbus_model.py`.
- Limit: 8 hours.

## Read

- `run`, `frozen/test_mbus.py`, `frozen/mbus_model.py`, all of both.
- `read/README.md`, `read/isa3.md`, `read/peasm_header.txt`, `read/tb.v`, `read/Makefile`, `read/Bench_of_test.py`, `read/ws2812_uart_of_test_su_chip.py`, all.
- `read/architecture.md`: up to and with the section on the predictive launcher and the pin contention flags. `read/tickgen.md`: all but its end. `read/pblock.md`: the headings only, since the plan does not use the Protocol Block.
- `source/MBDOC48.PDF` (text made with pdftotext into `out/`): p.14 to 33, 35, 45, 46, 56 (6.7.2), 70 (8.1), and a search for pause, idle, bit time, collision and alarm in the rest.

## Plan

One hart (hart 0), no Protocol Block, no tick generator.

- Timer: a bit is 2604 units, a unit is 2^n ticks (`tpre`): n = 0 for 9600, 2 for 2400, 5 for 300 Baud, and 1, 3, 4 for 4800, 1200, 600. The bit is 64 ppm short at every rate, 0.0007 bit over a character.
- Receiver: start edge with `waitp`, every bit sampled once in its middle. Start, parity and stop bit of each character are checked (p.26).
- Telegrams: short frame, and long and control frame followed by the L field to their end with all the checks of p.26. After a whole telegram a new one may start at once. After any fault the firmware waits for 10 bit times of mark, which cannot occur inside a telegram (9 is the longest run of ones), and 10 is under the 11 of the first idle time of the tests. The same wait comes at the start.
- A pause of more than 10.5 bit times inside a telegram ends it (p.21: no pauses).
- Answer: 12.5 bit times after the end of the last stop bit (p.25: 11 to 330 + 50 ms). A space on the line in the first 11.5 of them cancels the answer and is read as the first character of a new telegram.
- SND_NKE (40h) gets E5h. REQ_UD2 gets RSP_UD with FCB 0 or 1, and also with FCV = 0 (4Bh, 6Bh), since p.23 and p.27 describe a REQ_UD2 with FCV cleared; Table 1 does not list it. Own address and 254 are answered, always with the own address (p.30).
- Not planned, optional in p.26: SND_UD, REQ_UD1, secondary addressing, change of the bit rate by telegram, collision detection. The slave stays silent on them.

## Expected

- Will pass: all tests of `frozen/test_mbus.py`, about 120 words, one hart. Most likely first failures: what `waitp.to` leaves in the timer (the firmware loads the timer anew before each one), the direction in which `shin.lsb` shifts, the 11 bit times of mark before the first telegram.
- User data: 96 bytes at most with `DATA_W` at 0xA0 to 0xFF. 252 bytes (L = 255, the largest long frame) should work with `MB_DATA` = 0x20 and the first 128 bytes written with FRAME_W; a boundary test will show it.
- Will not be there: the optional functions above.

## Boundary tests planned (`extra/test_mbus_edge.py`)

Largest long frame in both directions (252 user data bytes); 600, 1200, 4800 Baud; slave addresses 0 and 1, requests to 251 and 252; a telegram straight after the answer and straight after a telegram to another slave; a repeat 11 bit times after a telegram that was cut off; every single fault in every character of a short frame; faults in a long frame that holds a telegram to this slave; a character more than the telegram; a start of the harts in the middle of a telegram; a break on the line; a master whose bit rate is off (own figure, the source gives none).

## Planted bugs and the frozen test each one must fail

| Bug, one place of the firmware changed | Must fail |
|---|---|
| `parity`: the parity bit is not checked | `test_mbus_faults` |
| `stopbit`: the stop bit is not checked | `test_mbus_faults` |
| `early`: the answer comes 3 bit times earlier (9.5) | `test_mbus_snd_nke` |
| `addr255`: 255 is taken as the test address in place of 254 | `test_mbus_addresses` |
| `nofollow`: a long frame is not followed by its L field, the next character is taken as a start character | `test_mbus_foreign_telegram` |
| `nopause`: no time limit inside a telegram | `test_mbus_repeat_after_time_limit` |
| `lfield`: L is the number of user data bytes + 2 | `test_mbus_rsp_fixed` |
