<!-- PREREG_k3b_v2_sub2.md 의 추가 등록 3: r2 가 배선 판정기의 회차 수 결함으로 멈춘 원인, 고친 판정기와 음성 시험, 아직 보드에서 돌지 않은 단계를 실물 기록으로 미리 확인한 결과 (sub2, 2026-12-23, r3 실행 전) -->
# PREREG k3b_v2 ADD3

## r2 에서 멈춘 이유
- r2(40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_0851)는 4.6 배선 확인에서 "WIRING NOREAD (48 of 32 rounds printed)" 로 멈췄습니다(rc 5). 배선이나 칩의 문제가 아닙니다. run_wiring/vcp.txt 에는 48 회차가 모두 있고 48 개 모두 00 a5 5a c3 3c 입니다.
- 원인: G474 펌웨어 원본(docs-wip fpga/zcu104_demo/g474_spi_master/main_autooff2.c 95 행)은 `#define ROUNDS 48` 이고 회차를 출력하는 반복도 ROUNDS 를 씁니다. 그런데 wiring_judge.py 와 본 등록 4.6 은 32 회차로 적혀 있었습니다. self-test 도 만든 입력이 32 줄이라 이 차이를 볼 수 없었습니다.
- r2 에서 통과한 것: PA6 조건(AF5, SPE 0), 4.5 J87-8 idle(16,384 표본 모두 1, 변화 0, 실행 전 메모의 예측대로), G474 백업, 복원과 HOLD. K3B_READY/K3B_END 동기화와 restore 경로도 보드에서 동작했습니다.

## 바뀐 것
1. 배선 판정기 wiring_judge_r3.py(wiring_judge.py 의 사본): 회차 수 48, 0~47 의 48 개가 모두 있고 모두 00 a5 5a c3 3c 여야 WIRING PASS 48/48 입니다. 판정 문구와 기대 byte 는 그대로입니다. self-test 는 48 회차 입력으로 바꾸고, 32 줄뿐인 경우를 더했습니다(5 경우).
2. 실행기 run_k3b_v2_r3.sh(run_k3b_v2_r2.sh 의 사본): 배선 판정기를 wiring_judge_r3.py 로 부르고, 해시 검사가 PREREG 와 ADD1~3 을 보며 네 도장이 모두 있어야 본 실행을 합니다. 그 밖은 r2 그대로입니다(PA6 조건, G474 복원, 백업 원본 검사).
3. 본 등록 4.6 의 "32 개 read" 는 "48 개 read" 로 읽습니다. 판정 기준(모두 맞아야 PASS, 아니면 배선 기록으로 멈춤)은 그대로입니다.

## 음성 시험 (r2 의 실제 캡처를 바탕으로, 보드 접속 없음)
- r2 캡처 그대로: WIRING PASS 48/48(참고, r3 의 배선 확인은 보드에서 다시 함).
- 한 줄 빠짐(k=29 삭제): WIRING NOREAD (47 of 48).
- 한 byte 틀림(k=17 의 5a 를 5b 로): WIRING FAIL 47/48, 첫 불일치 회차 17.
- 32 줄뿐(k=32~47 삭제): WIRING NOREAD (32 of 48).
- 옛 판정기로 r2 캡처: WIRING NOREAD (48 of 32), 멈춘 원인을 그대로 재현.

## 아직 보드에서 돌지 않은 단계를 실물 기록으로 확인 (4.7 본 측정, 4.8 idle)
- 11-23 의 실제 VCP 기록(docs-wip evidence/board_k3b_pel_auto2_0eeefc8d_20261123/run1/vcp.txt)을 같은 판정기와 예측(judge_auto2.py, prediction_k3b_20261123.json)으로 보면 AUTO2_JUDGE AGREES 입니다. 기본값(--min-repeat 1000, 본 실행이 쓰는 값)과 예행의 --min-repeat 0 모두 AGREES 이고, 기록의 REPEAT 줄은 n=1000 두 개(BR6, BR7)라 기본값과 맞습니다. 11-23 의 judge.txt 와 같은 판정입니다.
- 명령 "6 7 F37 6 R 6 R 7" 의 실제 소요(11-23 run1/drive.log): 6, 7 다음 명령까지 2.257~2.574 s(11-23 은 조용한 2 초를 기다림), F37 과 R 다음까지 0.503 s 입니다. 결과 출력은 SEND 뒤 0.6 초 안에 끝났습니다. r3 의 vcp_run 은 6, 7 뒤 조용한 3 초, F, R 뒤 2 초, 명령마다 최대 120 초를 기다리므로 11-23 보다 깁니다. R 다음의 6 과 7 이 1000 회 반복을 하고 REPEAT 줄을 내는 것도 그 2.6 초 안에 끝났습니다.
- 4.7 의 칩 쪽 시작(board_up, K3B_READY 파일)은 r2 의 4.6 에서 같은 함수로 보드에서 동작했고, 4.7 은 이미지 키(pel_auto2)와 시간 한도(600 s)만 다릅니다. 4.8 의 restore 와 G474 복원은 r2 가 멈출 때 보드에서 동작했습니다(G474_RESTORE OK).

## 해시
- `GATE/v2_20261220/k3b_v2/run_k3b_v2_r3.sh` d4cc9ea9cb693ae4ea63d7bc489840df1fef345b5494040b4f52e144c0761380
- `GATE/v2_20261220/k3b_v2/wiring_judge_r3.py` 9074697c80015782d35d5c32bb58e208ec18f0fc74d5bb8aae4f89636b3b9838

## 그대로인 것
- 비트(504654b1), 본 측정 판정기와 예측, 판정 기준, 순서(4.2 ~ 4.8), 시작 조건은 본 등록과 ADD1, ADD2 그대로입니다.
