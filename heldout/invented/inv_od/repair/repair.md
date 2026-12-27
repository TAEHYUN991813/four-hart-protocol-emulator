# inv_od: a limit of the program, not of the chip
The chip answers a partner on two wires (clock and data) and reports every request to a computer. For a wrong request it reports one of four reasons.

**Rule (end of 7.3):** beside the message that is just running, the chip keeps under 64 bytes. **When it broke:** the partner may send the next wrong request
soon after the last one, and reports that the computer does not fetch wait in the chip. While the computer keeps reading, at most one waits. If it is away for
1.4 ms and the partner sends wrong requests at full speed, 26 wait, and with the 38 bytes below that makes 64.
- **Old program** (306 words): 38 bytes in fixed places, and a list with one more byte for each waiting report. With the 259th the list runs over, and 256
  reports are lost at once.
- **New program** (337 words): equal reasons in a row share one counter (to 63), and there are eight counters. All data take 47 bytes at any time, 63 with all
  registers (the chip's own queues to and from the computer, 4 bytes each, not counted).

**Cost:** 31 words. While a counter is free, all times on the wires are within 0.2 us of the old ones. Of equal reports 444 to 506 can wait (before: 258), but
only ten if the reason changes every time. With one more, the clock stays low until the computer has fetched all reports of the oldest counter. None is lost.

**Still not met:** this wait breaks section 6, which wants the clock released within 30 us. It takes a computer that is away for 2 ms and a partner that makes
another mistake every time. A denser store would only put this off: under 64 bytes hold at most about 250 reasons of 2 bits, and the text wants every report,
however long the computer is away. Memory, reports or release: on any chip one must give way. Here it is the release.

**Tests:** `test_memory` counts the bytes in the chip that the program has changed, less 16 for the running message, so its edge is at 43 waiting reports and
not at 26. Old: 63 with 42, 64 with 43 (one of the 38 is not in use yet). New: 31 both times. `test_reports` wants all reports in order after 43 mixed and
after 259 equal mistakes. The old program loses 256. All 11 tests of the round pass with the new program.
**Also tried:** all counters in use while the computer is away or slow, counters at their end, old data in the memory at the start, all edge times, random
talks, and every order in which the two threads can interleave (in a model with fewer and shorter counters).
**Where to put it:** not next to `inv_od.pe`. `check.sh` copies every `inv_od*.pe` of that folder, finds two programs, and all 11 tests fail.
Start 2026-12-27 05:00:38 UTC, end 2026-12-27 06:45:16 UTC.
