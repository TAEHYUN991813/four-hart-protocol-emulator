# DMX512 RDM responder

| File | Role | Words |
|---|---|---|
| `firmware/rdm.pe` | RDM (Remote Device Management, ANSI E1.20) responder on hart 0, on the DMX512 line of an RS-485 transceiver: break detection, RDM packets with start codes 0xCC 0x01, checksum, destination UID (own, all devices, own manufacturer), DISC_UNIQUE_BRANCH with the encoded response and no break, DISC_MUTE / DISC_UN_MUTE, GET DEVICE_INFO, GET/SET DMX_START_ADDRESS, GET/SET IDENTIFY_DEVICE with an ID pin, NACK_REASON for unknown PIDs, wrong command classes, bad data and sub-devices; responses start 200 us after the request; nothing is sent for broadcasts except discovery. | 381 of 512 |

`firmware/dmx.pe` (controller and fixture) is unchanged; the responder is a separate file because the two together would not fit. No RTL change: `tset`/`twait` bit grid, `shin.lsb`, `shout.lsb`, `waitp.to`, `ld`/`st` on the frame buffer. Checked in simulation only, not on a board.

## Sources

ANSI E1.20 itself was not read: ESTA gives it out only after a sign-in, and the copies found on the web were not used. The firmware and the test model follow secondary sources that quote it:

| Source | Used for |
|---|---|
| Open Lighting Project, OLA source: `common/rdm/RDMCommand.cpp` (message length = slots before the checksum; checksum = 16-bit sum from the start code, high byte first), `include/ola/rdm/RDMEnums.h` (command classes 0x10/0x11, 0x20/0x21, 0x30/0x31; PIDs 0x0001, 0x0002, 0x0003, 0x0060, 0x00F0, 0x1000; NACK reasons 0x0000 unknown PID, 0x0001 format error, 0x0005 unsupported command class, 0x0006 data out of range, 0x0009 sub-device out of range; ACK_OVERFLOW 3), `common/rdm/ResponderHelper.cpp` (DEVICE_INFO: 19 bytes, version 0x0100, model, category, software version, footprint, personality, start address, sub-device count, sensor count), `common/rdm/DiscoveryAgent.cpp` and `DiscoveryAgentTestHelper.h` (DISC_UNIQUE_BRANCH response: up to 7 x 0xFE, 0xAA, EUID11..EUID0 = each UID byte b as b \| 0xAA, b \| 0x55 from the manufacturer ID's high byte, ECS3..ECS0 the 16-bit sum of the 12 encoded bytes in the same way) | packet layout and the discovery encoding |
| Open Lighting Project, Ja Rule firmware: `firmware/src/transceiver_timing.h` and `constants.h`, comments quoting E1.20 tables 3-1 to 3-4 | responder receive: break 88 us to 1 s, mark after break 8 us to 1 s, inter-slot time up to 2.1 ms; responder delay (end of request to response) 176 us to 2.0 ms; controller receive (what a responder may send): break 88 to 352 us, mark after break up to 88 us; a whole DISC_UNIQUE_BRANCH response within 2.9 ms |
| Wikipedia, "RDM (lighting)" | start code 0xCC; no responses to broadcasts except discovery; discovery by binary search with muting |

| Rule | Firmware |
|---|---|
| Break of 88 us or more starts a packet | a low of 84 us (`BRKDET` 2100 ticks); the test shows 88 us taken and 80 us not |
| Slots at most 2.1 ms apart | `rxs` gives up after 2.1 ms (`ISTH/ISTL`); the packet is counted in `RFRM` |
| Start code 0xCC, sub-start code 0x01, message length 24 or more | other start codes are counted (`ROTH`) and skipped; lengths 24 to 60 are taken |
| Checksum over every slot before it | wrong: counted in `RCSE`, no response |
| Destination: own UID, all devices `FFFF:FFFFFFFF`, own manufacturer `mmmm:FFFFFFFF` | the last two are broadcasts: SET is carried out, nothing is sent |
| Response: destination = request source, source = own UID, same transaction number, response type, message count 0, same sub-device, command class + 1, same PID | `resp` |
| Response 176 us to 2.0 ms after the request; break and mark after break within what a controller takes | 200.9 us (normal) and 204.8 us (discovery) after the end of the request; break 180 us; mark after break 16 us |
| DISC_UNIQUE_BRANCH: answer when not muted and lower bound <= UID <= upper bound, without break | `dub`, `ucmp` (48-bit compare, most significant byte first), `enc` |

## Pins

| Constant | Default | Use |
|---|---|---|
| `TX` | P0 | to the DI pin of the RS-485 transceiver, high when idle |
| `RX` | P1 | from its RO pin |
| `DE` | P2 | driver enable: high only from the start of a response to the end of its last stop bit |
| `ID` | P3 | high while IDENTIFY_DEVICE is on |

## Data memory

| Address | Name | Use |
|---|---|---|
| `0x00`-`0x05` | UID | own UID, manufacturer ID first (host writes it) |
| `0x06`, `0x07` | ADRH, ADRL | DMX512 start address, 1 to 512 (host sets it; SET DMX_START_ADDRESS changes it) |
| `0x08` | IDENT | identify, 0 or 1 |
| `0x09` | MUTE | discovery mute flag |
| `0x0A` | RPKT | RDM requests for this responder with a good checksum (broadcasts included) |
| `0x0B` | RCSE | requests with a wrong checksum |
| `0x0C` | ROTH | packets with another start code (DMX512 data) |
| `0x0D` | RACK | responses sent, discovery responses included |
| `0x0E` | RNAK | NACK_REASON responses |
| `0x0F` | RFRM | framing errors, inter-slot time-outs, lengths outside 24 to 60 |
| `0x20`-`0x9F` | | frame buffer: request, then response |
| `0xA0`-`0xB2` | DINFO | DEVICE_INFO template, 19 bytes; bytes 12 and 13 (start address) are taken from ADRH/ADRL when it is sent |

## Timing

One bit is 100 ticks (4 us, 250 kbit/s). The receiver samples each bit in its middle from the start edge and checks the first stop bit. At the middle of the last first stop bit of a request the responder starts a 16-bit timer of 5,150 ticks; the response (break, or the first start bit of a discovery response) begins when it ends: 200.9 us after the end of the last stop bit (176 us minimum). The processing in between (checks, building the response, its checksum) takes far less. The break is 45 bits (180 us), the mark after break 3 periods plus the set-up of the first slot (16 us), the slots have 2 stop bits and follow each other without a gap. DE rises with the break and falls in the clock the last stop bit ends.

## Tests

`test/test_rdm.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_rdm

The controller model is written from the sources above, not from the firmware: packet builder with length and checksum, response parser, DUB encoder and decoder, a line driver for breaks, marks after break, slots and gaps, and a recorder of TX and DE that finds the break, the mark after break and the slots, checks every edge on the 4 us grid and measures the turnaround.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `d4ef761`, two simulations sharing a machine at load 23 of 32):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_rdm_model` | the model alone: length and checksum of a GET, the DUB encoding (UID 7a70:12345678), decode with 7 and 0 preamble bytes, a corrupted byte rejected | PASS | | 0 s |
| `test_rdm_discovery` | DUB over the whole range, lower = upper = UID, UID + 1 to max and 0 to UID - 1 (no answer), the first step of a binary search, DISC_MUTE (ACK with control field 0000), DUB while muted (silent), broadcast DISC_UN_MUTE (no response), DUB again | PASS | every discovery response 24 slots (7 x FE, AA, 12 + 4 encoded), decodes to the UID, 204.82 us after the request, 1,056 us long, no break, DE off in the clock the last stop bit ends; DISC_MUTE response: turnaround 200.90 us, break 179.96 us, MAB 15.96 us, every edge on the 4 us grid; counters (pkt 9, cs 0, other 0, resp 5, nack 0, frame 0); late flags 0 | 231 s |
| `test_rdm_getset` | GET DEVICE_INFO (transaction number 5), GET/SET DMX_START_ADDRESS 1, 512, 0, 513, PDL 1; SET IDENTIFY 1, GET, 0, 2; GET of PID 0x0082; SET DEVICE_INFO; sub-device 1; wrong checksum; another UID; manufacturer broadcast SET 100; all-devices broadcast SET 200; broadcast SET IDENTIFY 1; a DMX packet with start code 0; GET with transaction number A5 | PASS | DEVICE_INFO `0100 1234 0100 00000005 0004 01 01 0011 0000 00`; SET 0 and 513 NACK 0006, PDL 1 NACK 0001, IDENTIFY 2 NACK 0006, unknown PID NACK 0000, SET DEVICE_INFO NACK 0005, sub-device 1 NACK 0009; ID pin 1 / 0 / 1 as set; the broadcasts change the address (100, 200) and send nothing; every response 200.90 us after the request, break 179.96 us, MAB 15.96 us; counters (18, 1, 1, 15, 7, 0) | 361 s |
| `test_rdm_rx_timing` | break 88 us with MAB 8 us; break 80 us; slot 10 after 2.0 ms; slot 10 after 2.2 ms; bit time x 1.02 and x 0.98 | PASS | taken, not taken, taken, dropped (RFRM + 1), taken, taken | 113 s |

Since 2026-11-13 (a gap of [test_gaps.md](test_gaps.md)) the search of `test_rdm_discovery` no longer stops at the first response it can decode: it halves the range 8 times, each probe must be answered exactly when the UID lies in its range, and the range must end as 7a0000000000..7affffffffff. The module then sends 16 packets and gets 7 discovery responses (counters pkt 16, resp 7). Control: with the early exit of the UID comparison removed (only the last UID byte decides) the test fails at the second probe, a response to 000000000000..3fffffffffff; the four DUB cases before the search pass with that bug.

## Controls

Each control is a copy of `rdm.pe` with one planted bug, run with `RDM_FW=<path>`.

All three fail at the check they aim at.

| Planted bug | Test | First failure |
|---|---|---|
| Discovery encoding with 0x55 first and 0xAA second (`enc`) | `test_rdm_discovery` | DUB over the whole range: the response does not decode to a UID |
| Turnaround of 80 us (`DLYH` 0x08) | `test_rdm_getset` | GET DEVICE_INFO: turnaround 78.02 us (176 us minimum) |
| Responses to broadcasts (`resp` without the broadcast check) | `test_rdm_getset` | manufacturer broadcast SET 100: a response to a request that needs none |

## Limits

- Only the root device, the PIDs above and response type ACK or NACK_REASON: no ACK_TIMER, no queued messages, no SUPPORTED_PARAMETERS, SOFTWARE_VERSION_LABEL (required by E1.20) or other PIDs; the message count is always 0.
- Requests with a message length above 60 are not taken (the parameter data of the supported PIDs is at most 12 bytes).
- The responder does not take the DMX512 data (start code 0) itself; `dmx.pe`'s fixture does that on another chip or after a change of pins.
- The break threshold is fixed at 84 us; marks after break longer than 2.1 ms are not taken (E1.20 allows up to 1 s).
- The DE timing around discovery responses (E1.20 has its own limits for them) was not available and is not checked beyond DE being high over the response.
- Simulation only: no board, no gate-level run.
