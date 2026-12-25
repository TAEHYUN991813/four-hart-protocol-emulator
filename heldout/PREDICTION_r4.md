<!-- Prediction of the fourth blind round; written by the director, who implements no pick. Fixed before the round's value exists. -->
# Prediction for the fourth blind draw (commitment_r4.json)

Written by the director, who implements no pick, on 2026-12-22, before the beacon value exists. It is based on the candidate rows, on the RTL named in `judge_rules_blind4.md` and on the results of the third round. The sessions that write tests or firmware do not read it. A wrong prediction stays as written. `shortest_unit_ticks` is in ticks of 40 ns.

| id | prediction | reason |
|---|---|---|
| mbus | pass | 8E1 at a slow rate, short answers with a byte checksum |
| psram_qpi | partial | device role on four data lines behind an outside clock; the read turnaround and the part's real clock rates are out of reach, a slow clock should work |
| dht22 | pass | pulse widths of tens of microseconds, one line |
| cbm_iec | pass | slow handshake; EOI is a timeout rule |
| amiga_kbd | pass | slow clock and data with a handshake |
| lanc | pass | byte slots at a slow bit rate |
| mdb | pass | nine-bit frames, long response limit |
| cctalk | pass | one wire with echo, byte checksum |
| loconet | pass | carrier sense and backoff are timers in firmware |
| x10_tw523 | pass | envelopes of 1 ms against a zero crossing |
| tpi | pass | the chip drives the clock |
| c2 | pass | host-driven strobes; the read turnaround is the risk |
| ds1302 | pass | device role with a bidirectional line; the third round's psx_pad was predicted partial for the same reason and passed |
| hdq | pass | slow single wire, both roles |
| em4100 | pass | Manchester at a slow rate, fixed frame |
| kcs | pass | two tones and async framing |
| smpte_ltc | pass | biphase mark; the reader has to follow a changing rate, which is the risk |
| wol | pass | the frame fits the 128-byte buffer |
| lldp | pass | a minimal frame fits the buffer |
| sntp | partial | ARP, IP, UDP and a 64-bit time stamp in one program memory; the reply must not need more than 128 bytes |

Totals: 18 pass, 2 partial, 0 fail.

- Implied average of six picks: 5.4 passes. Predicted range, counted on the tests as frozen: **4 to 6 passes of 6**.
- Expected causes if a pick does not pass: an error left in a test model (three of eight in the third round), program memory, speed in a device role.
- Expected time to the first full pass: 10 minutes to 2.5 hours per pick (the third round took 12 minutes to 2 h 31 min).
