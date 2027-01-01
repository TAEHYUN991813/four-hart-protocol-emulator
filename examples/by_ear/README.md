# The chip learns a protocol by listening

A device speaks on a wire. We do not say which rules it uses.\
The chip listens to eight of its messages.\
Then it speaks the same protocol with new messages, and understands new messages of the device:

![Four steps. 1, listen: the device sends eight messages, and the chip records the wire. 2, learn: a program finds the rules, such as the time of one bit and the check at the end. 3, speak: the chip sends eight new messages, and the device reads them all. 4, understand: the chip reads a new message of the device and refuses a damaged one.](by_ear.png)

The learner knows the bytes inside the eight messages, as if you had pressed known keys on a remote control, and it knows the [list of possible rules](rules.md).\
It is not told which of them this device uses.\
The device was not ours to choose: a public random number drew 1,000 protocols from that list after all programs here were frozen.

| | Protocols | Learned, and every new message right | Not sure | Wrong |
|---|---|---|---|---|
| In simulation, with the circuit that we submit | 1,000 | **997** | 3 | 0 |
| On real wires, the circuit in an FPGA and a microcontroller as the device | 1,000 | **997** ([119 of them only to understand](#on-real-wires)) | 3 | 0 |

"Not sure" is an answer: two different rules explain all eight messages, and the program does not guess.\
For example, two sets of rules can differ only in messages of even length. If all eight messages happen to have odd lengths, nothing in them shows which set it is.

## Who does what

| Part | Where it runs | What it does |
|---|---|---|
| Listen | the chip | its [capture](../../docs/capture.md) writes down every change on the wires, to 20 ns |
| Learn | a program on the PC, [`learn.py`](learn.py) | finds the rules in that record, or says that it is not sure |
| Write the firmware | a program on the PC, [`program.py`](program.py) | turns the rules into two programs for the chip |
| Speak | the chip, core 0 (harts 0 and 1) | makes the signal from the bytes of the host |
| Understand | the chip, core 1 (harts 2 and 3) | takes the signal apart, tests its check, and hands the bytes to the host |

The circuit stays the same for all protocols. Only the two programs change: 135 to 313 instructions together.

## Nine ways to put the same bytes on a wire

Each protocol uses one of these nine shapes. The figure shows one example of each; which level or edge stands for a 1 is drawn, too:

![The same two bytes in nine shapes, one row each. word: a start, eight bits and a stop. level: 1 is high, 0 is low. toggle: a 1 changes the level. halves: a 1 falls in the middle, a 0 rises. edges: a 1 changes twice, a 0 once. pulse: a 1 is long, a 0 is short. pairs: two bits pick one of four places. clock2: a clock marks each bit. clock3: a third wire frames the message.](by_ear_nine.png)

The random number also draws everything else: the time of a bit (0.6 to 30 µs), the order of the bits, bytes at the head, a length, a mask on every byte, parity, extra bits, a start signal, and a check of one of five kinds with its own numbers, or none.\
The page [rules.md](rules.md) fixes all choices and their chances. We wrote that page; which 1,000 protocols come out of it was not ours to choose.

## Try it

```sh
bash examples/by_ear/bench/build.sh                                        # once: the simulation of the chip, with Verilator
python3 examples/by_ear/run.py examples/by_ear/results/draw.json --id e0731   # one protocol: some seconds
python3 examples/by_ear/run.py examples/by_ear/results/draw.json --jobs 8      # all of them
```

The last line counts them: `BY_EAR 1,000 protocols: learned 997, not sure 3, wrong 0`.

It needs Python 3.10 to 3.13 and Verilator 5 on Linux.\
A [job on GitHub](../../.github/workflows/by_ear.yaml) learns all 1,000 again on ten machines and compares each one with the recorded result.

[Do it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/by_ear.html): you make up the rules, and the chip finds them out.

## What the learner writes

For protocol e0731 it said:

- one wire, P5, rests high
- one bit lasts 7.79 us; a 1 is high
- every byte begins with one low bit and ends with 1 high
- low bit first
- the message starts with 0x00
- every payload byte is XORed with 0xBE
- the last byte is the sum of all bytes

## Why you can believe the numbers

- **The draw.** The page of rules and all programs have a [time stamp](results/time_stamp/) from before the random number existed. `python3 examples/by_ear/draw.py verify examples/by_ear/results/draw.json` draws all 1,000 again and tells how to check the signature of the random number.
- **The learner cannot look.** It runs in a locked process of its own ([`box.py`](box.py)). Only the eight known payloads and the chip's records go in. The Linux kernel refuses it files, the network and other programs, and [`box_test.py`](box_test.py) tries 16 ways around that.
- **The test notices mistakes.** With one bit of one payload told wrongly, the learner said "not sure" 1,000 times out of 1,000. With one rule changed in the program, the device refused 1,000 of 1,000.
- **The judge is strict.** The device must read every new message, and every change on the wire must be within a quarter of a slot of its place. A slot is the shortest time step of the protocol. The largest offset was 0.08 in simulation and 0.16 on real wires.
- **The programs alone.** Made straight from the drawn rules, without listening, they passed for 1,000 of 1,000.
- **Each main run was done once**, and the result of every protocol is in [results](results/).

## On real wires

The chip is the submitted circuit in an FPGA (ZCU104). The device is a microcontroller (STM32G474) that knows the drawn rules and plays them on three wires.\
On this bench the chip can drive two of the wires. So it learned 878 protocols to speak and to understand, and the 119 with three wires only to understand.

| | In simulation | On real wires |
|---|---|---|
| New messages that the chip spoke, all right | 7,976 | 7,024 |
| New messages that it understood, or refused because one bit was damaged, all right | 11,344 | 11,344 |
| Protocols learned from eight messages heard once each | 852 | 842 |

For the others it asked to hear some messages again, each at most four times in all, to measure the time of a bit better.\
In 155 of the 1,000 protocols a message has no check, so nothing in it can show a damaged bit. These got no damaged messages.

`python3 examples/by_ear/replay.py examples/by_ear/results/draw.json examples/by_ear/results/wires_*` needs no board: it learns and judges again from what was recorded on the wires, and gets the same result.

The same records were judged a second time by [`second_judge.py`](second_judge.py), which shares no code with the first judge. An AI agent wrote it before the main run from [rules.md](rules.md) and the page about the recorder alone.\
It comes to the same result for each of the 1,000 protocols, and ends with `disagreements 1`. That one is about a recorded lesson, not about the chip's messages:
in one of the 8,179 records, of protocol e0781, a change stands 1.04 times as far from its place as the second judge allows.\
The recorder wrote that message in steps of 4 clocks, and one slot is 34 clocks. So it left out one clock at most of the changes, and these small errors added up; [its page](../../docs/capture.md) allows up to three. The second judge expects them to go both ways. We saw this after the run and left the program as it was.
