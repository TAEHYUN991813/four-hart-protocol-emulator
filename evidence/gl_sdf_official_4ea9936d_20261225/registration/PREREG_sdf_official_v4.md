<!-- v4 netlist 4ea9936d 의 SDF gate-level 시험을 공식 GitHub action 레이아웃의 SDF 로 다시 돌리는 사전 등록: 규칙은 gl_sdf_rest_4ea9936d(PREREG_sdf_v4 + ADD3 + ADD4b) 그대로, SDF 출처만 바뀜 (sub2, 2026-12-25) -->
# PREREG sdf_official_v4: 공식 레이아웃 SDF 로 G1, T2, T1fix, G9, G5 다시 돌리기

## 1. 왜 다시 돌리는가
- 칩은 공식 GitHub action 의 레이아웃(LibreLane 3.1.0, run 51475500121)으로 만들어집니다. 지금까지의 SDF 시험(gl_sdf_test, gl_sdf_rest, sdf_tap)은 이 PC 의 레이아웃(LibreLane 3.1.0rc1, 07_WT/v4_harden_20261223, HEAD 9cae4381)의 SDF 를 썼습니다.
- 넷리스트는 같습니다. 공식 run 의 final/nl/tt_um_taehyun9999_protocol_emulator.nl.v MD5 가 4ea9936daf2a317227903dccd9ae67ff 로, 이 PC 의 것과 같습니다(이 등록 전에 확인). 다른 것은 배치·배선이고, 그래서 SDF 가 다릅니다.

## 2. 규칙 (바꾸지 않음)
- 규칙은 gl_sdf_rest_4ea9936d_20261224 의 것입니다: ../sdf_v4/PREREG_sdf_v4.md(OTS 2026-12-23 06:19:45)와 ADD3(T1 이름 정정, T1fix 의 두 시험 이름), ADD4b(실행기 한도 정정). 이 등록의 다섯 묶음에는 ADD3 의 고친 USB 시험(G6·G7·G8 전용)과 ADD4 의 고친 tight_extra.py(G2 전용)가 닿지 않으므로, 시험 파일은 v4 트리(9cae4381) test/ 그대로입니다. git status 에 바뀐 파일이 없습니다.
- 실행기: remote_gl_tc_pf_v4.sh, ../sdf_v4 의 것과 바이트까지 같은 사본(sha256 e9829895…, PREREG_sdf_v4.sha256 에 등록된 값). 실행기 본문은 고치지 않았고, 이미 있던 환경 변수만 씁니다: SDF_DIR(공식 SDF 폴더), CPUS(코어 하나), TAG=gl_sdf_offv4_4ea9936d. NETLIST 는 기본값(v4 트리의 final/nl, 4ea9936d)입니다.
- 이름표: nl_names_4ea9936d.py(sha256 5444ce36…, 본 등록과 같음). hold_ffs 열두 개는 이 PC 레이아웃의 STA 순위(hold_rank_4ea9936d.txt)로 고른 것이고, 규칙대로 바꾸지 않습니다. 공식 레이아웃에서 hold 여유가 가장 작은 FF 가 이 열두 개와 다를 수 있다는 한계를 여기 적습니다.
- 시험 목록과 이름: queue_off_list.txt 의 15 줄. G1, T2, G9, G5 의 시험 이름은 ../sdf_v4/queue_v4_lm_list.txt·queue_v4_th_list.txt 와 줄마다 같음을 대조했고, T1fix 는 ADD3 의 두 이름(test_dly_sdf_output_taps, test_dly_sdf_input_taps)입니다.
- run PASS: rc 0, FAIL 0, sdf_errors 0(실행기 끝 줄 REMOTE_GL). 그 밖의 것(SKIP, timeout, NO_SUMMARY, DEAD)은 PASS 가 아니고 그대로 적습니다. G5 의 두 시험(u_core 를 읽는 것)과 G9 의 세 시험(gate level 에서 곧바로 돌아오는 것)은 v4 처럼 셈에서 뺍니다. 틀린 예측도 그대로 적습니다.

## 3. 바뀌는 것: SDF 출처
- GDS_logs.zip(공식 run 51475500121 의 artifact, 617,036,506 바이트, sha256 722d1e1dde80e521c0aec5a85140dba677117c93450c079f82f4d77374a16e77 = GitHub digest)에서 runs/wokwi/final/ 만 ../official_ci_v4_gdslogs_20261225/x/ 에 풀었습니다.
- SDF sha256 (공식 / 이 PC):

| corner | 공식 final/sdf | 이 PC final/sdf (이전 시험) |
|---|---|---|
| nom_fast_1p32V_m40C | ac1e811e19477f67f044eede5c7513c5d33a1aea17c614abccee86a1c17528a0 | be5fd1de4b9ed42e00c82ecad3d6fea75d1a0d79eb73526a30dda3664c14cf0e |
| nom_typ_1p20V_25C | 51edde886e2f7842a582b402c5545bbff3748131fe6bc34b0e9a3853ce74edd0 | 175587a70a003711a9014313741549e4cb43a2806d65fba4875cad46edc2914c |
| nom_slow_1p08V_125C | 7801b33422281bc236c7643b93f8b1d00d5824683f82c31f9ab9065827deee09 | 1bd7317b0ec5d94890401b65db9d2a1cd612fbad6d4e15861fa06da4fd63c652 |

- 등록 전 확인(결과가 아닌 입력 확인): 실행기를 STAGE_ONLY=1 로 세 corner 돌려 VERIFY_SRC PASS, assign 0 개, sdf_for_icarus.py 변환이 끝남을 보았습니다(이 폴더의 gl_stage/stage_check, 확인 뒤 지움). 변환된 SRAM clock-to-output 은 공식 slow u_prog 7.241/7.111 ns 로, 이 PC 시험의 7240/7110 ps 와 같습니다.
- 두 SDF 비교(sdf_compare.py, 결과 sdf_compare_ours_vs_official.txt): 줄 수와 항목 순서가 같고, 지연 항목(IOPATH·INTERCONNECT) 가운데 바뀐 것은 fast 8,315, typ 9,893, slow 11,604 개(전체 약 26.6 만 개의 3 ~ 4 %)입니다. 바뀐 항목의 차는 평균 1.3 ~ 1.8 ps, 최대 fast 26 ps, typ 30 ps, slow 46 ps 입니다. slow 의 INTERCONNECT 합은 285.6 ns 대 285.5 ns, IOPATH 합은 34146.9 ns 대 34146.2 ns 입니다. 셀 지연이 거의 전부이고 배선 지연은 작아, 배선이 달라도 시험이 재는 값은 조금만 움직일 것으로 봅니다.

## 4. 예측 (run 마다)
근거는 이 PC 레이아웃의 v4 결과(../sdf_v4/RESULT_sdf_v4_table.md 와 run.log)와 3 절의 SDF 차이입니다. 한 경로가 셀 10 ~ 20 개라면, 바뀐 항목이 그 경로에 몰려도 경로 차는 slow 에서 수십 ps ~ 0.2 ns 안이라고 봅니다.

- G1 세 corner(test_sdf 네 시험): TESTS=4 PASS=4 FAIL=0. SRAM clock-to-output 은 매크로 값이라 위 확인처럼 같습니다. clk to P0(이 PC: fast 1585/1564, typ 2341/2311, slow 3593/3541 ps)은 ±150 ps 안. slow 의 가장 작은 recovery 여유(이 PC 4274 ps)는 3.9 ~ 4.6 ns. hold_margin 은 열두 FF 의 D 변화 수만 단언하므로 SDF 차이와 무관하게 PASS.
- T2(test_usb_fs_fw_fine_sdf_pb, 단언 nx ≤ 1.0 ns 이고 pr ≤ 1.0 ns):
  - fast: PASS, nx 0.30 ~ 0.50 ns(이 PC 0.400), pr 0.26 ~ 0.46 ns(0.358).
  - typ: PASS, nx 0.45 ~ 0.72 ns(0.584), pr 0.40 ~ 0.65 ns(0.521).
  - slow: FAIL 1, nx 1.08 ~ 1.36 ns(이 PC 1.220), pr 0.90 ~ 1.18 ns(1.040). 이유: nx 는 USB 송신 출력 두 갈래의 지연 차이고 셀 지연이 대부분입니다. 레이아웃이 다른 v1(1.072)·v2(1.288)·v4(1.220)가 0.22 ns 폭 안에 있었고, 공식 판은 같은 넷리스트에 배선만 달라 그 폭보다 덜 움직일 것으로 봅니다. 1.0 아래로 내려가려면 0.22 ns 이상 줄어야 하므로 FAIL 을 예측합니다. 만약 PASS 라면 그대로 적고, slow 1.0 ns 초과가 이 PC 배선 때문이었다고 해석합니다.
- T1fix 세 corner(test_dly 두 시험): TESTS=2 PASS=2. tap 하나의 지연(이 PC fast 511 ~ 526, typ 747 ~ 781, slow 1183 ~ 1250 ps)은 지연 사슬 셀의 값이라 ±2 % 안. bypass·tap 0 지연은 핀 배선이 들어가 ±10 % 안.
- G9 세 corner: TESTS=3 PASS=3. 세 시험이 gate level 에서 곧바로 돌아오므로 SDF 와 무관합니다(셈에서 뺌).
- G5 세 corner: TESTS=4 PASS=2 FAIL=2. FAIL 두 개는 v4 와 같이 `tb.user_project contains no child object named u_core`(넷리스트 이름 문제, SDF 무관)이고 셈에서 뺍니다. 셈하는 두 시험은 PASS.
- 셈하는 판정: G1 4 × 3, T2 1 × 3, T1fix 2 × 3 = 21 개 가운데 slow_T2 하나만 FAIL 로 예측합니다.

## 5. 실행 장소와 순서
- linux-mini(<account>@<address>), 실행기가 원격에서 setsid nohup 으로 띄우므로 이 PC 의 세션이 끝나도 원격 run 은 계속 돕니다. 원격 폴더 ~/jane_sim/gl/gl_sdf_offv4_4ea9936d/<run>/.
- 대기열 queue_off.sh: 짧은 것부터 G1 × 3, T2 × 3, T1fix × 3, G9 × 3, G5 × 3(queue_off_list.txt 순서). 코어는 slots.conf 에 적힌 것만, run 하나에 코어 하나(CPUS). 시작 때 linux-mini MemAvailable 에서 한 run 의 최대 메모리(peak_kb.conf)를 빼도 6 GB 이상 남을 때만 띄우고, 한 run 을 띄운 뒤 5 분 기다립니다. 08:00 이후에는 새 run 을 띄우지 않고, 이미 도는 run 은 그대로 둡니다.
- 코어: 지휘 지시(03:0x)에 따라 처음에는 13 하나로 한 run(fast_G1)만 돌려 메모리와 속도를 잽니다. 12, 14 ~ 23 은 지휘의 알림 뒤에 slots.conf 에 더합니다. slots.conf 와 peak_kb.conf 는 배치 설정이라 도장 목록에 넣지 않습니다.
- 감시: wait_off.sh(모든 run 이 끝나면 0, 원격 PID 없음 + REMOTE_DONE 없음 + run.log 정지면 2, 대기열이 끝 표시 없이 사라지면 4).
- 시간 추정(linux-mini 실측, 이 PC 레이아웃): G1 7,225 ~ 7,343 s, T2 10,479 ~ 10,600 s, G5 6,562 ~ 6,741 s, typ_G9 4,515 s; T1fix 와 fast·slow G9 는 taehyun 실측 5,478 ~ 5,778 s, 2,107 s 를 1.25 배로 봅니다.

## 6. 시작 조건
- 이 파일과 SHA256SUMS_sdf_official_v4.txt(이 파일, 실행기, 대기열, 감시, 시험 목록, 이름표, 비교 스크립트, 시험 파일, 공식 SDF 세 개)에 OTS 도장을 찍은 뒤에만 시작합니다. 대기열은 .ots 가 있고 sha256 이 맞을 때만 첫 run 을 띄웁니다.
