# Results

Written by `run.py --keep`. All times are times on the simulated bus. The rows of every transfer are in the `.tsv` files beside this one.

## Who answers

| Harts that run | Addresses that answer, of 0x08 to 0x77 | Case |
| --- | --- | --- |
| all four | 0x20 0x48 0x50 0x51 0x52 0x53 0x54 0x55 0x56 0x57 | pass |
| 0 and 1, the thermometer | 0x48 | pass |
| 2, the expander | 0x20 | pass |
| 3, the EEPROM | 0x50 0x51 0x52 0x53 0x54 0x55 0x56 0x57 | pass |
| all four, and a fault planted in the EEPROM's address | 0x20 0x48 0x49 0x4a 0x4b 0x4c 0x4d 0x4e 0x4f | pass: the test reports it |

## Each device does its work

| What the host does | What it gets | Case |
| --- | --- | --- |
| reads the thermometer in the order of the Linux driver, the room at 23.5 °C | 23500, 23500, 23500 | pass |
| writes two pages of the EEPROM and reads them back | 3ca500ff123456789abcdef00f55aa81 | pass |
| sets four outputs of the expander to 1, 0, 1, 0 | pins P1 to P4: 1, 0, 1, 0 | pass |
| reads the thermometer's alarm through the expander: before, at 30 °C, after it has read the temperature | 1, 0, 1 | pass |

## The thermometer while two devices change

| Record | Changes | Temperature reads | No answer | Wrong value | Longest read, otherwise | Longest read, during a change | Longest wait for a free bus, otherwise | during a change | First right answer of the new device after | Case |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| core 1 stops and starts inside temperature reads | 20 | 238, 178 of them during a change | 0 | 0 | 192.0 µs | 192.0 µs | 0.0 µs | 0.0 µs | 1942.8 µs to 2297.6 µs | pass |
| core 1 stops inside a transfer with a device that goes | 11 | 127, 84 of them during a change | 0 | 0 | 192.0 µs | 192.0 µs | 0.0 µs | 13.6 µs | 1848.8 µs to 2136.6 µs | pass |
| the host asks all four addresses in turn, the record of the picture | 1 | 21, 10 of them during a change | 0 | 0 | 192.0 µs | 192.0 µs | 0.0 µs | 0.0 µs | 2516.0 µs | pass |
| control: the same change by a reset of the chip | 1 | 23, 18 of them during a change | 18 | 4 | 192.0 µs | 41.6 µs | 0.0 µs | 0.0 µs | 1813.4 µs | pass: the test sees the lost reads |
| control: the change without the jump to the first word | 1 | 18, 12 of them during a change | 0 | 0 | 192.0 µs | 192.0 µs | 0.0 µs | 0.0 µs | never | pass: the test sees that the new device is missing |

## Every change

The time runs from the first SPI edge of the change to the STOP of the first right answer of the new device.

| Case | New on core 1 | Words | Core 1 stops in | Core 1 starts in | Core 1 stands | First right answer after | Afterwards: supply, expander, EEPROM |
| --- | --- | --- | --- | --- | --- | --- | --- |
| swap_0 | power supply | 319 | START | address again, ACK clock, SCL low | 2019.6 µs | 2297.6 µs | right, no answer, no answer |
| swap_0 | expander and EEPROM | 285 | address again, ACK clock, SCL low | START | 1560.4 µs | 1950.7 µs | no answer, right, right |
| swap_1 | power supply | 319 | address, bit 2, SCL low | first byte, bit 1, SCL low | 2017.6 µs | 2291.6 µs | right, no answer, no answer |
| swap_1 | expander and EEPROM | 285 | first byte, bit 1, SCL low | address, bit 2, SCL low | 1558.4 µs | 1942.8 µs | no answer, right, right |
| swap_2 | power supply | 319 | address, bit 8, SCL high | first byte, bit 4, SCL high | 2005.6 µs | 2265.6 µs | right, no answer, no answer |
| swap_2 | expander and EEPROM | 285 | first byte, bit 4, SCL high | address, bit 8, SCL high | 1808.8 µs | 2167.2 µs | no answer, right, right |
| swap_3 | power supply | 319 | address, ACK clock, SCL low | first byte, bit 8, SCL low | 2017.6 µs | 2263.6 µs | right, no answer, no answer |
| swap_3 | expander and EEPROM | 285 | first byte, bit 8, SCL low | address, ACK clock, SCL low | 1796.8 µs | 2153.2 µs | no answer, right, right |
| swap_4 | power supply | 319 | address, ACK clock, SCL high | first byte, ACK clock, SCL high | 2021.6 µs | 2261.6 µs | right, no answer, no answer |
| swap_4 | expander and EEPROM | 285 | first byte, ACK clock, SCL high | address, ACK clock, SCL high | 1792.8 µs | 2147.2 µs | no answer, right, right |
| swap_5 | power supply | 319 | pointer, bit 4, SCL low | second byte, bit 2, SCL low | 2013.6 µs | 2247.6 µs | right, no answer, no answer |
| swap_5 | expander and EEPROM | 285 | second byte, bit 2, SCL low | pointer, bit 4, SCL low | 1800.8 µs | 2141.2 µs | no answer, right, right |
| swap_6 | power supply | 319 | pointer, ACK clock, SCL high | second byte, bit 7, SCL high | 2013.6 µs | 2225.6 µs | right, no answer, no answer |
| swap_6 | expander and EEPROM | 285 | second byte, bit 7, SCL high | pointer, ACK clock, SCL high | 1800.8 µs | 2119.2 µs | no answer, right, right |
| swap_7 | power supply | 319 | repeated START | second byte, ACK clock, SCL low | 2015.2 µs | 2221.2 µs | right, no answer, no answer |
| swap_7 | expander and EEPROM | 285 | second byte, ACK clock, SCL low | repeated START | 1799.2 µs | 2113.2 µs | no answer, right, right |
| swap_8 | power supply | 319 | repeated START | STOP | 2017.2 µs | 2219.2 µs | right, no answer, no answer |
| swap_8 | expander and EEPROM | 285 | STOP | repeated START | 1797.2 µs | 2109.2 µs | no answer, right, right |
| swap_9 | power supply | 319 | address again, bit 5, SCL high | after the STOP | 2001.2 µs | 2199.2 µs | right, no answer, no answer |
| swap_9 | expander and EEPROM | 285 | after the STOP | address again, bit 5, SCL high | 1813.2 µs | 2105.2 µs | no answer, right, right |

## Stops and starts in the middle of a transfer with core 1

| Case | Core 1 | What the host reads in that transfer | The host waits for a free bus | Next temperature | It starts after | First right answer of the new device after |
| --- | --- | --- | --- | --- | --- | --- |
| cut_0 | stop while the expander ACKs its address | nothing (no answer) | 0.0 µs | right | 43.2 µs | 2103.2 µs |
| cut_0 | stop while the power supply sends a 0 | c1 ff (wrong) | 0.0 µs | right | 63.2 µs | 1884.8 µs |
| cut_1 | stop while the expander sends the last bit, a 0 | ff ea (right) | 1.5 µs | right | 14.7 µs | 2074.6 µs |
| cut_1 | stop while the power supply ACKs its address | 1f ff (wrong) | 0.0 µs | right | 79.2 µs | 1900.8 µs |
| cut_2 | stop while the expander sends a 0 | ff e1 (wrong) | 0.0 µs | right | 27.2 µs | 2087.2 µs |
| cut_2 | stop while the power supply sends a 1 | ff ff (wrong) | 0.0 µs | right | 71.2 µs | 1892.8 µs |
| cut_3 | stop while the EEPROM sends the last bit, a 0 | 00 00 (right) | 13.6 µs | right | 26.8 µs | 2086.8 µs |
| cut_4 | stop while the EEPROM ACKs its address | nothing (no answer) | 0.0 µs | right | 43.2 µs | 2103.2 µs |
| cut_4 | stop while the power supply receives a byte | nothing (no answer) | 0.0 µs | right | 27.2 µs | 1848.8 µs |
| cut_5 | stop in the EEPROM's write cycle | 17 80 (right) | 0.0 µs | right | 185.6 µs | 2007.2 µs |
| cut_5 | start inside a transfer to the new device's own address | nothing (no answer) | 0.0 µs | right | 25.2 µs | 2136.6 µs |
