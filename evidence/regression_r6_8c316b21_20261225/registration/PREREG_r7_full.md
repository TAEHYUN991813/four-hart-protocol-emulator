<!-- 시험대의 클록 결함을 고친 커밋에서 마지막 회귀를 다시 거는 등록: 앞 등록(r6b_full/PREREG_r6b_full.md)의 규칙은 그대로이고 커밋, 폴더, 자리, 블라인드 대상만 바뀜 (지휘, 2026-12-25 08:35 KST 에 쓰기 시작) -->
# PREREG: 마지막 회귀를 커밋 e2efae78e079a43155db20ddf47e964f3f8c5db2 에서

이 등록은 `r6b_full/PREREG_r6b_full.md`(sha256 bc412c7597495157d9f766b2684e8b27af5191eefd2165860a8b0d7723400122, 도장 2026-12-25 02:18:00)를 대신합니다. 규칙의 전문은 그 등록과 마찬가지로 `PREREG_r6_full_copy.md` 에 있고, 두 글의 사본을 이 폴더와 도장 목록에 함께 넣습니다.

## 바꾸는 까닭
- `test/test.py` 의 `Bench.start()` 는 부를 때마다 clock 발생기를 하나 더 켰습니다. 한 시험이 시험대를 세 번 넘게 다시 시작하고 발생기들의 위상이 서로 다르면, 칩은 한 주기에 상승 edge 를 둘 이상 받습니다. 위상이 같거나 발생기가 둘이면 칩이 받는 상승 edge 는 한 주기에 하나입니다.
- 구문 분석으로 발생기를 두 번 이상 켤 수 있는 시험을 골라 실제 주기를 재는 점검을 2026-12-25 07:39 부터 돌리고 있습니다(linux-mini, clkscan_director). 지금까지 끝난 시험 가운데 실제로 빨라진 것은 `test_pdm.test_pdm_mic_external` 하나이고, 그 시험의 뒤쪽 세 속도(2.0, 2.4, 3.072 MHz)가 150 MHz 의 clock 으로 돌았습니다. 그래서 `docs/pdm.md` 의 한계값이 실제보다 좋게 적혀 있었습니다.
- r6b_full 의 로그에는 이 시험의 틀린 숫자가 그대로 남습니다. 제출하는 증거의 로그에 그런 숫자를 두지 않으려고, 시험대를 고친 커밋에서 전체를 다시 돌립니다.
- r6b_full 의 결과를 보고 바꾸는 것이 아닙니다. 이 글을 쓸 때 r6b_full 은 16 run 이 끝났고 모두 통과했습니다(FAIL.txt 없음). 이 회귀를 시작할 때 r6b_full 은 멈추며, 그 결과는 저장소에 넣지 않고 폴더째 남겨 둡니다.

## 커밋
- `COMMIT = e2efae78e079a43155db20ddf47e964f3f8c5db2`(가지 v4/bench-one-clock-director-1225, 부모 7db21906, 그 부모 661e84d5).
- r6b_full 의 커밋 69b0d820 과 견주어 src(8c316b21), macro(76c290df), firmware(956d066c), host(83b158ae), spec(5848722f), info.yaml 은 같습니다.
- test 는 두 파일만 다릅니다: `test/test.py`(clock 마다 발생기 하나만 돌게 함)와 `test/test_pdm.py`(`test_pdm_mic_external` 이 2.4 MHz 까지 맞아야 통과하도록 기준을 1.536 MHz 에서 올림). 검사를 약하게 한 곳은 없습니다.
- tools 는 문서와 그림을 만드는 도구만 다릅니다(build_demo.py, doc_controls.py, known_answer_fig.py, ledger_check.py, readme_numbers.py, rtl2js.py, sealed_demo.py). 회귀의 run 은 이 파일들을 부르지 않습니다. 그 밖은 docs, evidence, fpga, heldout 입니다.
- 이 커밋의 precommit 은 `SIM_GAP` 하나만 FAIL 입니다(gaps 1143, sim_gap_check_e2efae78.out). 거의 모든 시험이 읽는 `test/test.py` 가 저장소의 증거보다 새로워졌기 때문이며, 이 회귀가 그 빈칸을 채웁니다. 나머지 검사 열 개는 PASS 입니다.

## 대상과 기대값
- 표 여섯은 `prepare_commit.sh e2efae78e079a43155db20ddf47e964f3f8c5db2` 로 만들었습니다. run 239, 시험 1,587(HOLE 0)이며, 첫 줄(`# commit`)을 빼면 expected_runs, expected_tests, runtimes, RULE2B_words 는 r6b_full 의 표와 같습니다(tables_vs_r6b_full.txt).
- 블라인드 73: `test/test.py` 가 여섯 과제 모듈 모두의 입력이므로 규칙대로 여섯 모듈이 모두 RERUN 이고, 동결된 시험 73 개를 공식 씨앗으로 모두 다시 돌립니다. 동결된 시험 파일은 바뀌지 않았습니다. 공식 블라인드 결과는 앞의 것 그대로이고, 이번 실행은 회귀입니다.
- 시작 전 시험: `pre_start_tests/pdm_mic_ic1/`(Icarus 11, TESTS=1 PASS=1 FAIL=0, 43.76 s). 고친 시험대로 위상이 어긋날 수 있는 시험 21 개를 fpga-work 에서 먼저 돌리고 있으며(/dev/shm/jane_clkfix/results.txt), 이 글을 쓸 때까지 끝난 9 개가 모두 통과했습니다.

## 그대로인 것
- 실행 방법, 결과 없음과 다시 돌림, 판정 1, 2', 3, 4, 독립 셈은 모두 PREREG_r6_full_copy.md 의 것입니다. 거기서 폴더 `r6_full` 은 `r7_full`, 커밋 `f171a0d3…` 은 `e2efae78e079a43155db20ddf47e964f3f8c5db2` 로 읽습니다. 판정 3 은 이번에 73 시험 모두에 적용합니다.
- 분배기와 판정 도구는 같은 파일입니다: r5_dispatch.sh(md5 1d20aefd), judge_r5_full.py(36dd4449), make_runlist.py(5a1058f2), blind_check.py(0374521a), wm_ssh.sh(8b44eaca), b64run.sh(dcc68c90). prepare_commit.sh, make_sums.sh, estimate_r7_end.py, hosts.conf, slots.conf 는 폴더 이름과 자리만 바꾼 사본입니다.
- 증거 폴더의 이름은 `evidence/regression_r6_8c316b21_20261225` 그대로입니다(tools/sim_gap_allow.txt 의 until 줄과 같음). 판정 4 는 until regression 줄 열다섯을 모두 지운 상태에서 봅니다.

## 자리
- fpga-work: 코어 0 ~ 9, `mem fpga-work 3072`. 코어 4, 5, 6 은 ISPD 가 여는 09:00 뒤에 엽니다(그때까지 #slot 으로 닫음).
- window-mini: 코어 16 ~ 23, `mem window-mini 8192`. taehyun: 코어 10, 11, `mem taehyun 4096`.
- linux-mini: 코어 12 ~ 23, `until 2026-12-25T14:00`, `mem linux-mini 6144`. 배율 50 으로 세어 14:00 의 10 분 전까지 끝날 run 만 받습니다. 처음에는 PAUSE_linux-mini 로 막고, clock 점검과 claims 실행이 쓰지 않는 코어만 엽니다.
- 처음 몇 바퀴는 fpga-work 만 열어 가장 긴 run 들을 가장 빠른 PC 에 보내고, 이어 나머지 PC 의 PAUSE 를 지웁니다. 자리를 바꿀 때마다 slots_changes.txt 에 시각과 까닭을 적습니다.

## 예측
- 판정 1, 2', 3, 4 가 모두 맞습니다.
- `test_pdm_mic_external` 의 결과 줄은 시작 전 시험과 같습니다: `[(768, True, 240, 140), (1000, True, 225, 145), (1536, True, 245, 145), (2000, True, 238, 138), (2400, True, 238, 138), (3072, False, 238, 178)]`.
- 가장 걸릴 만한 곳은 시험대를 여러 번 다시 시작하는 시험 가운데 아직 고친 시험대로 돌려 보지 않은 것입니다. 그런 시험이 떨어지면 합치지 않고 원인을 먼저 찾습니다.
- 끝: 09:00 에 시작하면 r6b_full 에서 잰 속도(표의 초에 대해 fpga-work 0.81, taehyun 1.03, window-mini 1.37 배)로 2026-12-25 14:50 ~ 15:30 입니다. 일은 run 239 의 118.5 h 와 블라인드 73 의 12.8 h, 합 131.3 h(표의 초)입니다.

## 시작
1. 네 PC 의 PAUSE 파일을 두고 prepare, check, dry 를 돌린 뒤 도장을 찍습니다.
2. r6b_full 에 PAUSE_ALL 을 두고 분배기와 감시를 멈춘 뒤, 그 분배기가 띄운 run 을 그 세션 번호로 멈춥니다. 멈춘 run 의 이름과 까닭을 r6b_full/NOTE_stopped_for_r7.md 에 적습니다.
3. fpga-work 4 ~ 6 의 줄을 닫고 PAUSE_fpga-work 를 지운 뒤 분배기를 시작합니다. 이어 taehyun 과 window-mini 의 PAUSE 를 지웁니다.
