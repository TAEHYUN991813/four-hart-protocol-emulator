# ARP, ping and UDP echo responder (`firmware/net.pe`)

The firmware answers ARP requests (RFC 826) for its IPv4 address, ICMP echo requests
(RFC 792, "ping") and UDP datagrams (RFC 768) sent to it: the UDP echo service (RFC 862)
on port 7 (or a port set in the data memory) sends the data back, and a datagram for any
other port gets an ICMP port unreachable (RFC 792, RFC 1122 4.1.3.1). It does not build a
new frame for the replies: it rewrites the received frame in the 128-byte frame buffer
(swaps the addresses and ports, changes the opcode or type, updates the checksum; for port
unreachable it moves the request's IP header and first 8 data bytes behind new IP and ICMP
headers) and sends it back with `txframe`, and the chip appends the FCS. It runs on hart 0
alone (CTRL = 1) and uses 360 of the 512 program words (253 before UDP). On an FPGA board a Linux PC
got an answer to 1,000 of 1,000 pings and 200 of 200 UDP packets over a cable ([evidence](../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md)).

## Host setup

| Step | SPI bytes |
|---|---|
| Stop the harts | `01 00` |
| Load the program | `10 00` + words |
| Settings | `12 00` + MAC (6 bytes) + IPv4 address (4 bytes), wire order; `12 0F` + UDP echo port (2 bytes, high first; `00 00` for the default 7) |
| Address filter (optional) | on 10BASE-T and RMII a setting of `eth_pb.pe` or `rmii_pb.pe` (`CFG` bit 1 and the station address at 0x18, [ethernet_pb.md](ethernet_pb.md), [rmii.md](rmii.md)) |
| 10BASE-T | `eth_pb.pe` from word 512 on hart 1 and the line settings, as the host procedure of [ethernet_pb.md](ethernet_pb.md) says: the chip's FCS, link pulses (needed by a real link partner) and the address filter are its settings |
| Start | `02 00`, `01 04` (soft reset), `01 01` (run hart 0) |

The MAC is written twice when the filter is used: once for `net.pe` and once for the Protocol Block program.
Without the filter the firmware checks the destination MAC itself; with it, frames for
other unicast or multicast addresses never reach the firmware and are not counted.
The host FIFO is not used. While the firmware waits for a frame the receiver owns the
buffer, so host `FRAME_W` and `FRAME_TX` are ignored; stop the hart and cancel the receive
(`43 00`) before sending frames from the host.

## Data memory

| Address | Content | Default |
|---|---|---|
| `0x00`-`0x05` | MAC address, first byte sent first | `02:00:00:00:00:01` (`.equ MAC0`..`MAC5`) |
| `0x06`-`0x09` | IPv4 address, first byte sent first | `192.168.0.2` (`.equ IP0`..`IP3`) |
| `0x0A` | ARP replies sent (mod 256) | cleared at start |
| `0x0B` | IP replies sent: ICMP echo, UDP echo and port unreachable (mod 256) | cleared at start |
| `0x0C` | Frames dropped as errors (mod 256) | cleared at start |
| `0x0D` | Frames ignored as not for this host or not supported (mod 256) | cleared at start |
| `0x0E` | Status code of the last frame (table below) | `0x00` |
| `0x0F`-`0x10` | UDP echo port, high byte first | 7 (`.equ UPORT`) if both bytes are 0 |

If all ten address bytes are 0 when the firmware starts (the power-on value; an all-zero
MAC or IP is not a usable address), it stores the `.equ` defaults there, so a host can
read them back with DATA_R. Every frame the firmware sees ends in exactly one counter.
DATA_R reads one byte after the other, so the status is not read atomically: the
firmware stores the code before the counter and the code sits after the counters, so a
read that shows a counter change also shows that frame's code.

## Status codes

| Code | Meaning | Counter |
|---|---|---|
| `0x00` | No frame since the start | |
| `0x01` | ARP reply sent | ARP |
| `0x02` | ICMP echo reply sent | IP |
| `0x03` | UDP echo reply sent | IP |
| `0x04` | ICMP port unreachable sent (UDP to another port) | IP |
| `0x40` | Destination MAC is neither this MAC nor broadcast; or an IP frame to the broadcast MAC (RFC 1122 3.3.6) | ignored |
| `0x41` | More than 128 bytes before the FCS (does not fit the buffer) | ignored |
| `0x42` | EtherType is neither ARP (`0x0806`) nor IPv4 (`0x0800`) | ignored |
| `0x50` | IP version/IHL not `0x45` (options), a fragment (MF or offset), or total length above 255 | ignored |
| `0x51` | IP protocol is neither ICMP (1) nor UDP (17) | ignored |
| `0x52` | IP destination is not this address | ignored |
| `0x53` | ICMP type/code is not echo request (8/0) | ignored |
| `0x55` | UDP to a closed port from a source that is not one host (0.x.x.x, 127.x.x.x, 224.0.0.0 and up): no ICMP error (RFC 1122 3.2.2) | ignored |
| `0x60` | ARP hardware type not 1, protocol type not `0x0800`, or opcode not request | ignored |
| `0x61` | ARP target IP is not this address | ignored |
| `0x80` | Bad FCS (or the host cancelled the receive) | errors |
| `0x81` | Runt: shorter than 64 bytes with the FCS (IEEE 802.3 minFrameSize) | errors |
| `0x82` | IP total length below 28 or beyond the received bytes | errors |
| `0x83` | Bad IP header checksum (RFC 1122 3.2.1.2: verify, discard silently) | errors |
| `0x84` | Bad ICMP checksum | errors |
| `0x85` | UDP length is not the IP payload length (so also below 8) | errors |
| `0x86` | Bad UDP checksum (non-zero and wrong; RFC 1122 4.1.3.4: discard silently) | errors |

## What the replies contain

ARP (RFC 826): target hardware and protocol address = the request's sender, sender = this
MAC and IP, opcode 2, Ethernet destination = the request's sender hardware address,
source = this MAC, bytes 42 to 59 set to 0, 60 bytes sent plus the chip's FCS. A request
must be for Ethernet (hardware type 1) and IPv4 (`0x0800`) and come to the broadcast MAC
or this MAC (Linux refreshes its cache with unicast requests). Hardware and protocol
address lengths are not checked (optional in RFC 826).

Echo (RFC 792, RFC 1122 3.2.2.6): Ethernet destination = the request's source, source =
this MAC; IP destination = the request's source, source = this IP; ICMP type 0. All
other bytes stay: TOS, identification, flags, TTL, ICMP identifier, sequence and all the
data, and the frame keeps the request's length (Ethernet padding included). Swapping the
two IP addresses does not change the one's complement sum, so the IP header checksum
stays valid without a change. The ICMP checksum is updated, not recomputed: RFC 1624
eqn. 3 for the word `0x0800` -> `0x0000` is HC + `0x0800` with end-around carry, except
that a result of `0xFFFF` becomes `0x0000` (the result recomputation would give; plain
RFC 1141 addition would leave `0xFFFF`). The firmware verifies both checksums of the
request first (RFC 1071 sum over the header, and over the ICMP message using the IP total
length, with a 0 byte added for an odd length).

UDP echo (RFC 862, RFC 768): Ethernet and IP addresses as for the ICMP echo, source and
destination ports swapped, everything else kept (data, UDP length, checksum, the IP
identification, flags, TTL). Swapping the two addresses and the two ports leaves the one's
complement sum of the pseudo header, header and data unchanged, so the request's checksum
is the reply's: a request without a checksum (0) gets none, and one whose sum computes to
0 (sent as `0xFFFF`) keeps `0xFFFF`. Before answering, the firmware checks that the UDP
length equals the IP payload length and, if the checksum is not 0, verifies it over the
pseudo header (the two addresses, which lie just before the UDP header in the frame, plus
one word of protocol 17 and the UDP length), the header and the data with a 0 byte for an
odd length. A wrong checksum is dropped before the port is looked at, so it never causes a
port unreachable.

Port unreachable (RFC 792, RFC 1122 3.2.2 and 4.1.3.1): a 70-byte frame to the request's
source: IPv4 header with TOS 0, total length 56, the request's identification and flags,
TTL 64, protocol 1, a new checksum, this IP to the request's source; ICMP type 3, code 3,
checksum, 4 unused bytes 0, then the request's IP header and the first 8 bytes of its data
(the UDP header) exactly as received. It is not sent for a source address that is not one
host (`0x55`); the other cases where RFC 1122 3.2.2 forbids an ICMP error (IP or link-layer
broadcast, non-initial fragments, ICMP errors) never reach this point (`0x52`, `0x40`,
`0x50`, protocol 1).

## Supported and not supported

| Item | Status | Reason or limit |
|---|---|---|
| ARP reply for this IP | Supported | |
| ICMP echo reply | Supported | ICMP data 0 to 86 bytes (frame up to 128 bytes before the FCS), even and odd lengths |
| Settings without re-assembling | Supported | DATA_W before the run, `.equ` defaults when 0 |
| Errors and drops reported | Supported | Status code and four counters |
| Frames over 128 bytes before the FCS | Not supported | The frame buffer is 128 bytes; ignored with `0x41` (Linux `ping -s 87` and up) |
| IP fragments | Not supported | Reassembly needs more than one 128-byte buffer; ignored with `0x50` |
| IP options (IHL above 5) | Not supported | The rewrite uses fixed byte offsets; ignored with `0x50` |
| UDP echo (RFC 862) and port unreachable | Supported | Data 0 to 86 bytes; one echo port, set in the data memory |
| A UDP length shorter than the IP payload | Not supported | Dropped with `0x85`; RFC 768 does not say what a receiver does with it |
| Rate limit for ICMP errors | Not supported | One port unreachable per datagram |
| TCP, other ICMP types | Not supported | Ignored with `0x51` and `0x53` |
| IP broadcast or multicast destination | Not supported | Only this address answers (`0x52`, or `0x40` for the broadcast MAC) |
| Fresh TTL in the echo reply | Not supported | The reply keeps the request's TTL. A new TTL needs a second checksum update (about 15 words; not written). A request that arrived with TTL 1 through a router gets a reply that the router drops; RFC 1122 3.2.1.7 forbids sending TTL 0, which a request never carries after a router |
| VLAN tags (802.1Q), IPv6 | Not supported | EtherType `0x8100` and `0x86DD` are ignored with `0x42` |
| Sending ARP requests, ARP table, gratuitous ARP | Not supported | The firmware only answers, and the answer goes to the addresses in the request, so it needs no table |
| CSMA/CD | Not supported | The receiver shares the buffer and is not armed while sending, so there is no carrier sense or collision detection; a reply that collides is lost and the requester retries |
| Auto-negotiation | Not supported | The chip sends normal link pulses only (`eth_pb.pe` CFG bit 0, [ethernet_pb.md](ethernet_pb.md)); a switch falls back to 10BASE-T half duplex by parallel detection |
| Frames during a reply | Not supported | One buffer: the receiver is armed again only when the reply has been sent (table below); a frame that starts earlier is lost |

## Measured timing (`test/test_net.py`, RTL simulation)

Times from the end of the request's last bit cell on the receive line to the first edge
of the reply on TD+/TD-, and to the end of the reply's TP_IDL. The firmware arms the
receiver in the tick the transmitter becomes free, so the second column is when the
chip can take the next frame (the test checks it is armed right after).

| Request (bytes before the FCS) | Response time | Reply ends (ready again) |
|---|---|---|
| ARP request (60) | 14.26 us | 72.16 us |
| Echo, short, padded to 60 (ICMP 11 bytes) | 18.30 us | 76.20 us |
| Echo, Windows default (74) | 24.32 us | 93.42 us |
| Echo, odd length (75) | 24.54 us | 94.44 us |
| Echo, Linux default (98) | 28.38 us | 116.68 us |
| Echo, largest that fits (128) | 34.36 us | 146.66 us |
| UDP echo without checksum (60) | 16.04 us | 73.94 us |
| UDP echo, 18 data bytes (60) | 23.62 us | 81.52 us |
| UDP echo, 33 data bytes (75) | 26.60 us | 96.50 us |
| UDP echo, largest that fits (128) | 36.66 us | 148.96 us |
| Port unreachable for 1 data byte (60) | 39.06 us | 104.96 us |
| Port unreachable for 80 data bytes (122) | 54.30 us | 120.20 us |

The response time includes the receiver's end-of-frame detection (no edge for 180 ns),
the checks and the rewrite at one instruction per 40 ns tick (the checksum loops take
about 10 ticks per 16-bit word) and the transmitter start. From 74 to 128 bytes it grows
by 10.0 us, about 0.19 us per byte. The ICMP echo answers 0.24 us later than before UDP
was added (the address rewrite moved behind the checksum update, shared with UDP). A port
unreachable verifies the request's UDP checksum, copies 28 bytes and computes two new
checksums (20 and 36 bytes). The tests assert below 20 us for ARP, below 40 us for both
echoes and below 80 us for port unreachable (regression bounds; no RFC gives one).

## Tests (`test/test_net.py`)

The requests are built field by field from the RFC layouts with `struct`, the expected
replies come from the same field model with both checksums computed from scratch by an
independent RFC 1071 function, and the ICMP checksum is also compared with RFC 1624
eqn. 3 applied to the request. The reply is decoded from the TD+/TD- edges by the
Manchester decoder of `test_eth.py` and its FCS is checked with a bitwise CRC-32.

| Test | What it checks |
|---|---|
| `test_net_arp` | Broadcast and unicast ARP requests answered byte for byte; a request for another IP (`0x61`) and an ARP reply (`0x60`) ignored; counters |
| `test_net_ping` | Echo replies for Linux (98) and Windows (74) default pings, the largest frame (128), odd length (75), short padded (60), the RFC 1624 corner (request checksum `0xF7FF`, reply `0x0000`); 129 bytes ignored (`0x41`) |
| `test_net_ignores_and_errors` | No reply and the right code for bad FCS, runt, bad IP checksum, bad ICMP checksum, total length beyond the frame, other IP, other MAC, IP to the broadcast MAC, IPv6, fragment, TCP, ICMP timestamp; a good ping afterwards is answered |
| `test_net_settings` | One assembly, settings A, then B (A now ignored), then all zero (defaults stored and answered), then the hardware address filter: a frame for another MAC never reaches the firmware |

Three more tests in the module check the frame buffer instructions that `net.pe` is built on, with short programs of their own (not `net.pe`):

| Test | What it checks |
|---|---|
| `test_fw_reads_received_frame` | `rxarm`, `rxwait` (Z = 0 for a good frame), `rxbytes` and `ld` from the frame buffer at `0x20` + byte, absolute and through a register |
| `test_fw_answers_in_place` | a program swaps the two MAC addresses of a received frame and sends it back with `txframe` (length - 4, the chip appends the FCS), twice in a row, without the host |
| `test_fw_buffer_ownership` | a frame buffer store lands while the buffer is free and is dropped while the receiver owns it |

Tests that pass on the submitted design: `test_net` 7 of 7 ([table of the runs](../evidence/regression_r6_8c316b21_20261225/summary.tsv)). It runs with `ETH_PB=1`, the line hardware of the Protocol Block.

## Controls

`test_net.py` has no variable that selects another firmware, so each change was made in `firmware/net.pe` of a separate copy of the repository and run there, on `b4edcc2` (2026-11-12). Both fail:

| Change | Test | Caught by |
|---|---|---|
| The RFC 1624 case of a reply checksum of `0xFFFF` not turned into `0x0000` (the `jnz ic2` after the all-ones test replaced by `jmp ic2`) | `test_net_ping` | The five echo replies before it are right; for the request whose checksum is `0xF7FF` the reply carries `0xFFFF` where the model (RFC 1624) wants `0x0000` |
| The ARP opcode left at 1 (request) instead of 2 (reply) | `test_net_arp` | The reply to the first ARP request carries opcode 1 where the model wants 2 |

## UDP tests (`test/test_udp.py`)

Run from a private directory (`COCOTB_TEST_MODULES=test_udp`; `NET_FW=<path>` runs another
firmware file). The datagrams and the expected replies are built from RFC 768, 792, 862
and 1122 with `struct` and the RFC 1071 function of `test_net.py`, every checksum from
scratch; a request whose UDP checksum computes to 0 is made by choosing its last two data
bytes. `check_unreach` checks a port unreachable against the RFC rules alone (addresses,
IHL 5, not a fragment, TTL above 0, protocol 1, total length, both checksums, type 3,
code 3, unused 0, the request's 28 bytes unchanged), apart from the byte comparison that
also fixes the firmware's free choices (identification and flags of the request, TTL 64,
TOS 0). Every reply passes the Manchester decoder of `test_eth.py`: each edge on the
50 ns grid (2.5 clocks), gaps of 50 or 100 ns, the 300 ns positive TP_IDL start, the FCS.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `78a6277`):

| Test | Checks | Result | Wall |
|---|---|---|---|
| `test_udp_echo` | Echo of 18, 33 (odd), 0 and 86 data bytes (128-byte frame), without a checksum, with the checksum `0xFFFF`; then the echo port set to 5000 with DATA_W: 5000 echoes and 7 gets a port unreachable | PASS, response 802 to 1833 clocks (16.0 to 36.7 us) | 20 s |
| `test_udp_port_unreachable` | Port unreachable for 1 and 80 data bytes and for a datagram without a checksum, field by field and byte for byte; nothing for the sources 0.0.0.0, 127.0.0.1, 224.0.0.9, 255.255.255.255 (`0x55`) | PASS, response 1754 to 2715 clocks | 10 s |
| `test_udp_errors` | No reply and the right code for a wrong UDP checksum (also on a closed port: no port unreachable), UDP length 2 above and 2 below the IP payload, UDP length 4, the broadcast MAC, another IP, TCP; a good echo afterwards | PASS | 10 s |

`test_net.py` passes unchanged except that its "UDP" case, now served, became a TCP case.

## UDP controls

Each is a copy of `net.pe` with one planted bug; all three fail.

| Planted bug | Test | First failure |
|---|---|---|
| Echo without swapping the ports | `test_udp_echo` | the first reply's UDP header is `9c40 0007`, the model's `0007 9c40` |
| UDP checksum not verified | `test_udp_errors` | the datagram with the wrong checksum is echoed: status `0x03`, want `0x86` |
| Port unreachable quotes 20 bytes instead of 28 (no UDP header) | `test_udp_port_unreachable` | bytes 62 to 69 and the ICMP checksum differ from the model |

## Gate level

`test_net` on the hardened netlist of commit `7c40aac` (md5 `06966f3f`) in the Tiny Tapeout local-check container (cocotb 2.0.1, Icarus Verilog 13.0), 2026-11-11: TESTS=7 PASS=7 FAIL=0, 2,600 s wall with six modules sharing the machine. The test file and `net.pe` were the same as in `b4edcc2`. The UDP version of `net.pe` (below) has not been run at gate level yet. Log outside the repository; `docs/verification.md` section 6 lists the other modules.

## Sources

| Document | Edition | Used for | Kind |
|---|---|---|---|
| RFC 826, An Ethernet Address Resolution Protocol | November 1982 | ARP packet layout, request and reply opcodes | original text |
| RFC 791, Internet Protocol | September 1981 | IPv4 header fields, header checksum | original text |
| RFC 792, Internet Control Message Protocol | September 1981 | echo request and echo reply | original text |
| RFC 768, User Datagram Protocol | August 1980 | UDP header, pseudo header, checksum 0 and `0xFFFF` | original text |
| RFC 862, Echo Protocol | May 1983 | echo service on UDP port 7 | original text |
| RFC 894, A Standard for the Transmission of IP Datagrams over Ethernet Networks | April 1984 | EtherType `0x0800` | original text |
| RFC 1071, Computing the Internet Checksum | September 1988 | the independent checksum function of the test | original text |
| RFC 1624, Computation of the Internet Checksum via Incremental Update | May 1994, eqn. 3; the `0xFFFF` case of RFC 1141 | the reply checksum from the request checksum | original text |
| RFC 1122, Requirements for Internet Hosts - Communication Layers | October 1989, 3.2.1.2 (verify the IP header checksum), 3.2.1.7 (TTL), 3.2.2.6 (echo reply source address and data), 3.3.6 (link-layer broadcast with a unicast IP), 3.2.2 (contents of an ICMP error, when not to send one), 4.1.3.1 (port unreachable SHOULD be sent), 4.1.3.4 (discard a wrong non-zero UDP checksum silently) | which frames are answered or ignored | original text |
| IEEE 802.3 | edition and clause not recorded | minimum frame of 64 bytes with the FCS, padding to 60 bytes before it | original standard, named only |
