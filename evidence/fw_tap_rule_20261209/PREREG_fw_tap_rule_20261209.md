# 펌웨어 fine edge tap 선택 규칙 개선 사전등록(PREREG), 2026-12-09, sub3

지휘 결정(12-09): 하드닝 되돌림은 하지 않고, 칩을 바꾸지 않는 펌웨어 tap 선택 규칙만 개선 후보로 봅니다. Hermes 교차검토 msg_555dd9452779 의 세 조건을 함께 넣었습니다. 이 문서는 모델 계산과 SDF run 결과를 보기 전에 쓰고 OTS 로 고정합니다.

## 0. 이미 본 것 (정직 기록)
- d5e01a4c 의 세 corner test_dly_sdf 로그(출력선 tap 0, tap 46, step 범위, dlyr.cal), 333edc3a slow 의 같은 로그.
- tap_align.py 손계산 네 가지: (cal 15, tap 3/5), (cal 16, tap 3/6), (333edc3a tap, cal 15) 와, PREREG 작성 중 머릿속으로 본 (2, 5) 조합 하나입니다. 전수 계산은 아직 하지 않았습니다.

## 1. 판정기 불변 확인 (Hermes 1)
- 기준 트리는 후보 가지 84e6b14d 이고, 여기서 src tree 는 a5e5cff8, firmware/usb_fs_pb.pe blob 은 082ec3ce, test/test_usb_fs.py blob 은 3121f655 입니다.
- 이 트리의 test_usb_fs.py 에는 FINE_PRE 상수나 펌웨어 줄 대조 assert 가 없습니다(`grep -rn FINE_PRE test firmware tools` 결과: usb_fs_pb.pe 35 행 주석 한 줄과 test/README.md 무관 줄뿐). Hermes 가 인용한 :800/:705 는 옛 usb_fs.pe 경로의 줄입니다. 시험은 펌웨어 파일을 있는 그대로 읽습니다(763 행 PB_FW, 640 행 docstring).
- 따라서 바꾸는 것은 firmware/usb_fs_pb.pe 의 FINE_PRE 계산 상수뿐이고, 시험 파일은 한 글자도 바꾸지 않습니다. 판정 줄(661 행 `assert nx <= 1.0 and pr <= 1.0`, 662 행 SE0, EOP)과 측정 방법(report_tx)이 바뀌어야 하는 상황이 되면 중단하고 보고합니다.
- usb_fs_pb.pe 35 행 주석("the same first lines as usb_fs.pe")은 사실과 달라지므로 주석 한 줄을 고치는 것은 허용하고, 바뀐 줄 수를 기록합니다. 옛 usb_fs.pe 는 바꾸지 않습니다.

## 2. 후보 규칙의 범위 (Hermes 3, 크기)
- 규칙 가족 F: 현재 코드 구조(2 cal 에 상수 a 를 더하고 d 로 나눈 몫)를 그대로 두고, 상수 네 개(reg1 의 a1, d1, reg0 의 a0, d0)만 바꿉니다. 명령어 수가 같으므로 word 수 증가는 0 입니다. 바뀐 상수는 8 비트 즉치값 안에 있어야 합니다(2 cal + a <= 255, cal <= 45).
- 탐색 범위: d in 1..30, a in 0..(2 d + 30). d 를 바꾸면 cmpi 와 addi(256 - d) 두 줄이 함께 바뀝니다.
- F 안에 조건을 만족하는 규칙이 없으면 멈추고 보고합니다. 표 방식(cal 별 lookup)은 word 수를 먼저 세어 지휘에게 올린 뒤에만 검토합니다.

## 3. 모델 M1 (채택 판정용, Hermes 2 경계 전수)
- clock 20 ns, 반 clock 10 ns 를 세 칸으로 나눈 목표 지연은 0, 10/3, 20/3 ns 입니다. select 0 은 tap 0(지연 0 의 기준), select 1 은 reg0 의 tap n0, select 2 는 reg1 의 tap n1 입니다.
- 모든 cal c = 12..45 에 대해, cal 사슬의 tap s_cal 은 [20/(c+1), 20/c] 의 어느 값이든 될 수 있다고 봅니다.
- 출력선 tap 은 s = r s_cal 이고, r 은 [r_lo, r_hi] 안의 어느 값이든 됩니다. r 범위는 측정점 네 개(d5e01a4c fast, typ, slow 와 333edc3a slow)의 출력선 P0, P1 상승·하강 평균 tap(= (tap46 - tap0)/46)에서 r_lo = min(s_out c / 20), r_hi = max(s_out (c+1) / 20) 로 정합니다. fast, typ 처럼 cal 이 두 값으로 읽힌 경우 작은 값을 c 로 씁니다.
- 세 edge 의 오차 e0 = 0, e1 = n0 s1 - 10/3, e2 = n1 s2 - 20/3 에서 s1, s2 는 서로 독립으로 위 범위 안의 어느 값이든 됩니다(line, edge 가 섞이는 경우). 상한 U(c) = max(e) - min(e) 의 최악값입니다.
- 채택 조건: 모든 c in 12..45 에서 U(c) <= 1.0 ns. 한 c 라도 넘으면 그 규칙은 채택하지 않습니다.
- 모델 대조군: 현재 규칙(a1 4, d1 6, a0 7, d0 12)이 cal 15 와 d5e01a4c slow 의 실측 s 에서 1.0 을 넘고, cal 16 과 333edc3a slow 의 실측 s 에서 1.0 이하가 나와야 합니다. 이것이 맞지 않으면 모델을 쓰지 않고 보고합니다.
- 참고용 M2(채택 판정에 쓰지 않음): 세 측정점의 실측 s 로만 계산한 상한.

## 4. SDF 판정 (3 단계, M1 에서 규칙이 나온 경우만)
- 넷리스트 d5e01a4c(최종판), 같은 시험 test_usb_fs_fw_fine_sdf_pb, 같은 1.0 ns 한도, fast, typ, slow 세 corner. 실행은 linux-mini cpu 18-23, nice 19.
- 채택 조건: 세 corner 모두 PASS. 하나라도 FAIL, 시간 초과, 사유 없는 SKIP 이면 채택하지 않습니다.
- 대조군: 현 펌웨어(blob 082ec3ce)로 같은 세 corner 를 같은 날 다시 돌려 fast, typ PASS, slow FAIL(1.072/1.146)이 재현되어야 합니다. 재현되지 않으면 판정을 보류하고 보고합니다.
- 회귀: 새 펌웨어로 test_usb_fs 모듈 RTL 시험 전체와 test_pbfw 계열(usb_fs_pb.pe 를 쓰는 시험)이 현재와 같은 결과여야 합니다.
- 채택해도 현재 결과(slow FAIL)는 docs 에 함께 남깁니다.

## 5. 순서
6.4 남은 항목보다 뒤 순서입니다. 모델(2 단계)은 이 PC 에서 파이썬 계산만 하고, SDF(3 단계)는 linux-mini 코어만 씁니다.
