# Errata of the submitted circuit

Three defects are known in the submitted circuit (`src/` tree `8c316b21`, `RTL_REV` `0x10`). We found them on 2026-12-27, after the circuit was frozen, and left the circuit as it is. No program in this repository is affected. The first two came with version 2 on 2026-12-20. The third is as old as the Protocol Block.

| | What goes wrong | How to avoid it |
|---|---|---|
| [1](#1-a-h-pin-write-can-undo-an-open-drain-launch) | A line that the edge launcher pulls or releases goes back after 20 ns, if the same hart writes a pin with a `.h` instruction in the very clock of the launch | Write pins without `.h` while such a launch is pending |
| [2](#2-a-pin-conflict-can-go-unreported-while-the-host-reads-the-flags) | A short conflict on a pin shows in no read, if it begins and ends while the host reads the conflict flags | Read the flags while the pins are quiet |
| [3](#3-after-a-very-short-select-pulse-one-bit-can-be-wrong) | The Protocol Block plays a device, and the host lifts the select line for less than 40 ns. The first bit after that can be wrong | Hold the select line high for more than 40 ns between two transfers |

## 1. A `.h` pin write can undo an open-drain launch

**What happens.** A program can tell the edge launcher to pull or release a line at a chosen clock (`pelsel.oe`, then `plaunch`). In one case the line changes at the right clock, but goes back after one clock (20 ns).

![In one clock the edge launcher pulls line A low and the program of the same hart writes a pin with low.h. The line should stay low from the next clock on. It goes low, and is back high after 20 ns.](fig/errata_1.png)

**When.** The hart that armed the launch executes a pin write with `.h` (`low.h`, `high.h`, `rel.h`, `shout.h`, `wrp.h` or `woe.h`) in the very clock in which the launch fires. It does not matter which pin it writes, or whether that pin changes. A `.h` write that the debug unit injects into this hart does the same. All four harts behave this way.

**Why.** A `.h` write lands one clock later than a plain write. When it lands, it puts back all eight enable bits of its hart as they were one clock before (`oeB_n = hp_oe` in [`src/pe_core.v`](../src/pe_core.v)). The launch has changed one of them in between. The circuit once had a mask against this. It was removed on 2026-11-18, when launches changed output levels only and nothing needed it.

**Not affected.** Launches that change the output level (`pelsel` without `.oe`), as in the search on SPI; pin writes without `.h`; a `.h` write of another hart, or in any other clock.

**How to avoid it.** While such a launch is pending, its hart uses pin writes without `.h`. Or another hart arms the launch. Both ways kept the launch at every moment that we tried.

**Programs here.** The search on I2C uses `pelsel.oe`, and one USB program uses `.h` writes. No program uses both.

## 2. A pin conflict can go unreported while the host reads the flags

**What happens.** When the chip drives a pin high and something else holds it low, the chip sets a [flag](architecture.md#pin-contention-flags) for that pin. The host reads the eight flags with the command `CONT_R` (`0x35`). A conflict that begins and ends while the last flag byte is on its way to the host shows in no read. And if the host sends the command but reads no flag byte, all flags are cleared.

**Why.** After each byte the chip prepares the next one at once: it copies the flags into the send register and clears them (`cont_take` in [`src/pe_hostif.v`](../src/pe_hostif.v)). If the host stops there, nobody gets this copy.

**Not affected.** A conflict that ends before the read, and one that lasts longer than the read. The next read reports both.

**How to avoid it.** Read the flags while the pins are quiet, for example after the program has stopped, and read at least one flag byte.

**Programs here.** The programs of the chip cannot read these flags. Only the test of the flags does ([test_v2_c2.py](../test/test_v2_c2.py)), and no conflict begins during its reads.

## 3. After a very short select pulse, one bit can be wrong

**What happens.** The [Protocol Block](pblock.md) can play a device with a select line. The host ends a transfer when it lifts this line, and the next transfer begins with the next word. If the line was high for less than 40 ns, the first bit of this word can be wrong: it still belongs to the word before. The other seven bits are right.

**When.** The chip sees the line high at one clock edge only. In our tests this happened after every pulse of 20 ns, after some of 25 to 39 ns, and after none of 41 ns or more.

**Why.** The block prepares each bit one clock ahead (`nb_cur` in [`src/pe_pblock.v`](../src/pe_pblock.v)). In the clock in which it sees the line high, it still prepares a bit of the old word. If the line is low again one clock later, this bit goes out.

**Not affected.** Devices that are written as programs, as in the search on SPI. The Protocol Block as the host.

**How to avoid it.** Hold the select line high for more than 40 ns between two transfers.

**Programs here.** No program in `firmware/` uses the block in this way. Two programs of the board tests do, and both are safe: one makes a single transfer each time it is started, the other asks for 10 us of select high.

## How we found them

We had made 1,650 random changes to the circuit, one at a time, to see whether the tests notice ([mutation.md](mutation.md)). Some were still open, and we wrote new tests for them. One of these tests moves a pin write across the moment of a launch. It failed on the unchanged circuit: the first defect. Then we asked the same of the other late additions, and found the second. The third came up when we wrote a test for an open change in the Protocol Block and also tried a very short pulse.

The older tests had not shown them. The test of a `.h` write beside a launch is older than `pelsel.oe`, and we did not extend it. The test of the flags reads them only while the pins are quiet. No test of the Protocol Block asked what comes out after so short a select pulse. A random test may have made such pulses, but it compares the circuit with a model that follows the circuit clock by clock and makes the same mistake. The proofs say nothing about the three: what they state about the pins leaves out the clock in which a `.h` write lands, and they cover neither the flags nor the first bit after a select pulse.

Tests that show the three defects and the ways around them, with logs of the submitted circuit and of corrected copies: [evidence](../evidence/errata_8c316b21_20261227/summary.md).
