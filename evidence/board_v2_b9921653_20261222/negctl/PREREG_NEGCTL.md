<!-- NEGCTL 사전 등록: v2 보드 재생 캡처에 대한 판정기 음성 대조의 대상·변형 규칙·예측·판정 규칙 (sub3, 2026-12-22, 보드 결과를 보기 전에 고정) -->
# PREREG NEGCTL: v2 보드 캡처에 대한 판정기 음성 대조

작성 sub3, 2026-12-22. 이 문서와 아래 해시의 파일은 OTS 로 도장한 뒤 바꾸지 않습니다. 바꿀 일이 생기면 새 문서(PREREG_NEGCTL_r1.md)를 만들고 이 문서는 그대로 둡니다.

## 1. 무엇을 보는가

- 보드 판정기(run_allproto_v2.py judge, sigrok 디코더)가 틀린 파형을 실제로 FAIL 로 잡는지를, v2 보드 재생이 남긴 캡처에서 셉니다.
- 이 시험은 판정기를 시험합니다. 칩을 시험하지 않습니다. 칩이 실제로 틀린 파형을 냈을 때의 판정은 이 시험으로 볼 수 없습니다.

## 2. 대상

- 행: replay/v2g_all_rows.tsv 와 replay/v2g_2nd_rows.tsv 의 kind = sigrok 행 98 개(job 이 처음 나온 줄). own 행 36 개는 제외합니다. own 판정기는 표본마다 기대 출력과 비교하는 다른 방식이라 이 규칙이 맞지 않습니다. ownuio 3 행은 실행기에 이미 음성 대조(OWNUIO_NEG)가 있습니다.
- 보드 캡처: 40_BOARD_EVIDENCE_20261119/replay_278a2d1c_* 폴더(비트 278a2d1c, 실행기 run_replay_v2_y03.sh)가 남긴 04_capture_data/<job>_ila.vcd(crop9j, norm13, apply_scale 를 거친 판정 직전 VCD)와 rows/<job>.tsv. 행마다 그 캡처를 가진 가장 새 폴더를 씁니다. 증거 폴더는 읽기만 합니다.
- 보드 대상 자격: 그 폴더의 RESULT_lines.txt 에서 그 행의 판정이 PASS 또는 PASS_PARTIAL 인 행.

## 3. 시험(도구: negctl/negctl.py, negctl/negctl_run.py)

- C0: 원본 VCD 를 그 행의 기대값으로 판정. 보드에서는 RESULT_lines 의 판정과 같아야 합니다(도구 재현 검사).
- A1(보드만): 채널마다 시뮬 VCD 의 전이 간격 열 전체(N_sim - 1 개)가 보드 전이 간격 열 안에서 모든 간격 차 max(60 ns, 2 %) 이하로 일치하는 첫 위치 o 를 찾습니다. 찾으면 보드에서 뒤집는 cell 은 o + N_sim // 2 번째로, 시뮬과 같은 내용의 같은 cell 입니다. 못 찾으면 ALIGN_BAD 로 그 채널은 판정하지 않습니다. 시뮬 전이가 3 개 미만이면 NO_CELL.
- A1 규칙의 이력: 처음 판은 '전이 수 N 이 같을 것'이었는데, 사전 검사(판정 없음)에서 077_pdm·141_xy2 의 보드 캡처가 기대 구간보다 길어(같은 내용 반복) 전 채널이 ALIGN_BAD 가 되어, 도장 전에 위 규칙으로 바꿨습니다. 바꾼 뒤 사전 검사에서 지금 있는 캡처의 채널 42 개가 ALIGN_OK, 1 개가 NO_CELL 입니다. 판정 결과는 보지 않았습니다(6 절의 3 행 제외).
- M1: 판정 디코더의 채널(spec 의 P/J/O 이름)마다, 그 채널의 전이 N 개 중 n = N // 2 번째와 n+1 번째 사이 구간을 반전(validate/vcdflip.py 그대로). 전이가 3 개 미만이면 NO_CELL. FAIL 또는 SHORT = 검출, PASS 또는 PASS_PARTIAL = 미검출로 셉니다.
- C2: 원본 VCD 를, 같은 디코더 이름을 쓰고 기대 목록이 다른 행(표 순서에서 앞쪽의 가장 가까운 행)의 기대값으로 판정. 그런 행이 없으면 NO_PARTNER.

## 4. 시뮬 기대값(보드 결과를 보기 전에 만든 예측)

- 파일: negctl/sim_expect/NEGCTL_sim.tsv (sha256 0e731149c240ffce1749d75bb8ac0ff5c84e7d928d172cad9765d294326417c3). 같은 시험을 expect json 의 'sim' VCD 에 적용한 결과입니다.
- 요약: C0 PASS 98/98. M1 판정 216 개 중 검출 168(0.778), 미검출 48(PASS 31, PASS_PARTIAL 17), NO_CELL 4. C2: FAIL 59, SHORT 1, PASS 2(054_jtag, 056_jtag_tap 이 055_jtag_idcode 의 기대 목록을 포함하기 때문), NO_PARTNER 36.
- 검출이 하나도 없는 행 12 개: 133_usbpd_sink, 086_psi5_s1, 097_sdnative, 085_ps2_loop_s1, 032_hdlc_s3, 124_timecode, 118_swd_host, 022_edge_rx, 025_eeprom256, 011_cjtag_s2, 064_mil1553, 052_j1850.
- 이 미검출 48 개는 판정기의 사각입니다. 원인은 두 가지로 보입니다(가설, 보드 결과와 별개로 따로 분석). (가) PASS_PARTIAL 규칙: 창 끝 항목을 버리고 안쪽이 기대 목록의 연속 구간이면 통과하므로, 변형 뒤 디코드가 앞부분만 남으면 통과합니다. (나) 비교 class 밖의 채널이나 디코더가 다시 동기를 잡는 채널(clock, 선택 신호).

## 5. 예측과 판정 규칙

- R0(유효성): 보드 C0 가 RESULT_lines 판정과 다른 행은 그 행 전체를 TOOL_INVALID 로 빼고 보고합니다. TOOL_INVALID 가 대상 행의 10 % 를 넘으면 이 회차 전체를 무효로 보고합니다.
- R1(주 예측): A1 을 통과한 (행, 채널) 쌍에서 보드 M1 의 검출 여부가 시뮬 M1 과 같은 비율이 0.95 이상.
- R2: 보드 검출률은 같은 쌍 집합의 시뮬 검출률과 5 %p 안.
- R3: C2 의 보드 판정 범주(PASS 계열 / 그 밖)가 시뮬과 모든 짝 행에서 같음.
- 다른 쌍은 모두 목록으로 내고 원인을 따로 적습니다. 어떤 판정도 사후에 바꾸지 않습니다. 이 회차는 기존 보드 판정(RESULT_lines)을 바꾸지 않습니다.

## 6. 이미 본 결과(공개)

- 도구를 만들면서 보드 캡처 3 행에 C0 와 M1 을 돌려 결과를 봤습니다(12-22 17시대, replay_278a2d1c_20261222_1610): 029_fram(P2~P5 모두 FAIL), 142_zacwire(P0 FAIL), 039_i2c_uart_bridge_s1(P6, P7 FAIL), 세 행 모두 C0 PASS, A1 OK. 이 3 행은 R1·R2 를 셀 때 포함한 값과 뺀 값을 둘 다 냅니다.

## 7. 보드에서 볼 수 없는 것

- 20 ns 보다 짧은 타이밍과 아날로그 레벨: ILA 는 칩 clock 으로만 표본을 잡습니다.
- 칩 자체의 오류: 변형은 캡처 파일에 넣은 것입니다.
- 실장치 상호작용: 재생기는 시뮬 입력을 다시 틉니다.

## 8. 사전 검사 결과(판정 없음, 12-22)

- negctl/precheck/NEGCTL_board_precheck.tsv: 자체 시험 OK(126_uart 시뮬 C0 PASS, M1 FAIL), 대상 98 행 중 캡처 있음 19 행(그중 NOT_ELIGIBLE 2: 기록 판정이 PASS 가 아님), 캡처 아직 없음 79 행(재생 진행 중), A1 ALIGN_OK 42, NO_CELL 1, ALIGN_BAD 0, C2 짝 6.

## 9. 실행 명령

- 사전 검사(판정 없음): `python3 negctl/negctl_run.py board <out> <evidence dir>... --precheck`
- 본 실행(v2 재생이 끝난 뒤): `python3 negctl/negctl_run.py board <out> <evidence dir>... --jobs 5`
- 도구 해시: SHA256SUMS_negctl.txt
