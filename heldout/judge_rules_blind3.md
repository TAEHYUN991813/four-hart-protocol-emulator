# Judging rules of the third blind round (fixed before the draw)

These rules judge each protocol drawn by `heldout/commitment_v4.json` (round 6723326, 2026-12-13T03:00:00Z). The beacon is the drand default chain (League of Entropy mainnet, scheme `pedersen-bls-chained`, a round every 30 s, genesis 1595431050), chain hash `8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce`; `chain_info.json` here is its chain information. Round numbers belong to a chain: on this chain round 6723326 is published at genesis + 6723325 x 30 s = 2026-12-13T03:00:00Z (on the quicknet chain the same number fell in April 2024 and is not the draw). The value is read from two hosts, which must agree: `https://api.drand.sh/8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce/public/6723326` and `https://drand.cloudflare.com/8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce/public/6723326`. They are fixed before the round's value exists; the freeze record (freeze_record_v1.json in this folder, made after this file) carries the SHA-256 of this file, and its OpenTimestamps proof shows when.

## Outcomes

- `pass`: every test and every boundary test of the task passes; each planted-bug control fails the tests named for it; a clean copy passes the same tests; where the table below names an external judge, that judge agrees; and `git diff --shortstat rtl-freeze-v1..<commit> -- src macro info.yaml` of the result commit is empty.
- `partial`: only part of the protocol's specification passes (one direction, a lower speed, a check done in firmware instead). What is missing goes in the column "What the chip could not do". A receiver that works only at the test speed because the input is outside the edge unit's range is `partial`.
- `fail`: no pass within the 8-hour time box, or a cause is found that the frozen RTL cannot do it.
- `not started`: not started; the reason is written down.
- When a test model is corrected and run again, the change is first written in the failure table with the clause of the original specification, and committed separately, without a firmware change (docs/flexibility.md, section 4).

## External judge

An external judge is a decoder written by others that reads the task's signals and says what they carry. Its result must equal the expected values of the task's tests. The judge of each candidate is fixed here:

| Kind | Candidates | Judge |
|---|---|---|
| sigrok decoder for the protocol | `dht22` (`am230x`), `em4100` (`em4100`), `cbm_iec` (`iec`, DSView), `c2` (`C2`, DSView) | required; the decoded fields must equal the expected values |
| sigrok decoder for the bytes only | `psram_qpi` (`qspi`, DSView), `psx_pad`, `tm1638`, `ds1302` (`spi`, LSB first where the protocol is), `lanc`, `cctalk`, `loconet`, `mdb`, `seatalk1` (`uart`, 9 data bits for `mdb` and `seatalk1`) | required for the byte values; the meaning above the bytes is judged by the tests |
| sigrok decoder with a condition | `rcmm` (`ir_irmp`) | required if the IRMP library that `ir_irmp` loads decodes RC-MM in the installed version, checked on the clean control below before the task's result is read; otherwise `none`, with the reason |
| no decoder | `mbus`, `hx711`, `amiga_kbd`, `x10_tw523`, `tpi`, `sbw`, `hdq`, `kcs`, `smpte_ltc`, `pocsag` | `none`; judged by the task's own model and the negative controls of the tests |
| Ethernet frames | `wol`, `lldp`, `sntp`, `tcp_echo` | `tshark` reads the frames (from the simulation's frame dump or the PC's capture): no checksum error, and the fields equal the expected values |

Decoder versions: libsigrokdecode commit `71f45144` (2024-10-01) and the decoders of DSView commit `3b027abe` (2024-08-16, `libsigrokdecode4DSL/decoders`). The input is the simulation's VCD (`sigrok-cli -I vcd`) and, when the task runs on the board, the logic analyzer capture. The command line of each judgement is kept with its output.

If the external judge and the tests disagree, the outcome is `fail`. It changes only if the judge is shown wrong against a clause of the original specification; that is written in the failure table first and committed on its own.

## Negative controls of the external judge

Before a judge's result for a task is read, the judge runs on three inputs. It is accepted as that task's judge only if all three come out as stated:

1. Clean: the unchanged VCD (or capture) of the passing run decodes to the expected values.
2. Changed signal: a copy with one data bit inverted, or one pulse moved outside the width the specification allows, decodes to a different value or to an error annotation. The change and the decoder output are kept.
3. Planted-bug firmware: the VCD of one of the task's planted-bug control firmwares decodes to a value different from the expected one.

If a judge fails any of the three, the task's external judge becomes `none` and the reason is written down. For `tshark`, the changed signal is one byte of the frame changed after the checksum was computed, which must be reported as a checksum error.
