# Tests of `amiga_kbd`, fourth blind round

Written before any firmware of this protocol existed. Files: `test/amiga_kbd_model.py` (keyboard model, computer model, checks of the wires) and `test/test_amiga_kbd.py` (scenarios and tests).

## Source

Commodore-Amiga, *Amiga Hardware Reference Manual*, Third Edition, August 1991, ISBN 0-201-56776-8: Appendix G "Keyboard Interface", pp. 357 to 364, and "The Keyboard", p. 251. Read from the scan at archive.org; the appendix was read a second time in the hypertext edition of the Amiga Developer CD 2.1, whose time values are the same. Both are in `docs/sources.tsv`.

| Value | Source | In the tests |
|---|---|---|
| Bit order 6-5-4-3-2-1-0-7 | p. 357 | `ORDER` |
| High = 0, low = 1 on KDAT | p. 358 | `clock_bit`, `Computer.run` |
| KDAT set about 20 us before KCLK low, KCLK low about 20 us, KDAT kept about 20 us, about 60 us per bit | p. 358 | `T_SETUP`, `T_LOW`, `T_HOLD`, each +-2 us |
| Data taken at the rising edge of KCLK | p. 251 | `Computer.run` |
| Handshake pulse: the keyboard detects 1 us or more; the computer gives 85 us | p. 357; "at least 85" p. 251 | `HS_DETECT`, `HS_SOFTWARE` |
| 143 ms from the last clock without a handshake, then a 1, again every 143 ms | p. 359 | `TIMEOUT_MS` |
| Lost sync `$F9`, then the garbled code again | p. 359 | `transmit` |
| Power-up: only 1 bits before sync, at most eight; no `$F9`; `$FD`, held keys, `$FE` | p. 360 | `power_up` |

## Tests, and the behaviour of a correct chip that passes each

| Test | Role of the chip | It passes because the chip |
|---|---|---|
| `test_amiga_kbd_keyboard_codes` | keyboard | puts every code on KDAT in the order 6-5-4-3-2-1-0-7, 1 as low, set 20 us before a 20 us KCLK pulse and held 20 us after it, and releases KDAT at the end. |
| `test_amiga_kbd_keyboard_handshake` | keyboard | notices a 1 us handshake at any moment after it has released KDAT behind its last bit and an 85 us one that begins while the last bit is on the line, and starts the next code only after KDAT is high again. |
| `test_amiga_kbd_keyboard_late_handshake` | keyboard | sends nothing while it waits and accepts a handshake 0.1 ms before the time-out ends. |
| `test_amiga_kbd_keyboard_resync` | keyboard | without a handshake clocks out single 1 bits one time-out apart until one comes, then sends `$F9`, the same code again and the next code. |
| `test_amiga_kbd_keyboard_power_up` | keyboard | sends only 1 bits until the first handshake (here the eighth clock), then `$FD`, the held keys, `$FE` and the waiting code, with no `$F9`. |
| `test_amiga_kbd_keyboard_real_timeout` | keyboard | waits 143 ms, not less and at most 5 % more, with the constant of its own file. |
| `test_amiga_kbd_computer_codes` | computer | takes a bit at each KCLK pulse, low as 1, gives the host the code with its bits back in place, and pulls KDAT low for at least 85 us after every eighth bit and at no other time. |
| `test_amiga_kbd_computer_timing` | computer | follows KCLK and not a fixed bit time (bit cells 10 % short and long), and is ready for the next code 1 us after its handshake ends. |
| `test_amiga_kbd_computer_resync` | computer | gives no handshake for an incomplete character, keeps its bits, ends it with the keyboard's 1 bits, and then receives `$F9` and the repeated code. |
| `test_amiga_kbd_computer_power_up` | computer | handshakes the eighth clock it sees, for eight 1 bits and for the rest of a broken-off character, and then receives the power-up stream and a code. |
| `test_amiga_kbd_computer_real_timeout` | computer | still holds 7 bits of a character after 143 ms and ends the character with the 1 bit that comes then. |
| `test_amiga_kbd_model_examples` | none | (no chip) the keyboard model gives the two printed diagrams of p. 358, `$35` and `$B5`. |
| `test_amiga_kbd_model_pair` | none | (no chip) each model, in the chip's place, passes all scenarios of its side against the other model, with time-outs of 1, 2 and 143 ms. |
| `test_amiga_kbd_model_faults` | none | (no chip) each of 31 planted faults of the models makes the scenario named for it fail. |

In all chip tests the chip also never drives KCLK or KDAT high (p. 357), and, as the computer, never pulls KCLK (p. 357). The late flag at the end is a rule of this repository (`test/README.md`), not of the source.

The time-out is shortened to 1 or 2 ms in every chip test except the two `real_timeout` ones, to keep the simulation time down.

## External judge

`judge_rules_blind3.md` lists `amiga_kbd` under "no decoder": the judge is `none`, and the task is judged by these models and the negative controls. For a waveform or a board capture, the signals and expected values are:

| Signal | Simulation (`tb`) | Meaning |
|---|---|---|
| KCLK | `p0` (chip's own part: `uio_oe[0]`, `uio_out[0]`) | a bit is taken at the rising edge |
| KDAT | `p1` (chip's own part: `uio_oe[1]`, `uio_out[1]`) | low = 1; between characters a low pulse is the handshake |

KDAT at the eight rising edges of KCLK, H = high, L = low, first sent first:

| Code | Bits sent | KDAT |
|---|---|---|
| `35` | 01101010 | HLLHLHLH |
| `B5` | 01101011 | HLLHLHLL |
| `62` | 11000100 | LLHHHLHH |
| `E2` | 11000101 | LLHHHLHL |
| `00` | 00000000 | HHHHHHHH |
| `80` | 00000001 | HHHHHHHL |
| `44` | 10001000 | LHHHLHHH |
| `C4` | 10001001 | LHHHLHHL |
| `59` | 10110010 | LHLLHHLH |
| `D9` | 10110011 | LHLLHHLL |
| `E7` | 11001111 | LLHHLLLL |
| `78` | 11110000 | LLLLHHHH |
| `01` | 00000010 | HHHHHHLH |
| `81` | 00000011 | HHHHHHLL |
| `60` | 11000000 | LLHHHHHH |
| `63` | 11000110 | LLHHHLLH |
| `F9` | 11110011 | LLLLHHLL |
| `FD` | 11111011 | LLLLLHLL |
| `FE` | 11111101 | LLLLLLHL |

What is on the wires in each test; `1` is a single clock with KDAT low, `x*` a code of which two clocks (one in `real_timeout`) are lost: missed by the computer model in the keyboard tests, absent from KCLK in the computer tests.

| Test | On the wires | Characters the computer has |
|---|---|---|
| `keyboard_codes` | 1 FD FE 35 B5 62 E2 00 80 44 59 E7 78 | FF, then the codes |
| `keyboard_handshake` | 1 FD FE 35 B5 44 C4 59 D9 01 81 | FF, then the codes |
| `keyboard_late_handshake` | 1 FD FE 44 C4 35 | FF, then the codes |
| `keyboard_resync` | 1 FD FE 59 35* 1 1 F9 35 B5 | FF FD FE 59 AD F9 35 B5 |
| `keyboard_power_up` | 1 1 1 1 1 1 1 1 FD 60 63 FE 35 | FF FD 60 63 FE 35 |
| `keyboard_real_timeout` | 1 FD FE 35* 1 F9 35 | FF FD FE B2 F9 35 |
| `computer_codes` | 35 B5 62 E2 00 80 44 59 E7 78 | the same |
| `computer_timing` | 35 D9, four times | the same |
| `computer_resync` | 59 35* 1 1 F9 35 B5 | 59 AD F9 35 B5 |
| `computer_power_up` | 1 (eight times) FD FE, five bits of B5, 1 1 1 FD 60 FE 35 | FF FD FE B7 FD 60 FE 35 |
| `computer_real_timeout` | 35* 1 F9 35 | B2 F9 35 |

In the keyboard tests, except `power_up`, the computer model starts with seven 1 bits already in its register, so that one clock ends its first character (`FF`).

## Where the source leaves room, and the reading used

1. "About 20 microseconds" has no tolerance (p. 358). The chip as the keyboard may be 2 us off; the keyboard model is run at 18, 20 and 22 us.
2. "Last clock of the transmission" (p. 359) can be the falling or the rising edge of the last KCLK pulse. The chip as the keyboard must not start the resync bit earlier than 143 ms after the falling edge; the handshake that must still be accepted comes 0.1 ms before the end, counted from the rising edge. A chip that counts from either edge passes.
3. No upper limit is given for the start of the resync bit. The tests allow 5 %, and at least 1 ms with the shortened time-outs.
4. The handshake may begin "when the computer has received the eighth bit" (p. 357), which is the rising edge of KCLK (p. 251), while the keyboard still holds the last bit for 20 us. A pulse of 85 us that begins 2 us after that edge is therefore valid, also when the last bit is a 1 and KDAT shows no falling edge. Pulses of 1 us are only given after the keyboard has released KDAT, because before that they cannot always be seen on the line.
5. Two values are given for the handshake, 1 us and 85 us (p. 357). The chip as the keyboard must take 1 us; the chip as the computer must give 85 us.
6. The source gives no gap between the end of the handshake and the next code, only that both lines are high (p. 357) and that the pulse goes "low then high" (p. 251). The keyboard model uses 50 us, and 1 us in `computer_timing`.
7. The start of the first 1 bit after power-up is not given; the self-test comes first (p. 360). It is not checked beyond the time limit of the test.
8. How a glitch puts the two sides out of sync is not described (p. 359). The tests lose KCLK pulses, which is the case the text explains: the keyboard has finished and the computer is in the middle of a code. A lost handshake for `$F9` itself is not tested, because the text does not say what is repeated then.
9. Who makes `$FD` and `$FE` is a choice of the test interface: the chip does, and the host names the held keys.

Not tested: Reset Warning and Hard Reset (p. 361; "You cannot rely on this feature for all Amigas", and not in the task row), the self-test and `$FC` (p. 360), the Caps Lock LED (p. 359), the key matrix (p. 362) and the type-ahead buffer (p. 251).
