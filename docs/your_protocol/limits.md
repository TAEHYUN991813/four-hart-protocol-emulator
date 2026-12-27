# What the text of a protocol needs

You write down a bus protocol that does not exist. It joins a **node** (the chip) and a **partner** (the device at the other end of the wires). Behind the node is a **computer** that gives it commands and gets its reports. One author writes the tests from your text alone, and another one writes the program of the chip. So every number, every order and every special case must be in the text.

## The limits

They are there because the chip has them. They leave some room.

1. **Wires.** The node has eight wires at most, P0 to P7. It drives a wire high, drives it low or releases it. In the tests a released wire is high at once.
2. **Speed.** Two changes that the node makes, or that it has to see one after the other, are at least 200 ns apart. The two sides count separately. Wires may change together, as on a parallel bus, if nothing depends on which one was first; then all of them stay steady for at least 200 ns.
3. **Exactness.** Each change that the node makes has at least 60 ns of room to either side, whether its time counts from a change of its own or of the partner. The node sees the time of a change in steps of 40 ns. If times carry data, the longest one for a value and the shortest one for the next value are at least 200 ns apart.
4. **Answers.** From the moment when the node can know what to answer, after a change or a silence, it gets at least 3 us until its first change. Two things may come sooner. An acknowledge bit may come in the next bit if a bit lasts at least 800 ns. An answer that the node has ready may follow a clock of the partner bit by bit, each bit due 300 ns or more after its edge, if the period is at least 500 ns.
5. **Memory.** A frame has at most 64 payload bytes; if both sides send at once, both together. Beside the running frame the node keeps at most 64 bytes in mind.
6. **The computer** sends bytes to the node and gets bytes from it, both in order, and nothing else.
   - It may be slow. The node may have to wait for a byte before a frame, but never inside a frame.
   - It may send the next command early. This command waits until the node takes it.
   - It may take the bytes of a report late. The node keeps them, and every limit that follows counts that much later.
   - The times of commands and reports count at the computer, and bytes need time on their way. So the latest times are long: at least 200 us + n x 40 us from the start of a command of n bytes to what the node does because of it, and at least 200 us + n x 10 us from the cause of a report of n bytes to its last byte. After a frame the partner waits as long as the report may take, or until the node calls.

## What the chip cannot do

- **Nothing analog.** It knows high and low. It cannot measure or set a voltage, a current or a slope, and it has no third level.
- **Nothing faster than its clock of 50 MHz.** A program alone reaches about 3 million bits a second, in both directions at once, if a bit needs little work. A few faster protocols are possible under more rules: see `heldout/invented_fast/limits.md` in the repository.

## What the text must have

- **The wires:** who drives which one and when, and the levels at rest.
- **The times** of all changes on both sides, and of the reports: the earliest and the latest, as numbers. "At once" is not enough. Where a side looks at a wire: from when until when the other side keeps it steady.
- **The frame,** field by field, with the order of the bits of each field.
- **The check:** which bytes it covers, its start value, the order of its bits, and a worked example in hexadecimal digits.
- **Each special rule,** with its numbers and with what happens when it is broken.
- **What goes wrong:** what the node does after a wrong check, a missing end, and an answer that is late or never comes.
- **The computer:** every command and every report, byte by byte.
- **Two complete examples:** the bytes from the computer, the frame on the wires, the bytes to the computer.
- **A list of statements** that a test can check, R1, R2 and so on: 10 to 30 of them.

## Good to know

- One or two pages are enough: 2,000 words at most, everything that `wc -w` counts. Leave out options and second ways to do the same thing.
- All tests together get about 20 ms of simulated time, some sixty exchanges of 300 us with their waits. So do not ask for every length from 1 to 64.
- Bits of 1 to 4 us are a good choice. Slower ones are easy for the chip and only make the simulation long.
- Do not take a protocol that exists, and do not name one. An agent would write that one from memory.
- If you use drawn features, use them as they are.
