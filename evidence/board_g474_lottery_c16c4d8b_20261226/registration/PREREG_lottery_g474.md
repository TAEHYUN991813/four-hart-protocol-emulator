# Registration: protocols from the lottery, and PS/2, over wires

Written 2026-12-26 23:33 (KST), before the run. A time stamp (`PREREG_lottery_g474.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

A public random source picked 14 protocols from our list after the circuit was fixed, and each got its firmware then. All of them ran in simulation, against models that we wrote. Do five of them also work over wires, with something on the other side that is not ours? And PS/2, the one protocol of the competition's list that had not met any real device?

| Protocol | The chip is | On the other side: an STM32G474 microcontroller, and what in it is not ours |
|---|---|---|
| M-Bus (from the lottery) | a meter, `mbus.pe` unchanged | the UART unit of the microcontroller, with parity, framing and noise checks in hardware; the public library libmbus makes every request and parses every answer |
| SeaTalk 1 (from the lottery) | a talker and a listener on one wire, `seatalk1.pe` unchanged | the UART unit in its single-wire mode with 9-bit characters |
| DS1302 (from the lottery) | the clock chip, `ds1302.pe` with its pin numbers changed | the public driver arduino-ds1302, compiled unchanged; we gave it only its four pin functions |
| HDQ (from the lottery) | the battery gauge, `hdq_device.pe` unchanged | the public script hdq.py, run unchanged on a PC; the UART unit is its serial port |
| PlayStation pad (from the lottery) | the pad, `psx_pad.pe` with its pin numbers changed | the SPI unit as the console; the wire that acknowledges a byte is not connected, because the board has four wires |
| PS/2 | a keyboard, `ps2_device.pe` unchanged | a timer unit that captures each edge of the clock, and the DMA that reads or writes the data line at that edge; the program that checks the frames is ours |

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, joined to the microcontroller by wires on a breadboard.

A second microcontroller board (an STM32F446) is still wired to the same four lines. On the evening of 2026-12-26 a separate test showed that it can pull a line low by itself, when nobody drives the fourth line and noise on that line works as its debug clock. So the runner puts its debug port back to sleep before the first row and after the rows that use the fourth line as a clock. In all other rows the pin of the microcontroller on the fourth line is set to low and locked. The runner checks both and stops if a check fails.

## The run

`PLAN=plan_main.tsv UNITS_GO=1 bash run_units.sh`, once: 31 rows, 12 of them controls. The seeds come from a hash, so nobody picks them. If a tool fails (the cable, the debugger, the board's network), the whole run is started again once, and both attempts are kept and told. A wrong count is not a tool failure: it stays a failure and is told as one, protocol by protocol.

## The rules

The judge is `judge_units.py`, which calls `judge_lottery5.py`. It prints PASS only if every row passes, and a control passes when the planted error shows. A protocol counts as shown only if all of its rows pass. The scripts `count2_*.py` count the same lines a second time; they share no code with the judge.

```
Rules (every number fixed before the run):
  mbus_<baud>_a<addr>    the chip is an M-Bus slave (mbus.pe), USART1 of the G474 the master, 8E1 with parity, framing and noise flags
                         of its own; every request frame made by libmbus, every answer parsed by libmbus. Every round: SND_NKE answered
                         E5; REQ_UD2 (FCB 1, FCB 0, test address FE, and again after an SND_UD) answered with an RSP_UD that libmbus
                         parses (check sum, lengths, stop byte), C 08, the chip's address, CI 72, the identification, version, access
                         number and every record value of the seed; no answer to another address, to a wrong check sum, to odd parity
                         or to SND_UD; no parity, framing, noise or overrun flag; the first answer byte between 11 and 330 bit times
                         after the request (M-Bus documentation p.25, the 50 ms part not used); the chip's data memory as loaded, no
                         hart late; the bit rate of the G474 within 0.1 % of the name
  ctl_mbus_lfield        planted bug (L field one short): every RSP_UD refused by libmbus, every E5 still there
  ctl_mbus_rxpar         planted bug (parity of received characters not checked): the request with odd parity answered every round
  ctl_mbus_rate          the G474 at half the chip's bit rate: no request answered as wanted
  stk_send_<baud>        the chip is a SeaTalk 1 talker (seatalk1.pe SEND, one open-drain line), USART1 of the G474 in single-wire
                         half-duplex mode with 9-bit characters (bit 8 = command bit) listens: every datagram of the seed arrived
                         whole and right, in order, no cut datagram, no stray character, no framing, noise or overrun flag, at least
                         10 bit times of mark before every command character (Part 1, collision management), no mark inside a datagram
                         longer than half a bit; the chip answered A0 with 0 collisions to every SEND; no hart late
  stk_listen_<baud>      the G474 sends the datagrams of the seed (each character read back unchanged through the half-duplex echo, no
                         flag); the chip, listening, reported every one of them right and in order, then A0; no hart late
  ctl_stk_cmdbit         planted bug (command bit on every character): no datagram arrives right at the G474
  ctl_stk_msb            planted bug (received bits taken MSB first): not every datagram reported right by the chip
  ctl_stk_rate           the G474 at twice the chip's bit rate: no datagram arrives right
  ps2_rx[_b]             the chip is a PS/2 keyboard (ps2_device.pe), the G474 the host: TIM3 captures every falling CLK edge and DMA copies
                         the DAT level at that edge. Every scan code of the seed arrived in order as one 11-clock frame with start 0, odd
                         parity and stop 1; no cut frame; clock period inside a frame 60 to 100 us (10 to 16.7 kHz) and at least 50 us
                         from one frame to the next; the board wrote all of them into the chip; no hart late
  ps2_tx[_b]             the G474 sends commands (request to send, the bits written by DMA at the device's falling edges): every command
                         acknowledged at the 11th clock, every answer as the keyboard's (FA, EE, FA AA after FF, the last byte again
                         after FE, FE after a byte with a wrong parity bit) in frames without error; the chip reported every command
                         byte with status 1 exactly for the planted wrong parity bits; no hart late
  ps2_inh_k<k>           the G474 inhibits every frame at its k-th falling edge (CLK held low by PA9, written by DMA at that edge, let go
                         150 us later): every frame stopped there with its first k bits right, then sent again whole and right (Chapweske:
                         abort and retransmit when the host inhibits before the 11th clock); the board wrote all bytes; no hart late
  ctl_ps2_par            planted bug (even parity sent): every frame has a parity error at the G474
  ctl_ps2_noack          planted bug (no acknowledge): no command acknowledged
  ds1302_<x>             the chip is a DS1302 (ds1302.pe with its pins moved), the G474 runs the public driver arduino-ds1302 unchanged:
                         every round the control register reads 00 after writeProtect(false) and 80 after writeProtect(true); the time
                         set by the burst write comes back from the burst read (the second may be one later); 31 RAM bytes by burst and
                         one by the single write come back; the single write with write protect on is refused. Last RAM as the seed's
                         last round at the G474 and in the chip's data memory. The clock: 0 s at 0.5 s after the time was set, s seconds
                         at s + 0.5 s (the G474's crystal against the chip's 1 ms tick), across 31-12-99 23:59:59 to 01-01-00, and no
                         second while halted; no hart late
  ctl_ds1302_wp          planted bug (write protect not obeyed): the single write with write protect on taken in every round
  hdq_<baud>_<x>         the chip is an HDQ device with 128 registers (hdq_device.pe), the host is the public hdq.py (hdq_python, TI SLUA408A
                         UART method) run unchanged on the PC; its serial port is USART1 of the G474 in single-wire half-duplex mode on
                         the HDQ line. Its demo writes 01 and 00 to registers 0 and 1 and must print value 0x0001; every round of -f
                         must print all 64 register pairs as the seed has them (with 01 00 in the first pair); every run ends without
                         an exception; no framing or overrun flag on the bytes read (the byte read after the break excepted); the noise
                         flag is counted but not ruled: a device 0 is 113 us low and its end falls on the sample of UART bit 5 or 6
                         (112.8 us), so the three samples may differ there (seen in the simulation), and hdq.py's F8 rule reads C0 and E0 alike;
                         the chip's registers at the end as the seed with 01 00; no hart late
  ctl_hdq_bug_one        planted bug (a 1 sent 75 us low): not every pair printed as the seed
  ctl_hdq_rate           the G474 at 38400 instead of 57600: not every pair printed as the seed
  psx_<kind>             the chip is a PlayStation pad (psx_pad.pe with its pins moved), SPI1 of the G474 the console (CPOL 1, CPHA 1, LSB
                         first, 281 kHz, the shift register of the unit): every pad access answered FF, the ID, 5A and the switch and
                         analog bytes of the seed; every memory card access (first byte 81) left without an answer (FF); the chip's
                         last MOT bytes those of the last pad access, its count of accesses that of the G474 (modulo 256); no hart late
  ctl_psx_msb            planted bug (answer bits MSB first): no pad access answered right
```

## What was measured before

- The whole plan ran once for practice on 2026-12-26 from 23:00 to 23:14 (KST), with other seeds (`g474_lottery_dev_c16c4d8b_20261226_2300`). 29 of the 31 rows were as the rules want. The two HDQ rows were not: 160 of 640 register pairs came back as the seed.
- The mistake was in our script that loads the chip on the board. It wrote the 128 registers of the battery gauge one after the other from address 0x00. The host link of the chip has bytes 0 to 31 of that memory at 0x00 and bytes 32 to 127 at 0xA0, so only the first 32 registers had the values of the seed.
- `board/hdq_board.py` was corrected. The programs of the chip and of the microcontroller, the plan, the judge and the rules were not changed. The four HDQ rows ran again from 23:24 to 23:30 (`g474_lottery_dev_c16c4d8b_20261226_2324`), and all four were as the rules want.
- One rule had been changed before any run on the board: the noise flag of the HDQ rows is counted but not ruled, for the reason that the rule gives.
- The seeds of the registered run are new. The text that they come from is the SHA-256 of the result lines of the two practice runs, one file after the other (f38cea27...).

The development runs are kept beside the run. No number of theirs is used for a claim.

## What it cannot show

- An FPGA is not the chip. The microcontroller and the wires are one example each.
- No meter, instrument, battery, console or keyboard of a maker takes part. What is not ours is named in the table.
- The levels are 3.3 V. M-Bus, SeaTalk 1 and PS/2 have other levels on their real cables.

## The files

| File | SHA-256 |
|---|---|
| plan_main.tsv | `070d8246ac500f626bc8c798b0193a24ef207e3e33aa2fc13fc811b418553dd3` |
| run_units.sh | `e36b87347eb13e68a4003c847e8e3d9e49a7dc1e96200fd8ab7d82ea0859b859` |
| zcu104_demo_e3_strip.bit | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
| board/ds1302_board.py | `b4151db49e6a6e3f3a8db61f085f164837e00bc7c658ab652ff7f514a41c135e` |
| board/hdq_board.py | `b040200cc760e76f0d487550393d1d94c1f5867539e0cd0e54b6386313da2f30` |
| board/mbus_board.py | `bf719d8d35a36fec060bd9d0d3009a9d9b3b27e4554cb4cb6fe8500e908c7657` |
| board/ps2_board.py | `e7ec982671eb8c66ac09930a8a84554caefab2c6c85160271ac6617959fea8c1` |
| board/psx_board.py | `3e4cebe1199e0284d26c66ada92f5d5b05b6303327c17a653f331b0434e49cf2` |
| board/stk_board.py | `fdd10aaa3422bccd3d245fb6287271e6e6c033cf78932e84e0a0621f0a75ba6d` |
| chip/ds1302_g474.pe | `ae92d3993a9a6f0ee765fd8f1a0125cd18247a00ea38ffe27c5d0789c47a68aa` |
| chip/ds1302_g474_bug_wp.pe | `c8db590b7408f9034c255dfc0df6251272e85486d7ec81a3c0fcd322729d575e` |
| chip/hdq_device_bug_one.pe | `693c2e2a99e1c31234533972d23a620721d2c190b6dca1a8ee9f585c062bcb07` |
| chip/mbus_bug_lfield.pe | `ded10c6295546d5d8be920d6575e278e78d96d92e885823acda40ff106cc51d7` |
| chip/mbus_bug_rxpar.pe | `577c1369b3ec019f2858a800484b0ddc4d1dd67cd6473b93ad674be6c72d21c5` |
| chip/ps2_device_bug_noack.pe | `0c6223e5416f77a9f38f3a885581b385d115b55e1e1610133c481b4c4d06abcf` |
| chip/ps2_device_bug_par.pe | `06481d6fbdd5128b5086c444766ed7258a84ffa982bb2dadfc86cd4f68377c87` |
| chip/psx_pad_g474.pe | `8ff5f985639017a3d4fe39f730f64087a12d255fd9c59901f7a5d459bcd23398` |
| chip/psx_pad_g474_bug_msb.pe | `7bed85dd74fcb871ea5235f58825844c053d825b49c0eb29977b378e51e77d8f` |
| count2_ds1302.py | `c391da4c5eb326fb9834f0c31426c57af34ba84dd4327896e1c9e712feaa4fe9` |
| count2_hdq.py | `8e8e4366ea8ef8946b88b6f6246f638dd4a6c91ca46ed2753f6775ef6b7c417e` |
| count2_mbus.py | `d658993212fe026a9bce16e73ad6c76883a2944065c086ff91573ddc9ed7bd73` |
| count2_ps2.py | `e2ce832b7793b24f0410c4774463a5b102f21546a1e502bd146d510a3d63aca8` |
| count2_psx.py | `72b4f4156cc8ef0e6f6a0ac7f754c9d8f6ee8ef0a5892b5484f59c2092782a02` |
| count2_stk.py | `236dbfab034337d9acb14b5b767c9b8fa0351ba0785f88d84adeb9fab7250f37` |
| g474/build/g474_ds1302_unit_flash.bin | `a3852b567d32c527e0036d809edfce9056d69ee9754d6e8e9efdfead3faa9c7a` |
| g474/build/g474_hdq_unit_flash.bin | `6df8e40b34e1d698bc59e563c90154017691796945c5490c8febf94b958d5d43` |
| g474/build/g474_mbus_unit_flash.bin | `905b589248b6a69f10fe2e957d3abf4a2d11a986ebf1da196544fb38efba151e` |
| g474/build/g474_ps2_unit_flash.bin | `924f0c20a6d6c3020caba99d10ba0cdfe47ad15e529ac86d39a7c1ffbb8d6a65` |
| g474/build/g474_psx_unit_flash.bin | `15b3b15a05bde17727c51e8a9a9373188eda64c744d9e45254c2b98ebc43a9f6` |
| g474/build/g474_stk_unit_flash.bin | `14199b9a65f31341d73df14756f255a34b1f637a57253ef8c0988bd45b51f840` |
| g474/build/g474_uart_scope3_unit_flash.bin | `cfd1f8c298e74bcb6aee80288dd8299d247bf073d0f0306e59ee19bf0f32eb2c` |
| g474/common.h | `96393d9252b2e3d3e3edafb88a0a13174db5d979372666829d83a70e6c919b9e` |
| g474/ds1302_glue.cpp | `823c176d3690f4b1385b28d3e1699d8e82ab7c4fb6da4c2a9d67490b42d2fd05` |
| g474/g474_ds1302_unit.c | `61563b767f4ab663e48c86f60e9fb06f4a12ce5fb6940dc9da57a7fc28c60b67` |
| g474/g474_hdq_unit.c | `6ef3eec4cadf3c06beb77c824237d42102a8f5e63dfc6ac258db8db12a986c5d` |
| g474/g474_mbus_unit.c | `246af27df376f9f97c0e85e5c96b5e9a63aa5c8725ac71138daf2c8d17e5c423` |
| g474/g474_ps2_unit.c | `6f61d06d6a93e92b6052cd29d3144a2352173632a2cb8c94037ef4ec8c7a0bb4` |
| g474/g474_psx_unit.c | `2daebf617269188a052d18f3949df484e1ff3273ac6c0e6bea9b588b36a7c657` |
| g474/g474_stk_unit.c | `75527778f7619342149b01154ac15feccfb67f7b2bee6524ae423a2b00cd9d76` |
| g474/g474_uart_scope3_unit.c | `fc73ff0d337f151f56801e2c6bb87a26577efe188f3d028218d5005e11662d86` |
| g474/glue_regs.h | `b0a02617e699c4895a73600dbc222e3ae0f8b4335a01d1445706485f7be54385` |
| g474/startup_flash.c | `b73ef977496bc0dbd38e5935c95a5610eb322a2029ae02c3ea894702dddfd55c` |
| images_ds1302.json | `319beb517061b609b7332dd0bd619f50dda9e1689f82231b3e2dbb8ef3ec918a` |
| images_hdq.json | `26d32417b2fb70e62c34de0960481b8ae28010c2fd617aef145383532d6e892e` |
| images_mbus.json | `2b3c206ed290c5dfc2b8c7fd2a8cf0224e13c7e5a439f4795700a24e7215dc75` |
| images_ps2.json | `4f1b293c9179214de599a2566eb3abf84f8492caa3c76d50457e2f9a64866e48` |
| images_psx.json | `ac52c451b95d5b0ccf531fd9aefd9472a96d3bd4648274127b5dfbf2ae61affe` |
| images_stk.json | `3f1ea3c3cdfd6eef2cced0b2b90e794512172f71396721819399845b2629ad31` |
| judge_lottery5.py | `cd11c8b74620858db1f3c2783f2b2132bc6f7b17263fdebcdd428c06cf8336d7` |
| judge_units.py | `99a138f98ab3f2e4dd2093bc19d037e4e7c61191b5cad39bc0c54cac8b6466c9` |
| pc/build/mbus_tool | `68394e68c57f170399fbf42a0a569204caebd6236cb53ecdb333b77e9be296b4` |
| pc/ds1302_pc.py | `63b5eee8abce7f50b739314dae6703a01d0b0575e500eecc9b35ee8685db8a0f` |
| pc/hdq_pc.py | `12f5e14cff6dece2c20a690c7a1f242db3e12aeb6e5c4099666070cb369570e6` |
| pc/mbus_pc.py | `85456f75ebc45bcb5eb489158a1acfd01357eae424209c7a3d2f85296b8a1e35` |
| pc/mbus_tool.c | `b9b842580c9803b88e2f3e4294fb20e1becbabe2a6bd4cb5896e5ba4501f38a6` |
| pc/ps2_pc.py | `fdcf6ecac662872f2ed8d5fa6ff15f28850ce11a810ba52a7c75e4681e67f078` |
| pc/psx_pc.py | `0e91769825b815cb5b89f9e6b07f3b38364e6cfbdf54e0eb0eaf87ea45dfc328` |
| pc/stk_pc.py | `eb4de21ad447ea490547c32a0b21250d032d7d0d4150d8d9f07f9a18b91affde` |
| s3_lock.cfg | `4ad8b8489279b5fbe414fdfe1a09fba827296a1c4fbc5cc82e3e3e8aeb35e7a2` |
| third_party/arduino-ds1302/DS1302.cpp | `749ff2dc30d5b95d3cb64e8d583b1284e2757977e1fb8fc218a7827cadb00b0f` |
| third_party/arduino-ds1302/DS1302.h | `b8739f8519feee542b74c49fd977aedd50ddb4a8c25fb260aceeec1c04d65482` |
| third_party/hdq_python/hdq.py | `571aeb12feeb509344e3d35334801089a3f00b5610503b5f9473679b7f2c3bf5` |
| third_party/libmbus/mbus/mbus-protocol.c | `dddfb43c266a29e2ecd6af773f9b7b0d8c3c68cf5b4a333101c72d122e06012c` |
| third_party/libmbus/mbus/mbus-protocol.h | `18d6cc6897b05620ed2836aaa091179cde9a79a2a887a27041e0d3f4ede07ade` |
