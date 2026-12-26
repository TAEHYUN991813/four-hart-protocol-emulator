# Review of the FourDrop tests (inv_q1)

2026-12-26 10:28 KST

**Result: not ready to freeze.** Seven changes are needed (section 2). The most important one is 2.1: a test asks for more than the text, so a right chip can fail it. Bit order, column order, check bytes, start values of the node and both examples agree with the text. 14 statements have no test or only a part of one (section 3). I recommend tests for three of them before the freeze.

## 1. The text, sentence by sentence

L = line of `spec.md`, P = `partner_inv_q1.py`, N = `node_inv_q1.py` (the node model), T = `test_inv_q1.py`, S = `selftalk_inv_q1.py`. Times are in us. "Agrees" means that I compared the number, the order or the rule itself, not only that a line exists.

### Wires and pulses (sections 1 and 2)

| Statement | Line | Result |
|---|---|---|
| L3: the node never starts an exchange | P91, P215, P298, P431 | agrees: outside its own turn the node may pull no wire |
| L13: five wires D0 to D3 and A | T12, P80-82, N69 | agrees; P0 to P4 are the choice of the test, the text names no pins |
| L13, R1: neither side drives high | P105-106, P135, T58 | **weaker than the text**: the watch reads the drivers only when a wire changes its level and after 1 us without a change (P113-114). See 2.3 |
| L13: at rest all five wires are released | P91, P213, P215, P298 | agrees |
| L13: the sender drives D0 to D3, the receiver drives A | P195, P255, P111-112 | agrees |
| L17: Dk low means the value k | P40, P192, P264-267; N170, N181, N233 | agrees |
| L22, R2: A low 0.5 to 10 after step 1 | P203; N72 | agrees, with 0.03 for the 20 ns grid of the chip (P18) |
| L23, R3: Dk released 0.5 to 10 after step 2 | P280; N73. The partner's own step: P83, P206, T167 (10), T172 (0.5) | agrees |
| L24, R2: A released 0.5 to 10 after step 3 | P212; N72. The partner's own step: P84, P288, T167, T172 | agrees |
| L26, R4: next step 1 is 0.5 to 20 after step 4 and at least 2 after step 1 | P294; N73, N231. The partner's own step: P189, T167 (20) | agrees. The "at least 2" part cannot fail by itself: four steps of 0.5 or more already make 2. Harmless |
| L28: the sender holds Dk, and only Dk, until A is low | P275-277, P111-112, P263-266 | agrees |
| L28: the receiver reads the D wires between steps 1 and 2 | N169-170; P230 | agrees; no test changes a D wire after step 2 (questions.md 7) |
| L28: A stays low until Dk is released | P207-209 with T167 (10) and T173 (44.5) | agrees |

### Frames (section 3)

| Statement | Line | Result |
|---|---|---|
| L32: header, 0 to 64 payload bytes, check byte | P56-59, P66; T119 (64), T117 (65), T237 (0) | agrees |
| L34, R6: bits 1-0, 3-2, 5-4, 7-6, parity; 2 x upper + lower | P40, P308; N55, N230 | agrees, compared with my own code for all 256 bytes |
| L34: parity pulse D0 or D1, exclusive or of the eight bits | P34-35, P309; N23-24, N230 | agrees |
| L36, R7: check byte over header and payload, with its own parity | P49-53, P59, P311; N27-31, N50, N229 | agrees |
| L38-44: header 00/01, 02/03, 04/05, bits 7-3 are 0 | P66-69, P318, P321, P327; N43-45, N82, N190-192 | agrees |
| L48, R8, R9: table of 4 columns, row by row in, column by column out; header and check byte stay | P43-46, P58-59, P336-338; N18-20, N195-197, N227 | agrees, compared with my own table for 0 to 64 bytes |
| L50, R5: a pause under 90 is inside the frame | T173 (89 before four pulses, also before the last); N74, N182 | agrees |
| L50, R5: a pause over 110 is the end | T162-165 (150.5) | agrees; 150 is the shortest pause that the text allows here |
| L50: no pulse after a pause of 90 to 110 | P294 (the node: 20 at most); P21, T173 (the partner: 89 or 150.5) | agrees |
| L50: t0 is the last step 4 | P214, P297; N184, N241 | agrees |
| L50: a new frame only after all five wires were high for 150 or more | P325 (150), P21 (150.5); N144 | agrees after a frame; not tested when a wire was low in between. See 3.11 |

### Wire faults (section 4)

| Statement | Line | Result |
|---|---|---|
| L56: the receiver gives up 45 to 55 after step 2 | P219 with T194 (all four wires); N176 | agrees |
| L56: the sender gives up 45 to 55 after step 1 | P270 with T206; N234 | agrees |
| L56: the sender gives up 45 to 55 after step 3 | P283-284 with T201; N238 | agrees; not visible on the wires, so only the report and the silence show it |
| L56: a change within 45 is accepted | T173 (step 3 at 44.5), T174 and T178 (steps 2 and 4 at 44.5) | agrees |
| L57: two or more D wires low together | T72-78 (all 11 sets), P226-237; N171 | agrees |
| L58: the reply cannot begin in time because a wire is low | T80-86; N141-142, N145-146 | agrees for the reply to a new request; not for a repeat or a send by the timer. See 3.11 |
| L60: releases all its wires, drops the frame | P221, P232-233, P272, P284 | agrees (12 after step 1 for doubled wires: 10 to read them and 2) |
| L60: ignores the wires until all five have been high for 100 | P239-246, T70, T77; N76, N126-132 | **looser than the text**: the D wire falls after 85, not just before 100. See 2.5. Only D wires are tried, never A. See 3.6 |
| L60: t0 of such a frame is the moment all five became high | P223, P236, P271, P286; N161 | agrees, but no test can tell it from the moment of the fault. See 3.4 |
| L60: a dropped reply counts as one send | T201, T206-208; N226 | agrees |

### Exchange (section 5)

| Statement | Line | Result |
|---|---|---|
| L65, R10: reply with the same s, begun 150 to 600 after t0 | P325, P332; N77, N153 | agrees |
| L66: acknowledge 150 to 1000 after t0 of the reply | P21, P320-323 | agrees (150.5) |
| L68: open until the acknowledge, a new request or giving up | T209, T219-251 | agrees |
| L70: the partner repeats 1000 to 1500 after t0 | P511 (1000.5) | agrees |
| L70: no repeat after a pulse of the reply | T202, T205, T232, T235, T299 do repeat then | allowed: L72 says what the node does with any repeat. The other partner rules (four sends, 100 ms of silence) bind only the partner |
| L72: with no exchange open every request is new | T228-230, T151, T209; N198, N205 | agrees |
| L72, R19: the other s closes the old exchange first | T173-176, T237-240, T343-351; N202-204 | agrees |
| L72, R15: a repeat is not reported, its payload is ignored, reply again after 150 to 600 | T202-206, T231-234; N198-201 | agrees |
| L72: no fifth reply to a repeat | T235-236 (610); N201 | agrees |
| L74: the reply payload is fixed for a new request, else nothing | T288, T300; N206-208 | agrees; the moment itself is not tested. See 3.8 |
| L74: a repeated reply is identical | P514, T201, T203, T206, T300 | agrees for sends 2 and 3. See 3.9 |
| L74, R18: only a good acknowledge with the right s closes | T142-150, T224-227; N191-194 | agrees |
| L74: wrong s, or nothing open: no report | T219-223, T224-227 | agrees |
| L76, R16: sends again 2.8 to 3.3 ms after t0 of the last frame | P514 (after a good reply), T200-201 (after a bad frame); N78, N155 | agrees; only once in a row. See 3.1 and 3.7 |
| L76: a D wire going low stops the timer | none | **not tested**. See 3.2 |
| L76, R17: after four sends it gives up, 83, the payload is discarded | T206-209; N216-219 | agrees |
| L78: a planned reply is cancelled and not counted | T243-251, P181-202; N137-140 | agrees, but a node that begins its reply before 150.5 skips this part. See 3.5 |

### Bad frames (section 6)

| Statement | Line | Result |
|---|---|---|
| L82: every pulse is acknowledged, then the frame is judged | P203-212 in all bad frames, also of 67 bytes | agrees |
| L82: one code, the first that applies: 04, 03, 01, 02 | T112 (03 before 01), T134 (01 before 02), P62-72; N38-51 | agrees; both functions give the code of my own version for 200000 random frames |
| L85, R13: every condition of 03 | T106-117 | agrees: 1, 5, 11 to 14 pulses, 67 bytes (nothing longer, see 3.13), D2, D3, each of the bits 7 to 3, kinds 1 and 3, acknowledge with payload |
| L86, R11: parity | T130-133 | agrees: header, payload and check byte |
| L87, R12: check byte | T135-136 | agrees |
| L89: no answer, nothing changes, the timer starts again | T141-150, T200-201; N185-188 | agrees |

### Computer side and start values (sections 7 and 8)

| Statement | Line | Result |
|---|---|---|
| L95: `01 N p1 ... pN`, N from 01 to 40 | P415, P507 (1), T102 and T119 (64); N270-275 | agrees |
| L97: takes a command only with no exchange open and no payload waiting | T331-342; N265-266 | agrees for "no payload waiting"; "no exchange open" is not visible in any test (questions.md 4). See 3.10 |
| L97: a command already begun may finish at any time | T285-304 | **asks for more than the text** at T303. See 2.1 |
| L97, R21: complete with its last byte, used by one exchange | T288, T295, T139, T151, T209; N208, N275 | agrees after an acknowledge and after 83; not tested after a new request. See 3.3 |
| L97: the wires never wait for the computer | T286-290 | agrees (questions.md 3) |
| L97: 1 ms before the first pulse is early enough | P406, P419 | agrees, except at T303 |
| L99, R22: 85 for another command byte, for 01 00 and for N above 40; the next N bytes are discarded | T262-268, T271-274; N267-273 | agrees, 65 bytes are counted exactly. After `01 FF` the test ends too early. See 2.7 |
| L101: reports in the order of their causes | P364-380 | agrees |
| L105: 81 after 90 to 500 and before the first reply pulse | P384-386, P362; N204, N220-221 | agrees with 60 for the link (see 3.14). Above 16 bytes the test gives 8 more for each byte and drops "before the reply" (questions.md 2): the link needs it |
| L106: 82 c, c is 00 if no send had begun | T150, T175, T239 (04), T248 (00); N212 | **looser than the text** at T91, which also takes 01. See 2.4 |
| L107: 83 after 2.8 to 3.8 ms | T208; N217 | agrees |
| L108: 84 e, 90 to 500 after t0, code 04 0 to 500 after the fault | P355, P390; N160, N187 | agrees |
| L109: 85 within 500 of the wrong byte | T263-265, T271-273; N279 | agrees |
| L111: 82 before 81; a repeat and an ignored acknowledge give no report | T239-240, T175-176, T204, T234, T223 | agrees |
| L115: start values, 100 us of high wires after power-up | T47-70, T219-223; N88-91, N135 | agrees: no exchange, no payload and no report are open at the start |

### Statements R1 to R22 and examples (sections 9 and 10)

| Statement | Line | Result |
|---|---|---|
| L119-140: R1 to R22 | as above | each one is used by at least one chip test. R1 has the gap of 2.3 |
| L144-186: example 1 | P448-467, P495-502 | agrees: I worked out the 4 check bytes, the column orders and all pulses of both examples from section 3. The text, its tables and the copies in the partner are the same |
| L188-251: example 2 | P468-492, P505-516 | agrees, with the damaged parity pulse in byte 3 and the repeat after 1000.5 |

## 2. What has to change before the freeze

The most important first. I saw every one of these in a run, not only in the code. The changes work in copies of the tests (section 4).

**2.1 T303 (with T297): the test asks for more than the text.**
The last two bytes of a command come while an exchange is open. questions.md 9 says that the node may leave them in the queue until the exchange is over. But `loaded(load)` counts the 1 ms of L97 from the moment the bytes entered the queue, in the middle of the exchange. L97 gives the node 1 ms "with the node free to take it", so this 1 ms begins when the exchange is over. The test leaves only 40 to 480 us between the end of the exchange and the next request, depending on the speed of the node. A node that needs 900 us for these two bytes keeps to the text and fails: "R21 (the command took long): the payload of the reply on the wires is nothing, not A1 B2 C3 D4". One that needs 300 us passes.
Change: T301 `free = await p.acknowledge(1) + 110` (the frame has ended by then), T303 `await p.silent(max(await load, free) + 1000)`.
L97 can also be read the other way: a node is always free to take the rest of a command that has begun. Then the test is right, but questions.md 9 must no longer allow the node to leave the bytes. The change in the test is simpler and makes no check weaker.

**2.2 P261: a wait without an end.**
`receive()` leaves its loop only when the node pauses. Nothing counts the pulses, so the test never ends if the reply of the node never ends. In my run test_example_1 was still receiving after 73 ms of simulated time, when my own limit of 240 s stopped it. I do not know whether `./run` has such a limit.
Change: after P262, fail when `i == 330`. A frame has 66 bytes at most (L32).

**2.3 P113-114: the check of R1 misses short pulses.**
The watch looks at the drivers of the node only when a wire changes its level, and after 1 us without a change. A node that drives a wire high while it is high anyway changes no level. A node that drives A high for 0.4 us before every A low passes all 11 tests. L13 and R1 say that the node never drives high.
Change: in `start()` (T16-18) also watch the drivers: wait for a change of `uio_oe` or `uio_out`, then `ReadOnly()`, then fail if `driven()` is 1 on one of the five pins. T57-59 reads the drivers in a similar way.

**2.4 T91: looser than the text.**
The test takes `82 00` and `82 01`. L106 says "00 if none had begun", and here none had begun. L60 counts only a frame "that the node was sending". questions.md 1 reads it the same way, and S68 asks for 00. Today a node that counts a reply which never began passes all 11 tests.
Change: `[0x82, 0]`.

**2.5 P239, P242 and N287: looser than the text.**
L60 and L115 say 100 us, but `noise()` pulls the wire low after 85. A node that listens again after 90 us passes all 11 tests. The "fastest" node of the model listens after 95, though it is meant to keep to the text (N284). The self-talk does not show it, because only the slowest node gets the noise.
Change: `at=98` in P239 and 99 in P242, and `high=100` in N287.

**2.6 S129: a wrong start value (self-talk only).**
The time of the second report counts from a `now()` that is read after the first report was taken. Both reports can come together, and then `82 01` is there before its own start. It passes today only because the request has 3 bytes: with 4 or 8 bytes the same lines fail on right nodes ("came -2 us after its cause").
Change: `free = now()` once before S128, and `free` in both lines, as in T291-293.

**2.7 T274-275: the test ends too early.**
After `01 FF` the test sends three of the 255 bytes to discard and ends 60 us later (P429). L109 gives a wrong `85` up to 500 us. A node that discards nothing after `01 FF` and hands its reports over after 400 us passes all 11 tests. With quick reports the same node is caught.
Change: before `end()` in T275, `await p.silent(now() + 500)`.

Two checks can never fail, but do no harm: P339-340 (P301-338 have already compared everything) and "at least 2 us" in P294 (four steps of 0.5 us or more always make 2).

## 3. Statements that no test checks

"Passes" means: I made a node that breaks only this statement, and all 11 chip tests passed on it. A scene is a small test in `work/sim/review_scenes.py`. It uses only functions that the partner has now. Four right nodes (text, slowest, fastest, random steps) pass all 13 scenes, and the wrong nodes fail in the scene of their row. I ran the scenes only on my own bench (section 4).

I recommend tests for 3.1 to 3.3 before the freeze. They are rules of the normal exchange, and a chip can easily get them wrong. Scenes 7, 1 and 3 can be copied.

| | Statement | What is missing | Scene |
|---|---|---|---|
| 3.1 | L76, R16, R17: the timer starts again after every reply | A node that does not start the timer again after its second or a later whole reply passes. The plain case is missing: the partner is gone, four whole replies come, then 83. T201 and T206 cut the later replies off, and after the others a repeat, an acknowledge or a new request comes first | 7 |
| 3.2 | L76: any D wire going low stops the timer | A node that begins its reply in the middle of a frame, because its 3 ms are over, passes. No test has a frame on the wires at that time | 1, 5 |
| 3.3 | L97, R21: the payload is used by one exchange | A node that keeps the payload when a new request closes the exchange passes. In all these exchanges the reply was empty | 3 |
| 3.4 | L60: t0 of a faulty frame is the moment all five wires became high | A node that takes the moment of the fault passes. Where the timer is tested after a fault (T206-208), both are the same moment | 2 |
| 3.5 | L78: a planned reply is cancelled and not counted | Only T243 tries it, and a node that begins its reply within 150.5 us skips that part. A bad frame before the reply is never tried: a node that then drops the exchange passes. A frame just before a send by the timer is not tried either (scene 5) | 9 |
| 3.6 | L60: ignore the wires until all *five* are high | A node that looks only at the D wires passes | 8 |
| 3.7 | L76: the timer starts again after any frame | Nodes that do not start it again after an ignored acknowledge, or after a repeat that gets no fifth reply, pass | 12, 13 |
| 3.8 | L74: the payload is fixed when the request is accepted | A node that fixes it when the reply begins passes. No command ends between these two moments. A test can see it only on a node whose reply begins well after `81` | |
| 3.9 | L74: a repeated reply is identical | A node with another payload in its fourth send passes. The tests see only one pulse of a fourth send, or its payload is empty | 7 |
| 3.10 | L97: no command is taken while an exchange is open | A node that takes them passes (questions.md 4). A test could send a command that is longer than the queue of the chip: the rest must stay in `pc.out` until the exchange is over | |
| 3.11 | L50, L58: a wire is low when a reply is due | Tested only for the first reply to a request, with A low until the fault is reported. Not tested: a repeat after such a fault, the timer after it (a node that never sends that reply again passes), a send by the timer while a wire is low, and A released before the reply is due (a node that begins 100 us later, not 150, passes) | 4, 10, 11 |
| 3.12 | L28, L57: two D wires that do not go low together | They always go low in the same moment (questions.md 7) | |
| 3.13 | L85: more than 66 bytes | Only 67 bytes are tried. A node that counts bytes in 8 bits would take 258 bytes for 2 | |
| 3.14 | L105 to L109: the exact limits of the reports | The test gives the link 60 us, so a report that is a little too early or too late can pass. The bench cannot do better | |

Not a gap: a node that takes a pause of 145 us as inside a frame also passes, but no side may begin a pulse at that time (L50). The limits for the partner in L70 (four sends, 100 ms of silence) are not rules for the node.

## 4. How I checked

- `./run selftalk selftalk_inv_q1`: 35 of 35 pass. `./run model test_inv_q1`: 11 of 11 pass (two runs). The only files that I caused in `t/` are the three logs of these runs in `t/out`: `1225T233055Z_selftalk_selftalk_inv_q1.log`, `1225T233055Z_model_test_inv_q1.log` and `1226T010028Z_model_test_inv_q1.log`.
- Both examples: my own script worked out all 8 frames (column order, check bytes, all pulses) from sections 2 and 3 of the text. The text, the copies in the partner and the model give the same.
- Column order for 0 to 64 bytes, pulses and parity for all 256 bytes, and the error codes of 200000 random frames: no difference between the partner, the model and my own version. There is no wrong bit order.
- The 11 chip tests, unchanged, on a small bench of my own (`work/sim`) that can take any node. With the author's node it gives the same results as `./run model`, and the end times differ by 0.2 us in 59 ms.
- 11 right nodes, at the ends of what the text allows: all pass, except the two that need 900 us in 2.1 (one quick, one slow).
- 116 nodes that each break one statement: 97 are caught, 18 pass all 11 tests, and with one the test does not end (2.2). Of the 18, four belong to section 2 (2.3, 2.4, 2.5, 2.7), 13 to section 3, and one cannot be seen from outside (the pause of 145 us).
- The changes of section 2, in copies of the tests (`work/patched`, made by `work/make_patched.py`): 8 right nodes, also the two of 2.1, pass all 11 tests, the wrong nodes of 2.2 to 2.5 and 2.7 are caught, and the self-talk passes 35 of 35. I added 2.7 last and ran it only in `test_commands_of_the_computer`, on three of the right nodes and on the wrong one.

Not checked: the chip, its firmware, and the content of `run`, because they are not on my reading list.
