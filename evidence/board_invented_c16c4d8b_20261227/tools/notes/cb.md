<!-- inv_cb 파트너의 메모: 규격서에서 고른 해석, 일부러 넣는 실수, 허용 폭, 실행 기록 -->
# cb: notes of the partner's author

Written from `specs/cb/spec.md` and `specs/cb/example.py` alone. Files: `g474/inv_cb.c`, `lists/cb.py`, `judge/cb.py`.
The meaning of the `x` and `r` lines is told at the top of `g474/inv_cb.c`. One exchange is one request of the partner, with the commands
that the computer gives before it and the reports that follow.

**The number in `go`:** the shortest frame needs 23 to 28 ms, a frame with 60 data bytes about 430 ms. An exchange with an answer cannot be
shorter than about 55 ms, so the 50 ms of INTERFACE.md section 5 are not possible here. By the lists `good 300` takes at most 40 s and
`faults 200` at most 24 s: give `go 45` (`SECONDS_GO=45` in the co-simulation). The program ends by itself after its last exchange.

## 1. Readings of the text

| No. | Text | Question | Reading |
|---|---|---|---|
| 1 | section 1, "gap ... from the last rising edge", "330 to 370 us" | The rise of a wire that is let go is slow. Where does the gap begin? | At the moment at which the wire is seen high, 0.1 to 0.2 us after it was let go. The judge allows 0.15 us for it. |
| 2 | section 1, "a good request may have up to 40 us between falling edges inside a burst and 110 us from one burst to the next" | Is 110 us counted from fall to fall? | Yes: the sentences before it count falling edges only ("at least 100 us after the previous one"). |
| 3 | section 4, "T of a frame is the whole number of ms from the reference event to the first falling edge of that frame" | Which T does the partner send before its first reset? | FFFF, as in example 1: "The partner had no reference event yet". |
| 4 | section 4, "may differ by 1 plus 0.1 % of the value, counted from the true time in ms or from its whole number" | Which range is right for a true time of x ms? | From floor(x) - 1 - 0.1 % to x + 1 + 0.1 %. |
| 5 | section 4, "latest good request with C = 0x80" | Does a wrong request with C = 0x80 set the reference event? Does a good one without an answer? | The wrong one does not (section 7: "leaves ... the time count unchanged"), the good one does: it is good "when it has no error of section 7". The lists hold both. |
| 6 | section 4, "T stops at 0xFFFF and stays there" | Is it tested? | No: it needs 65.5 s without a reset. The lists reach about 9 s. |
| 7 | section 5, "The node ignores REQ from 100 us after that request edge until 1.0 ms after the last falling edge of its answer" | Can the partner test it? | Yes, by breaking its own rules (kind `noise`): falling edges on REQ from 102 us after the request on, up to 995 us after the answer; REQ low during the whole answer; REQ repeats the answer edge by edge. The exchange has to go on as if nothing had happened. |
| 8 | section 5, "ignores ... until 1.0 ms after the last falling edge ... Then it is idle", and the partner's rules (2 ms, 4 ms) | What if the next request comes after 1.0 ms, but before the partner's rules allow it? | The node is idle, and "a request starts with a falling edge on REQ while the node is idle": it has to take it (kind `quick`, 1005 us and more). |
| 9 | section 6, "Command bytes sent during a frame act once idle" (R21), "each within 1.2 ms after it was sent or the node became idle" | How does the computer hit a frame without seeing the wires? When does such a command act? | It gives the next command when the `52` report has come: the answer is on the wires for 23 ms or more after that. Such commands are 8 bytes long at most, so they fit into a short queue. The first one acts at most 1.0 + 1.2 ms after the answer's last falling edge; for every further one 1.2 ms more are given to the node. So the next request comes 2.25 ms after the answer or later. |
| 10 | section 6, "If a request starts in the middle of a command, the node keeps the part already taken and goes on when idle again" | What does such a request get? | After `41`: no answer, for "taking the byte 41 removes any loaded answer". After `46` alone: the answer with the fault that was armed before, for "a command acts when its last byte is taken". |
| 11 | section 7, "at the end mark, or when a 513th bit burst is over" | A frame of 65 bytes with an end mark: which error? | 4, found at the 513th bit; the rest is ignored. |
| 12 | section 7, "A wire that stays low gives one falling edge, hence error 1" | And if it stays low in the last pulse of a bit in the frame? | That burst is right, and no falling edge comes for 1.0 ms: error 2. |
| 13 | section 7, "Among errors found at the end mark, the lowest number wins" | 31 bits: fewer than 4 bytes, and no multiple of 8 | Error 3. In the same way 3 bytes with a wrong K or a wrong C give 4, and a wrong C with a wrong K gives 5. |
| 14 | sections 5 and 6, times of the reports | Can they be judged? | Not by the microcontroller, and the computer's log only knows when the PC looked. Contents and order are judged, times are not. |

## 2. The lists

Every range of the text is used with both of its ends in turn, then with two values between them. The partner's own times:

| Time | Text | Used | Why not to the last 0.1 us |
|---|---|---|---|
| period | 27.5 to 28.1 us | 27.64 to 27.96 | the microcontroller's own falling edges come up to 0.1 us early or late |
| low | 13.4 to 14.4 us | 13.45 to 14.05 | the same, and the wire rises 0.1 to 0.2 us after it was let go |
| gap | 330 to 370 us | 330.4 to 369.8 | the same |
| pause after an answer | at least 2 ms | from 2001 us | |
| pause after a request without an answer | at least 4 ms | from 4001 us | |

The two periods of a line come in turn in each burst, the two gaps after even and odd bits: both at one end, both at the other end, one of
each, or two values between. The computer needs time for its commands: 26 to 33 ms, longer for long ones, and at least 18 ms more than it needs when more than four bytes
wait (13 to 20 ms until the first development run on the board, in which the computer was held for up to 15.1 ms; changed by the harness author at the director's wish,
in place since 08:58 on 27 December); short commands may wait in the
queue (reading 9).

`good`: right requests on right commands. The first request comes without a loaded answer, the second before the first reference event
(T = FFFF), the third resets the time count. Then one of four requests of each kind has C = 80; in the last quarter of the list there is no
reset, so the time count gets large. Data lengths: 0 to 3 bytes in most frames, 4 to 60 bytes in one of 25, every second one of them 60, for
requests and answers alike; all lengths in both directions would need 25 s more. Of ten exchanges: five with an answer; two with an answer
that has a wanted fault (`46 01`, `02`, `03`; after one of three a second `46` with 0, 1, 2 or 3 replaces the first) and then the same answer
again without it; one without an answer, or with an armed fault that has to wait; one with two loads of which the second counts; one in the
middle of a command (after `41`, after `41 n`, before the last byte, anywhere, or after `46`).

`faults`: half of the exchanges are right ones as above (40 of 100 when n is 100). The others come at least five times each when n is 100 or
more. With n = 200 every sort of each kind comes at least once; this was counted for 20 seeds, and so were the first values of the ranges.

| Kind | Sorts | What is wrong | Report by the text |
|---|---|---|---|
| burst | 12 | a burst of 9, 15, 21, 27, 45, 51 (these come first), then 1, 18, 36, 52 to 71 or another wrong number of periods, as the first, the last or any bit, or as the end mark (45 and 51 always) | `45 01` |
| no end | 4 | no end mark: after all bits, after some whole bytes, after one bit, after any bit | `45 02` |
| odd bits | 4 | the end mark after 33 bits, after 31 bits, or after another number that is not a multiple of 8 | `45 03` |
| size | 7 | an end mark alone; 1, 2 or 3 bytes with a right K; 3 bytes with a wrong K or a wrong C; 65 bytes | `45 04` |
| check | 4 | K with all bits, the lowest, the highest or any bits changed | `45 05` |
| control | 9 | C with one wrong bit (each of the seven), any other wrong C, a wrong C with a wrong K; K is right in the others | `45 06`; `45 05` with the wrong K |
| stuck | 2 | REQ stays low for 2 to 21 ms: in the first pulse of all, or in the last pulse of a bit | `45 01`; `45 02` |
| bad command | 15 | 61, 255 or another number of bytes above 60 in a load; a fault of 4, 41, FF or another number above 3; the first byte 00, 40, 42, 45, 47, 61, FF or another unknown one. The request after it shows what is loaded and armed | `3F x` |
| loose | 5 | right for a receiver, but outside the sender's limits: 10 and 14, 22 and 26 periods, end marks of 46 and 50; 39.85 us from fall to fall; bursts 110 us and 998 us after the last falling edge | `52`, and the answer |
| noise | 8 | REQ moves while the node must not look at it (reading 7): it is low from 102 us after the request until 1.5 ms after the answer; it repeats the answer; pulses after the answer, the first at 102 or the last at 995 us; pulses after the request in the same way, with an answer and without one | as without the noise |
| wrong T | 4 | T = 0000, FFFF, 8000 or any other in the request: "The node does not check the T of a request. It reports it." | `52` with that T, and the answer |
| quick | 6 | the request comes 1005 to 1500 us after the last falling edge of the exchange before (reading 8): after an answer, after a good request without one, after an interrupted command, after a wrong burst, after a frame without an end, after a wrong check | as any other request |

After one of three wrong requests more pulses follow, the last one 995 us after the frame: the node has to ignore them. In front of half of
the wrong requests an answer is loaded, in front of one of four a fault is armed: the next right requests show that both are still there.

## 3. What the judge checks

The replies to all commands and the reports of all requests, byte for byte and in order; T in `52` is what the partner sent, T in `53` is
what the partner read. The answer burst for burst: every bit with exactly 12 or 24 periods, 18 in the first one with fault 3, the end mark
with 48 or none with fault 2, K right or inverted with fault 1. The time count of the answer. That there is no answer where none is allowed
and that ANS is high in the pauses, in the first ms after `go` and during every request (all but 1 us before each edge of REQ is watched).

Times of the node, in us. LOOK = 0.10: a change is noted 0 to 14 ticks (0 to 0.1 us) late. RISE = 0.15: ANS is let go, not driven high, and
is seen high 0.1 to 0.2 us later.

| Name | Limits of the text | Widening |
|---|---|---|
| period (fall to fall) | 27.5 to 28.1 | LOOK |
| low | 13.4 to 14.4 | LOOK, above RISE |
| gap (last rise to next fall) | 330 to 370 | below RISE, above LOOK |
| turn (the request's last fall to the answer's first one) | 1200 to 1800 | 0.15; the time of the partner's own fall is known to 0.1 |

`T_minus_ms` in the line of the judge: T of the answers minus the true time in ms, smallest and largest.

## 4. Runs

All in the co-simulation (`SECONDS_GO=45 sim/run.sh`, slope 100 ns), the chip with its real program. Before the first of them the files were
tested only against a model of the node of my own, written from the text as well. In that model 30 mistakes can be switched on, one at a time;
`faults 7 200` shows each of them, and passes without them (05:30 to 05:43).

| Start (27 Dec) | Run | Result | Folder in `sim/runs/` |
|---|---|---|---|
| 05:20:06, **first complete run** | cb good a1 20 | PASS, 20 of 20 right, 56304 times, 0 outside, 16 answers | cb_good_a1_20_1227_052006 |
| 05:25:09, first run of the fault list | cb faults a1 20 | PASS, 20 of 20 right, faulty 10/10, 36276 times, 0 outside, 12 answers | cb_faults_a1_20_1227_052509 |
| 05:29:23 | cb good b2 300 | PASS, 300 of 300 right, 536052 times, 0 outside, 255 answers, 33.4 s of simulated time | cb_good_b2_300_1227_052923 |
| 06:16:49 | cb faults c3 200 | PASS, 200 of 200 right, faulty 100/100, 262776 times, 0 outside, 118 answers, 20.8 s of simulated time | cb_faults_c3_200_1227_061649 |

The same `cb faults c3 200` had been started at 05:39:37 with `sim/run_lm.sh` too (cb_faults_c3_200_1227_053937). That simulation was still on its way
when the run of 06:16:49 had passed, so I stopped it at 06:51. Its folder holds no result, neither right nor wrong.
