# Three devices in one chip, and two of them change

An I2C bus connects a computer with small parts, such as a thermometer or a memory (EEPROM).\
Here one chip takes the place of three such parts at the same time.\
Then two of them turn into another part, and the thermometer goes on answering:

![Three scenes. 1, before: the chip is a thermometer, a port expander and a memory. 2, the change, 1.7 ms: the thermometer stays, and a new program is loaded in the place of the other two. 3, after: the chip is a thermometer and a power supply. In each scene the computer on the I2C bus asks for the temperature and gets 23.5 degrees.](overview.png)

| Device | Address | Runs on | Program |
|---|---|---|---|
| Thermometer TMP102 | 0x48 | core 0, two harts | [`firmware/tmp102.pe`](../../firmware/tmp102.pe) |
| Port expander PCA9555 | 0x20 | core 1, hart 2 | [`expander_eeprom.pe`](expander_eeprom.pe) |
| EEPROM 24LC02B | 0x50 to 0x57 | core 1, hart 3 | the same file |
| Power supply with PMBus, after the change | 0x40 | core 1, hart 2 | [`firmware/pmbus.pe`](../../firmware/pmbus.pe) |

`expander_eeprom.pe` is two programs of `firmware/` behind one another.\
Its first lines name the four differences, and the test builds the same words from the two files and compares them.

## Run it

```sh
python3 examples/three_devices/run.py                  # all 26 cases, three at a time: about 20 minutes
python3 examples/three_devices/run.py --case swap_0    # one case: about 2 minutes
```

Run it from the top of the repository, with `iverilog` and `test/requirements.txt` installed as in [Try it](../../README.md#try-it).\
The last line is `THREE_DEVICES PASS` or `THREE_DEVICES FAIL`.

## Results

| Test | Result |
|---|---|
| The host asks all 112 addresses | only 0x20, 0x48 and 0x50 to 0x57 answer; with one device alone, only its own addresses |
| Each device does its work | temperature read in the order of the Linux driver, two EEPROM pages written and read back, four outputs set: all right |
| One device sees another | the thermometer's alarm pin is an input of the expander: the bit falls at 30 °C and rises after the temperature is read |
| 20 changes, there and back; core 1 stops and starts in 20 places of a temperature read | 238 temperature reads: 0 without an answer, 0 wrong |
| 11 changes in which core 1 stops or starts while one of its own devices is at work | 127 temperature reads: 0 without an answer, 0 wrong |
| Longest temperature read | 192.0 µs, the same during a change; the chip never holds SCL |
| From the start of a change to the first right answer of the new device | 1.8 to 2.3 ms in these 31 changes; 2.5 ms in the picture, where the host asks four addresses in turn |
| The old addresses after each of these changes | no answer |
| Control: the same change by a reset of the chip | 23 temperature reads: 18 without an answer, 4 wrong |
| Control: the change without step 4 below | the power supply never answers |
| Control: a wrong EEPROM address planted in the program | the test reports it |

[All tables](results/table.md), with every change and every cut; beside them the log and the list of all transfers of each case.

## The same change, transfer by transfer

Time runs from left to right, and each row is one address on the bus.\
Every bar is one transfer of the I2C host in the simulation, drawn at its own time and length: green if the device gave the right answer, white if nobody answered.\
The first row is green all the way: the thermometer.\
In the yellow part core 1 stands still for 1.7 ms, most of it while its new program is loaded.\
Below is one of the temperature reads on the two wires.

![Reads of four addresses over time: the thermometer answers all the time, the port expander and the EEPROM until core 1 changes, the power supply after it](change.png)

## How the change works

1. The computer behind the chip clears the run bits of core 1. Core 0 runs on.
2. The [debug unit](../../docs/debug.md) gives the two stopped harts one instruction each that releases SDA, so the bus is free again. Three more clear their other pins.
3. The new program goes into the program memory of core 1 over SPI.
4. The debug unit gives each hart an `ljmp` to the first word of its new program.
5. The run bits of core 1 are set again.

Two features of the circuit make this possible.\
Each core has its own program memory and its own run bits, so one core can be loaded while the other one works.\
The debug unit can run an instruction on a hart that is stopped, and `ljmp` moves its program counter; without that jump only a reset, which both cores share, brings a hart back to its first word.

The chip is not reset, the I2C host is not restarted, and nobody clears the bus.

## Conditions

- This is a simulation of the chip's Verilog, with the I2C host and the bus monitor of [`test/`](../../test).
- The thermometer's own clock is 100 times faster than in the real part: a conversion takes 100 µs instead of 10 ms, and it measures 800 times a second instead of 8. The bus and the other devices keep their real times.
- The bus runs at 400 kHz in the scans and the device cases, and at 250 kHz in the cases with a change, because the power supply's program needs a longer low time of SCL.
- The time of a change is mostly the loading of the program. Here SPI runs at 3.3 MHz.
- The EEPROM starts blank after each change, with all bytes 0xFF. The expander has no INT output here.
- Core 1 can stop in the middle of a transfer with one of its own devices. The host then sees no answer or wrong bits in the rest of that transfer, and has to repeat it.
- The host waits until the bus is free before it starts a transfer, as the I2C specification asks. After such a cut that took at most 13.6 µs here.
- A program that has ended with `halt` needs the reset; the programs here never end.
