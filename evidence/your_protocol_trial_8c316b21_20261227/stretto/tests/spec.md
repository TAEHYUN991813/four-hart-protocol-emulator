# Stretto

## 1. What it is

Stretto is an exchange in both directions at once, without a clock wire. The partner sends a message of 1 to 32 bytes, the **subject**. The node sends one of the same length, the **answer**, and begins while the subject still runs: it follows 7.5 steps behind and copies the rhythm of the subject note by note. Only the silence after the last note tells the node how long the subject is, and that the last four notes that it still has to send must carry its check.

All bytes in this text are hexadecimal. All times are measured on the wires.

## 2. The wires

S0, S1, S2, S3 are on P0, P1, P2, P3; only the partner drives them. A0, A1, A2, A3 are on P4, P5, P6, P7; only the node drives them, and it may release a wire that is to be high.

After power-up all eight wires are high. There is no level at rest: every wire keeps its level until its next change, also between frames. Only changes count, and a rise means the same as a fall. Neither side makes a change that this text does not name.

## 3. Notes, places and times

**Step.** A step is 1.5 us.

**Note.** A note is one change of one wire. It carries a digit from 0 to 3: the number of wires to go forward from the wire of the note before to the wire of this note. The wires count round, so 0 comes after 3. With the digit 0 the same wire changes again. The first note of every subject counts from S0 and the first note of every answer from A0, whatever changed last.

**Places.** t0 is the time of the first change of a subject. Place g is the time t0 + g x 1.5 us, with g = 0, 1, 2 and so on. Each further note comes one or two places after the note before, as the partner likes; this rhythm carries no data. Only the last four notes of a subject (all, if it has fewer) are always on places in a row, unless it has a chord (section 6). The partner makes each note within 100 ns of its place.

**The end of the subject.** Two places in a row without a change mean that the subject has ended with the change before them. The node can know this 3.1 us after the last place. The first of its own last four notes comes 6.75 us after that place.

**The answer.** For each note of the subject on place g the node makes one note at t0 + g x 1.5 us + 11.25 us, within 80 ns. This counts from the place, not from the note, which may be 100 ns off.

## 4. The frame

A byte is four digits, the two highest bits first: E4 is 3, 2, 1, 0.

**The subject** is L data bytes b1 to bL, then its check byte. L is 1 to 32, so the subject has N = 4 L + 4 notes.

**The answer.** The node has L own data bytes d1 to dL, then its own check byte. The digits of these bytes are the own digits. Note number k of the answer carries the digit s XOR o, bit by bit: s is the digit of note number k of the subject, and o is own digit number k.

The computer gives the own data bytes (section 7). If more are needed, they are 00; a surplus is dropped.

**The check.** K starts with 1. For each byte, K becomes the remainder of 256 x K + byte in the division by 251. The check byte is the last K, 00 to FA.

- The check byte of the subject covers b1 to bL.
- The check byte of the answer covers b1 to bL, as the node received them, and then d1 to dL: 2 L bytes, and K starts only once.

Example: the bytes E4 1B C6 00 give K = 01, E9, BC, 86, A8. So the check byte of the subject E4 1B is BC. If the own data bytes are C6 00, the check byte of the answer is A8.

## 5. The course of an exchange

1. The node waits until it has a whole command from the computer.
2. **The call:** the node changes A0 once. The call comes at least 20 us after the end of the frame before. It comes at the latest 1200 us after the last of these events: the computer has sent the last byte of the command; the frame before has ended; the computer has taken the last byte of the report before.
3. The partner begins the subject 5 to 200 us after the call: one subject for each call, and none without a call.
4. The answer follows, as in section 3.
5. **The end of the frame** is 11.25 us after the place of the last change of the subject.
6. **The report:** its first byte comes after the last change of the subject. Its last byte comes at the latest 200 us + r x 10 us after the end of the frame, for a report of r bytes.

Also after a wrong or missing answer the partner only waits for the next call, without a limit.

## 6. What can go wrong

- **Wrong check.** The last byte of the subject is not its check byte. The answer is the same as always; its check covers the data bytes that came. Report 58.
- **Wrong length.** The number of notes N is not a multiple of 4, or is less than 8. The answer has a note for each of them, at its time. The last four own digits (all, if there are fewer) may be anything; those before them are the digits of d1, d2 and so on. Report 58.
- **Chord.** Two, three or four S wires change on the same place, each within 100 ns of it. On place 0, t0 is the first of these changes and the others come at most 100 ns later. The node still answers all notes before the chord, each at its time; their own digits are those of d1, d2 and so on, without a check byte. Then it makes no change until the next call. The partner may stop with the chord or go on with notes and chords, each one or two places after the one before. These carry nothing, but the subject ends only with the last of them. Report 58. Example: notes on places 0, 1 and 3, a chord on 4, then silence. The node makes notes at t0 + 11.25, 12.75 and 15.75 us, and the frame ends at t0 + 17.25 us.
- **No subject.** No S wire has changed 250 us after the call. The node gives up, and the frame ends at this moment. Report 54, not earlier.

A subject never has more than 132 notes and chords. Each command gives one call and one report, also after a fault, and its bytes are then used up. The frame after a fault is like any other.

## 7. The computer

**The command** is the byte n, 01 to 20, and then n own data bytes d1 to dn. The computer sends nothing else. It may pause between any two bytes; the node then waits, without a limit and without a call. It may send the next commands early; they wait.

**The reports,** in the order of the commands:

- 4F, L, b1 to bL: the subject came with the right check.
- 58: wrong check, wrong length or chord.
- 54: no subject.

The computer may take the bytes of a report late. Then the node keeps them, and every limit that follows counts that much later. The next call may come before the computer has taken them.

## 8. Two examples

**Example 1,** after power-up. From the computer: 01 C6. The node calls: A0 falls. The partner sends E4 1B and the check byte BC. So L is 2, the own data bytes are C6 00, and the check byte of the answer is A8.

```
place     0     1     3     4     5     6     8    10    11    12    13    14
s         3     2     1     0     0     1     2     3     2     3     3     0
wire     S3    S1    S2    S2    S2    S3    S1    S0    S2    S1    S0    S0
o         3     0     1     2     0     0     0     0     2     2     2     0
s XOR o   0     2     0     2     0     1     2     3     0     1     1     0
wire     A0    A2    A2    A0    A0    A1    A3    A2    A2    A3    A0    A0
t0+us 11.25 12.75 15.75 17.25 18.75 20.25 23.25 26.25 27.75 29.25 30.75 32.25
```

To the computer: 4F 02 E4 1B. The levels are now S0 to S3 = 0 0 1 1 and A0 to A3 = 1 0 1 1.

**Example 2** follows without a power-up. From the computer: 02 5A 77. The node calls: A0 falls. The partner sends 2D and the wrong check byte 33; 32 would be right. L is 1, so 77 is dropped, and the check byte of the answer is 59, over 2D 5A.

```
place     0     2     3     4     5     6     7     8
s         0     2     3     1     0     3     0     3
wire     S0    S2    S1    S2    S2    S1    S1    S0
o         1     1     2     2     1     1     2     1
s XOR o   1     3     1     3     1     2     2     2
wire     A1    A0    A1    A0    A1    A3    A1    A3
```

To the computer: 58. The levels are now S0 to S3 = 0 1 0 1 and A0 to A3 = 0 0 1 1.

## 9. What a test can check

- R1. A0 to A3 stay high from power-up until the first whole command has come. The node never drives S0 to S3.
- R2. A whole command gives one call within the limits of section 5, a part of one gives none.
- R3. Each note of a subject without a chord gets one note of the answer, 11.25 us after its place, within 80 ns. Beside this and the call no A wire changes.
- R4. R3 holds for every rhythm that section 3 allows, and when the partner's notes are up to 100 ns early or late.
- R5. The answer carries d1 to dL and then, in its last four notes, its check byte, also for L = 1 and L = 32.
- R6. Missing own bytes are 00, and the check covers them. Surplus ones are in no answer, not in the next one either.
- R7. A right subject gives the report 4F, L, b1 to bL.
- R8. Any other last byte than the right check byte gives only 58, and the answer is still complete and right.
- R9. A subject of 1 to 7 notes, or of a number that is not a multiple of 4, gets R3 and the report 58.
- R10. After a chord on the first, a middle or the last place the node answers exactly the notes before it, whatever follows the chord. The report 58 comes only after the last change.
- R11. Without a subject the report 54 comes 250 to 460 us after the call, and no wire changes until the next call.
- R12. Subjects that begin 5 us and 200 us after the call are both answered.
- R13. Levels stay between frames, and a frame works from any levels.
- R14. Each command gives one report, in order, within the limit of section 5.
- R15. With a computer that pauses inside a command, sends commands early or takes reports late, nothing is lost or mixed up.
- R16. After each kind of fault the next frame is right.
