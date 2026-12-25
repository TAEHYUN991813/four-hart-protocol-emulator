<!-- PREREG_sdf_v4 의 추가 등록 1: 아직 시작하지 않은 긴 run 8 개를 이 PC(fpga-work)로 옮기는 실행 장소 변경. 시험 목록, corner, 판정, 예측은 그대로 (sub3, 2026-12-23, 지휘 지시) -->
# PREREG sdf_v4 ADD1: 실행 장소만 바꿉니다

## 이유
- 지금 계획(schedule_v4.txt, 모든 자리가 빈다고 볼 때 +11.66 h)은 대부분이 v2 SDF 가 끝나는 13 시 무렵에 시작하므로 자정을 넘겨 끝납니다.
- 이 PC 는 v4 회귀가 12:45~13:30 에 끝나면 코어 0-9 가 빕니다(지휘).

## 08:52 현재
- 시작한 것 4 개(linux-mini): fast_G10, fast_G6, fast_G7, fast_G8. 이것들은 그대로 둡니다.
- 아직 시작하지 않은 31 개를 세 PC 로 나눕니다. 합치면 35 개, 중복 0 입니다.

| PC | 목록 | 개수 | run |
|---|---|---|---|
| 이 PC | queue_v4_local_list.txt | 8 | typ_G8, slow_G8, slow_G7, typ_G7, slow_G6, typ_G10, slow_F, fast_F (긴 것부터) |
| linux-mini | queue_v4_lm_list_add1.txt | 10 | slow_T1, typ_T2, slow_T2, slow_G1, typ_G5, slow_G5, typ_G1, fast_G5, fast_G1, typ_G9 |
| taehyun | queue_v4_th_list_add1.txt | 13 | fast_G3, slow_G10, slow_G3, slow_G4, typ_G6, typ_G3, typ_G4, fast_G4, fast_T1, typ_T1, fast_T2, fast_G9, slow_G9 |

## 실행기와 대기열
- 이 PC 의 실행기 `local_gl_tc_pf_v4.sh` 는 `sdf_v2/local_gl_tc_pf.sh` 의 사본입니다. 원본과 다른 점은, ADD1 portfix 대신 "assign 문 0 개" 를 확인하는 것 하나입니다(원격 v4 실행기와 같음).
- 도구: Icarus Verilog 13.0 (stable) (v13_0)은 linux-mini 빌드의 사본(`tools_ext/iv13_stage`, 감싸개 `GATE/sdf_rest_d5e01a4c_20261209/ivbin`)이고, bin/iverilog, bin/vvp, lib/ivl/ivl, lib/ivl/vvp.tgt 의 md5 가 linux-mini 와 같습니다. taehyun 은 같은 태그(커밋 dfeee909)를 따로 빌드한 판이라 md5 가 다릅니다. cocotb 는 세 PC 모두 2.0.1 이고, PDK 는 `04_LOCAL_FLOW/pdk_rc1` 입니다.
- 이 PC 의 대기열 `queue_v4_local.sh`: 이 PC 의 vvp 전체가 10 미만이고, 이 대기열이 돌리는 SDF 가 `LOCAL_SDF_CAP` 파일의 값 미만일 때 하나씩 넣습니다. 코어는 `taskset -c 0-9` 입니다. `LOCAL_SDF_CAP` 은 지휘가 회귀가 끝날 때 씁니다. 파일이 없으면 0 이라 아무것도 시작하지 않습니다. v3 둘째 하드닝이 들어오면 6 이하로 줄입니다.
- linux-mini 와 taehyun 은 원래 대기열(queue_v4_lm.sh, queue_v4_th.sh, 무수정)을 새 목록으로 다시 띄웁니다. 원래 대기열의 반복 bash(PID 1746649, 1746781, sub3 가 띄운 것)만 멈추고, 이미 시작한 4 run 의 감시는 그대로 둡니다. 목록 파일은 제자리에서 고치지 않습니다.

## 동일성 확인 (이 PC 의 첫 v4 run 전에)
- 이미 linux-mini 에서 끝난 v2 slow_G9(TESTS=3 PASS=3, 4,159 s)를 같은 실행기 판으로 이 PC 에서 다시 돌립니다(`sdf_v2/local_identity_g9.sh`, vvp 10 미만일 때 시작). 시험별 PASS 와 끝 시각(ns)이 linux-mini 결과와 같아야 합니다. 걸린 시간으로 이 PC 와 linux-mini 의 속도 비를 구합니다.
- 같지 않으면 이 PC 의 v4 run 을 시작하지 않고(`LOCAL_SDF_CAP` 을 쓰지 않음) 원인을 봅니다.
- 시간 어림: 이 PC 에서 v2 G6 을 돌렸다 멈춘 기록(12-22, slow_G6 15,707 s 에 7.73 ms)으로 보면, 이 PC 는 linux-mini(v1, slow G6 15.2 ms 에 30,149 s)와 거의 같은 속도입니다. 그래서 동일성 확인 전까지는 속도 비 1.0 으로 계산합니다.

## 바꾸지 않는 것
- 시험 목록(35), corner, 판정(PREREG_sdf_v4 3 절), 예측(4 절), G2 를 ADD 로 따로 등록하는 것.

## 끝 시각 어림 (속도 비 1.0)
- 이 PC: 13:00 무렵 8 개가 함께 시작하면, 가장 긴 G8(v1 linux-mini 약 35,800 s)이 23:00 무렵 끝납니다.
- taehyun: v2 의 남은 5 개가 끝난 뒤 13 개, 약 166,000 s 를 5 자리로 돌립니다(linux-mini 의 0.8 배). 20~21 시 무렵 끝납니다.
- linux-mini: 시작한 4 개는 17~18 시, 짧은 10 개는 v2 가 비운 자리에서 19 시 무렵까지 끝납니다.
- 전체: 23 시 무렵으로, 지금 계획(자정 넘김)보다 약 2 시간 앞당깁니다. 동일성 확인에서 속도 비가 나오면 다시 적습니다.
