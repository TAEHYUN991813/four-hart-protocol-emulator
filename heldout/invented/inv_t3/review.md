# Review of the tests of inv_t3 (SlotCall) before the freeze

Three things have to change, all small: two in `tests/partner_inv_t3.py`, one in `tests/test_inv_t3.py` (part 2). Every number, order,
start value and bit order of the text is otherwise used as it is written, and both examples of the text are right.

Letters for the lines: **p** = tests/partner_inv_t3.py (partner and judge), **n** = tests/node_inv_t3.py (node model),
**t** = tests/test_inv_t3.py (tests on the chip), **s** = tests/selftalk_inv_t3.py (the two models). Times are in us.
I read spec.md, questions.md, tests/ and read/. I changed nothing outside review/; `./run` wrote its own logs in out/.

## 1. The text, sentence by sentence

| Statement | Lines | Result |
|---|---|---|
| **Section 1** | | |
| The node requests, the partner asks to be clocked, a good response is the acknowledgement | n226-243, p735-745, p594-614 | agrees |
| Bytes on the wire most significant bit first | n145, n175, p251, p552, p754 | agrees |
| The check takes each byte least significant bit first | n121, p43-44 | agrees |
| Only the node starts exchanges; the partner's sign starts nothing | p494-502; signs in idle time at t117, t200, t215 | agrees |
| A reset frame comes before the next data frame after the node gives up | n245, n254, p511, p628; t119-136 | agrees |
| **Section 2** | | |
| CLK, FRM, DO are driven high or low by the node, high at rest | n82-83, p401-403, p447-448, p475, p586; t52-56, t69 | agrees |
| DI is pulled low or released by the partner only | p769-770; the node must not drive it: p404-405, p756-757 | agrees; looked at every 5 us and at each CLK rise of a response |
| Times without a unit are in us | p25, n16 | agrees |
| **Section 3** | | |
| Period 1.6, slot 16: eight periods, then two with CLK high | n22-24: 8 x 0.8 + 7 x 0.8 + 4.0 = 16.0 | agrees; no limit of its own (question 1) |
| FRM fall to first CLK fall 1.8 to 2.2 | n21, p492, p523 | agrees |
| CLK low 700 to 900 ns | n22, p529, p531 | agrees |
| CLK high 700 to 900 ns between two pulses of a byte | n23, p525, p544 | agrees |
| CLK high 3.8 to 4.2 between two bytes | n24, n167, p527, p546 | agrees |
| Last CLK rise to FRM rise 1.5 to 1.7 | n25, n171, p540, p588 | agrees |
| The receiver takes each bit at the CLK rise, high bit first | n153-161, p534, p679 | agrees |
| DO: next bit 200 to 400 ns after each CLK fall, held until the next | n26, n146-147, p574-580 | agrees |
| DO goes high 700 to 900 ns after the last CLK rise | n27, n169-170, p541-542, p571-573, p589 | agrees |
| The partner looks at DO from 200 ns before to 200 ns after the rise | p534 with p576-580: one move only, 200 to 400 after the fall | agrees |
| The node ignores DI during the request | p687-690, used at t119, t126, t129, t252 | agrees |
| DI: next bit 200 to 500 ns after each CLK fall | p110 (350), p767; t252 (200 and 500), t274; s142 | agrees |
| DI is held until the next CLK fall | p767 | agrees; `narrow` (p758-765) departs on purpose, questions.md says so |
| DI is released 200 to 1000 ns after the FRM rise | p110 (600), p661; t125 (350), t252 (200 and 1000), t274; s149 | agrees |
| The node looks at DI from 100 ns before to 100 ns after the rise | n28, n153-161; p758-765: the bit stands from 500 after the fall to 120 after the rise | agrees, 20 ns to spare |
| **Section 4** | | |
| The call comes 5 to 100 after the FRM rise, or not at all | p110 (10), p728-729; t86-87, t92, t273; s154 | agrees; 118.95 at t86-87 is later than this partner may call, see remark 2 |
| FRM falls 4 to 10 after the call, then clocking as in section 3 | n29, n207, p478-480, p492, p744 | agrees |
| The call is held until the first CLK fall, then bit 7 of the first byte | p740, p761, p767 | agrees |
| No CLK fall 20 after the call: released, by 21 | p741 (20.5), p747-750; s259-264 | agrees |
| A call up to 119 is in time | n30, p593, p742; t86-87 (118.95) | agrees |
| No fall by 121: the attempt has failed, FRM stays high | n30, p592, p616-619; t86-87 (121.1) | agrees |
| Between 119 and 121 either | p111 forbids such a call in a test | agrees |
| **Section 5** | | |
| CTL: S bit 7, Z bit 6, M bit 5, bits 4 to 0 zero | p28, p516, p67-70, p718-724; n18, n185-195 | agrees |
| LEN 0 to 64; payload in the order given | p53, p155, n126, n357; t171-179 (64 and 0) | agrees |
| CHK high: bits 7 to 4 zero, 3 to 0 = check bits 11 to 8; CHK low = bits 7 to 0 | p54, n127 | agrees |
| The frame ends after LEN + 4 slots | n166, p62, p491, p520-521, p586-587 | agrees |
| Request: M = 0; reset frame CTL 40, LEN 0; data frame Z = 0 | p516, p552; n256, n260 | agrees |
| The response repeats S and Z; reset response LEN 0 | p718, p724, p732; judged at p66-72 and n192-196 | agrees |
| **Section 6** | | |
| Polynomial 0x86D, 12 bits; start 0xFFF; bit 0 first; t = bit 11 XOR b, shift, XOR; nothing at the end | p41-48, n118-123 | agrees; both equal my own long division on 3000 random messages |
| 00 02 48 69 gives 0x4A8, sent 04 A8 | s34, t36 | agrees; my own result is 0x4A8 |
| **Section 7** | | |
| "In step" is false at power-up | n76, p277 | agrees |
| Start: not before the last byte, 100 after the last FRM rise | n283, p437-439, p503-506 | agrees; the byte counts from its beginning, up to 7 looser (question 5) |
| Start: not before 5 after the end of a node sign | n284, p439, p505; aimed at by t221 | the limit agrees; **t221 misses the sign on a chip: change 3** |
| Start: at most 200 after the latest of byte, 100 after the FRM rise, previous report | n285-289, p438, p411-413, p507-509 | agrees; + 7 for the byte (question 5), no limit while a report is due (question 8) |
| Reset first if not in step; then in step, S = 0, data frame | n254-260, p511, p604-606 | agrees |
| The data frame comes 100 to 300 after the reset response | n32, n259, p607-608 | agrees |
| The reset fails: the command is dropped and reported | n245-250, p627-629; t114-133 | agrees |
| Up to four attempts with identical bytes | n214, n218, p486, p512, p623; bytes p548-558 | agrees |
| F: the deadline, or the response's FRM rise | n227, n230, p592-593, p597-598, p619 | agrees |
| The next attempt comes 100 to 200 after F | n31, n221, p592 (219 to 321 after the FRM rise), p597, p624 | the limits agree; **p726-727 and p796-799 ask for more: change 1** |
| Judging 1: LEN above 64 ends after slot 1 with the usual end, cause 03 | n166, n171, n180-181, p60-61, p521, p540, p588; t114, t119, t129, t157 | agrees |
| Judging 2: wrong check or CHK high bits 7 to 4, cause 02 | n182, n190-191, p62-65; t119, t154 (all four bits) | agrees |
| Judging 3: S, Z, bits 4 to 0, reset response with LEN, cause 03 | n192-196, p66-72; t114-130, t149-157 | agrees |
| In this order | p60-72; t122-123 (check and S wrong gives 02) | agrees |
| No call is cause 01 | n227, p619; t114, t157 | agrees |
| S is inverted after a good response to a data frame | n260-261, p612; t95 | agrees |
| After the fourth failure not in step; the cause of the fourth is reported | n245-248, p627-628; t133, t160 | agrees |
| Partner: no call if LEN above 64, wrong check, CHK high bits, CTL bits 5 to 0, reset with S or LEN, FRM too early, FRM low for 10, another CLK fall, CLK high for 20 | p681-685, p698-712; s218-233 | agrees, all nine |
| Partner: a reset forgets S; same S is a repeat, byte for byte; else hand on once and build; at power-up no S | p269, p717-724; s234-237, s257 | agrees |
| **Section 8** | | |
| A sign is low for 3.6 to 4.4 while FRM is high | n34, n271-276, p458, p467, p786, s146 | agrees |
| Counted: 3.6 to 4.4. Not counted: below 2, above 8 | n316-326, p668, p801-807; t71 (1.9), t73 (8.1), p799 (9.0), t117 (4.4), t200 (3.6) | agrees |
| Only a pulse wholly inside an FRM-high time counts | n321-323, p654, p667, p804; t119-129 | agrees |
| Node: a sign 950 to 1050 after the later of FRM rise and last sign start; after power-up too | n33, n264, n272, p275, p426-429, p463-465 | agrees; the window of power-up is 55 wide (question 4) |
| No sign during an exchange, which ends with its last attempt | p461-462, p613, p628 | agrees |
| A command that waits for bytes does not stop the signs | p424-429; t174, t218-221 | agrees |
| Partner: a sign 450 to 550 after an FRM rise or node sign, else 950 to 1050 after its own; none while FRM is low | p772-783, p790; s153-163 | agrees |
| Both timers advance only while FRM is high and start at zero | n133-134, n174, n332, p271, p280, p354-358, p397, p637 | agrees |
| Node timer: zero after each counted sign and at each good response's FRM rise | n231-232, n326, p600, p807 | agrees |
| At 3400 to 3600 the node reports 4C | n35, n329-334, p638-644 | agrees |
| Partner timer: zero after each counted node sign and correct request; at 3500 it notes a miss | p397-398, p669, p714; s245-254 | agrees |
| M = 1 once in the next newly built response, reset too; a repeat keeps its M | p715, p718-724, p731-733; s249-258 | agrees |
| Each timer reports once, and again only after a return to zero | n332-335, p206-211, p638-645; t75-76, t201 | agrees |
| Exchanges go on as usual | - | no test on the chip: part 3, b |
| **Section 9** | | |
| 53, n, n bytes | n345-367, p146-160 | agrees |
| n above 64: the n bytes are discarded, 42 | n357-365, p155-156, p178-180; t197-205 | agrees |
| Another first byte is discarded by itself, 42 | n346-350, p151-153; t193-196 | agrees |
| Neither touches the wires | p499-500 | agrees |
| Causes: 52 and 4D at the response's FRM rise, 46 at the fourth F, 4C at 3500, 42 at the last byte | p180, p603, p611, p619, p627, p638-644 | agrees |
| Complete between the cause and 1000 later | p195-203, p220-223 | agrees; + 60 for the link (question 7), from the moment the computer reads again (question 6) |
| The bytes of a report stay together | p183-190, p218-219 | agrees |
| 4D before the 52 of the same response, and before the data frame's outcome | p602-611; t45, t240 | agrees |
| 4C may come between any two reports | p206-212 | agrees |
| A successful reset is not reported otherwise | p215-216 | agrees |
| **Section 10** | | |
| Example 1: four tables, the computer's bytes, S becomes 1 | t33-37, t43 (CTL 80), s43-48 | agrees; I worked out all hex values, bits, slot counts and field names |
| Example 2: four tables, 0x2B6 against 0x3AD, cause 02, 4D then 52 01 3C | t38-45, s35, s49-56 | agrees, worked out in the same way |
| **Section 11** | | |
| R1, R2, R3, R4, R5 | p401-405, p447-448, p475-476; p492, p523-546, p573-590; p527, p555-556; p520-521, p586-587; p551-565 | agree |
| R6, R7 | p559-560; p564, p605, p612, t95 | agree |
| R8, R9, R10, R11 | p478, p744; p592, p624; p557-558, p597; p500-502, p623, t101-104 | agree, apart from change 1 |
| R12, R13, R14, R15 | p627; p511, p560; p520-521, p540; p66-68 | agree |
| R16, R17, R18, R20 | p611; p180, p500; p424-429, p456-467, p473-474; p602-603 | agree |
| R19: once, 3400 to 4600 after the last zero | p199-211, p631-649: 3400 to 3600 + 1000 + 60 | agrees; a last zero by a good response is never used: part 3, a |
| R21, R22 | p705-712, p719-720; s218-237, s257, t285 | agree; they are rules of the partner |

Limits that are wider than in the text, all harmless: 1 ns at both ends (p391, p464); a 4C after a return to zero may come up to 200 late
(p193, the window keeps the 3600 of the old count); see also the notes in the table. Limits that are tighter than the text, both stated in
questions.md: DO must stay high during a response (p569-570, question 2); reports other than 4C come in the order of their causes (p217-219,
question 8).

Judge lines that never speak first: p221 and p223 (p216 and p197 are earlier), p475-476, p376 (only when both models share the wires). They
repeat other lines, so nothing is lost. All 94 named faults of the node model are caught by the tests on the chip in style `middle`. In style
`late` four pass (`early 4C`, `early start`, `loses reports`, `starts late`), because that style hides them, not because of the judge.

## 2. What has to change before the freeze

**Change 1. The pulse of `Plan(bump=True)` can become a call. p726-727 and p796-797, used at t122, t126 and t129.**
A test asks for more than the text. The pulse is planned at the distance that the node needed the last time, and `_bump` only asks whether FRM
is high. The text lets each attempt come 219 to 321 after the FRM rise, whatever the one before did. If the next attempt comes more than about
66 (59 to 73) sooner than the last one, its reset request is over already when the pulse begins. Then DI falls just after the *new* FRM rise,
where it is a call, and the judge blames a correct node for R8 or R9, or the end of the pulse damages the partner's own response.
`_call` has the guard that is missing here (p736).
Proof with ./run and the node model of tests/: `INV_STYLE=6 ./run model test_inv_t3 four_failures` fails with "R8: from the partner's call to the FRM
fall: 0.84 us". The last distance was 304.6, the new one 237.2.
Random correct nodes: 6 of 100 seeds of the node model and 13 of 160 of my own node fail, all in `four_failures`. With the change none does.
A program with steady delays will not meet this. One whose waiting times vary by more than about 60 will, sooner or later.

```python
727            self._at(t + self.gap - 2 * US, lambda: self._bump(t))
796    def _bump(self, rose):
797        if self.lv[FRM] and self.frm_rose == rose:          # not after the next request: there it would be a call
```

**Change 2. A wait without an end. p415, with p170-172.**
Reading 9 of questions.md promises that a test gives up when a byte has waited for 2000. The condition contains `waits(self.desk.said)`, and
that is true as long as the last byte of a bad command has not been sent. So the limit is switched off in the very case that needs it: a node
that stops taking bytes inside the 65 or 255 bytes of `bad_commands` (t197-204), while its signs and its timer go on. My node with this fault
was still waiting after 300 ms of simulated time. With the change the test ends at 5.6 ms and names section 9.

```python
415        if self.pc.out and not self.desk.held and not self.desk.want and not self.desk.miss and came is None and \
```

**Change 3. A check that cannot fail once the program needs 8 or more to start. t220-221 in `slow_computer`.**
The last byte shall arrive 1 after the start of a node sign. This is the only place that aims at "5 after the end of a node sign". The aim uses
the first period, and that one contains the time that the program needs before its timer starts (the comment in t221 says so). The byte comes too
late by just this time, and the sign lasts only 4.0. I gave my node a set-up time and one fault:

| Set-up time of the program | FRM falls inside the sign | FRM falls 0.2 after the sign |
|---|---|---|
| 0 to 2.5 | caught | caught |
| 3 to 7.5 | passes | caught |
| 8 to 50 | passes | passes |

I do not know the set-up time of the real program; question 4 allows up to about 50. With the change both faults are caught at every set-up time
from 0 to 50, and a correct node passes.

```python
220    await p.until(lambda: p.sign1 > 0)
       first = p.sign1
       await p.until(lambda: p.sign1 > first)                  # the first period has the start of the program in it, the second has not
221    await p.byte_at(0x33, p.sign0 + p.period + 1 * US)      # during the next sign
```

`review/fixed/` has copies of both files with these three changes and nothing else. They lose nothing: the self-talk passes, and all 94 named
faults are still caught, none by fewer tests than before.

Remarks for questions.md, no change of a test:

1. Reading 9 says that any speed is right, but reading 5 counts the start from the arrival at the chip. A correct node that needs 40 for each
   byte passes everything, with 60 it fails `shortest_and_longest`, with 120 nine of the eleven tests. Better: "any speed that keeps the limits
   of section 7".
2. The list of what the partner does on purpose names the calls at 121.1. It should also name those at 118.95 (t86-87), because the partner of
   the text does not call after 100.

## 3. Statements that no test checks

A node with exactly this fault passes all eleven tests on the chip. I tried it with my own node, one steady and six random ones, unless noted, and
with change 1 in place, so that its false alarms do not blur the result.

| | Section and statement | Fault that passes | Cheap place for it |
|---|---|---|---|
| a | 8, R19: the timer runs again from a good response on | after a good response there is never a 4C again until the partner signs | end of `random_commands`: wait for a 4C (O1) |
| b | 8: exchanges go on as usual after a 4C | 4C ends "in step", the next command starts with a reset | the same place: one more command (O1) |
| c | 7: only a fourth failure ends "in step" | M = 1 in a data response ends it | `missed_sign`: a second command (O2) |
| d | the same | a bad command ends it | `bad_commands`: a bad byte between two good commands (O3) |
| e | 7: a failure drops only its own command | the commands that wait are dropped too | `wrong_responses`: give the next command at once (O4) |
| f | 9: 4D of a reset response, 1000 after that response | the 4D waits for the data frame's outcome (2 of 6 random nodes are caught) | `wrong_responses`: M = 1 in the reset response (O5) |
| g | 7: bits 4 to 0 of CTL in a reset response | they are not looked at | `four_failures`: `ctl(0x10)` in place of the last `ctl(0x40)` (O6) |
| h | 9: the bytes of a report stay together | a 4C that falls due cuts into a report that waits | `slow_computer`: no partner signs, hold for 3700 (O7) |
| i | 8: a good reset response returns the timer to zero | it does not | - |
| j | 8: a partner sign counts while a report waits for the computer | it does not | - |
| k | 9: long commands one after the other | a buffer of 100 bytes overflows | - |
| l | 9: a report that waits while the next response arrives | both share one buffer (4 of 6 random nodes are caught, the steady one is not) | - |

`review/more/test_inv_t3.py` is a copy with change 3 and the additions O1 to O7. On it the faults a to h are all caught (by the steady node and by
three of three random ones), and correct nodes pass (seven styles of the node model, 40 random nodes of mine). For i to l,
`review/scenes_inv_t3.py` has a scene each: correct nodes pass (336 of 336 runs), and the steady node with the fault is caught. I would take O1
at least: R19 is a numbered statement, and a partner that dies after a good exchange is the usual way to a 4C.

Not checked, and rightly so:

- left open in questions.md: a 42 during an exchange (question 5), DI low at the FRM rise or a call before 5 (question 10), pulses of 2 to 3.6
  and 4.4 to 8, calls between 119 and 121;
- the partner's own rules (section 7 "Partner rules", its call, its signs, its timer, R21, R22): only in the self-talk, because the chip is the node;
- a partner sign during the node's own sign: the two never meet when both keep to the text;
- DI driven by the node for less than 5 us outside the CLK rises of a response (p404 looks every 5 us); 3.3 V.

## 4. What I ran

| Run | Result |
|---|---|
| Section 6 and all eight tables of section 10 with my own script (`examples.py`) | no difference |
| `./run model test_inv_t3` | 11 of 11 pass |
| `INV_STYLE=6 ./run model test_inv_t3 four_failures` | fails with R8, although the node is correct (change 1) |
| The same files in a small simulator of mine (`shim/`, `harness.py`), self-talk | 59 of 59 pass |
| Node model, styles middle, early, late, swing, 1 to 5 | 11 of 11 pass in each; style 6 fails `four_failures` |
| Random correct nodes, original files: 100 seeds of the node model, 160 of my own node written from the text (`my_node.py`) | 6 and 13 fail, all in `four_failures` |
| The same nodes with the three changes, and 140 more of mine with set-up times of 0 to 50 | none of 400 fails |
| Self-talk with the changed partner | 59 of 59 pass |
| The 94 named faults of the node model, style `middle` | all caught, with the original files and with the three changes |
| Correct nodes on `more/`: styles middle, early, late, swing, 1 to 3, and 40 random ones of mine | none fails |
