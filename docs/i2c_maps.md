# I2C target memory maps: DDC/EDID, QSFP (SFF-8636), IPMB

| File | Role | Words |
|---|---|---|
| `firmware/edid.pe` | The display side of DDC: an EDID 1.4 base block and one extension block (256 bytes) at A0h/A1h. The firmware writes each block's checksum at start and then raises HPD; sequential reads run on past 128 bytes and wrap at 256; data writes are not acknowledged; the E-DDC segment pointer (60h) is not implemented and not acknowledged. | 94 of 512 (one hart) |
| `firmware/qsfp.pe` | The management interface of a QSFP module (SFF-8636, flat memory): lower page 00h and upper page 00h at A0h/A1h, the address counter rolling over inside each 128-byte page, writes of up to four bytes applied at the STOP to the writable bytes only, page select reverting to 00h, CC_BASE and CC_EXT computed at start, interrupt flags latched and cleared when read, IntL from the flags, masks and the power-up interrupt, ModSelL, four Tx disable outputs, four Rx LOS inputs. | 236 of 512 (one hart) |
| `firmware/ipmb.pe` | An IPMB responder node: takes request messages written to its slave address, checks both checksums, and sends the response as a master write to the requester (Get Device ID, Get Self Test Results, completion codes C1h, C2h, C7h), with bus idle detection, clock stretching, arbitration and retries. | 262 of 512 (one hart) |

No RTL change. The I2C byte loop is the one of `firmware/eeprom24.pe` (SCL and SDA read together with `rdp`, so SCL must be P6 and SDA P7). Checked in simulation only.

## Sources

| Document | Original or secondary | Used for |
|---|---|---|
| VESA Enhanced Extended Display Identification Data Standard, Release A Rev. 2 (EDID 1.4), 2006 | original | 3.3 header; 3.4 vendor and product ID (3.4.1 compressed ASCII); 3.5 version 1.4; 3.6 to 3.9; 3.10.2 / Table 3.21 detailed timing; 3.10.3.3 range limits (FDh), 3.10.3.4 name (FCh); 3.11 / Table 3.40 extension count at 7Eh and checksum at 7Fh (the 128 bytes sum to 00h); Table 2.5 every extension block ends with its checksum; Table 2.7 tag FFh (defined by the manufacturer) |
| VESA Enhanced Display Data Channel Standard 1.2, 2007 | original | 2.2.5 segment pointer at 60h; 2.2.6 some displays auto-increment past 128 bytes; 2.2.6.1 a 256-byte EDID read as two 128-byte reads at word offsets 00h and 80h; 6.1 to 6.5 current address, random and sequential reads; section 6 a display need not support data writes at A0h; 9.1.2 a display without the segment pointer does not acknowledge 60h and the host goes on; 10.2 a display whose data fits in segment 0 need not implement the segment pointer; pin lists with hot plug detect |
| SNIA SFF-8636 Rev 2.12, "Management Interface for 4-lane Modules and Cables", April 2026 | original | 5.2.3.1 address 1010000; 5.3.1 the address counter rolls over inside the 128-byte page; 5.3.2 a write starts at the STOP, a repeated START aborts it and discards its data; 5.3.3 up to four sequential data words; 5.3.6 a random read does not move the counter beyond the offset; Table 5-1 400 kHz, tBUF 20 us; 5.5 / Table 5-3 writable bytes, volatile, 0 at power on; Table 6-1 map; 6.2.2 / Table 6-3 byte 2 (Flat_mem, IntL, Data_Not_Ready), the power-up interrupt until byte 2 is read; Table 6-4 revision 0Ah; 6.2.3 latched flags cleared when read and set again while the condition lasts; 6.2.8 / Table 6-13 masks 100-104 for flag bytes 3-7, channel masks on page 03h; Table 6-10 byte 86 Tx disable; 6.2.11 an unsupported page select value reverts to 00h; 6.3.22 CC_BASE, CC_EXT (low 8 bits of the sums) |
| SNIA SFF-8679 Rev 1.9, "QSFP+ 4X Hardware and Electrical Specification", April 2025 | original | 6.3.1 with ModSelL high the module shall not respond to or acknowledge any two-wire communication; 6.3.5 IntL active low, open collector; Table A-1 Deselect_Abort 2 ms, tNACK 10 ms for volatile writes |
| Intel, Intelligent Platform Management Bus Communications Protocol Specification v1.0, rev 1.0, 1999 | original (its license allows review copies; the firmware follows the message format, it copies no text) | Table 1-2 checksum; 1.11 master writes only, no repeated START; 2.5 responses to valid requests, a busy node may NAK; 2.5.1 a bad checksum is ignored; 2.6.1 duplicate requests may be answered again; 2.9 unexpected responses ignored; 2.11 / Figure 2-2 request and response format; 3 / Table 3-1 network functions (06h/07h App); Table 4-1 timing (T1, T5, T7, T8); Figures 5-1 and 5-2 the Get Device ID example |
| IPMI v2.0 command and completion code values | secondary, two public sources: Linux `include/uapi/linux/ipmi_msgdefs.h` (`IPMI_NETFN_APP_REQUEST` 06h, `IPMI_GET_DEVICE_ID_CMD` 01h, `IPMI_INVALID_COMMAND_ERR` C1h, `IPMI_REQ_LEN_INVALID_ERR` C7h) and ipmitool (`include/ipmitool/ipmi_mc.h`: `BMC_GET_DEVICE_ID` 01h, `BMC_GET_SELF_TEST` 04h, `IPM_SFT_CODE_OK` 55h, `struct ipm_devid_rsp` of 15 bytes; `lib/ipmi_strings.c`: C1h "Invalid command", C2h "Invalid command on LUN", C7h "Request data length invalid") | the commands and codes the responder uses; C2h and 55h come from ipmitool alone |
| SMBus 3.2 Table 2 | original (as in `docs/smbus.md`) | tHIGH at most 50 us: the IPMB node takes a bus with SCL and SDA high for 55 us as idle |
| NXP UM10204 Rev. 7 Tables 10 and 11 | original (as in `docs/i2c.md`) | the bus minimums checked by the monitor, tVD;DAT 0.9 us (Fm) |

The IPMB specification's Figure 5-2 prints a value column that does not match its own field column (data byte 2 `01h` for device ID `03h`, checksum `9Ch` for `8Ah`); the test's checksum function gives `8Ah` for the fields, the value the field column gives.

## DDC/EDID (`edid.pe`)

| Pin | Use |
|---|---|
| P6 | SCL (input) |
| P7 | SDA (open drain) |
| P5 | HPD: low until both checksums are written, then driven high |

EDID byte e (0 to 255) is `ld`/`st` address e: block 0 at 0x00-0x7F, block 1 at 0x80-0xFF (data memory 0x00-0x1F and 0xA0-0xFF, frame buffer 0x20-0x9F). The host writes the EDID before the run with `DATA_W` and `FRAME_W`; the firmware writes byte 7Fh of each block (addresses 0x7F and 0xFF) so the block sums to 00h, so the host can change any field without computing the checksum. Ethernet and the capture cannot be used with it (shared frame buffer).

| Standard | Firmware |
|---|---|
| E-DDC 6.1 to 6.3: current address, random and sequential reads at A0h/A1h | the word offset is set by a write of one byte; reads increment it after each byte |
| E-DDC 2.2.6: reads may continue past 128 bytes | they do, and wrap from 0xFF to 0x00 |
| E-DDC section 6: data writes need not be supported | a data byte after the word offset is not acknowledged and not stored |
| E-DDC 10.2, 9.1.2: no segment pointer when the data fits in segment 0 | 60h is not acknowledged; a host that writes the segment pointer first reads segment 0 as usual |
| EDID A2 3.11: checksum | computed at start for both blocks |

## QSFP management interface (`qsfp.pe`)

| Pin | Use |
|---|---|
| P6, P7 | SCL, SDA |
| P5 | IntL, open drain, low = asserted |
| P4 | ModSelL input, low = selected (the test drives it; with the pull-up alone the module is deselected) |
| P0-P3 | Tx1..Tx4 Disable outputs = byte 86 bits 0-3 |
| ui[3]..ui[6] | Rx1..Rx4 LOS conditions: a 1 latches byte 3 bit 0-3 |

Map byte e (0 to 255) is `ld`/`st` address e: lower page 00h = bytes 0-127, upper page 00h = bytes 128-255 (Flat_mem: no other page). The host loads the map before the run (identifier, monitors, serial ID, any preset flags). At start the firmware writes CC_BASE (191) and CC_EXT (223), clears the writable bytes (86-106, 111, 112, 118-127; Table 5-3, 5.5), sets byte 2 to 04h (Flat_mem, IntL asserted, Data_Not_Ready low), drives the Tx disable pins from byte 86 and asserts IntL. Vendor-specific bytes 252-255 of the upper page hold the data words of the last write (the firmware's write buffer).

| Standard | Firmware |
|---|---|
| 5.3.1 the address counter rolls over inside the 128-byte page | reads and writes: 127 -> 0 and 255 -> 128 |
| 5.3.2, 5.3.3 up to four data words, written at the STOP; a repeated START discards them | buffered, applied at the STOP; a fifth word is not acknowledged and the write is dropped; a repeated START drops it |
| Table 5-3 writable bytes | 86-106, 111, 112, 118 stored; 119-126 (password, optional) acknowledged, not kept; 127 page select; everything else acknowledged and ignored |
| 6.2.11 page select of an unsupported page reverts to 00h | any value written to 127 leaves 00h (only page 00h exists) |
| 6.2.3 flags latch and clear when read | bytes 3-21 are cleared after they are sent; Rx LOS conditions are latched between transfers and set again while they last |
| 6.2.8 masks | bytes 100-104 mask flag bytes 3-7; bytes 8-21 have no mask (theirs are on page 03h) |
| 6.2.2 IntL until byte 2 is read after power up; byte 2 bit 1 shows IntL | as stated; IntL and byte 2 are updated at every STOP and when a LOS condition latches |
| 6.2.4 two-byte monitor reads must be coherent | the monitors change only between transfers (the host writes them before the run); a FRAME_W of the monitors while the harts run is not supported: the firmware loads each byte as it sends it and keeps no copy, so such a write between the two bytes of a read gives one byte of each value |
| SFF-8679 6.3.1 ModSelL high: no response | checked at the address byte and before every byte of a transfer; a read stops driving SDA within one byte |
| Table A-1 tNACK (volatile writes) | 0: the next transfer is acknowledged at once |

IntL and byte 2 are recomputed after the STOP (19 flag bytes and 5 masks, about 4.6 to 8.1 us), inside the 20 us bus free time of Table 5-1.

## IPMB responder (`ipmb.pe`)

| Address | Use |
|---|---|
| `0x00` OWN | own slave address, 8-bit (write) form; 0 at start: 72h |
| `0x01` NDEV | number of Get Device ID data bytes at `0xA0`; 0 at start: 11 bytes of defaults (device ID 01h, revision 01h, firmware 1.00, IPMI version 02h, no additional support, manufacturer and product 0) |
| `0x02` COK, `0x03` CBAD, `0x04` CFAIL | responses sent, requests dropped, responses not delivered (mod 256) |
| `0x05` LAST | 01h response sent; 81h shorter than 6 bytes; 82h header checksum; 83h message checksum; 84h a response (odd netFn); 85h longer than 32 bytes; C0h not delivered after 3 tries. Stored before its counter, after the counters in address order |
| `0x06` LEN | length of the last request (rsSA not counted) |
| `0xA0`.. | Get Device ID data (up to 16 bytes) |
| `0x20`-`0x5F` | request and response buffers (frame buffer) |

| Request | Response |
|---|---|
| netFn 06h, LUN 0, cmd 01h Get Device ID, no data | 00h and the NDEV bytes |
| netFn 06h, LUN 0, cmd 04h Get Self Test Results, no data | 00h, 55h, 00h |
| either of those with request data | C7h |
| another cmd or netFn, LUN 0 | C1h |
| rsLUN not 0 | C2h |
| bad header or message checksum, odd netFn, fewer than 6 bytes | none (dropped, counted) |
| 33 bytes or more | the 33rd byte is not acknowledged; dropped |
| a read of the node's address | not acknowledged (IPMB uses master writes only) |

The response header follows Figure 2-2: rqSA, netFn + 1 with rqLUN, checksum, rsSA, rqSeq with rsLUN, cmd, completion code, data, checksum. While the node answers it does not listen, so a request that comes then is not acknowledged (2.5 allows it) and the requester retries.

Master side: 100 kHz, SCL LOW 125 ticks (5.0 us) and HIGH 125 ticks counted from the rise the node sees (5.16 us measured), START hold and STOP setup 5 us. Before a START the node waits for SCL and SDA high for 55 us (SMBus tHIGH max 50 us), so it does not start inside another master's transfer. A target may stretch SCL at any bit. When a 1 it sends reads back as 0 it has lost arbitration: it lets go of both lines and tries again 100 us later; an address NACK is retried the same way; after 3 tries the response is dropped (C0h, CFAIL).

## Tests

`test/test_i2c_maps.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_i2c_maps

The models are written from the documents: `edid_base` builds the EDID 1.4 block field by field from 3.3 to 3.11, `Display` is the DDC side of E-DDC 6.1 to 6.3, `Qsfp` the SFF-8636 module (map, roll-over, writable bytes, page select, clear-on-read flags, IntL), `ipmb_request` / `ipmb_response` the Figure 2-2 messages with the Table 1-2 checksum, which is first checked against the bytes of Figures 5-1 and 5-2. The controller, target and monitor are the UM10204 models of `test_i2c.py`; the monitor also fails if the chip drives SCL or SDA high.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `78a6277`):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_edid_ddc` | 400 kHz: HPD high after start; two 128-byte reads at 00h and 80h; the block checksums the firmware wrote (A2 3.11), header, version 1.4, the detailed timing decoded (25.17 MHz, 640 + 160, 480 + 45, sync 16/96 and 10/2); one 256-byte read; an E-DDC host with the segment pointer (60h and its data byte not acknowledged, then Sr A0h 80h Sr A1h); current address read; FE FF 00 01; a data write not acknowledged and not stored; 51h and 37h not answered; the 256 bytes unchanged | PASS | HPD 46.3 us after the run command (the two checksum loops); tVD;DAT at most 600 ns (30 clocks; Fm limit 900 ns); bus minimums low 1300, high 1200, su_dat 580, hd_dat 100 ns | 56 s |
| `test_qsfp_map` | 400 kHz with tBUF 20 us: IntL asserted after power up; bytes 0-2 = 11h 0Ah 04h; IntL kept by the preset flags, released after they are read; flags read back as 0; byte 2 = 06h; upper page 00h with CC_BASE and CC_EXT; page select 03h reads back 00h; 126, 127, 0, 1 and 254, 255, 128; Tx disable pins from byte 86; a 4-byte write of the masks; a fifth data word not acknowledged; read-only and password bytes kept; a write ended by a repeated START discarded; Rx1 LOS latched while masked (IntL stays high), IntL at the STOP that clears the mask, set again while LOS lasts, cleared; ModSelL high: no ACK; ModSelL raised during a 16-byte read | PASS | IntL edge 4.6 to 8.1 us after the STOP (tBUF 20 us); Tx disable pin 1.3 us after the STOP; after ModSelL rose the chip sent 3 bytes and stopped driving SDA 15.2 us later (Deselect_Abort 2 ms); tVD;DAT at most 760 ns (38 clocks) | 40 s |
| `test_ipmb_requests` | 100 kHz: Get Device ID, Get Self Test Results, rqSeq 3Fh with rqLUN 2, C1h for an unknown cmd and for netFn 0Ah, C2h for rsLUN 1, C7h for request data; no response and the right code for a bad header checksum, a bad message checksum, a response message, 5 bytes; the 33rd byte not acknowledged; a read of 72h not acknowledged; counters; then 15 bytes of Get Device ID data set by DATA_W | PASS | response START 54.9 to 59.9 us after the requester's write returned (4.7 us after its STOP), STOP at most 2.18 ms after it (Table 4-1 T5: 227 ms); chip SCL LOW 5000 ns (250 clocks), HIGH 5160 ns (258 clocks); bus Sm minimums met (period 10 us) | 124 s |
| `test_ipmb_bus` | the requester's target stretches 50 us after each byte and 2 us on every bit; a requester not listening at the first try (NACK, then delivered); one never listening (3 NACKs, C0h); another master starting at the node's START with a lower address (the node loses at bit 5, retries, delivers; the other transfer completes); another transfer right after the request (the node waits for the idle bus) | PASS | stretched response finished 2.67 ms after the request; START 55.28 us after the other transfer's last SCL rise | 99 s |

## Controls

Each control is a copy of one firmware with one planted bug, run with `EDID_FW`, `QSFP_FW` or `IPMB_FW`. All six fail.

| Planted bug | Test | First failure |
|---|---|---|
| EDID checksums not written | `test_edid_ddc` | the first 128-byte read: byte 7Fh is the host's 00h, the display model has the checksum 8Ch |
| EDID word offset wraps at 128 instead of 256 | `test_edid_ddc` | the read at 80h returns block 0 again |
| QSFP flags not cleared when read | `test_qsfp_map` | IntL stays low after the preset flags are read ("flags read: IntL not 1 within tBUF") |
| QSFP address counter runs across the page boundary | `test_qsfp_map` | the 4-byte read from 126: chip `00 00 11 63`, model `00 00 11 0a` (it went on to byte 128 and 129, the upper page) |
| IPMB response keeps the request's even netFn | `test_ipmb_requests` | Get Device ID: the response's second byte is 18h, the model's 1Ch |
| IPMB header checksum not checked | `test_ipmb_requests` | the request with a bad header checksum is answered |

## Limits

- EDID: 256 bytes (base block and one extension); no segment pointer, so no E-DDC segment 1 and up; no DDC/CI (37h); HPD only goes high once (no hot-plug pulse on a change).
- QSFP: flat memory only (no pages 01h-03h, so no thresholds and no channel masks), no password check, no Data_Not_Ready time (monitors are valid from the start), no ResetL or LPMode input, no tWR or tNACK busy time; monitors and LOS inputs as described; byte 8 and bytes 9-21 are not maskable.
- IPMB: two commands; one request at a time (a request that arrives while the node is answering is not acknowledged); no Seq-based duplicate rejection (the two commands have no side effect, 2.6.1); 32-byte messages; it never sends requests of its own, so it never waits for a response.
- Simulation only, no board.
