# Rules of the draw

This page fixes how a protocol is drawn, what the chip gets to hear, and what counts as learned.\
It is written before the value that draws the protocols exists.

A drawn protocol is a **sheet**: one JSON object with the fields below.\
A sheet says everything about the wires, so two programs that read the same sheet make the same signal.

## 1. From the payload to the bytes of a message

A message carries a **payload** of 1 to 10 bytes. The bytes on the wire are, in this order:

| Part | Field | Values |
|---|---|---|
| Head | `head` | a list of 0, 1 or 2 fixed bytes |
| Length | `length` | `none`; `payload`: one byte with the number of payload bytes; `rest`: one byte with the number of all bytes that follow it, the check included |
| Payload | `mask` | each payload byte XOR `mask`; 0 means that nothing is changed. Only payload bytes are masked |
| Check | `check` | `none`, or an object, below |

The check object:

| `kind` | Bytes | Value |
|---|---|---|
| `sum` | 1 | (`start` + all covered bytes) mod 256 |
| `negsum` | 1 | the two's complement of `sum` |
| `xor` | 1 | `start` XOR all covered bytes |
| `crc8` | 1 | CRC of width 8 with `poly`, `init`, `mirror`, `xorout` |
| `crc16` | 2 | CRC of width 16 with the same four; `first` = `high` or `low` says which byte is sent first |

`cover` = `all` (head, length and payload) or `payload`. The check is taken over the bytes as they are sent, that is after the mask.\
The CRC is the usual model: the register starts at `init`; without `mirror` each byte goes in with its high bit first and the register shifts left; with `mirror` each byte goes in with its low bit first and the finished register is mirrored (refin = refout = true); then XOR `xorout`. `poly` is written the normal way, without its highest term, also with `mirror`; its lowest bit is 1.

## 2. From the bytes to the bits

`order` = `msb` or `lsb`: the bit of each byte that is sent first.\
`parity` = `none`, `even` or `odd`: one more bit after the eight bits of every byte. With `even` the nine bits hold an even number of ones.\
`stuff` = `none`, or `{"after": n, "of": "equal"}`: after n equal bits in a row one bit of the opposite value is put in; or `{"after": n, "of": "ones"}`: after n ones in a row a zero is put in.\
The count starts at the first bit of the message. A bit that was put in counts as the first bit of the next run. If the message ends on a full run, the extra bit is sent too. Parity bits are stuffed like the others.

## 3. From the bits to the wires

Time is counted in **slots** of `slot_ns` nanoseconds. `idle` is the level of the data wire between messages; the other level is called **active**.\
`code` says how bits become levels:

| `code` | Slots | The data wire | More fields |
|---|---|---|---|
| `word` | 1 per bit | every byte is a word: one active slot, then its bits (with parity, if any), then `stop` slots at the idle level. Words follow one another without a pause | `one` (level of a 1), `stop` = 1 or 2 |
| `level` | 1 per bit | the level of the bit | `one` |
| `toggle` | 1 per bit | changes at the start of the bit if the bit is `on`, else stays | `on` = 0 or 1 |
| `halves` | 2 per bit | a 1 is the two levels of `one`, a 0 the same two in the other order | `one` = `"10"` or `"01"` |
| `edges` | 2 per bit | changes at the start of every bit, and in the middle too if the bit is `on` | `on` = 0 or 1 |
| `pulse` | per bit | active for a slots, then idle for b slots; `zero` = [a, b], `one` = [a, b] | `zero`, `one` |
| `pairs` | 4 per two bits | two bits, the first one worth 2, make a number k from 0 to 3: slot k is active, the other three are idle | |
| `clocked` | 2 per bit | the level of the bit for both slots, and a clock wire beside it, below | `one`, `clock` |

**Start and end.** With every code but `clocked`, the data wire can carry a fixed pattern before the first bit and after the last one:

- `start`: a list of run lengths in slots, empty or of even length: active for the first number, idle for the second, and so on. The first bit begins right after it.
- `tail`: 0, or a number of active slots right after the last bit. The wire is at the idle level after that.

In `toggle` and `edges` the first change is taken from the idle level, where `start` ends.

**Clock and select.** `clock` = `{"idle": level, "edge": "late" or "early"}`:

- `late`: the clock is at its idle level in the first slot of a bit and at the other level in the second.
- `early`: the other way round.

In both the bit is read in the middle, where the clock changes.\
`select` = `none`, or `{"active": level, "lead": m, "trail": n}`: a third wire takes its active level m slots before the first bit and leaves it n slots after the end of the last bit. Without it, a message starts with the first change after a silence and ends with the next silence.

**Silence.** Inside a message the wire of a one-wire code never keeps its level for more than 16 slots, and a clock changes in every slot from its first change to its last. Between two messages all wires rest for at least 40 slots, counted from the end of the last bit, `stop`, `tail` or `trail`.

## 4. What is drawn

There are nine **shapes**, and each protocol gets one of them with equal chance. The rest is drawn with equal chance from the values that go with the shape.

| Shape | `code` | `start` | `tail` | `stuff` | `parity` |
|---|---|---|---|---|---|
| `word` | `word` | empty | 0 | none | none, even, odd |
| `level` | `level` | burst or sync | 1 to 4 | after 3 to 7 `equal` | none, even, odd |
| `toggle` | `toggle` | burst or sync | 1 to 4 | after 3 to 7: `equal`, or, with `on` = 0, also `ones` | none, even, odd |
| `halves` | `halves` | burst or sync | 1 to 4 | none | none, even, odd |
| `edges` | `edges` | empty, burst or sync | 1 to 4 | none | none, even, odd |
| `pulse` | `pulse` | empty, burst or sync | 1 to 4; 0 is also possible if the two active times differ | none | none, even, odd |
| `pairs` | `pairs` | burst or sync | 0 to 4 | none | none |
| `clock2` | `clocked`, `select` none | – | – | none | none, even, odd |
| `clock3` | `clocked` with `select` | – | – | none | none, even, odd |

- burst: `[m, k]`, m from 4 to 16, k from 2 to 8.
- sync: 4, 6, 8, 10 or 12 runs of one slot, then `[x, y]`, both from 2 to 4.
- `idle`, `one`, `on`, `stop`, `order`, `parity`, `clock` and the active level of `select` have the values of sections 2 and 3, with equal chance.
- `pulse`: a and b from 1 to 6 each, for zero and one; the two symbols differ.
- `select`: `lead` and `trail` from 1 to 4.
- `head`: 0, 1 or 2 bytes with equal chance; `length`: the three with equal chance; `mask`: 0 with a chance of one half, else 1 to 255.
- `check`: `none`, `sum`, `negsum`, `xor`, `crc8`, `crc16` with equal chance; `cover` with equal chance; `start`, `init`, `xorout`: 0, all ones, or any value, with a chance of one third each; `poly` any odd value; `mirror`, `first` with equal chance.
- `slot_ns`: from 600 to 30,000, evenly on a logarithmic scale, rounded to 0.1.
- `jitter`: every change of a wire that the device makes comes early or late by up to this part of a slot: 0 to 0.05, in steps of 0.01. Each change gets its own value. Changes that belong to one instant on two wires stay together.
- `gap`: the silence after a message of the device, 40 to 100 slots.
- `pins`: the wires are pins P0 to P7 of the chip, all different, in the order data, clock, select. Every other pin is open and reads 1.

No protocol is dropped, swapped or drawn again.

## 5. The lesson

1. The chip is connected to the wires of a device that speaks the drawn protocol. It drives none of them.
2. The device sends eight messages. Their payloads are drawn: 1 to 10 bytes, any values. The learner is told the payload of each.
3. The chip records the wires with its own [capture](../../docs/capture.md). The learner may ask to hear each one up to four times in all, for example to pick a better time step. Each time gets new jitter.
   On real wires, changes that belong to one instant can reach the chip up to 100 ns apart.
   The learner does not get what is not the signal: a record begins with the first change, and after the last one it shows silence to the end of its memory.
4. From the eight payloads and the entries of the chip's record alone the learner writes a sheet, or says that it is **not sure**. It is not told the shape, the wires, the slot or anything else of the drawn sheet. It knows this page.

## 6. The test

A program for the chip is made from the learned sheet and loaded through the host link: core 0 speaks, core 1 understands. Then:

- **Speak.** The device lets go of the wires. The chip puts them at their idle levels, and then the device listens. The host hands the chip eight payloads that were not in the lesson, again 1 to 10 drawn bytes. The device must read every one of them right, and every change of the wires must come within a quarter of a slot of the place where the device itself would have made it, counted from the first change of the message. Between two messages the chip must rest as section 3 says.
- **Understand.** The device sends eight more new payloads. The chip takes the message apart by itself, checks it, and hands the payload to the host. The device sends the next message when the host has the answer to the one before, and never before the silence `gap` is over. If the protocol has a check, the device then sends four messages in which one payload bit was turned over after the check was made (parity and stuffing fit the bytes that are sent, so only the check is wrong); the chip must report all four as damaged.

The outcome of a protocol is one of three:

| Outcome | Meaning |
|---|---|
| `learned` | all of Speak and all of Understand |
| `not sure` | the learner gave no sheet |
| `wrong` | a sheet, but something in the test did not hold |

What is judged is what goes over the wires, not the sheet: if two sheets describe the same messages, both are right.

**From the sheet.** The same test is also run with a program made from the drawn sheet itself. This asks a different question: can the chip speak a protocol that somebody writes down?

## 7. Who made what

The device with its judge, and the learner with the program maker, are written from this page by two AI agents that do not see each other's code.
