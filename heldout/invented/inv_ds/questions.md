# Questions about spec.md of inv_ds

The changed text answers all eight questions of the first version. No question is open.

## The eight questions and what the text says now

| Question | Text | The tests |
|---|---|---|
| 1. Must an answer be received in which every gap has 1800 ns? | 5.4: only one that keeps the times of section 2 | as before: gaps of 1400 to 1800 ns, every change within 100 ns of its place |
| 2. When has a byte reached the computer? | 6.3: when the computer has it; 60 us more for a late look; no limit runs while the computer takes nothing | as before |
| 3. How early may a request start before a tester sees the last report byte? | 5.1: 15 us | as before |
| 4. ND and NS after power-up | 5.1: never high before the first frame, low within 1000 us of the node's start | **changed**: a high of less than 1 us passed before, and the 1000 us ran from the return of `start_node`, 50 us too late |
| 5. How long may command bytes wait? | 6.1: 3000 us never pass without the node taking one, giving a report byte or changing a wire | **changed**: changes of the partner's wires no longer restart the limit. A tester sees up to 150 us late that a byte was taken, so 3200 us are noticed, 3100 us not always |
| 6. Changes of PD or PS before Z | 5.3, R18: a node may notice them or not, testers make none | as before: none |
| 7. Changes behind bit 127 that no sender should make | section 2: ignored, but they break the quiet | as before |
| 8. The rest of a frame after error 05 or 06 | 5.4: ignored; the quiet counts from its last change | as before |

One reading remains, for 5.1: a wire that nobody drives is high on this bench. So "never high" is taken as: the node never drives
ND or NS high before the first frame, not even for one clock, and does not release them once they are low.

## The review

Items 1 to 5 are done, and every statement of its part 3 that costs little time is checked. Three things are not as the review
has them:

- **114, pauses.** The review proposes 1100, 1100, 150 and 1100 us (before bytes 1, 2, 3 and 5; byte 0 is the 51). The tests use
  1100, 600, 600 and 1100 us: the same time, and the pause before the first payload byte, which the review names too, is long
  as well.
- **66, the computer behind dropped commands.** The computer takes no byte behind an error 01, 02 and 03, once each, while the
  next command lies in the chip already.
- **145, a dropped command behind an exchange that was given up.** It stands behind error 05, with a frame that goes on for 410 us.
  Behind error 04 a node that waits for the quiet has seen nothing yet when it takes the next byte, so nothing would show there.

The model run needs 59.5 ms of simulated time now (54.5 before; the limit is 60), the slowest legal node 219 ms.

Not changed, and why:

- **114, a pause of more than 1100 us:** it costs its whole length in simulated time, and a limit of 1 ms is noticed already.
- **P 370, `a request is missing`:** it cannot fail today, but it does no harm and guards against a later change of `run`.
- **16, 22, 73, 81, 87, 91:** no simulation shows 3.3 V; no legal frame shows the 1200 ns by themselves; a bad request ends the
  test; testers make no change before Z and avoid the free spans.
