# Second registration: the chip serves a web page over a serial line

Written 2026-12-27 19:14 (KST), before the run. A time stamp (`PREREG_web.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

A program for the chip (`chip/web.pe`, 886 words, one core) answers ping and serves one small web page over a serial line: UART, SLIP, IPv4, ICMP echo, and as much TCP and HTTP as the page needs. Do the network stack of Linux, ping, curl and Chrome, all unchanged, accept it as a host, without one wrong byte?

## The two sides

**The chip** is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. After the program is loaded and started, its host link is silent.

**The partner** is code of others, unchanged: the kernel of a PC with its TCP, ping, curl and Chrome. A USB serial converter on the FPGA board, an FT4232H, makes the serial line. Between the converter and the kernel stands a script of ours, `pc/slip_tun.py`. It adds and removes the SLIP frame, writes down every packet, and turns single bits in the rows that ask for it. It does not know TCP, checksums or the page. All of it runs in a network namespace, apart from the PC's own network.

## The run

`PLAN=plan_main.tsv WEB_GO=1 bash run_web.sh`, once: 15 rows. The program is loaded afresh for each row, so the visit number begins at 1.

| Row | Bit rate asked for | Amount | Turned bits | What |
|---|---|---|---|---|
| ping_921k | 921,600 | 1,090 pings: 218 sizes, 0 to 217 bytes, 5 each | - | pings of many sizes, data drawn by the seed |
| ping_3M | 3,000,000 | 1,090 pings: 218 sizes, 0 to 217 bytes, 5 each | - | pings of many sizes, data drawn by the seed |
| pages_921k | 921,600 | 6,000 pages: one client | - | one client, one page after the other |
| pages_2M | 2,000,000 | 12,000 pages: one client | - | one client, one page after the other |
| pages_3M | 3,000,000 | 15,000 pages: one client | - | one client, one page after the other |
| eight_3M | 3,000,000 | 12,000 pages: 8 clients, 1500 each | - | eight clients at the same time: the page, the pin to 1 and to 0, a page that is not there |
| broken_3M | 3,000,000 | 2,400 pages: 4 clients, 600 each | one of 16 packets | four clients, some packets to the chip get one turned bit |
| chrome_921k | 921,600 | 3 pages | - | Chrome: a window with the page, a click on the link that moves the pin, the text of the page |
| chrome_2M | 2,000,000 | 3 pages | - | Chrome: a window with the page, a click on the link that moves the pin, the text of the page |
| chrome_3M | 3,000,000 | 3 pages | - | Chrome: a window with the page, a click on the link that moves the pin, the text of the page |

**Controls**: a copy of the program with one planted mistake, at 3,000,000 bit/s.

| Row | Amount | The mistake |
|---|---|---|
| ctl_ipsum | 3 pings, 3 pages asked for | the header checksum of every answer is wrong by one |
| ctl_tcpsum | 3 pings, 3 pages asked for | the TCP checksum of every answer is wrong by one |
| ctl_ack | 3 pings, 3 pages asked for | the acknowledgment number of every answer is one too high (with the right checksum for it) |
| ctl_char | 3 pings, 3 pages asked for | one character of the page is wrong, after its checksum has been made |
| ctl_nocheck | 240 pages: 4 clients, 60 each | the program does not look at the TCP checksum of the packets that it gets |

**Each row runs once and is judged once.** One wrong answer fails the row and the run. If a tool fails (the network of the board, the USB connection, Chrome does not start), the whole run is started again once, and both attempts are kept and told. A wrong answer is not a tool failure, and neither is a fault in a script of ours.

## What counts as right

`judge_web.py` makes the verdict from the raw records alone. In it, `MIN_BROKEN = 100`.

```
Rules
1. The line. The pcap file holds every packet in both directions. Every packet from the chip must be, byte for byte, the answer that
   web_model.py gives for a packet that was sent to the chip before, in the same order. No packet gets two answers, no packet with a wrong
   checksum gets one, and no other packet may come from the chip.
2. No answer missing. A packet that needs an answer and got none must be one that the chip counted as dropped (no room). With one client at a
   time the chip must drop nothing at all. (Chrome opens several connections at once, so it counts as several clients.)
3. The counters in the chip's memory at the end agree with the pcap file: right, wrong and other packets, and the number of visits, which is
   the number of different requests that were answered with the page. The late flags of both harts are 0.
4. Pages. curl got every page that it asked for, with the right status, and each is byte for byte the page that the chip has to send for that
   connection. The visit number goes up by exactly one from page to page; with several clients at the same time all numbers from the first to
   the last are there, each once, and every client sees them rise.
5. Pings. Every request was answered with the same data; ping itself reports no loss and no wrong data byte. A port where nobody listens
   refuses the connection: curl says so.
6. The pin. Its level at the end, read from a register of the FPGA and not from the chip, is the one that the last new request asked for.
7. The host link was silent while the row ran: the transfer counter of the FPGA's SPI engine is the same at both ends.
8. Broken packets (rows with flip). The number that the bridge turned is the number of packets with a wrong checksum in the pcap file, and at
   least MIN_BROKEN of them were sent.
9. Chrome. The page and the click on the link "1" are in the pcap file, the second page says that the pin is 1, and the text that headless
   Chrome read out holds the number of the last visit.
10. Controls. Each is a copy of the program with one planted mistake. Rules 1 to 3 hold with exactly this mistake added to every answer, so the
   chip did what was planted; no page arrives, and Linux counted the reason (or answered with a reset). The control without checksum test
   passes if rule 1 is broken, that is, if this judge finds an answer to a broken packet.
```

Packets that the chip had no room for are allowed with several clients at a time, because Linux sends them again. Their number is told and has no limit. Speed and waiting times are told too and are not judged.

## What was seen before

- This is the second registration of this test. The first run (2026-12-27 17:43) failed: 14 of 15 rows passed, and that verdict stands. In the row broken_3M one packet had no answer in the record. It was the last packet of that recording, a FIN that Linux sent a third time after the last curl had ended. Our script pc/slip_tun.py sent it and stopped before the answer came. The chip had counted the packet as right. With the same bytes the simulated chip answered it, and the answer was missing from the record in 2 of 2 trials.
- One file that takes part in the test has changed since then, pc/slip_tun.py: after the order to stop it takes no more packets from Linux, and it ends when the line has been silent for 0.5 seconds. With it the answer was in the record in 2 of 2 trials. The seeds of the plan are new, so other pings, other requests and other turned bits come. The chip's program, the judge, the rules, the limits and the amounts are the same.
- The first run is not joined with this one. Whatever comes out, both are published.
- With the corrected script all 13 rows of the small plan passed in the simulation once more.
- A development run on the board with the corrected script, 2026-12-27 19:07, had 13 of 13 rows right: 1,660 page requests of curl, 128 pings, and Chrome at 3,000,000 bit/s. No late flag was set, and apart from the planted mistakes no packet from the chip was wrong.
- In that run the bridge stopped only after the line had been silent for at least 0.5 seconds. 11 recordings ended with a packet from the chip, the other two with a packet that needs no answer. In every row the last packet that needs an answer has one in the record.
- The notes below were written before the first run. In them "this registration" is the first one, and the scripts are the ones of the first run.
- In the simulation the submitted RTL, with the FPGA wrapper of the board run and a model of the serial converter, spoke to the real network stack of a Linux PC. The chip's program, the board script, the scripts of the PC and the judge were the ones of this registration. All 13 rows of a small plan passed. The amounts were small, 6 pages for each bit rate, because the simulation is about 100 times slower than real time.
- The pass before that one failed in the two ping rows. A new check looked for curl's English words, and curl answered in the language of the PC. The packets were right. ping and curl now speak English, and the rule stayed.
- While the program was written, one of its two threads was late three times at 3,000,000 bit/s. The program was changed each time. No row of the last pass shows a late flag.
- A first request with the sequence number 0 was once taken for a repeated one. The program now counts how many requests its list holds.
- With eight clients at once 13 of 107 packets found no room in the chip in the simulation. Linux sent them again, and all 24 answers were right. That is why packets without room are allowed there. The simulation gave a wrong picture here: on the board only 9 of 1,288 packets found no room.
- An earlier version of the program was right at 3,000,000 bit/s when its first look at the line came 8 to 19 clocks after the start edge, and wrong at 20. The program uses 14. The present version gave only right answers at all three bit rates with bit times 2 % too long or too short.
- A development run on the board, 2026-12-27 17:14, with this bit, the same images, board script, PC scripts and judge, and a smaller plan, had 13 of 13 rows right: 1,660 page requests of curl, 128 pings (the first registration said 116, but that is only the number of pings for which ping printed a time), and Chrome at 3,000,000 bit/s. No late flag was set and apart from the planted mistakes no packet from the chip was wrong.
- Three things could not be simulated and were open before that run. Opening the serial port 13 times put no broken packet on the line. The converter ran at 3,000,000 bit/s without an error in either direction. No row had to be started twice because of the network of the board.
- In that run the script turned a bit in 65 packets of the row broken_3M. The judge's line says "broken 51", because it prints only those that the chip counts. The other 14 were bare ACKs, which the chip forgets without counting. Rule 8 compares all 65.
- The amounts of this plan were chosen after that run, from its times. No rule and no limit was changed. Two rows are new, Chrome at 921,600 and at 2,000,000 bit/s. They passed in the simulation and have not run on the board. The same holds for visit numbers above 500: in the simulation the counter was started at 9,997 and at 99,995, and it went past 10,000 and 100,000 rightly.

No number of the development runs is used for a claim.

## What the run does not show

- One PC, one kernel, one serial converter, one FPGA. An FPGA is not the chip.
- This is not a full TCP. The chip keeps no table of connections. Its first sequence number is the client's own, which RFC 9293 does not allow. It never sends anything again by itself, it closes each connection after one answer, and it does not answer a bare ACK to a closed port with a reset.
- Only a request that begins with `GET / `, `GET /1 ` or `GET /0 ` gets the page. The request must come in one segment without TCP options.
- A repeated request keeps its visit number only while it is among the last 32 that were counted.
- The bit turns are made in packets to the chip, before the SLIP frame. Errors on the wire itself are not made.
- The pin that the page moves, P2, does not leave the FPGA in this build. Its level is read from a register of the FPGA.
- The counter that shows a silent host link has 8 bits: 256 transfers would look like none.

## The files

| File | SHA-256 |
|---|---|
| plan_main.tsv | `61f8659850e7a42cb7e781f4e58a78e4f51502ba8809d9f33f34668b477521b6` |
| board/web_board.py | `84eee4eec8f5109c9e22035d232968463bdb797235457723c516bf157045550c` |
| chip/images_web.json | `8ddee48e2edef82f4da34e5d8692c9ce4804b56f9f4d8a76ec7f226c6df54ea4` |
| chip/images_web.txt | `7138ff0923823a06197daf87e2d40d971978bd40bbb1e1fa052e191f78c855c5` |
| chip/make_images.py | `0b5f6c3858f3c7e238ea2bc45aa7b7ea244d6a53fabbf7d61dd831cd5a522ac6` |
| chip/page.html | `3fea64cc800c2dc9fae0f5ca953eab6e09904e176fdb0a841e789a0ab538368c` |
| chip/web.pe | `656cf9ea765b2f140fedbd2389bf15b0acedec53b6e76266bf8dfe3b042992eb` |
| judge_selftest.py | `5205961dc50fb548b6c72382411f269023f17963e77fcc1b207cd52c8dba314f` |
| judge_web.py | `ade27236ce6128adc87d0db2159bfc088c1d60176a39830fde0edb23a1a01047` |
| make_plans.py | `4f4f063735e3f0478c3436b6df08fff4a5e5f8f9502f0919c805c9ef0d5bbddf` |
| pc/chrome.sh | `52fffb4cba9936707f685b468b7839b5783c1708acfec0ce3614b83e4de93dbc` |
| pc/client.py | `998d90ba907a856de8ceab3dac398b2b87df779bce95e3c29df162ec56670541` |
| pc/ns.sh | `702dcdcc8a5975eb29ce2be1f2fd6fca7abeefc627fb7c5d3933ea4aa3f608eb` |
| pc/slip_tun.py | `30e9ae820efa09232edafc5dfce984ca25a1ea5d0c254ec3b88869ef266bc691` |
| run_web.sh | `4133bbc19db9c43f8d41d1143b4f3a720f7993cb35ae2f1a9325449b467b6da7` |
| web_model.py | `6b991749a2bec1c9b06fb778d79939bbdfad8825d5a1a2bf25d3750311dbbf58` |
| zcu104_demo_p1_strip.bit | `f9d4a6f1aa953e01f41edf4ee2ff085b4accaed35cac0f4ce36313cf9c1038a5` |
