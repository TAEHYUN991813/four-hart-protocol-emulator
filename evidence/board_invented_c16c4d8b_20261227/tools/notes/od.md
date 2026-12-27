<!-- inv_od 상대편 노트: 줄 형식, 잘못의 목록, 규격에서 고른 해석, 실행 기록 -->
# od: notes of the partner author

Written from `specs/od/spec.md` and `specs/od/example.py` alone. Numbers in brackets are sections of the text.

## Files

- `g474/inv_od.c`: the partner. CLK = W0, DATA = W1, both open drain: pulled low or let go, never driven high.
- `lists/od.py`: the lists. Random numbers come from SHA-256 of the seed.
- `judge/od.py`: the judge.

## The line for one exchange

`x <pause us> <first> <data> <seed> <how> <stop> <wait> <more> <check> <form> <bytes> <holds>`

| Field | Meaning |
|---|---|
| pause | from the rise of CLK (ready) to the start mark, 5 us or more |
| first, data | ticks of 1/144 us from the start mark to the first fall (and from the last rise to letting DATA go), and from a fall to the new DATA (0 = another one for each bit) |
| how, stop, wait, more | how the request is sent, see below |
| check | the check byte, 100 (hex) = the right one |
| form, bytes | 0: the payload, coded by the partner; 1: bytes 1 to 15 of the frame as they are |
| holds | four bytes for each hold in the answer: bit (0 = every bit), ticks from its fall to the pull, ticks from its fall to the release (two bytes) |

`how` = 0 the whole frame; 1 stops after `stop` bits with CLK high; 2 stops with CLK low; 3 and 4 one rise comes late, but in time (CLK high or low meanwhile); 5 one rise comes too late and `more` bits follow; 6 the whole frame, but before it CLK, or CLK and DATA, are pulled on the ready bus without a start mark.

`r <k> <flags> <verdict> <bits> <bytes> <pause> <slack> <delay> <first> <ten: smallest and largest of DATA fall, DATA rise, low time, high time, high time after a hold> <off> <pull> <up> <giveup> <longbit> <long> <strays> <idle>`

Times are ticks. `slack` = the least time that the partner had left before one of its own changes. `delay` = start mark of the answer after the last rise of the request. `off` = DATA let go after the last bit. `pull`, `up` = CLK pulled, and let go again. `giveup` = DATA let go after a hold that was too long. `longbit`, `long` = the bit with a high time above 2 us. `idle` = from the last rise of the exchange before to the rise that made the node ready. Verdict: 0 right, 1 wrong check, 2 missing end, 3 wrong length, 4 aborted, 5 rejected, 6 nothing came, 7 the node did not get ready. Flags: 1 DATA low too early, 2 CLK or DATA pulled during the request, 4 DATA moved while CLK was high, 8 DATA moved twice in a bit, 16 list full, 32 the pull of CLK could not be seen because the partner pulled it as well, 64 read bit by bit, 128 CLK was not low after the exchange before, 256 CLK high when the partner let it go after an abort, 512 DATA still low then, 1024 the node was not busy before the first command, 2048 DATA was low between two frames.

## Mistakes in the list `faults`

Half of the exchanges are wrong. The eight kinds come equally often (at least five times each with n = 100), and each goes through its forms in turn.

| Name | What the partner does | Report |
|---|---|---|
| stop | stops after 0 to 127 bits, CLK high | E0 01 |
| low | stops after 0 to 127 bits, CLK low until 16 to 38 us after the last rise, so also over the time at which the node pulls it | E0 01 |
| gap | one rise comes 16 us or more after the one before, then 1 to 6 bits follow | E0 01 |
| check | the right check + 1, one bit wrong, random, FF where 00 is right | E0 02 |
| header | bit 7, bits 6..4, LEN 15 | E0 03 |
| run | a mark with less than two bytes behind it within LEN (the padding would complete it), count 0, count above 64, count 1 or 2 with another value, more than 64 bytes | E0 04 |
| order | wrong check and wrong header, wrong check and wrong run code, wrong header and wrong run code | E0 02, 02, 03 |
| abort | holds CLK for 120 us or more during the answer | 82 04 |

In the other half, at least five each with n = 100: a rise that comes up to 8 us after the one before (`slow`), padding that is not 00 (`padding`), codings that no sender makes but a receiver must take (`coding`: neighbouring runs of one value, uncoded runs), and changes on the ready bus that are no start mark (`noise`).

Besides, at least five each with n = 100: commands with an unknown first byte, N above 64, a wrong F, a payload that needs more than 14 bytes, and two of these at once (the lowest code counts). With n = 200 these ends come for certain: N = 65 and 255, F = 0 and 4, payloads that need 14 and 15 coded bytes, the count 0, a count of 1 or 2 with another value than 7D, a count above 64. The field `faulty` counts the exchanges with a mistake of the partner or with such a command before them.

In both lists: answers without a fault and with F = 1, 2, 3; holds of one bit, of several and of every bit, with releases from 2.0 to 90.0 us after the fall; requests and answers whose right check is 00 or FE; more than half of the loads come when the partner is waiting already, so its start mark comes 5 us after CLK rises; some of them come in pieces; and some loads wait in the queue. Three of ten payloads are at the ends of the run coding: runs of 1, 2, 3, 63 and 64 bytes, of 7D and of others.

## Readings of the text that I had to choose

1. (6) After a gap the node may be holding CLK low while the partner still sends. The partner then lets go and takes the rise of CLK as the end of the rejection. Only the release (40 to 55 us after the last rise that counts) can be judged then.
2. (5.2) "Other changes are ignored" on a ready bus: tested with CLK pulled alone, and with DATA pulled and let go while CLK is low. The partner then waits 5 us again.
3. (5.4) After an abort the partner lets CLK go when its hold ends, 120 to 417 us after the fall. The pull of the node cannot be seen before that, so its time is not judged. After a hold of just 120 us the next load comes later, and CLK must be low when the partner has let it go.
4. (5.4) The node must notice within 120 us that CLK is still low. The judge looks at the time when DATA is let go. If the held bit was a 1, nothing can be seen, and only the report 82 04 tells it.
5. (7.2) F = 03 with a hold of bit 12: the high time counts from the rise after the hold.
6. (7.3) The times of reports towards the computer are not judged: the computer looks every 20 us and can be held for milliseconds. Their order is judged.
7. (5.2) The release of CLK after a command: the earliest time (10 us after the pull) is judged for each exchange. The latest time (300 us) can only be judged roughly, because the partner and the computer have no common clock. The judge takes the partner's time from the last rise of an exchange to the ready bus, less the computer's time from the report of that exchange to the last byte of the next load. This is the time of the report (up to 500 us) and of the release (up to 300 us) together. The middle value of all exchanges must not be above 800 us; it is printed as `report_and_ready_us`.
8. (5.1) While the partner holds bits by hand it looks at DATA only at the rises, so in such an answer the times of DATA are not judged. The other answers show them.

## Widening of the limits in the judge

- 14 ticks (97 ns) on every time that is read, because a change is noted 0 to 14 ticks late; 18 ticks for the rise after a hold.
- 0.2 us where a limit ends with a wire that is let go: it needs 0.1 to 0.2 us to be high, and the text says "at once".
- Times after the partner's own last rise: 4 more ticks, and 0.1 us because the partner counts with a rise time of 0.1 us.

## Coding checked against the examples

The program was run on a bench of my own with the commands and requests of both examples of the text. All four frames were equal to the text bit for bit, and so were the reports.

## First complete run with the chip's program

27 Dec 04:53 to 04:54, seed 0d01, nothing changed before or after it (this paragraph was written at 27 Dec 05:11):

- `od_good_0d01_20_1227_045319`: PASS, 20 of 20 right, 5538 times of the node checked. Answer 7.49 to 7.60 us after the request, long high time 3.71 to 3.78 us, CLK pulled 22.39 to 22.50 us after the answer.
- `od_faults_0d01_20_1227_045347`: PASS, 20 of 20 right, all 16 exchanges with a wanted mistake as the text says, 2818 times checked.

No exchange was wrong, so there was nothing to decide between the two sides.

## Last runs

With the files as they are now:

- `od_good_b094_300_1227_053423`, seed b094: PASS, 300 of 300 right, 80286 times of the node checked, none outside. Answer 7.47 to 7.59 us after the request, low 1.26 to 1.41 us and high 1.15 to 1.29 us as the partner sees them, long high time 3.67 to 3.79 us, CLK pulled 22.38 to 22.53 us after the answer.
- `od_faults_71c6_200_1227_054151`, seed 71c6: PASS, 200 of 200 right, all 156 exchanges with a mistake as the text says, 27752 times checked. Rejection 22.44 to 22.67 us after the last rise and 25.10 to 25.17 us long; the node gave up 110.08 to 110.15 us after the fall.
- `od_good_0d03_20_1227_062827`, seed 0d03: PASS, 20 of 20. The record of its wires (`WAVES=1`) was read by a separate script that uses nothing of the partner: every change of both sides was inside the limits of (5.1) to (5.4); the longest hold was 89.951 us.

Before that, with a list that differed only in the ends of the holds, seed 0d02: `od_good_0d02_20_1227_052414` PASS 20 of 20 and `od_faults_0d02_20_1227_052452` PASS 20 of 20 (15 with a mistake). The same script read the wires of the first of them: every change of both sides was at its place, but one: the partner had let CLK go 90.008 us after a fall, and the text allows 90 (5.4). So the holds of the list now end 8 ticks (56 ns) earlier. The node had served the hold of 90.008 us. Two long runs, seeds b093 and b094, were stopped by me before their end (05:29 for that change of the list, 05:34 because their processor was needed elsewhere); they have no result.

## One change by the harness author after the second development run on the board (27 December, written at 09:48)

In that run (`inv_wires_dev_c16c4d8b_20261227_0901`) 7 of the 20 right exchanges were marked wrong, all for one number: the high time after a hold, 153 ticks at the least, where the judge wants 1.19 us less 18 ticks, which is 153.4. Two things on the partner's side came together:

- `wait_change` takes its first look about 25 ticks after our own release of CLK, but the wire is high after 14. So the high time was counted some 11 ticks too short.
- The input of the FPGA sees the slow rise of CLK earlier than the microcontroller does, so the node starts its count earlier. The simulation had one moment for both sides until then.

`by_hand` now calls `wires_free_rise` after a hold: it lets CLK go, takes eight looks at fixed distances, and notes the rise to 2 ticks. Nothing else in the program changed. The text, the list, the judge and its limits are as before. In the simulation with the real machine code of this program and with the earlier view of the FPGA (20 ns after the release, 108 ns for the microcontroller), seed d8fd5eb0, 20 exchanges: 14 right and 1.03 to 1.12 us before the change, 20 right and 1.17 to 1.19 us after it.

## What only the board can show

- The real rise of CLK and DATA with their resistors. All limits that end with a rise depend on it.
- The exact cost of my own code from the flash: the start mark 5 us after CLK rises, and the pull 200 to 600 ns after a fall.
- Crosstalk between the two wires while one of them is only held by its resistor.
