# The bench of a fast invented protocol

Eight wires, P0 to P7, join the chip (the node) and your test (the partner). This page says what the bench does that the specification cannot know.

**The wires**

- A wire that nobody drives is high at once: there is no rise time.
- `bench.drive(pin, 0)`, `bench.drive(pin, 1)` and `bench.drive(pin, None)` drive and release the partner's side. `bench.level(pin)` reads a wire, and `bench.line(pin)` is its cocotb handle, for `await bench.line(pin).value_change` and the like.
- `bench.other(pin)` tells what the chip drives on a wire: 0, 1 or None. Use it where the text says who may drive a wire, when a wire must be released, or that a wire is only driven low. The same four functions exist on both sides of `tb_wires.v`.
- If the chip and the test drive a wire at the same time, the wire shows the chip's level. On `tb_wires.v` it shows `x` when the two levels differ.
- The chip's clock has 20 ns, and every change of its pins lies on a grid of 10 ns, because it can use both edges of the clock. `tb_wires.v` has no clock: wait with `Timer` and `value_change`.

**The computer** (`pc`: the second result of `start_node(dut)`, or `wires.Computer()` when the two models talk without the chip)

- `pc.out` is the list of the bytes that it still has to send. The chip takes up to four of them before its program asks for one.
- `pc.got` is the list of the bytes that came back, and `pc.got.at` has the time in us at which each of them came. The chip holds up to four for a slow computer.
- A byte needs up to 60 us from the program to `pc.got`, because the computer looks at the chip every 17 to 25 us. Take the times of reports with that in mind.
- A slow computer: append to `pc.out` late, or hold it for a while with `async with pc.lock:`. Nothing moves in either direction until you let go.

**The time**

- `start_node(dut)` resets the chip, loads the program (about 5 us for each word) and lets it run for 50 us. The chip drives no wire before its program runs. To watch the wires from the reset on, start a coroutine before you call `start_node`.
- Each test starts with its own reset. The loading does not count in the limit for the simulated time.

**`./run`**

- The exit code is 0 only if the result is the wanted one: every test passes, or, for `null`, every test fails. The full log is in `out/`.
- `./run model test_<id>` runs the tests of the chip on your own node model, without a chip: `class Node` of `node_<id>.py` gets the chip's pins. It is made as `Node(side, pc)` and works from then on. `await pc.take()` gives it the next byte of the computer, and `await pc.give([...])` hands over a report.
