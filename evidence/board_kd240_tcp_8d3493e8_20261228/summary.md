# board_kd240_tcp_8d3493e8_20261228

A Linux PC talks to the submitted circuit (v4, `src/` `8c316b21`), running as an FPGA emulation, over a 10BASE-T cable. **The PC got an answer to 1,000 of 1,000 pings and to 200 of 200 UDP packets, and 300 of 300 TCP connections brought back every byte. With 5 % of the frames dropped on purpose, 50 of 50 connections did too.**

- **The chip:** a KD240 board. The Protocol Block sends and receives the frames (`firmware/eth_pb.pe`); a second program answers: `firmware/net.pe` for ping, ARP and UDP, and in the other phases a TCP echo server. The TCP server has no ARP, so for it the chip's address was entered on the PC by hand (`neigh.txt`).
- **The other side:** the TCP/IP of the Linux kernel, unchanged, behind a USB network card (Realtek RTL8152, 10/100 Mbit/s).
- **The wires:** TD+ on J2-3 and TD- on J2-5, each through 33 Ohm and 0.1 uF, to the receive pair of the card. The card's transmit pair goes to J2-8.

It ran on 2026-12-28 from 18:47 to 19:10. The script's judge says `KD_TCP_JUDGE AGREES` for all ten phases (`run/judge.txt`).

## What was measured

| Phase | What the PC does | Result |
|---|---|---|
| `net` | 1,000 pings; 200 UDP packets of 1 to 60 bytes; it asks for the chip's address by itself (ARP) | all answered |
| `tcp` | 300 connections, 1 to 4,096 random bytes each, every fifth ended with a reset; then a closed port, three times | 300 right; the closed port refused each time |
| `nc` | 20,000 random bytes through the program `nc` | the same bytes came back |
| `loss` | 50 connections while a bridge drops 5 % of the frames in each direction | 50 right; both sides sent lost data again |
| `window` | 10 connections in which the PC does not read for 3 seconds | 10 right; the chip never sent more than the PC had room for |
| `rto` | 1 connection; for 16 seconds the bridge drops every frame to the chip | the chip sent again after 1.0 s, then after 2.0, 4.0 and 8.0 s |
| four controls | the TCP program with one mistake put in on purpose: it sends wrong checksums; it reckons the checksum of what it receives wrongly, and so never answers; it does not respect the PC's room; it does not double its wait | each noticed. With the first two no connection worked. With the last two every byte came back, and only the rules for the window and the waiting times noticed them |

Four judges look at each TCP phase: the client on the PC, tshark on the recording, the kernel's error counters, and rules for the window and the waiting times. For `net` it is the client and the counters.

## What stands between the chip and the cable

- **Receiving.** A 10BASE-T receiver chip gives 0 while the line is quiet. This board has none: a pin of the FPGA reads one wire of the pair, which rests at 1. A small circuit beside the chip, [`rx_squelch.v`](build/rx_squelch.v), gives the chip a 0 when no edge has come for 1.28 us. It passes the data on unchanged.
- **The PC's side.** The kernel runs in a network namespace with its own address. A small program ([`ns_bridge.py`](tools/ns_bridge.py)) carries the frames between it and the card, and drops frames where a phase asks for it.
- **One frame at a time.** The chip has one frame buffer. A second frame that comes right after the first is lost, and TCP sends it again; that is where the longer waits in the recording come from. In the phase `tcp`, where nothing is dropped on purpose, this met the first data of 279 of the 300 connections: the PC sends them right behind its ACK, and again 0.2 s later.

## The TCP program

It is [`tcp_echo3.pe`](firmware/tcp_echo3.pe), 511 words. The program written for the draw, [`firmware/tcp_echo.pe`](../../firmware/tcp_echo.pe), has 507 and stays as it was. The four words more do two things:

- **After a time-out it sends 64 bytes at a time.** `tcp_echo.pe` puts all bytes without an answer into one frame, which works up to 64.
- **A new connection while one is open:** it asks the old partner if it is still there, and does not refuse the new one. If the old partner has gone, the new one gets in.

Both programs read the ACK number only in a frame that comes in order. After a lost frame of the PC the chip may therefore send data again that the PC already has (60 times in `window`, 5 times in `loss`); the PC throws them away.

## Three registered runs

This is the third registered run of that day; amounts, seeds and judge are the same in all three. In the first (16:57) the link pulses of the chip were off in the settings, and the network card saw no link. In the second (18:03), with link pulses, `rx_squelch.v` and the first of the two changes above, eight of the ten phases were as expected; `tcp` had 200 of 300 connections right and `loss` 22 of 50. The second change was made after that.

## Files

- `run/`: the logs, the recordings of the network card (`*.pcap`, large ones packed with xz), the counters and the judge's text. The judge gives the same text on this copy (`run/rerun_judge.txt`).
- `setups/`: every write to the chip that starts a program. `tools/`: the scripts and the judge. `firmware/`: the TCP program and its four controls.
- `build/`: the FPGA wrapper and the result of the build. The bit is not copied (`bitstream.sha256`).
- `screens/`: Wireshark with recordings of the run, and Vivado's Hardware Manager on the same board and bit right after it: a link pulse, a ping and the opening of a TCP connection, each with its recording (`*.csv.xz`; [`ila_eth.py`](tools/ila_eth.py) reads the frames from it). Cable numbers and folder names are covered in grey.
- Frames of the PC's own that were on the same wire are left out (`other_senders.tsv`). The names of the PC, the network card, the JTAG cable and folders are replaced by labels (`redactions.tsv`).
