# The chip reads recordings of real devices

Other people recorded the wires of real devices: sensors, memories, keyboards, remote controls.\
We played 255 of these recordings to the chip. In **248 of the 255** it read exactly the same as sigrok, a free program that many people use to read such signals:

![On top the wire of a TV remote control, recorded by someone else while the power button was pressed: a long start pulse, then four bytes. One arrow leads to this chip, one to the program sigrok. Each of them reads 40 BF 12 ED. Below: both read the same in 248 of 255 public recordings.](recordings.png)

"The same" means every byte, every start and stop, and every error in the signal, in the same order.\
The chip is the circuit that we submit, in simulation. It runs the programs from [firmware](../../firmware/) as they are; only their settings, such as the bit rate, are filled in.

| Signal | In the collection | Selected | The same |
|---|---|---|---|
| UART: serial ports, MIDI, LIN, readers for RFID tags | 256 | 109 | 105 |
| I2C: memories, sensors, clocks, a game controller | 166 | 111 | 110 |
| DMX512: stage lights | 17 | 13 | 13 |
| Infrared remote controls: NEC, RC-5, RC-6 | 17 | 9 | 9 |
| CAN: the bus in cars and boats | 16 | 4 | 4 |
| Gray code: rotary knobs (generated) | 5 | 2 | 1 |
| PT2262: a radio remote control | 3 | 1 | 1 |
| PS/2: a keyboard | 2 | 2 | 1 |
| Qi: wireless chargers | 2 | 2 | 2 |
| I2S: sound | 2 | 1 | 1 |
| Wiegand: a door card | 1 | 1 | 1 |
| All other signals | 531 | 0 | |
| **Sum** | **1,018** | **255** | **248** |

12 more recordings were used to write this test (11 selected ones and one that is longer than the limit). They are not counted in the last two columns; 11 of the 12 read the same.

## Where the recordings come from

[sigrok-dumps](https://github.com/sigrokproject/sigrok-dumps) is the public collection of the sigrok project, made by its users with many kinds of logic analyzers.\
Of the 255, 239 were recorded from devices and 16 were generated (9 MIDI, 5 LIN, 2 Gray code). We count a recording as generated if its folder or README says so. 33 of the 239 have no README; their folder or file names the device.\
The collection is in the public domain "unless noted otherwise", and the READMEs of the selected recordings note nothing else. The recordings are not copied here.

## Why these 255

The [rule](RULE.md) was written down before the chip read the first of them. [census.tsv](census.tsv) has a line for each of the 1,018 and gives the reason for each of the 752 that are left out:
for 337 our program is one side of the talk and answers, it does not only listen; for 147 we have no program; 105 do not say their bit rate or their wires; 86 are longer than 2 seconds (5 for the rare signals), because one second takes one to two minutes to simulate; 77 have other reasons.\
In 4 of the UART recordings three wires change; the first two of them are read.

sigrok, but not the chip, had read the recordings before the rule was fixed. Two recordings of a remote control were left out after sigrok had misread them; their README says that a tolerance of 5 %, which this sigrok has, is too small for them.

## The seven that differ

- **`rotary-ramp`** (Gray code, generated): the count is two bytes, and three times the host reads it between the change of one and of the other. sigrok: 5376. Chip: 5120, then 5376. All 12,732 counts of sigrok are there.
- **`rding_temper_..._snippet`** (I2C): each message stops while the clock of the last acknowledge bit is still high. sigrok counts the byte before it, the chip's program leaves it out, 32 times.
- **`ps2_keyboard_asdfgh_no_inhibit`** (PS/2): the keyboard gives 11 clocks for each byte. sigrok waits for a 12th and loses its place: 1c, f8, 87, 63. Chip: 1c, f0, 1c, 1b, the codes of the keys that were pressed.
- **`ampel64_4800_8n1_frame_errors`** (UART): a low pulse lasts less than half a bit. The chip's program takes it for a start bit and reads a6 with an error; sigrok waits for the next one and reads 53 with an error.
- **`mifare_..._106000`** (UART, three recordings): the README says 106,000 bits per second, the signal has 115,200. So both sides read mostly errors, and not the same ones. At 115,200 they read the same.

Does the comparison notice a mistake? We changed one bit in the signal of 39 recordings that had been read the same. The chip's list was different from the one before in all 39.\
With the changed signal for both, chip and sigrok read the same again in 33. In the other 6 they treat the broken message differently: one drops it, the other reports an error or a wrong value.\
"The same as sigrok" is not always "right": the PS/2 keyboard above shows it, and a mistake that both make would stay hidden.

## Run it

It needs Linux, Python 3.10 or later, Verilator 5, a C++ compiler and `sigrok-cli` 0.7.2 (a package of Ubuntu and Debian).

```sh
git clone https://github.com/sigrokproject/sigrok-dumps ../sigrok-dumps && git -C ../sigrok-dumps checkout 0ad13477
bash examples/recordings/bench/build.sh                                                             # once
python3 examples/recordings/run.py ../sigrok-dumps uart/errors/ampel64_4800_8n1_ok.sr               # one recording: some seconds
python3 examples/recordings/run.py ../sigrok-dumps --jobs 8 -o again.jsonl                          # all: 45 minutes with 8 processes
python3 examples/recordings/same.py examples/recordings/results/recordings.jsonl again.jsonl        # is it what we got?
```

[census.py](census.py) makes the selection again and [controls.py](controls.py) the test with wrong bits. A [job on GitHub](../../.github/workflows/recordings.yaml) does all of this on twelve machines.
