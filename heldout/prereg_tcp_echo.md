2026. 12. 14. (월) 00:34:27 KST

# Pre-registration: blind round 3, task 2 `tcp_echo` (firmware session)

Started (UTC): 2026-12-13T15:29:23Z (first command in the worktree; this file at 2026-12-13T15:34:27Z, before any simulation).
Branch `blind3/fw-tcp_echo`, base `c8b827a0`. No simulation has been run when this file is committed.

## What was read

- Sources: docs/sources.tsv rows 7 to 12 (RFC 9293, 862, 791, 1071, 826, 6298).
- docs/pblock.md (register map, line mode in the chip, quiet watch of page 3, limits), docs/architecture.md, docs/isa3.md,
  tools/peasm.py header, test/README.md, test/Makefile, test/tcp_echo_model.py, test/test_tcp_echo.py,
  heldout/judge_rules_blind3.md.
- 읽은 추가 문서: docs/ethernet_pb.md, test/eth_pb_mode.py (지휘 허용).
- Not read: src/, other firmware, other protocol pages, other models, other tasks' prereg/result.

## 문서에서 본 행 (lines seen in the documents that bear on ARP/IP/TCP)

- docs/ethernet_pb.md 65-66: `txframe` lengths 0x81 to 0xFF send an immediate-byte frame; a 10BASE-T firmware must not use them (frame <= 128 bytes).
- docs/ethernet_pb.md 67: `net.pe` answers an ARP request (response time 14,360 ns); not used here (no ARP in this pick, test_tcp_echo.py module text).
- docs/ethernet_pb.md 36-44 and test/eth_pb_mode.py 40-58: address filter off with LINE_CFG 0x05 (bit 3 = 0), crc_tx on, `TXBASE` 0x40 (rx_lock).
- docs/architecture.md (Ethernet): the chip does not pad, a frame under 60 bytes must be padded by the firmware; buffer 128 bytes.
- docs/architecture.md (Load/store address space): frame byte n at `0x20 + n`, register form reaches all 128 bytes.

## Plan A (the one to build)

One hart (hart 0), `rxarm`, then a polling loop on `rxbytes` (non-zero: a frame is coming, then `rxwait`) and on the
fractional tick generator (`tfn` N = 50000 clocks = 1 ms, `twait.f.nb`) for the retransmission timer. To send while a
receive is armed (a retransmission), the receive is ended with the quiet-watch event (page 3 `SPMH.qevt`, `QIET` n:
"an armed line-mode receive ends on it with length 0", pblock.md G6/4b), then `txframe`.
TCP: one connection; LISTEN, SYN-RECEIVED, ESTABLISHED, CLOSE-WAIT, LAST-ACK. MSS option 64 (frame buffer 128 bytes),
receive window = 128 - bytes held; echo buffer 256 bytes in page 1 of the shared SRAM (`ldx`/`stx`), indexed by the
stream offset mod 256; go-back-N retransmission from SND.UNA; RTO from bytes 12-13 (0 = 1000 ms), doubled per repeat,
reset on a new ACK; FIN sent once all echoed data is acknowledged. RST forms of 3.10.7.1/2, ACK for an unacceptable
segment, challenge ACK for SYN, RST at RCV.NXT closes silently, bad checksums dropped. Retransmit timer in whole ms
ticks, armed with RTO + 1 ticks (so the gap is in (RTO, RTO + 1] ms).

## Plan B (if the quiet-watch cancel does not work)

Black-box experiment first; if no firmware way ends an armed receive, the retransmission cannot be sent while armed:
then arm only in short windows, or (last resort) record retransmission as "could not do" (partial).

## Predictions (per function, with probability of passing its test at the end of the time box)

| Function | Prediction | Probability |
|---|---|---|
| ARP reply | not in this pick (no ARP test, module text); not built | n/a (will not be done) |
| 3-way handshake (test_tcp_echo_session part, resets) | will work | 85 % |
| Echo incl. window 8 and 64-byte segments | will work | 80 % |
| Retransmission (SYN,ACK and data, RTO doubling) | partly risky (depends on the receive cancel) | 65 % |
| Close (FIN after client FIN) | will work | 85 % |
| RST forms, errors test | will work | 75 % |
| All 6 tests of test_tcp_echo pass (outcome pass) | | 55 % |

## Expected fault injections (planted-bug controls)

1. TCP checksum computed without the pseudo header (or with a wrong carry): every test that gets a segment fails
   (model checksum check; tshark negative judge).
2. RTO not doubled on repeat: test_tcp_echo_retransmit fails (g2 < 2 RTO).
3. Possibly: SND window ignored (sends 20 bytes into an 8-byte window): test_tcp_echo_window fails.

## Settings to use

Data memory 0-5 MAC, 6-9 IP, 10-11 port (0 = 7), 12-13 RTO ms (0 = 1000) as the tests write them; LINE_CFG 0x05;
eth_pb.pe on hart 1 at 512 (the harness). Run: `make -B ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_tcp_echo`
(NODUMP=1 when the waveform is not needed), at most two simulations at a time.

## Firmware size estimate

Program memory limit for this firmware: 512 words (eth_pb.pe sits at 512). Estimate 380 to 480 words;
probability it fits in 512: 80 %.
