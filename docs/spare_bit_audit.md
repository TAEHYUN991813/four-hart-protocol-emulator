<!-- 4b A1/B 에 쓸 빈 비트(EDGE bit 4, SPMH bit 6)를 이미 1 로 쓰는 펌웨어나 host 코드가 있는지 전수 조사한 표 -->
# 빈 비트 감사: EDGE(page 1 sel 24) bit 4, SPMH(page 3 sel 27) bit 6, SPVH(page 3 sel 25) bit 6, 5

기준은 07_WT/usb4b(06f17f6b, 작업 트리)입니다.
조사 스크립트: tools/spare_scan.py (`python3 tools/spare_scan.py <repo> [sel,sel]`, 기본 24,27).
조사한 시각은 2026-11-30 01:5x KST 입니다.

## 범위와 방법
- 대상 파일
  - firmware/*.pe 141 개 전부
  - tools/, test/, fpga/, cosim/, verif_sv/ 의 .py, .pe, .tcl, .c, .h, .sv, .v, .txt, .json 중 'suw' 가 들어 있는 파일
  - host/ 폴더는 저장소에 없습니다.
- 스크립트가 따라가는 것
  - `.equ` 이름
  - SU 레지스터 이름(peasm SU_REGS)
  - 숫자 sel
  - 직전 `ldi` 값과, 그 레지스터를 `mov/addi/ori/andi/ld` 로 바꾼 런타임 값 표시
  - `suw LEN` 값으로 정한 page(bit 7 = page bit 0, bit 3 = page bit 1, ADV=1)
- Python 쪽 직접 쓰기(tb_su 의 `su.w(sel, v)`)는 grep 으로 따로 찾았습니다(`su.w(24|27` 와 `su.w(reg/sel, ...)` 변수형).
- host 명령(LINE_W, cfg_*)은 line 설정 0..15 만 씁니다. EDGE 와 SPMH 는 hart 의 `suw` 로만 닿습니다(docs/pblock.md 966-967, pe_pblock.v 64-67).
- 대조(같은 스크립트로 실행)
  - 실제로 그 레지스터를 쓰는 펌웨어가 잡히는지 봤습니다. firmware/edge_rx.pe:26(EDGE 0x84)과 firmware/spw_pb.pe:102(SPMH 0x30)가 잡혔습니다.
  - 일부러 심은 파일(scratchpad/ctl/firmware/planted.pe)도 잡혔습니다. `.equ EDG, 24` 와 `.equ PG1, 0x80` 를 거친 EDGE 0xFF 와, `ld` 로 읽은 런타임 값을 쓰는 SPMH 입니다. 둘 다 page 와 값(255, runtime)까지 맞게 보고됐습니다.
  - 그래서 '쓰는 곳 없음' 이라는 결과는 도구 고장이 아닙니다.

## EDGE (page 1, sel 24): bit 4

| 파일:줄 | 쓰는 값 | bit 4 | 런타임 변동 | 비고 |
|---|---|---|---|---|
| firmware/edge_learn.pe:18 | 0x40 | 0 | 없음(상수) | emode 1 |
| firmware/edge_rx.pe:26 | 0x84 | 0 | 없음 | emode 2, glitch 4 |
| test/test_su_edge.py:56 (page1() 의 {edge}) | 호출처 :146, :398, :404 = 0x40; :179, :318, :372 = 0x82 | 0 | 없음 | 인자는 모두 상수 |
| test/test_su_edge.py:202 | 0x0A | 0 | 없음 | owner 시험 |
| **test/test_su_edge.py:209** | **0x77** | **1** | 없음 | **owner 가 아닌 hart 의 쓰기라 받아들여지지 않음.** 시험이 EDGE 가 0x0A 로 남는지 확인함(:223 'EDGE kept from hart 0 (0x0A), not 0x77') |
| test/test_su_linemode.py:67 | 0xC0 | 0 | 없음 | emode 3 |
| test/test_su_usb_rx.py:80 | 0xC0 | 0 | 없음 | |
| test/test_su_rxs.py:58 (su.w) | 0xC0 | 0 | 없음 | tb_su 단독 |
| test/test_usb_pb_probe.py:68 | 0xC0 | 0 | 없음 | 4b 측정 시험(커밋 안 함) |
| **test/test_su_adv0.py:25 (su.w)** | **0x5A ^ 0x80 = 0xDA** | **1** | 없음 | **ADV=0 판(page 비트 없음, pe_pblock.v:814, :1087): 쓰기는 page 0 의 ITAB0 으로 감.** ADV=0 에는 EDGE 가 없음 |

page 1 sel 24 에 owner 가 1 을 쓰는 곳은 ADV=1 판에서 0 개입니다.
EDGE bit 4 를 RTL 에서 읽는 곳도 0 개입니다(grep `edgr[4]` 0 건; 대조로 `edgr[5]` 는 pe_pblock.v:894 등에서 잡힘).

## SPMH (page 3, sel 27): bit 6

| 파일:줄 | 쓰는 값 | bit 6 | 런타임 변동 | 비고 |
|---|---|---|---|---|
| firmware/spw_pb.pe:102 | 0x30 | 0 | 없음 | qarm1, qpair |
| test/test_spw.py:1543 | 0x30 | 0 | 없음 | |
| test/test_su_g6.py:64 | MSK >> 8 = 0x1FF >> 8 = 0x01 | 0 | 없음 | :30 MSK 상수 |
| test/test_su_g6.py:242 | 0x30 | 0 | 없음 | |
| **test/test_su_adv0.py:25 (su.w)** | **0xC3 ^ 0x88 = 0x4B** | **1** | 없음 | **ADV=0 판: page 3 이 없어 page 0 sel 27 로 감** |

참고로 page 1 sel 27 은 MIDWIN 이고 SPMH 가 아닙니다. firmware/edge_rx.pe:22(30), test/test_su_edge.py:52 가 여기에 해당합니다.
SPMH bit 6 은 지금 RTL 이 쓰기에서 버립니다(pe_pblock.v:867 `wdata & 8'h3F`). 그래서 지금 1 을 써도 효과가 없고, 다시 읽으면 0 입니다.

## SPVH (page 3, sel 25): bit 6 (se_on), bit 5 (se_val), 4b 기능 3

같은 스크립트로 sel 25 를 조사했습니다(`spare_scan.py . 25`).

| 파일:줄 | 쓰는 값 | bit 6, 5 | 런타임 변동 | 비고 |
|---|---|---|---|---|
| test/test_su_g6.py:66 | 0x80 \| PAT >> 8 = 0x81 | 0, 0 | 없음 | sp_on |
| **test/test_su_adv0.py:25 (su.w)** | **0xA5 ^ 0x88 = 0x2D** | **0, 1** | 없음 | **효과 없음**: ADV=0 판이라 page 3 이 없고, page 0 sel 25(ITAB1)로 감. 새 논리는 ADV 로 묶여 ADV=0 에서 상수 0 |

참고로 page 1 sel 25 는 ECNT 입니다(test_su_edge.py:48, test_su_rxs.py:56). test_spw.py 의 XIDX/XDAT 는 page 2 의 창이라 해당하지 않습니다.
SPVH bit 6..4 는 지금 RTL 이 쓰기에서 버립니다(pe_pblock.v `wdata & 8'h8F`). 4b 이후 마스크는 0xEF 이고 bit 4 는 계속 버립니다.

## 효과 없음으로 판정한 쓰기(지휘 11-30 선택 (a))
- test/test_su_edge.py:209 EDGE 0x77: owner 를 잃은 hart 의 쓰기를 RTL 이 받지 않습니다. 시험(:223)이 EDGE 가 0x0A 로 남는지 확인합니다.
- test/test_su_adv0.py:25 (sel 24 0xDA, sel 25 0x2D, sel 27 0x4B): ADV=0 판에는 page 가 없습니다(pe_pblock.v `page = ADV ? ... : 0`, `R_LEN ... ADV ? wdata : (wdata & 8'h77)`). 쓰기는 page 0 의 ITAB0..ITAB3 으로 갑니다. 새 비트(eend, qevt, se_on)는 `(ADV != 0) && ...` 로 묶여 있습니다.
- SPMH bit 6 은 4b 전까지 `wdata & 8'h3F` 로 버려졌습니다. 그래서 4b 전에 1 을 쓴 이미지가 있었더라도 효과가 없었습니다.

## 그 밖에 확인한 것
- tools/peiss/gen.py(test_iss_diff 무작위 SU 프로그램)
  - LEN 을 randrange(128) 로 씁니다. bit 7 은 0 이고 bit 3 은 1 일 수 있습니다.
  - 그러나 sel 24..28 은 쓰지 않습니다(:347-360 cfg 목록). 주석(:345-347)에 'page 1 은 모델에 없어 그리지 않음' 이라고 되어 있습니다.
- test_su.py:1737 무작위 쓰기는 reg < 16 입니다. test_su_pinchk.py:186 mid 설정에는 sel 24/27 이 없습니다.
- fpga/, cosim/, verif_sv/ 에는 해당 쓰기가 0 건입니다.

## 결론
- ADV=1(코어 0 Protocol Block)에서 owner 가 EDGE bit 4 나 SPMH bit 6 에 1 을 쓰는 이미지나 시험은 없습니다.
- 1 을 쓰는 곳은 두 개입니다. 둘 다 그 비트에 닿지 않는 쓰기입니다.
  - test_su_edge.py:209: owner 가 아니라 받아들여지지 않음
  - test_su_adv0.py:25: ADV=0 에서는 page 가 없음
- A1/B 를 넣으면 그 논리는 ADV 로 묶어야 합니다. ADV=0 이면 새 비트는 상수 0 입니다. 그래야 test_su_adv0 의 쓰기가 ITAB0 이나 page 0 sel 27 에 그대로 남고 새 기능을 켜지 않습니다.

## TAIL2: page 2 sel 28 의 쓰기 (4b R-C, 2026-11-30 07:4x)

page 2 sel 28 은 읽기 전용 `RXH`(RX FIFO head 의 bit 9..8) 자리였고, 쓰기는 버려졌습니다. 4b R-C 는 이 쓰기를 8 bit `TAIL2` {on, raw entry 6..0} 로 씁니다.
**읽기는 그대로 `RXH` 입니다. 그래서 `TAIL2` 는 쓰기 전용이고, 펌웨어가 다시 읽어 값을 확인할 수 없습니다.**

조사: `python3 tools/spare_scan.py . 28`. 결과는 sel 28 쓰기 41 줄이고, 그중 page 2 는 아래 두 줄뿐입니다(R-A 커밋에서 셋째 줄이 늘었습니다).
- page 1(ENDGAP)과 page 3(QIET) 쓰기가 잡혔습니다. firmware/edge_rx.pe:24, firmware/spw_pb.pe:158, test/test_su_g6.py 등입니다.
- 대조로 일부러 심은 파일(scratchpad ctl_y/firmware/planted.pe)도 넣었습니다. `.equ PG2, 0x08` 와 `.equ T2, 28` 를 거친 쓰기를 page 2, 값 129 로 맞게 보고했습니다.

| 파일:줄 | page | 쓰는 값 | 비고 |
|---|---|---|---|
| test/test_su_linemode.py:594 (TAIL2_FW) | 2 | {t2} = 0, 0x88 | 새 시험 test_su_linemode_tail2 |
| test/test_su_linemode.py:605 (TAIL2_LATE_FW) | 2 | {t2} = 0x88 | 같은 시험. frame 중의 쓰기라 받아들여지지 않고 cfg_late 가 섬 |
| test/test_su_linemode.py:698 (FAST_FW, R-A) | 2 | {t2} = 0, 0x88 | test_su_linemode_fast(TAIL + TAIL2 경우) |

이 시험들 말고 page 2 sel 28 에 쓰는 펌웨어, 시험, 도구는 0 건입니다.
- 4b 측정용 펌웨어 STEP4B_USB_20261130/fw_pb_nop2_tail2.pe(0x81)는 저장소 밖에 있습니다.
- 처음 쓴 시험 문자열에서는 `ldi` 가 Python 코드와 같은 줄에 있어, 스크립트가 page 를 0 으로 잘못 읽었습니다. 문자열을 줄바꿈으로 시작하게 고친 뒤 다시 돌려 page 2 로 확인했습니다.

host 쪽 쓰기:
- LINE_W(0x47)와 `cfg_*` 는 line setting 0..15 만 씁니다(pe_pblock.v cfg_sel 4 bit). 그래서 host 는 hart 의 page 2 sel 28 에 닿지 않습니다.
- tools/ 와 test/ 에서 `LINE_W` 를 grep 했습니다. test_su_linemode 와 tools/line_presets.py(커밋 안 한 초안)만 나오고, 모두 setting 0..14 입니다.
- tb_su 의 Python 직접 쓰기는 다음과 같습니다.
  - `su.w(28, endgap)`(test_su_rxs.py:57)는 page 1 입니다.
  - test_su_adv0.py:25 는 lenv 0x08 에서 sel 28 에 0x89 를 씁니다. 이것은 ADV=0 판이라 page 0(`LCFG`)으로 갑니다. 새 논리는 `(ADV != 0) && pg2` 로 묶여 있어 TAIL2 가 켜지지 않습니다.
- 무작위 쓰기는 다음과 같아 sel 28 에 닿지 않습니다.
  - test_su.py:1737: reg < 16
  - test_su_model.py:147/155: randrange(24)
  - tools/peiss/gen.py: sel 24..28 없음

결론: ADV=1 에서 page 2 sel 28 에 쓰는 곳은 새 시험뿐입니다. 기본값 0 이면 4b 전과 같습니다(등가 증명은 STEP4B_USB_20261130/equiv/y_rc_equiv.log).

## TXBASE(line setting 10) bit 7: fast start (4b R-A, 2026-11-30 07:5x)

`TXBASE` 는 8 bit 로 저장됩니다. 그러나 RTL 이 읽는 것은 [5:0](buffer word)뿐이었습니다(`fb_raddr <= txbase[5:0]`, `r_lim`, `dbg_txbase = txbase[5:0]`).
- 읽는 길도 없습니다. hart rdata 에 TXBASE 가 없고, host 는 line setting 을 읽지 않습니다.
- 그래서 bit 7 을 쓰는 데 FF 를 더하지 않습니다.
- bit 6 은 4c M2 의 `rx_lock` 이 쓰기로 되어 있습니다(sub3 11-30 배정). R-A 는 `txbase[7]` 하나만 읽고, 저장은 이전처럼 8 bit 전체를 그대로 둡니다.

조사:
- hart 는 line setting 10 에 닿지 않습니다. hart 의 line 쓰기는 page 0 sel 24..28 의 ITAB0..3, LCFG 뿐입니다(`hl_we`). 그래서 tools/spare_scan.py 의 대상이 아닙니다.
- host 쓰기는 grep(`LINE_W, 10`, `cfg_w(dut, L_TXB`, 프리셋 목록의 index 10)으로 찾았습니다.

| 파일:줄 | 값 | bit 7, 6 | 비고 |
|---|---|---|---|
| test/test_su_linemode.py:110, :564, :629, :833 | 0 | 0, 0 | |
| test/test_su_linemode.py:488 (rx_frame) | 인자 0, 32 | 0, 0 | 대조: bit 5 가 1 인 쓰기가 잡힘 |
| test/test_su_line.py:138, :479 | 8 | 0, 0 | |
| test/test_su_line.py:178 | 32 | 0, 0 | 대조: bit 5 |
| tools/line_presets.py usb_fs(커밋 안 한 초안) | 16 | 0, 0 | |
| test/test_su_linemode.py:720 fast_frames(새) | 0x80 또는 0 | 1, 0 | 새 시험 test_su_linemode_fast |

- 다른 LINE_W 쓰기는 setting 10 을 지나지 않습니다. test_su_line 의 `cfg_w32` 는 2..5 와 6..9 만 씁니다.
- 무작위 쓰기:
  - test_su_model 은 hart sel < 24 만 씁니다.
  - test_su.py:1737 은 reg < 16(hart 레지스터)입니다.
  - formal su_line 은 `cfg_d` 가 자유 입력이라 모든 값을 봅니다. L1 의 entry 수에 start clock 의 push 를 셉니다.

결론: 새 시험 말고는 bit 7 이나 bit 6 에 1 을 쓰는 곳이 0 건입니다. 기본값 0 이면 4b 전과 같습니다(STEP4B_USB_20261130/equiv/y_ra_equiv.log).

## 4b R-B 와 행 16: SPMH(page 3 sel 27) bit 7, SPVH(page 3 sel 25) bit 4 (2026-11-30 07:4x KST)

기준은 07_WT/usb4b_rx(50829fe2)입니다. 같은 스크립트로 `python3 tools/spare_scan.py . 25,27` 를 돌렸습니다.
EDGE(page 1 sel 24)는 8 bit 를 모두 씁니다(emode 7:6, 극성 5, eend 4, glitch 3:0). page 3 에서 쓰기 때 버려지던 비트는 SPVH bit 4(`wdata & 8'hEF`)와 SPMH bit 7(`wdata & 8'h7F`) 둘뿐입니다.
- SPMH bit 7 = `rbw`(R-B, 받은 바이트를 그 clock 에 씀), SPVH bit 4 = `sbad`(행 16, stuff 오류 프레임의 crc ok 0)로 씁니다.

| 파일:줄 | sel | 쓰는 값 | SPMH bit 7 / SPVH bit 4 | 비고 |
|---|---|---|---|---|
| firmware/spw_pb.pe:102 | 27 | 0x30 | 0 | |
| test/test_spw.py:1543 | 27 | 0x30 | 0 | |
| test/test_su_g6.py:64 | 27 | 0x1FF >> 8 = 0x01 | 0 | |
| test/test_su_g6.py:242 | 27 | 0x30 | 0 | |
| test/test_usb_pb_probe.py:64 | 27 | 0x40 또는 0 | 0 | |
| test/test_su_g6.py:66 | 25 | 0x80 \| 0x123 >> 8 = 0x81 | 0 | |
| test/test_su_sync_end.py:54 | 25 | 0x40 또는 0(:48) | 0 | page 는 스크립트가 '?' 로 냄. 앞에서 LEN 0x88(page 3) |
| test/test_usb_pb_rx_flush.py:96, :98 | 25, 27 | SPVH 0x40, SPMH 0x40 또는 0xC0 | SPMH bit 7 은 시험이 켬 | R-B 회귀 시험(이 묶음에서 더함) |
| (07_WT/usb4b 작업 트리, 커밋 안 함) firmware/usb_fs_pb.pe:637, :639 | 25, 27 | 0x40, 0x40 | 0 | PB 펌웨어 초안 |
| test/test_su_adv0.py:25 (su.w) | 25, 27 | 0x2D, 0x4B | 0 | ADV=0 판이라 page 3 이 없음(위 절) |

- page 1 sel 25/27(ECNT, MIDWIN: test_su_edge.py:48, :52 등), page 2 sel 27(SLNK: test_su_pair.py:39, :197 0x18), page 0(ITAB) 쓰기는 해당하지 않습니다.
- 대조: 심은 파일(scratchpad ctlx/firmware/planted.pe, `.equ SPH, 27` 과 `.equ PG3, 0x88` 을 거친 SPMH 0x80, SPVH 0x10)이 page 3, 값 128, 16 으로 잡혔습니다. 실제로 SPMH 를 쓰는 spw_pb.pe:102 도 잡혔습니다.
- 결론: ADV=1 에서 SPMH bit 7 이나 SPVH bit 4 에 1 을 쓰는 펌웨어나 시험은 없습니다(새 회귀 시험 제외). 두 비트는 4b 전까지 쓰기에서 버려졌으므로, 그 전에 1 을 쓴 이미지가 있었더라도 효과가 없었습니다. 새 논리는 `(ADV != 0) &&` 로 묶습니다.

## SLNK(page 2 sel 27) bit 7..5: 4f 직결 시프트와 4d+ cviol (2026-11-30 12:45, 8de91128 위)

조사 방법: `python3 tools/spare_scan.py . 27` 의 page 2 쓰기와 Python 직접 쓰기(`su.w(27`, `su_w(dut, 27`)를 전수로 봤습니다.
- 대조: 같은 쿼리가 firmware/spw_pb.pe:106 의 SLNK 쓰기와 test_su_pair.py:197 의 bit 4(pdbl) 쓰기 0x18 을 잡습니다.

4f 시험 밖의 쓰기:
- 값은 0x0F(firmware/spw_pb.pe:106), 0x08(test/test_su_g6.py:70, test/test_su_pair.py:39), 0x18(test/test_su_pair.py:197), 0x0C, 0x05, 0x0A(test/test_su_sym.py), 0x01(test/test_su_line.py:483) 입니다.
- 4d+ 의 cviol 시험(test_su_edge_viol, test_su_rx_viol)은 bit 7 에 1 을 써서 지웁니다.
- 그 밖에 bit 6..5 에 1 을 쓰는 곳은 없습니다.

| bit | 쓰임 | 커밋 |
|---|---|---|
| 5 | seg1(직결 시프트, rw) | 4f(db7a34dc, 이 바탕에서 b920c107) |
| 6 | dmis(읽기 sticky, RXW 앞에서 끊긴 직결 프레임; 1 쓰면 지움; seg1 0 이면 0) | 4f |
| 7 | cviol(4d+, 읽기 sticky 수신 부호 위반; 1 쓰면 지움) | 4d+(09b6268b) |

- 4f 의 수신 직결 drx(옛 ff10f5b7, bit 7)는 되돌렸고(164cf836), 이 바탕에는 옮기지 않았습니다. 그래서 bit 7 이 겹치지 않습니다.
- 주의: SLNK 쓰기마다 bit 5 를 원하는 값으로 써야 합니다(spw_pb.pe 의 0x0F 는 직결을 끕니다). bit 4, 6, 7 에 1 을 쓰면 그 표지를 지웁니다.
