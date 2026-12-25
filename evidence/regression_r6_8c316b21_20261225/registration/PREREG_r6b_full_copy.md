<!-- r6 회귀를 대조군 스크립트를 고친 커밋으로 다시 거는 등록: 앞 등록(PREREG_r6_full.md)의 규칙은 그대로이고 커밋과 폴더 이름만 바뀜 (지휘, 2026-12-25 02:14 KST 에 쓰기 시작) -->
# PREREG: r6 회귀를 커밋 69b0d820a6ca204af5f9addbfdefe80408065e1d 에서

이 등록은 `r6_full/PREREG_r6_full.md`(sha256 b2d28456ae81937c3fb0a8c3d1703de9208f6f8b22ada7d58b723c59f256b21d, 도장 2026-12-25 00:29:54)를 대신합니다. 그 등록은 "회귀 커밋이 바뀌면 이 등록은 무효이고 새로 등록합니다" 라고 정했습니다. 같은 파일을 이 폴더에 `PREREG_r6_full_copy.md` 로 넣고 도장 목록에 함께 넣습니다.

## 바꾸는 까닭
- 2026-12-25 02:08 에 대조군 재실행(e80d7aa8)의 기록에서, `gap_qi_short_preamble_counted` 와 `gap_qi_stop_as_parity` 가 linux-mini 에서 시간 제한 7,200 s 에 끊겼는데도 `caught` 로 적힌 것을 찾았습니다. `timeout` 이 보낸 SIGTERM 으로 멈춘 cocotb 는 시험을 실패로 적고, 스크립트는 results.xml 의 실패 수만 보았기 때문입니다. 같은 기록의 나머지 435 개 로그에는 끊긴 실행이 없습니다.
- 그래서 `test/controls*.sh` 14 개에서 시간 제한에 끊긴 실행을 `TIME_LIMIT`(잡힘 아님, 스크립트는 FAIL)으로 적게 고치고, test/README.md 에 한 문장을 더했습니다.
- 회귀의 run 은 `test/controls*.sh` 를 부르지 않습니다. 그래도 회귀 커밋과 제출 커밋의 test 트리를 같게 두려고, 첫 run 이 걸리기 전에 커밋을 바꿉니다.
- `r6_full` 의 분배기는 2026-12-25 00:30:05 에 시작했지만 자리가 모두 닫혀 있어 run 을 하나도 걸지 않았습니다(q/dispatch.log 두 줄, q/claim 비어 있음). 결과를 보고 바꾼 것이 아닙니다.

## 커밋
- `COMMIT = 69b0d820a6ca204af5f9addbfdefe80408065e1d`(가지 v4/demo-readme-director-1225, 부모 ee31aea7).
- f171a0d3 과 견주어 src(8c316b21), macro(76c290df), firmware(956d066c)는 같은 트리입니다. test 는 위 15 파일만 다르고, tools 는 문서 도구 둘(doc_controls.py, doclinks_historical.txt)만 다르며, 그 밖은 docs 와 evidence 입니다.
- 표(expected_runs_r5.tsv 등 여섯)는 `prepare_commit.sh 69b0d820a6ca204af5f9addbfdefe80408065e1d` 로 다시 만들었고, 첫 줄(`# commit`)을 빼면 r6_full 의 표와 같습니다(`tables_vs_r6_full.txt`). run 239, 시험 1,587, HOLE 0.

## 그대로인 것
- 대상, 기대값, 실행 방법, 자리와 순서, 결과 없음과 다시 돌림, 판정 1, 2', 3, 4, 독립 셈: 모두 PREREG_r6_full_copy.md 의 것입니다. 거기서 `r6_full` 은 `r6b_full`, `f171a0d3…` 은 `69b0d820a6ca204af5f9addbfdefe80408065e1d` 로 읽습니다.
- 분배기와 판정 도구: 같은 파일(r5_dispatch.sh, judge_r5_full.py, make_runlist.py, blind_check.py, b64run.sh, wm_ssh.sh). prepare_commit.sh, make_sums.sh, estimate_r6_end.py, hosts.conf, slots.conf 는 폴더 이름만 바꾼 사본입니다.
- 시작 전 시험(pre_start_tests/): f171a0d3 에서 돌린 것 그대로입니다(그 시험의 파일은 두 커밋에서 같음).
- 증거 폴더의 이름은 `evidence/regression_r6_8c316b21_20261225` 입니다(tools/sim_gap_allow.txt 의 until 줄과 같음).

## 시작
1. 세 PC 의 PAUSE 파일을 두고 prepare, check, dry 를 돌린 뒤 도장을 찍습니다.
2. window-mini 16-23 과 taehyun 10, 11 의 줄을 닫고 두 PC 의 PAUSE 를 지운 뒤 분배기를 시작합니다. handover.py 가 r5 의 자리가 비는 대로 하나씩 엽니다.
3. 2026-12-25 09:00 뒤 `rm PAUSE_fpga-work`.
4. r6_full 의 분배기, 인계 도구, 감시는 이 분배기를 시작하기 전에 멈춥니다. r6_full 폴더는 그대로 둡니다.
