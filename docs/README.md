# Documents

Every page of `docs/`, in five groups for a reader who judges the design, then the protocol pages.
- [writeup.md](writeup.md): the whole entry in about ten minutes: what is new, and how we know that it works
The repository's front page is the [README](../README.md); the full description is [overview.md](overview.md). \
Earlier revisions cited in docs by commit hash are commits of the private repository the design was developed in; this repository has the final tree only. [docs/private_history_map.tsv](private_history_map.tsv) gives the tree ids and the `src/*.v` digest of every cited commit ([`tools/private_history_map.py`](../tools/private_history_map.py)).

![A number in a document is looked up in the ledger, which names its raw log; the checker counts it again from the log, and the result must be the same number](fig/fig19_chain.png)

*The ledger names the raw file behind a number in these documents, and `python3 tools/ledger_check.py check` computes the number again from that file and compares. The ledger marks the few numbers that cannot be computed again, such as those whose raw log is kept outside the repository.*

## Start

What the chip is, what is claimed and where to begin.

| Page | What it is |
|---|---|
| [writeup.md](writeup.md) | The chip in ten minutes |
| [overview.md](overview.md) | Four-Hart Protocol Emulator: the full description |
| [submission.md](submission.md) | Submission summary for judges |
| [submission_details.md](submission_details.md) | Submission details for judges: the long version of submission.md (every grade and RTL revision) |
| [claims.md](claims.md) | For each claim, a command to paste into a clone, the line it prints, its time and tools; first, [one command](../tools/recheck.py) that counts the numbers of the README again |
| [faq.md](faq.md) | Questions a reviewer may ask |
| [brief.md](brief.md) | The protocols the brief names, one by one |
| [protocols.md](protocols.md) | Protocols, one row each |
| [info.md](info.md) | The Tiny Tapeout datasheet page |
| [demo/README.md](demo/README.md) | Six pages to open in a browser, with the chip translated from its Verilog. In one you make up a protocol and the chip learns it by listening; in the second you hide two numbers and the chip finds them; in the third you change its program and see what the other side makes of it; in the fourth you draw a protocol of your own and the page writes the program; in the fifth you pick one of 48 protocols and see its pins and what sigrok reads from them; in the sixth you run the gates of the final layout, see them switch, and break one |

## Design

How the chip works, block by block.

| Page | What it is |
|---|---|
| [architecture.md](architecture.md) | Architecture |
| [pblock.md](pblock.md) | Protocol Block: the helper of each core that moves the bits of fast buses |
| [files.md](files.md) | The files of `src` and `tools`, one line each, in English |
| [capture.md](capture.md) | Capture (on-chip logic analyzer) |
| [dly.md](dly.md) | Delay lines of P0 to P3 |
| [mbist.md](mbist.md) | SRAM self test (MBIST) |
| [debug.md](debug.md) | Debug unit: breakpoints, single steps and injected instructions |
| [tickgen.md](tickgen.md) | Fractional tick generator (R7) and `twait.f` |
| [errata.md](errata.md) | Errata: three known defects of the submitted circuit, and how to avoid them |
| [isa3.md](isa3.md) | Instruction additions: edges on every clock, waits on patterns and events |
| [dual_role.md](dual_role.md) | Same pins, two roles |
| [reset_clock.md](reset_clock.md) | Clock duty and reset release |
| [int5.md](../evidence/docs_record_20261211/int5.md) | int5: SRAM data memory, 1024-word program, two cores |
| [host_read_steal.md](host_read_steal.md) | Host reads of the shared SRAM without a steal: the design, and what v3 built |

## Evidence

How each claim is checked, on which RTL, and what the checks miss.

| Page | What it is |
|---|---|
| [verification.md](verification.md) | Verification |
| [revisions.md](revisions.md) | Revisions: which RTL a result belongs to |
| [evidence_grades.md](evidence_grades.md) | Evidence grade of each test module |
| [test_gaps.md](test_gaps.md) | Gaps found in the tests |
| [spare_bit_audit.md](spare_bit_audit.md) | Audit of the spare register bits taken by 4b (EDGE bit 4, SPMH bit 6, SPVH bits 6 and 5): every write in the firmware and the tests |
| [mutation.md](mutation.md) | Mutation testing |
| [iss.md](iss.md) | Reference model and differential test |
| [petime.md](petime.md) | Static deadline check |
| [thirdparty.md](thirdparty.md) | Tests against third-party device models |
| [sigrok.md](sigrok.md) | Third-party decode with sigrok |
| [spec_tables.md](spec_tables.md) | Timing tables: one table, three judges |
| [witness.md](witness.md) | Witness harts (on-chip protocol checkers) |
| [inject.md](inject.md) | Error injector chosen by a table (UART, I2C, SPI) |
| [evidence/README.md](../evidence/README.md) | What each evidence folder holds, with receipts and hashes |
| [formal/README.md](../formal/README.md) | The proofs: properties, scripts, logs and planted bugs |
| [test/README.md](../test/README.md) | How to run the tests |
| [ledger.yaml](ledger.yaml) | Every number the documents state, with the raw file it comes from |
| [numbers/first_screen.md](numbers/first_screen.md) | Every number of the README, the first tables of the overview and the submission page, and how each is checked: computed from its raw file by `tools/readme_numbers.py` (markers), compared by the ledger, or not generated and why |

## Hardware

Layout, FPGA boards and the chip measuring the other side.

| Page | What it is |
|---|---|
| [bringup.md](bringup.md) | First-day bring-up on the Tiny Tapeout demo board |
| [margin.md](margin.md) | Margin scan: the chip maps a device's timing window by itself (first version) |
| [can_dist.md](can_dist.md) | CAN bit disturber and sample point measurement (`firmware/can_dist.pe`) |
| [overview.md (section)](overview.md#11-physical-implementation) | Physical implementation: the hardening runs and their margins |
| [overview.md (section)](board/earlier_versions.md#board-demonstration-earlier-rtl-against-real-devices) | Board demonstration: earlier RTL against real devices, with Vivado ILA screens |
| [fpga/zcu104_demo/g474_spi_slave/README.md](../fpga/zcu104_demo/g474_spi_slave/README.md) | The Protocol Block's SPI demonstration against an STM32G474: firmware, scripts and the result of the board run |

## Flexibility and AI use

New protocols without an RTL change, what is new, and how AI tools were used.

| Page | What it is |
|---|---|
| [flexibility.md](flexibility.md) | Flexibility: frozen RTL and sealed held-out protocols |
| [instructions/README.md](instructions/README.md) | Every instruction with an example that runs, what goes into the program memory, and three ordinary programs: a sum, a maximum, a product |
| [first_protocol/README.md](first_protocol/README.md) | Adding a protocol yourself: a worked example (74HC595) with firmware, model, test and a planted bug; `first_protocol/check.sh` runs it |
| [your_protocol/README.md](your_protocol/README.md) | A protocol that you make up: you write its text, your own coding agent writes the tests and the program, and `your_protocol/check.sh` says whether the submitted circuit runs it |
| [novelty.md](novelty.md) | What is new |
| [pegen.md](pegen.md) | pegen: firmware from a table of levels |
| [ai-use.md](ai-use.md) | Use of AI tools |

## Protocols

One page per protocol or family (99 pages); [protocols.md](protocols.md) gives each one's firmware, tests, board runs and limits in one table. \
[abz](abz.md) · [adb](adb.md) · [arinc429](arinc429.md) · [avrisp](avrisp.md) · [avsbus](avsbus.md) · [bridge](bridge.md) · [can](can.md) · [can_j7](can_j7.md) · [canfd](canfd.md) · [cec](cec.md) · [cjtag](cjtag.md) · [dali](dali.md) · [dcc](dcc.md) · [display](display.md) · [dmx](dmx.md) · [dmx512](dmx512.md) · [ds18b20](ds18b20.md) · [dshot](dshot.md) · [eeprom24](eeprom24.md) · [eeprom256_fram](eeprom256_fram.md) · [eeprom93](eeprom93.md) · [endat](endat.md) · [ethernet_pb](ethernet_pb.md) · [gamepad](gamepad.md) · [hdlc](hdlc.md) · [i2c](i2c.md) · [i2c_maps](i2c_maps.md) · [i2c_sniff](i2c_sniff.md) · [i2s](i2s.md) · [i3c](i3c.md) · [iolink](iolink.md) · [ir](ir.md) · [ir2](ir2.md) · [iso7816](iso7816.md) · [j1708](j1708.md) · [j1850](j1850.md) · [jtag](jtag.md) · [jtag_tap](jtag_tap.md) · [keypad](keypad.md) · [kline](kline.md) · [knx](knx.md) · [led](led.md) · [lin](lin.md) · [mdio](mdio.md) · [midi](midi.md) · [mil1553](mil1553.md) · [modbus](modbus.md) · [modbus256](modbus256.md) · [modbus_master](modbus_master.md) · [morse](morse.md) · [net](net.md) · [nmea_pps](nmea_pps.md) · [nrf24](nrf24.md) · [onewire](onewire.md) · [ook](ook.md) · [pca9555](pca9555.md) · [pdm](pdm.md) · [peci](peci.md) · [picicsp](picicsp.md) · [pmbus](pmbus.md) · [profibus](profibus.md) · [ps2](ps2.md) · [psi5](psi5.md) · [qi](qi.md) · [rcser](rcser.md) · [rdm](rdm.md) · [rffe](rffe.md) · [rmii](rmii.md) · [sdi12](sdi12.md) · [sdnative](sdnative.md) · [sdspi](sdspi.md) · [sent](sent.md) · [servo](servo.md) · [sgpio](sgpio.md) · [sht1x](sht1x.md) · [slip_ppp](slip_ppp.md) · [smbus](smbus.md) · [spacewire](spacewire.md) · [spdif](spdif.md) · [spi](spi.md) · [ssi_biss](ssi_biss.md) · [swd](swd.md) · [swd_md](swd_md.md) · [swo](swo.md) · [timecode](timecode.md) · [tmp102](tmp102.md) · [uart](uart.md) · [updi](updi.md) · [usb_fs](usb_fs.md) · [usb_ls](usb_ls.md) · [usbpd](usbpd.md) · [vga](vga.md) · [w25q](w25q.md) · [w25q_quad](w25q_quad.md) · [wiegand](wiegand.md) · [ws2812](ws2812.md) · [xy2](xy2.md) · [zacwire](zacwire.md)
