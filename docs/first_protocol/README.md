# Your first protocol

An 18-word firmware that sends bytes to a 74HC595 shift register, a test that judges it with a model of that part, a planted bug the test must catch, and what to change for a protocol of your own.

| File | Role |
|---|---|
| [`sr595.pe`](sr595.pe) | the firmware: takes a byte from the host, shifts it out, latches it, answers with the same byte |
| [`hc595_model.py`](hc595_model.py) | the 74HC595: behaviour and time limits from its data sheet, nothing from the firmware |
| [`test_sr595.py`](test_sr595.py) | the test: runs the firmware on the chip's RTL and gives every pin change to the model |
| [`sr595_bug_lsb.pe`](sr595_bug_lsb.pe) | the firmware with a planted bug: least significant bit first |
| [`check.sh`](check.sh) | steps 4 to 6 in one command, PASS or FAIL |

Run the commands from the top of the repository, in a shell set up with the first four lines of [Try it](../../README.md#try-it). The outputs are copied from real runs, without the time and logger columns; `make` ends with an error when a test fails.

## 1. Pins and ticks

The firmware uses P0 for data (SER), P1 for the shift clock (SRCLK) and P2 for the latch (RCLK). On the part, tie OE low and SRCLR high.

A hart runs one instruction per tick of 40 ns. `tset P` starts a period of P ticks and each `twait` waits for its end, so the code after a `twait` runs at a fixed time. Here P is `HALF`, half a period of SRCLK. The limits are those of the SN74HC595 in Texas Instruments SCLS041J (October 2021), section 6.6, -40 to 85 °C, VCC = 2 V. The table has no row for 3.3 V, so the example takes the slower neighbour.

| Limit | Data sheet | This firmware gives | `HALF` at least, for this code |
|---|---|---|---|
| SER before SRCLK rises | 125 ns | (`HALF` - 2) x 40 ns | 6 |
| SRCLK and RCLK high, low | 100 ns | `HALF` x 40 ns | 3 |
| SRCLK period (5 MHz) | 200 ns | 2 x `HALF` x 40 ns | 3 |
| SRCLK rises before RCLK rises | 94 ns | 2 x `HALF` x 40 ns | 2 |
| SER held after SRCLK rises | 0 ns | SER changes only after SRCLK has fallen | any |

## 2. The firmware

```
        tset HALF               ; per byte: the wait for the host lies outside the period
bit:    shout r0, SER           ; MSB first; r0 rotates, so after 8 bits it holds the byte again
        twait
        high SRCLK              ; the 595 takes SER here, HALF - 2 ticks after shout (HALF for the first bit)
        twait
        low SRCLK
        djnz r1, bit
```

The - 2 is counted here: `shout` is the third instruction after a `twait` (`low`, `djnz`, `shout`), and `high` is the first after the next one. As the n-th instruction, `shout` would lead SRCLK by `HALF` - (n - 1) ticks: every instruction put before it costs 40 ns of SER set-up, `petime` does not see that, and `test_timing` does. Before the loop `rxb` waits for a byte from the host; after it the firmware pulses RCLK and answers with `txb`. All instructions are in the [architecture page](../architecture.md#instructions).

## 3. Assemble

```sh
python3 tools/peasm.py docs/first_protocol/sr595.pe -o /tmp/sr595.hex    # 18 words, hart1=0
```

## 4. Check the deadlines

[`petime`](../petime.md) decides without a simulation whether a `twait` can come after its period has ended.

```sh
python3 tools/petime.py docs/first_protocol/sr595.pe              # sr595.pe: PASS  (18 words)
python3 tools/petime.py -D HALF=3 docs/first_protocol/sr595.pe    # sr595.pe: VIOLATION (every-run)  (18 words)
```

With `HALF` = 3 it names the line: `line 15: LATE (every-run). 3 instruction(s) run after the anchor at line 17 (twait), period 3 unit(s) of 1 tick(s); at most period - 1 fit`. A `PASS` says that the firmware keeps its own periods and nothing about the 595: `HALF` = 4 passes here and fails in step 5.

## 5. Test it

```sh
export PYTHONPATH=$PWD/docs/first_protocol                        # once per shell
(cd test && make -B NODUMP=1 COCOTB_TEST_MODULES=test_sr595)      # about 12 s
```

```
SER before SRCLK: least 160 ns, limit 125 ns
TESTS=2 PASS=2 FAIL=0 SKIP=0
```

`test_bytes` compares what the 595 shows with what was sent; `test_timing` prints and checks the least value of all seven intervals. The simulation has no wire delays, so the 35 ns left on SER are what a board may use up. Without `NODUMP=1` the run writes the waveform `test/tb.fst`. `FW` runs another firmware, here one that is too fast for the part:

```sh
sed 's/HALF, 6/HALF, 4/' docs/first_protocol/sr595.pe > /tmp/half4.pe
(cd test && FW=/tmp/half4.pe make -B NODUMP=1 COCOTB_TEST_MODULES=test_sr595)
```

```
AssertionError: 11 timing errors, first SER before SRCLK: 80 ns, the data sheet asks for 125 ns (at 514540 ns)
TESTS=2 PASS=1 FAIL=1 SKIP=0
```

A test talks to the chip through `Bench` of `test/test.py`:

| Call | What it does |
|---|---|
| `b = Bench(dut)`, `await b.start()` | starts the 50 MHz clock and resets the chip; a line nobody drives reads high |
| `await b.run_program(text=..., harts=1)` | assembles, loads and starts a firmware. `harts` is a bit mask: 1 is hart 0, 2 hart 1 (from the label `hart1`), 3 both |
| `await b.send([0x35])`, `await b.recv(1)` | bytes to `rxb` and from `txb`. The FIFOs hold 4 bytes each way and `send` waits for room, so in a long run call `recv` in between |
| `b.line(0)`, `b.level(0)` | the signal of P0, to wait for a change, and its level now |
| `b.drive(3, 1)`, `b.drive(3, None)` | drives P3 as the other device, and releases it; while the chip drives a pin, the chip's level wins |
| `@no_late_at_end` | fails the test if a `twait` came late |

## 6. See the test catch a bug

```sh
(cd test && FW=sr595_bug_lsb.pe make -B NODUMP=1 COCOTB_TEST_MODULES=test_sr595)
```

```
AssertionError: byte 0: sent 0x35, the 595 shows 0xac
TESTS=2 PASS=1 FAIL=1 SKIP=0
```

`test_timing` still passes: the edges are right and the bits are not. Keep a broken copy for each thing your own test claims to check.

## 7. On the chip

There is no chip yet: this step has run only against the PC model of the host library (`host/pehost/pins_mock.py`). Set up the demo board and copy the host library to it as [bringup.md](../bringup.md#on-the-board) says, copy `/tmp/sr595.hex` as well, and in the board's REPL:

```python
import main_bringup
c = main_bringup.chip()                       # project selected, 50 MHz, reset done
c.load([int(w, 16) for w in open("sr595.hex").read().split()])
c.fifo_write([0x35])
c.fifo_read(1)                                # [53]: 0x35 is on QH to QA
```

P0 to P2 are `uio[0]` to `uio[2]`. Give the 595 the supply of the chip's I/O pins; at 4.5 V it already needs 3.15 V for a high level (section 6.3).

## 8. Make it yours

```sh
cd docs/first_protocol
cp sr595.pe mine.pe && cp hc595_model.py mine_model.py && cp test_sr595.py test_mine.py
sed -i 's/"sr595.pe"/"mine.pe"/; s/hc595_model/mine_model/' test_mine.py
cd ../..
(cd test && make -B NODUMP=1 COCOTB_TEST_MODULES=test_mine)       # passes as it stands
```

| To change | In the firmware | In the model and the test |
|---|---|---|
| Pins | the `.equ` numbers | `WIRES`, typed from the wiring, not taken from the firmware |
| Speed | `HALF`, from the limits and the instructions between two `twait` | the limits at the top of the model, with their document; `timeout_time` if a run takes more than 2 ms |
| Bit order | `shout` is MSB first, `shout.lsb` LSB first | the byte the device should show, in `test_bytes`: for the 595, the sent byte with its bits reversed |
| Clock polarity | the level before `next`, `high` and `low` in the loop | the edge on which the model takes the data |
| Reading the device | `rel` the pin once, `shin rd, pin` where the bit is valid; the chip sees a pin 40 ns late | the model answers with `b.drive` |
| Waiting for the device | `waitp pin, level`; `waitp.to` gives up at the end of the period (then run `tools/tmo_lint.py` on the file) | an answer that comes late, and none at all |
| Longer frames | take the bytes from the host before `tset`: a FIFO wait inside a period can make a `twait` late | several bytes per latch; for two 595 in a chain also the delay from SRCLK to QH' of the first, from the data sheet |

A protocol that stays in the repository goes to `firmware/`, `test/` and a page in `docs/`; the header of [`tools/register_protocol.py`](../../tools/register_protocol.py) says how to enter it in the lists.
