<!-- Table of a full search for firmware or host code that already writes 1 to the spare bits to be used by 4b A1/B (EDGE bit 4, SPMH bit 6) -->
# Spare bit audit: EDGE (page 1 sel 24) bit 4, SPMH (page 3 sel 27) bit 6, SPVH (page 3 sel 25) bits 6, 5

The base is 07_WT/usb4b (06f17f6b, working tree).
Search script: tools/spare_scan.py (`python3 tools/spare_scan.py <repo> [sel,sel]`, default 24,27).
The time of the search is 2026-11-30 01:5x KST.

## Scope and method
- Files covered
  - all 141 firmware/*.pe files
  - files that contain 'suw' among the .py, .pe, .tcl, .c, .h, .sv, .v, .txt, .json files of tools/, test/, fpga/, cosim/, verif_sv/
  - there is no host/ folder in the repository.
- What the script follows
  - `.equ` names
  - SU register names (peasm SU_REGS)
  - numeric sel
  - the last `ldi` value, and a runtime value mark when that register was changed by `mov/addi/ori/andi/ld`
  - the page set by the `suw LEN` value (bit 7 = page bit 0, bit 3 = page bit 1, ADV=1)
- Direct writes from the Python side (`su.w(sel, v)` of tb_su) were looked for separately with grep (`su.w(24|27` and the variable form `su.w(reg/sel, ...)`).
- The host commands (LINE_W, cfg_*) write only line settings 0..15. EDGE and SPMH are reached only by the `suw` of a hart (docs/pblock.md 966-967, pe_pblock.v 64-67).
- Controls (run with the same script)
  - Checked that firmware that really writes these registers is caught. firmware/edge_rx.pe:26 (EDGE 0x84) and firmware/spw_pb.pe:102 (SPMH 0x30) were caught.
  - A file planted on purpose (scratchpad/ctl/firmware/planted.pe) was also caught. It had an EDGE 0xFF through `.equ EDG, 24` and `.equ PG1, 0x80`, and an SPMH that writes a runtime value read with `ld`. Both were reported correctly including page and value (255, runtime).
  - So the result "no writer" is not a fault of the tool.

## EDGE (page 1, sel 24): bit 4

| File:line | Value written | bit 4 | Runtime variation | Remark |
|---|---|---|---|---|
| firmware/edge_learn.pe:18 | 0x40 | 0 | none (constant) | emode 1 |
| firmware/edge_rx.pe:26 | 0x84 | 0 | none | emode 2, glitch 4 |
| test/test_su_edge.py:56 ({edge} of page1()) | callers :146, :398, :404 = 0x40; :179, :318, :372 = 0x82 | 0 | none | all arguments are constants |
| test/test_su_edge.py:202 | 0x0A | 0 | none | owner test |
| **test/test_su_edge.py:209** | **0x77** | **1** | none | **a write by a hart that is not the owner, so it is not accepted.** The test checks that EDGE stays 0x0A (:223 'EDGE kept from hart 0 (0x0A), not 0x77') |
| test/test_su_linemode.py:67 | 0xC0 | 0 | none | emode 3 |
| test/test_su_usb_rx.py:80 | 0xC0 | 0 | none | |
| test/test_su_rxs.py:58 (su.w) | 0xC0 | 0 | none | tb_su alone |
| test/test_usb_pb_probe.py:68 | 0xC0 | 0 | none | 4b measurement test (not committed) |
| **test/test_su_adv0.py:25 (su.w)** | **0x5A ^ 0x80 = 0xDA** | **1** | none | **ADV=0 version (no page bits, pe_pblock.v:814, :1087): the write goes to ITAB0 of page 0.** ADV=0 has no EDGE |

In the ADV=1 version, there are 0 places where the owner writes a 1 to page 1 sel 24.
There are also 0 places in the RTL that read EDGE bit 4 (grep `edgr[4]` 0 hits; as a control `edgr[5]` is found at pe_pblock.v:894 and others).

## SPMH (page 3, sel 27): bit 6

| File:line | Value written | bit 6 | Runtime variation | Remark |
|---|---|---|---|---|
| firmware/spw_pb.pe:102 | 0x30 | 0 | none | qarm1, qpair |
| test/test_spw.py:1543 | 0x30 | 0 | none | |
| test/test_su_g6.py:64 | MSK >> 8 = 0x1FF >> 8 = 0x01 | 0 | none | :30 MSK constant |
| test/test_su_g6.py:242 | 0x30 | 0 | none | |
| **test/test_su_adv0.py:25 (su.w)** | **0xC3 ^ 0x88 = 0x4B** | **1** | none | **ADV=0 version: there is no page 3, so it goes to page 0 sel 27** |

For reference, page 1 sel 27 is MIDWIN and not SPMH. firmware/edge_rx.pe:22 (30) and test/test_su_edge.py:52 are such cases.
The present RTL drops SPMH bit 6 on a write (pe_pblock.v:867 `wdata & 8'h3F`). So writing a 1 now has no effect, and it reads back as 0.

## SPVH (page 3, sel 25): bit 6 (se_on), bit 5 (se_val), 4b function 3

sel 25 was searched with the same script (`spare_scan.py . 25`).

| File:line | Value written | bit 6, 5 | Runtime variation | Remark |
|---|---|---|---|---|
| test/test_su_g6.py:66 | 0x80 \| PAT >> 8 = 0x81 | 0, 0 | none | sp_on |
| **test/test_su_adv0.py:25 (su.w)** | **0xA5 ^ 0x88 = 0x2D** | **0, 1** | none | **no effect**: it is the ADV=0 version with no page 3, and it goes to page 0 sel 25 (ITAB1). The new logic is gated by ADV and is the constant 0 with ADV=0 |

For reference, page 1 sel 25 is ECNT (test_su_edge.py:48, test_su_rxs.py:56). XIDX/XDAT of test_spw.py are a window of page 2, so they do not apply.
The present RTL drops SPVH bits 6..4 on a write (pe_pblock.v `wdata & 8'h8F`). After 4b the mask is 0xEF and bit 4 is still dropped.

## Writes judged as having no effect (director 11-30, choice (a))
- test/test_su_edge.py:209 EDGE 0x77: the RTL does not accept a write from a hart that has lost ownership. The test (:223) checks that EDGE stays 0x0A.
- test/test_su_adv0.py:25 (sel 24 0xDA, sel 25 0x2D, sel 27 0x4B): the ADV=0 version has no page (pe_pblock.v `page = ADV ? ... : 0`, `R_LEN ... ADV ? wdata : (wdata & 8'h77)`). The writes go to ITAB0..ITAB3 of page 0. The new bits (eend, qevt, se_on) are gated with `(ADV != 0) && ...`.
- SPMH bit 6 was dropped by `wdata & 8'h3F` until 4b. So even if there was an image before 4b that wrote a 1, it had no effect.

## Other things checked
- tools/peiss/gen.py (random SU programs of test_iss_diff)
  - It writes LEN with randrange(128). bit 7 is 0 and bit 3 can be 1.
  - However, it does not write sel 24..28 (:347-360 cfg list). The comment (:345-347) says 'page 1 is not in the model, so it is not drawn'.
- The random writes of test_su.py:1737 are reg < 16. The mid settings of test_su_pinchk.py:186 have no sel 24/27.
- fpga/, cosim/, verif_sv/ have 0 such writes.

## Conclusion
- With ADV=1 (core 0 Protocol Block), there is no image or test in which the owner writes a 1 to EDGE bit 4 or SPMH bit 6.
- There are two places that write a 1. Both are writes that do not reach that bit.
  - test_su_edge.py:209: not accepted because it is not the owner
  - test_su_adv0.py:25: with ADV=0 there is no page
- When A1/B are added, their logic must be gated by ADV. With ADV=0 the new bits are the constant 0. Then the writes of test_su_adv0 stay in ITAB0 or page 0 sel 27 as before and do not turn on the new functions.

## TAIL2: write of page 2 sel 28 (4b R-C, 2026-11-30 07:4x)

page 2 sel 28 was the place of the read-only `RXH` (bits 9..8 of the RX FIFO head), and writes were dropped. 4b R-C uses this write as the 8 bit `TAIL2` {on, raw entry 6..0}.
**A read is still `RXH`. So `TAIL2` is write-only, and the firmware cannot read it back to check the value.**

Search: `python3 tools/spare_scan.py . 28`. The result is 41 lines of writes to sel 28, of which only the two lines below are on page 2 (a third line was added in the R-A commit).
- Writes of page 1 (ENDGAP) and page 3 (QIET) were caught. firmware/edge_rx.pe:24, firmware/spw_pb.pe:158, test/test_su_g6.py and others.
- As a control, a file planted on purpose (scratchpad ctl_y/firmware/planted.pe) was also put in. A write through `.equ PG2, 0x08` and `.equ T2, 28` was reported correctly as page 2, value 129.

| File:line | page | Value written | Remark |
|---|---|---|---|
| test/test_su_linemode.py:594 (TAIL2_FW) | 2 | {t2} = 0, 0x88 | new test test_su_linemode_tail2 |
| test/test_su_linemode.py:605 (TAIL2_LATE_FW) | 2 | {t2} = 0x88 | same test. A write during a frame, so it is not accepted and cfg_late is set |
| test/test_su_linemode.py:698 (FAST_FW, R-A) | 2 | {t2} = 0, 0x88 | test_su_linemode_fast (TAIL + TAIL2 case) |

Apart from these tests, there are 0 firmware, tests or tools that write to page 2 sel 28.
- The 4b measurement firmware STEP4B_USB_20261130/fw_pb_nop2_tail2.pe (0x81) is outside the repository.
- In the test string as first written, `ldi` was on the same line as Python code, so the script read the page wrongly as 0. The string was changed to start with a line break, the search was run again, and page 2 was confirmed.

Writes from the host side:
- LINE_W (0x47) and `cfg_*` write only line settings 0..15 (pe_pblock.v cfg_sel is 4 bit). So the host does not reach page 2 sel 28 of a hart.
- `LINE_W` was grepped in tools/ and test/. Only test_su_linemode and tools/line_presets.py (an uncommitted draft) appear, all with settings 0..14.
- The direct Python writes of tb_su are as follows.
  - `su.w(28, endgap)` (test_su_rxs.py:57) is page 1.
  - test_su_adv0.py:25 writes 0x89 to sel 28 with lenv 0x08. This is the ADV=0 version, so it goes to page 0 (`LCFG`). The new logic is gated with `(ADV != 0) && pg2`, so TAIL2 is not turned on.
- The random writes are as follows and do not reach sel 28.
  - test_su.py:1737: reg < 16
  - test_su_model.py:147/155: randrange(24)
  - tools/peiss/gen.py: no sel 24..28

Conclusion: with ADV=1, only the new tests write to page 2 sel 28. With the default value 0 it is the same as before 4b (the equivalence proof is STEP4B_USB_20261130/equiv/y_rc_equiv.log).

## TXBASE (line setting 10) bit 7: fast start (4b R-A, 2026-11-30 07:5x)

`TXBASE` is stored as 8 bit. However, the RTL read only [5:0] (buffer word) (`fb_raddr <= txbase[5:0]`, `r_lim`, `dbg_txbase = txbase[5:0]`).
- There is no read path either. The hart rdata has no TXBASE, and the host does not read line settings.
- So no FF is added to use bit 7.
- bit 6 is to be used by `rx_lock` of 4c M2 (assigned to sub3 on 11-30). R-A reads only `txbase[7]`, and the storage keeps all 8 bit as before.

Search:
- A hart does not reach line setting 10. The line writes of a hart are only ITAB0..3 and LCFG of page 0 sel 24..28 (`hl_we`). So it is not a target of tools/spare_scan.py.
- The host writes were found with grep (`LINE_W, 10`, `cfg_w(dut, L_TXB`, index 10 of the preset lists).

| File:line | Value | bit 7, 6 | Remark |
|---|---|---|---|
| test/test_su_linemode.py:110, :564, :629, :833 | 0 | 0, 0 | |
| test/test_su_linemode.py:488 (rx_frame) | arguments 0, 32 | 0, 0 | control: a write with bit 5 = 1 is caught |
| test/test_su_line.py:138, :479 | 8 | 0, 0 | |
| test/test_su_line.py:178 | 32 | 0, 0 | control: bit 5 |
| tools/line_presets.py usb_fs (uncommitted draft) | 16 | 0, 0 | |
| test/test_su_linemode.py:720 fast_frames (new) | 0x80 or 0 | 1, 0 | new test test_su_linemode_fast |

- Other LINE_W writes do not pass setting 10. `cfg_w32` of test_su_line writes only 2..5 and 6..9.
- Random writes:
  - test_su_model writes only hart sel < 24.
  - test_su.py:1737 is reg < 16 (hart registers).
  - In the formal su_line, `cfg_d` is a free input, so it sees all values. It counts the push of the start clock in the number of L1 entries.

Conclusion: apart from the new tests, there are 0 places that write a 1 to bit 7 or bit 6. With the default value 0 it is the same as before 4b (STEP4B_USB_20261130/equiv/y_ra_equiv.log).

## 4b R-B and row 16: SPMH (page 3 sel 27) bit 7, SPVH (page 3 sel 25) bit 4 (2026-11-30 07:4x KST)

The base is 07_WT/usb4b_rx (50829fe2). `python3 tools/spare_scan.py . 25,27` was run with the same script.
EDGE (page 1 sel 24) uses all 8 bit (emode 7:6, polarity 5, eend 4, glitch 3:0). On page 3, the only bits that were dropped on a write are SPVH bit 4 (`wdata & 8'hEF`) and SPMH bit 7 (`wdata & 8'h7F`).
- SPMH bit 7 = `rbw` (R-B, writes the received byte in that clock), SPVH bit 4 = `sbad` (row 16, crc ok 0 for a frame with a stuff error).

| File:line | sel | Value written | SPMH bit 7 / SPVH bit 4 | Remark |
|---|---|---|---|---|
| firmware/spw_pb.pe:102 | 27 | 0x30 | 0 | |
| test/test_spw.py:1543 | 27 | 0x30 | 0 | |
| test/test_su_g6.py:64 | 27 | 0x1FF >> 8 = 0x01 | 0 | |
| test/test_su_g6.py:242 | 27 | 0x30 | 0 | |
| test/test_usb_pb_probe.py:64 | 27 | 0x40 or 0 | 0 | |
| test/test_su_g6.py:66 | 25 | 0x80 \| 0x123 >> 8 = 0x81 | 0 | |
| test/test_su_sync_end.py:54 | 25 | 0x40 or 0 (:48) | 0 | the script gives the page as '?'. LEN 0x88 (page 3) before it |
| test/test_usb_pb_rx_flush.py:96, :98 | 25, 27 | SPVH 0x40, SPMH 0x40 or 0xC0 | SPMH bit 7 is set by the test | R-B regression test (added in this batch) |
| (07_WT/usb4b working tree, not committed) firmware/usb_fs_pb.pe:637, :639 | 25, 27 | 0x40, 0x40 | 0 | PB firmware draft |
| test/test_su_adv0.py:25 (su.w) | 25, 27 | 0x2D, 0x4B | 0 | ADV=0 version, so there is no page 3 (section above) |

- Writes of page 1 sel 25/27 (ECNT, MIDWIN: test_su_edge.py:48, :52 and others), page 2 sel 27 (SLNK: test_su_pair.py:39, :197 0x18) and page 0 (ITAB) do not apply.
- Control: a planted file (scratchpad ctlx/firmware/planted.pe, SPMH 0x80 and SPVH 0x10 through `.equ SPH, 27` and `.equ PG3, 0x88`) was caught as page 3, values 128, 16. spw_pb.pe:102, which really writes SPMH, was also caught.
- Conclusion: with ADV=1, there is no firmware or test that writes a 1 to SPMH bit 7 or SPVH bit 4 (apart from the new regression test). The two bits were dropped on writes until 4b, so even if there was an earlier image that wrote a 1, it had no effect. The new logic is gated with `(ADV != 0) &&`.

## SLNK (page 2 sel 27) bits 7..5: 4f direct shift and 4d+ cviol (2026-11-30 12:45, on top of 8de91128)

Method of the search: all page 2 writes of `python3 tools/spare_scan.py . 27` and all direct Python writes (`su.w(27`, `su_w(dut, 27`) were looked at.
- Control: the same query catches the SLNK write of firmware/spw_pb.pe:106 and the bit 4 (pdbl) write 0x18 of test_su_pair.py:197.

Writes outside the 4f tests:
- The values are 0x0F (firmware/spw_pb.pe:106), 0x08 (test/test_su_g6.py:70, test/test_su_pair.py:39), 0x18 (test/test_su_pair.py:197), 0x0C, 0x05, 0x0A (test/test_su_sym.py), 0x01 (test/test_su_line.py:483).
- The cviol tests of 4d+ (test_su_edge_viol, test_su_rx_viol) write a 1 to bit 7 to clear it.
- There is no other place that writes a 1 to bits 6..5.

| bit | Use | Commit |
|---|---|---|
| 5 | seg1 (direct shift, rw) | 4f (db7a34dc, b920c107 on this base) |
| 6 | dmis (read sticky, a direct frame cut off before RXW; write 1 to clear; 0 if seg1 is 0) | 4f |
| 7 | cviol (4d+, read sticky receive code violation; write 1 to clear) | 4d+ (09b6268b) |

- The receive direct drx of 4f (the old ff10f5b7, bit 7) was reverted (164cf836) and was not moved to this base. So bit 7 does not overlap.
- Caution: every SLNK write must write bit 5 with the wanted value (the 0x0F of spw_pb.pe turns the direct shift off). Writing a 1 to bit 4, 6 or 7 clears that mark.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
