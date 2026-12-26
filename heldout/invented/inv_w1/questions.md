# Questions about inv_w1 (spec.md)

## Answered by the second version of the text (its Section 13)

The tests follow the text. Seven answers are the readings that the tests had used, two (6 and 9) led to new checks.

1. Power-on is the start of the program, 50 us before `start_node` returns; the first A may be up to 50 later. As before.
2. A run that is too long is found at its count or at its value. As before; the limit was 0.2 too early and is now exact.
3. Code 07 is decided at 100 ms and reported by 100.5 ms. As before.
4. The time of the computer comes on top of the 500. As before: 60 us and, for a report longer than the four bytes that
   the chip holds, 30 us and 9 us for each further byte.
5. "Sent" means that the last byte has been handed to the computer. As before, see question 10.
6. **New:** a repeat waits until its `11` or `21` is sent. Every repeat is checked for it, and in t07 the computer stays
   away while an `11` with 64 bytes is due.
7. The node must take an answer that starts 10 or 1099 after E and a gap of 399, and not 1106 and 406. As before.
8. Only the level at the node's look counts. As before.
9. **New:** a low stop bit in the node's own header is a lost start with `21 03` (t13).

From the review, now in the text: a low restarts the 1500 also when W was high long enough before (t13), and `20 09` for a
bad command that waited counts from the final report before it (t05).

## Still open

10. **Section 8, "handed to the computer; a computer that does not take it delays the start".** The chip holds four bytes
    for the computer. Is a byte handed over when it lies there, or when the computer has taken it? The tests accept every
    moment between the two, and while the computer is away they use only reports of 7 and 67 bytes, whose last byte
    cannot lie there before the computer is back. A shorter report with an absent computer is not tested.

## The review (review.md): what was not done, and why

Changes 1 and 2 and the additions a to f are in the tests, and so is the rest of what Section 3 of the review calls "still
open", except for what no test of the node can show (the rules for the partner alone, the 3.3 V, the node's own start bits)
and for these, which cost too much simulated time:

- Code 07 for a new command (100 ms counted from B), and code 07 after a receive error: 100 ms each.
- The counts 66 to 254: 2.4 ms for each. 0, 1, 2, 65 and 255 are tried.

Left as they are:

- The check of the joint header of Example 2 in t02 (T:105 in the review) cannot fail after the checks before it. It
  stays because it shows the line "on the wire" of the text.
- The 2500 us after which a test stops waiting for the node to take the bytes of a command (P:409, P:422): not in the text,
  but they only end a wait, and they count from the last sign of life.

The 14 tests together now take 364 ms instead of 285.5 (381 ms with the slowest node), more than the 300 ms of the first
task. Change 1 alone costs 43 ms. Nothing was cut for it, because no test may become weaker.
