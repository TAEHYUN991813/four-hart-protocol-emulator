# The bench

Eight wires, P0 to P7, join the chip (the **node**) and the test (the **partner**). Behind the chip is a **computer**. This page says what the bench does that the text of the protocol cannot know. Times are times of the simulation.

## The wires

- A wire that nobody drives is high at once: there is no rise time.
- `bench.drive(pin, 0)`, `bench.drive(pin, 1)` and `bench.drive(pin, None)` drive and release the partner's side. `bench.level(pin)` reads a wire. `bench.line(pin)` is its cocotb handle, for `await bench.line(pin).value_change`, `.rising_edge` and `.falling_edge`.
- `bench.other(pin)` tells what the chip drives on a wire: 0, 1 or None. A wire that is driven high looks like a released one, so use it where the text says who drives a wire.
- If both sides drive a wire at the same time, the wire shows the chip's level.
- The clock of the chip has a period of 20 ns. Its pins change on a grid of 20 ns or finer.

## The computer

`pc` is the second result of `start_node(dut)`.

- `pc.out` is the list of the bytes that it still has to send: `pc.out += [0x01, 0x20]`. The chip takes up to four of them before its program asks for one.
- `pc.got` is the list of the bytes that came back, and `pc.got.at` has the time in us at which each of them came. The chip holds up to four for a slow computer.
- The computer looks at the chip every 17 to 33 us. It sends one byte each time and takes all that are there. So a byte needs up to 60 us from the program to `pc.got`. A command of n bytes needs about n x 23 us from `pc.out` to the program, and up to n x 33 us while the chip sends a lot.
- `await pc.wait_got(n, timeout_us)` waits until `pc.got` has n bytes in all, `await pc.wait_sent(timeout_us)` until `pc.out` is empty. Both fail after the timeout.
- `async with pc.lock:` holds the computer. Nothing moves in either direction until the block ends.

## A test

```python
import cocotb
from node import end_node, start_node

@cocotb.test()
async def test_examples(dut):
    bench, pc = await start_node(dut)       # reset, load the program, start it
    ...
    await end_node(bench, pc)               # fails if a hart of the chip was late
```

- `start_node(dut)` takes about 5 us for each word of the program, and 50 us more in which the program sets itself up. The chip drives no wire before its program runs. To watch the wires from the reset on, start a coroutine before you call it.
- A test that still runs 20 ms after the start fails. `start_node(dut, limit_ms=50)` gives it more.
- Every test begins with its own reset. A coroutine that a test started ends with the test, and an `assert` that fails in it makes the test fail.
- 1 ms of simulated time takes about 6 s with Verilator and 15 to 25 s with Icarus Verilog. `./run` takes Verilator if 5.036 or newer is there.

## `./run`

Without a name it says what it can do. The exit code is 0 if the last line is `AS WANTED`. The whole output of the simulator is in `out/`.

- With `./run model`, `class Node` of `node_model.py` gets the pins of the chip: `Node(side, pc)` with `side.drive`, `side.line`, `side.level` and `side.other`, and `pc.take()` and `pc.give()`. The tests do not notice the difference.
- `./run mistakes` reads `MISTAKES` of `node_model.py`, a dictionary with a name for each mistake and the test that must notice it. For each entry it runs this test with the environment variable `MISTAKE` set to the name.
