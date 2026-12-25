<!-- 6.1 칩 쪽 항목을 안 A 비트(45bdd3f5)로 다시 돌리는 사전 기록: 예측은 오늘 아침 57bd080c(60158602) 결과와 같음 -->
# PREREG 6.1 안 A 재측정 (2026-12-08 14:26:55, sub2, 지휘 14:2x 지시, 실행 전)

## 대상
- 칩: 안 A = c19a351a(src tree 81e338d8 = 57bd080c) + pe_mbist_col.v(bfec1ae3)·project.v(72664cd1), RTL_REV 0x0D. 칩 트리 07_WT/board_planA_c19a351a.
- ZCU104 비트: 02_FPGA_BUILD/zcu104_demo_planA_c19a351a_map1c_f446_b1pb_s1m9u_20261208/zcu104_demo.bit, md5 45bdd3f5, WNS 5.484, WHS +0.012, OE PASS(BOARD_STAGE_PIPELINE/build_planA_zcu_20261208/RESULT.md).
- 보드 호스트는 오늘 아침과 같습니다: host_preset/pe_demo.py(8750af1b, 아침 폴더) + 07_WT/board_57bd080c 의 pehost. 이미지, 판정기, 기대값도 아침 파일 그대로입니다.
- 실행기: 이 폴더의 사본. 아침 사본(rerun_6_1_57bd080c_20261208)과 다른 줄은 네 곳뿐입니다.
  1. eth/run_eth_ila_57bd080c_hp.sh: E6 경로를 이 폴더로, built_from 검사를 "at 57bd080c" 에서 "board_planA_c19a351a" 로.
  2. can/run_can_57bd080c_500w.sh: C6 경로를 이 폴더로(READY_FOR_CAN0/CAN0_OK 가 이 폴더에 생김).
  3. caninj/run_can_inject_57bd080c.sh: BIT_DIR/BM/MAP 한 줄을 안 A 비트로.
  나머지(accept_bit.sh, run_mbist.sh, f446 세 개, linkwatch.sh, 판정기, 이미지)는 아침 사본과 같습니다.
- 사전 점검(14:2x): /tmp/jane_zcu104.lock 비어 있음, 이 사용자의 cs_server/rdi_xsdb/xsdb 없음(hw_server 90927 상시), ZCU104 ping 0.72 ms.

## 순서
1. linkwatch 시작. 수용 관문(accept_bit.sh) -> MBIST+bringup 3 회.
2. F446 V2 -> JTAGDP -> SWDSH (host_preset 판).
3. ETH_TX (ZCU104 ILA).
4. CAN 500k 송수신(500w 판: 적재 뒤 READY_FOR_CAN0 -> 지휘 can0 500k restart -> CAN0_OK -> 수신기 뒤 4 s) -> CAN 결함 주입(시작 전 READY_FOR_CANINJ 파일을 남기고, 지휘가 can0 을 250k sp 0.800 restart-ms 100 ERROR-ACTIVE rx 0 으로 맞춘 뒤 CANINJ_OK 를 두면 시작).
5. ETH-K TX/RX, E065 는 KD240 비트라 다시 돌리지 않고 오늘 아침 결과를 씁니다. USB 는 케이블 손 확인 전이라 뺍니다.

## 예측 (= 오늘 아침 60158602 결과와 같음)
| 항목 | 아침 결과(근거) | 예측 |
|---|---|---|
| 수용 | ACCEPT_PROBE PASS, axi_id 0x50e0de01, rtl_rev 0xd, 되읽기 오류 0, ILA probe 10 (accept_60158602_20261208_0506) | 같음, BIT_ACCEPTED_45bdd3f5 |
| MBIST+bringup | 3/3 'RESULT mbist PASS', bringup PASS, pin gate GATE_OK (mbist_60158602_0509/0511/0514) | 같음 |
| F446_V2 | 판정 요약 "F446_JUDGE DIFFERS (49 checks, 2 expectations missing, 3 ... DOC_MISMATCH)", WRONG 3 줄(DOC_MISMATCH), judge.txt 와 f446.jsonl 이 11-30 과 바이트 일치 (regress_60158602_f446_jtag_swd_v2_20261208_0536) | judge.txt 와 f446.jsonl 이 아침과 바이트 일치 |
| F446_JTAGDP | "JTAGDP_JUDGE INCOMPLETE (48 checks, 3 expectations missing)", f446.jsonl 바이트 일치 (…_jtagdp_20261208_0540) | f446.jsonl 이 아침과 바이트 일치 |
| F446_SWDSH | STOP 없음, swd_host_gen HALF 10 2/2 통과, shorthigh 21 세션 통과 (…_swdsh_20261208_0543) | 같음(STOP 없음, 판정 줄 같음) |
| ETH_TX | E1/E2/E3 ILA_ETH AGREES, pin gate GATE_OK, ping 손실 0 (ethtx_pb_60158602_20261208_0546) | 같음 |
| CAN 500k | CAN_JUDGE AGREES (RESULT 01:3 81:4; TEC 0 bus-off 0 REC 0; KD240 RX 4 TX 3), 7 항목 ok (can_60158602_20261208_0608) | 같음 |
| CAN 주입 | CANINJ AGREES (0 of 28 steps differ) (caninj_60158602_20261208_0612) | 같음 |
| 링크 | ping 손실 0 | 손실 0. 10 ms 초과는 아침처럼 적재 구간에서만 생기면 기록만 합니다 |

## 멈춤 조건(지휘 14:2x)
- 어느 항목이든 예측과 다르면 그 항목에서 멈추고 다음 항목으로 가지 않고 지휘에 알립니다. 수용 FAIL, MBIST/bringup FAIL, ping 손실 1 회 이상, pin gate PIN_CHANGED, 보드 무응답도 같습니다.
- 바이트 일치 대상은 칩이 만든 기록(f446.jsonl, judge.txt)이며, 시각과 경로가 들어간 파일은 대상이 아닙니다.
- 보드 전원은 건드리지 않습니다.
