<!-- r6 커밋 f171a0d3 에서 ci_shards 의 run 전부(와 블라인드 규칙이 남긴 블라인드 시험)를 다시 돌리는 실행의 등록 초안: r5_full 의 PREREG_r5_full.md + ADD1 + ADD2 를 합침 (2026-12-24 23:50 KST 에 쓰기 시작, 준비 sub; 12-25 00:2x 지휘의 결정 반영; 실행 전, 도장 전) -->
# PREREG: r6 커밋에서 ci_shards 의 run 전부를 한 번에

> COMMIT 은 `f171a0d332d74f9721b7136d3202e4d66d1a1f03` 입니다(지휘의 00:0x 지시: 회귀는 이 커밋에서 돌리며, 그 위에 올라갈 docs 만의 커밋은 회귀와 상관없음). 이 글의 숫자는 `bash prepare_commit.sh f171a0d332d74f9721b7136d3202e4d66d1a1f03` 의 출력(make_runlist_f171a0d3.out, blind_check_f171a0d3.out, estimate_f171a0d3.out, r6_vs_r5_runs.txt)입니다. 커밋을 바꾸면 `prepare_commit.sh <새 커밋>` 한 번으로 표를 다시 만들고 아래 숫자를 대조합니다. 이 등록문의 이름은 도장 뒤 PREREG_r6_full.md 이고, SHA256SUMS_r6_full.txt(make_sums.sh 가 씀)와 그 OpenTimestamps 도장이 묶인 파일을 고정합니다.
> 분배기와 판정 도구는 r5 와 **같은 파일**입니다: r5_dispatch.sh(md5 1d20aefd), judge_r5_full.py(36dd4449), make_runlist.py(5a1058f2), blind_check.py(0374521a). 내용을 바꾸지 않으려고 이름도 그대로 두었고, 그래서 표 이름도 r5 의 것(expected_runs_r5.tsv, expected_tests_r5.tsv, runtimes.tsv, blind_*_r5.tsv, RULE2B_words_r5.tsv, expected_candidates_r5.tsv)을 씁니다. 이 폴더(r6_full/)의 표는 r6 커밋의 것이며, 첫 줄의 `# commit <id>` 가 이를 가립니다.
> 알아 둘 것(지휘 00:2x): f171a0d3 자체에서는 `tools/ledger_check.py check` 가 git_record RecordMismatch 로 실패합니다(새 시험 파일이 `git ls-tree HEAD -- test` 를 바꿈). 그 위의 다음 커밋(docs 만, git 기록을 다시 만듦)이 이를 고칩니다. 회귀는 precommit 을 돌리지 않고, 판정 4 는 트리에서 sim_gap_check 만 돌립니다. f171a0d3 의 전체 트리(evidence 포함, gds 제외)에서 `python3 tools/sim_gap_check.py` 는 `SIM_GAP PASS runs=239 tests=1587 evidence_folders=50 gaps=0 allowed=23` 입니다(12-25 00:22, sim_gap_check_f171a0d3.out).

## 왜
- r6 커밋은 firmware/clkfollow_tx.pe, test/test_clkfollow.py, test/clkfollow_expect.py 를 바꾸고 test/test_pel_step.py, test/pel_step_expect.py 를 더합니다(그 밖에 docs/, .github/ci_shards.json, tools/sim_gap_allow.txt). src 트리는 8c316b21 그대로입니다.
- f171a0d3 의 tools/sim_gap_allow.txt 에는 `until regression_r6_8c316b21_20261225` 줄이 하나(test_pel_step), `until regression_r5_8c316b21_20261225` 줄이 열넷 있습니다.
- r3_full, r5_full 처럼 커밋 하나의 결과 하나로 모든 run 을 다시 덮습니다. 결과는 증거 폴더 `evidence/regression_r6_8c316b21_20261225` 로 들어갑니다(allow 줄의 이름과 같음).
- r5 회귀에서 window-mini 가 시작 경합으로 거짓 DIED 여섯 줄을 남겼습니다(20:08:39 ~ 20:09:58, r5_full/q/died.txt; ADD2 로 고침). r6 는 처음부터 ADD2 판 받침 b64run.sh(md5 dcc68c90)로 시작하므로 그 경합이 다시 생기지 않습니다(window-mini 에 설치된 판은 23:49 읽기 전용 확인으로 dcc68c90, wm_readonly_check_2350.out).

## 커밋과 트리
- 커밋: `COMMIT = f171a0d332d74f9721b7136d3202e4d66d1a1f03`(v4/r6-clkfollow-sub2, 부모 c78585e8). src 트리가 8c316b21 인지 등록 때 적습니다(`git rev-parse f171a0d332d74f9721b7136d3202e4d66d1a1f03:src`). 이 등록 뒤에 회귀 커밋이 바뀌면 이 등록은 무효이고 새로 등록합니다.
- 각 PC 의 사본은 `git archive COMMIT`(evidence, gds 제외)이고 트리 폴더 이름은 r6_full 입니다(hosts.conf: fpga-work r6_full/tree, 원격은 /home/th/jane_sim/trees/r6_full, 실행 폴더 /home/th/jane_sim/runs/r6_full). 시작 전에 `r5_dispatch.sh check` 가 PC 마다 src, test, firmware, tools, host, macro, spec 의 파일 md5 목록 해시를 커밋의 것과 대조하고, 다르면 그 PC 에는 run 을 걸지 않습니다. 같은 자리에서 iverilog 판, cocotb 판, cocotbext 유무를 적습니다.
- 표와 대기열의 커밋: 여섯 표(expected_runs_r5.tsv, expected_tests_r5.tsv, runtimes.tsv, blind_decision_r5.tsv, blind_jobs_r5.tsv, RULE2B_words_r5.tsv)는 첫 줄에 `# commit <전체 id>` 를 적습니다. 분배기의 run 과 판정 도구는 여섯 표의 커밋 = COMMIT, 로컬 트리의 `ci_shards.py runs` = expected_runs_r5.tsv, q/COMMIT = COMMIT, run 수 > 0 을 확인하고 하나라도 어긋나면 거부합니다(r5 와 같은 코드).
- 블라인드 시험의 트리도 같은 사본입니다.

## 대상
- `make_runlist.py COMMIT --base e80d7aa8` 이 커밋의 `python3 tools/ci_shards.py runs` 를 그대로 받아 expected_runs_r5.tsv 를 만들고, r5 커밋 e80d7aa8 의 목록과의 차이를 찍습니다.
- `runs` 는 LONG 단위도 냅니다. 그래서 test_mbus.p300(약 12,840 s)이 대상에 들어갑니다(r5 와 같음).
- f171a0d3(make_runlist_f171a0d3.out): run 239, 시험 이름 1,587(pass 1,435, skipped 38, unpicked 114, HOLE 0), 일 118.5 h(fpga-work 초). e80d7aa8(238 run, 1,582 시험)과의 차이는 run 하나 더함(`+ test_pel_step	COCOTB_TEST_MODULES=test_pel_step`)뿐이고, 빠진 것과 인자가 바뀐 것은 없습니다. 커밋 메시지의 precommit 셈(SIM_GAP runs=239 tests=1587 gaps=0)과 같습니다.
- test_pel_step 은 ci_shards 의 run 입니다: ci_shards.py 는 고치지 않았지만 test/ 의 모듈을 찾아 run 을 내고, f171a0d3 은 .github/ci_shards.json 을 다시 만들었습니다(지시서의 염려, 곧 ci_shards 가 test_pel_step 을 못 보는 경우는 생기지 않았음).
- r5 표와 다른 줄은 r6_vs_r5_runs.txt 에 모았습니다(아래 "r5 와 다른 것").
- 블라인드 73 은 판정 3 의 규칙이 남긴 것만 더합니다. 대조군 재실행은 이 등록에 넣지 않습니다.

## 기대값
- `expected_tests_r5.tsv`: run 마다 cocotb 가 찾는 시험 이름 전부와 그 기대. 출처(먼저 이름을 가진 것이 이김)는 r5 와 같고, 1 번 표만 바뀝니다.
  1. `expected_candidates_r5.tsv`: r5 의 새 시험 행(각 등록에서 옮김) 그대로, 다만 test_clkfollow 의 네 행은 r6 의 여섯 행(test_clkfollow_37, _211, _1000, _control, _change, _change_control)으로 바꾸고 test_pel_step 의 세 행(test_pel_step_sizes, _workarounds, _control)을 더함. r6 행의 기대 pass 는 시작 전 시험(pre_start_tests/, 체크리스트 5)에서 옮겼고, est_fw_s 는 그 Icarus 시간(test_clkfollow 1,302 s, test_pel_step 215 s)입니다.
  2. r4_rerun_A(test_tmp102 는 ADD1 의 9 시험, 그 밖은 expected_tests_A.tsv). 3. r3_full expected_tests.tsv. 4. edge_default(모듈 전체 run 에서 count_1000, edge_debug 는 skipped). 5. x64 expected.tsv(v4 행). 6. blind4_on_v4 expected.tsv(동결 73, pass).
- COCOTB_TESTCASE 로 고르는 run 의 고르지 않은 시험은 `unpicked`(= skipped 여야 함)입니다. `HOLE` 이 하나라도 있으면 판정 도구가 판정하지 않습니다(f171a0d3 은 0).
- 처음 판정하는 시험(FIRST-JUDGED) test_mbus.ack300::test_mbus_300_ack 의 행은 r5 그대로 둡니다(출처 칸 `FIRST-JUDGED`). r5 회귀가 이 시험을 이미 판정했으면 r6 에서는 처음이 아니지만, 표와 판정 도구를 바꾸지 않으려고 행을 그대로 둡니다.
- skipped 의 근거는 tools/sim_gap_allow.txt 의 skipped 줄입니다.

## 실행
- 분배기: `r5_dispatch.sh`(r5 와 같은 파일, README.md). slots.conf 의 한 줄이 run 하나의 자리이고, 실행기 껍데기째(`setsid taskset -c <그 줄의 코어> nice -n 19 bash r5_launch.sh`) 그 코어에서 돕니다. 분배기 자신과 로컬 자식은 fpga-work 코어 7,8,9 에 nice 19 로 묶입니다(DISP_CPUS). 원격 도우미는 그 PC 의 자리 코어에 nice 19 로 묶입니다. 바퀴(30 s)마다 slots.conf 를 다시 읽고, 바꿀 때마다 slots_changes.txt 에 시각과 까닭을 적습니다.
- ssh 경로(ADD1 을 처음부터): 분배기는 `SSH=<r6_full>/wm_ssh.sh` 로 띄웁니다(md5 8b44eaca, ADD1 의 것 그대로). window-mini 일 때만 명령을 base64 로 싸서 `ssh window-mini "wsl -d Ubuntu-22.04 -- bash /home/th/jane_sim/bin/b64run.sh <base64>"` 로 보내고, 그 밖의 PC 는 분배기의 기본 ssh 를 같은 선택으로 exec 합니다. prepare, check, dry, run, status, stop 모두 같은 SSH 로 부릅니다. `r5_dispatch.sh fetch` 는 `$SSH` 를 쓰지 않아 window-mini 에서는 "fetch FAILED" 가 나며, window-mini 의 결과는 run 마다 분배기가 가져온 fetched/window-mini/ 의 것을 씁니다(ADD1 과 같음).
- 받침(ADD2 를 처음부터): window-mini WSL 의 /home/th/jane_sim/bin/b64run.sh 는 ADD2 판(md5 dcc68c9057694ed794743f002b4ced5d, 이 폴더의 b64run.sh; 앞 판은 b64run.sh.add1)입니다. `&` 로 끝나는 시작 명령은 자식이 setsid 로 떨어져 나갈 때까지 길어도 5 초, 그리고 1 초 더 기다린 뒤 같은 종료 코드로 돌아옵니다. 그 밖의 명령은 `exec bash -c` 입니다. 설치와 md5 확인은 지휘의 일입니다(23:49 에 이미 dcc68c90 으로 설치되어 있음을 읽음).
- 살려 두기(ADD1): 회귀 동안 지휘의 r5_wm_kit_1224/wm_bring.sh hold 가 WMI 로 `wsl.exe … timeout 50000 sleep 50000` 세션 하나를 켜 둡니다.
- 차례: 긴 것부터. 초는 runtimes.tsv 의 est_fw_s(fpga-work 초)이며 만드는 방법은 r5 와 같습니다(r6 의 두 run 만 시작 전 시험의 Icarus 시간).
- 자리(지휘의 12-25 00:2x 결정; r5 의 대기열이 비는 02:00 ~ 02:20 부터 자리가 비는 대로):
  - window-mini: 코어 16-23 여덟 자리(r5 와 같은 수), `mem window-mini 8192`(ISPD 의 조건, 00:12 에 풀린 것은 전송 제한과 채움 조건뿐이고 코어 16-23 과 메모리 8 GiB 이하는 그대로). hosts.conf 배율 19(until 자리가 없어 배정에는 쓰이지 않음).
  - taehyun: 코어 10, 11, `mem taehyun 4096`, 배율 13. 코어 0-9 는 쓰지 않습니다.
  - fpga-work: 코어 0-6(until 없음). 줄은 열어 두고 PAUSE_fpga-work 로 막으며, 12-25 09:00(또는 ISPD 의 조용한 시간 끝 줄) 뒤 지휘가 `rm PAUSE_fpga-work` 만 합니다(분배기를 멈추지 않음; r5 ADD1 의 linux-mini 와 같은 방법).
  - linux-mini: 쓰지 않습니다(hosts.conf 에 줄만 있고 slots.conf 의 줄은 닫힘).
  - 순서(분배기는 다른 분배기의 run 을 세지 않으므로 한 코어에 r5 와 r6 가 겹치지 않게 함; # 으로 닫은 줄의 PC 는 prepare 와 check 의 대상이 아니므로(r5_dispatch.sh 133 행) 처음에는 줄을 모두 엶):
    1. 도장 판 slots.conf(세 PC 의 줄이 모두 열림) 그대로 두고 `touch PAUSE_window-mini PAUSE_taehyun PAUSE_fpga-work` → `prepare`, `check`, `dry`.
    2. window-mini 16-23 과 taehyun 10, 11 의 줄을 `#slot` 으로 닫고 PAUSE_window-mini, PAUSE_taehyun 을 지움 → `run`.
    3. 지휘의 handover.py(r5_director_count_1224/)가, r5 에 더 걸 run 이 없고 그 코어의 r5 run 이 끝난 자리부터 r5 의 줄을 닫고 r6 의 `#slot` 줄을 하나씩 엶. 바꿀 때마다 slots_changes.txt 에 적힘.
    4. 09:00 뒤 `rm PAUSE_fpga-work`.
  - slots.conf 는 도장 뒤에 이 규칙대로 열고 닫으므로, 도장 목록(SHA256SUMS_r6_full.txt)에는 처음 판(세 PC 의 줄이 열린 판)만 들어갑니다.
- test_thirdparty 는 fpga-work 에서만 돕니다(cocotbext). 그래서 fpga-work 가 열리기 전에는 걸리지 않습니다.
- window-mini 가 60 분 넘게 불통일 때의 손 절차는 r5 ADD1 의 같은 절(r5_full/add1_wm/PREREG_r5_full_ADD1.md, "window-mini 가 60 분 넘게 불통일 때")을 r6_full 경로로 그대로 따릅니다.
- 결과 없음과 다시 돌림, 독립 셈: r5 등록과 같습니다(아래는 r5 문구 그대로).
- 결과 없음과 다시 돌림(실행 전에 정함):
  - **로그나 results.xml 에 실패한 시험이 하나라도 있는 run 은 FAIL 이며, 어떤 경우(rc 137/143, stop, RELEASED, DIED)에도 다시 넣지 않습니다.** 분배기는 다시 넣기 전에 그 시도의 xml 의 failure/error 와 로그의 cocotb `... failed` 줄을 보고, 있으면 FAIL.txt 와 summary_all.tsv 에 FAILED 로 적습니다.
  - 분배기가 스스로 run 을 멈출 때(until 비우기, `stop requeue`, `stop keep`)는 TERM 을 보내지 않고 KILL 만 쓰며, 세션이 사라진 것을 확인한 뒤 그 시도의 로그와 xml 에서 실패를 봅니다. KILL 로 죽은 vvp 는 로그에 아무것도 쓰지 못하므로 그때 보이는 실패 줄은 멈추기 전에 난 진짜 실패이며, 그 run 은 FAIL 이고 다시 넣지 않습니다.
  - 분배기 밖에서 온 TERM 으로 죽어 `failed` 줄이 남은 run 은 FAIL 로 두고 다시 넣지 않습니다(추정으로 지우지 않음). 그런 일이 생기면 원인을 적고 덧붙임으로 다룹니다.
  - 실패 여부를 확인하지 못한 시도(원격이 FAILED 나 CLEAN 을 답하지 않음)는 다시 넣지 않고 다음 바퀴에 다시 봅니다. 다시 넣는 시도는 그 전에 로그와 xml 을 `fetched/<PC>/…/<run>.*.attempt.<시각>` 으로 가져와 두며, 판정 도구는 앞 시도의 파일에서도 실패를 찾아 하나라도 있으면 판정 1 을 막습니다.
  - 사망: 프로세스도 끝 표지도 없는 바퀴가 셋 → 실패가 없을 때만 다시 넣고 q/died.txt 에 적음.
  - 횟수: 결과 없이 끝난 시도(NORESULT 와 DIED)를 run 마다 함께 세어 NORESULT_MAX(1)까지만 다시 넣습니다. 넘으면 그 run 은 다시 넣지 않으며, 마지막 시도가 DIED 이면 판정 도구가 MISSING, NORESULT 이면 NO_RESULT 로 찍고 판정 1 을 막습니다. 분배기가 스스로 비운 것(RELEASED)은 세지 않되 q/released.txt 에 남기고, 판정 도구가 run 마다 released, died, noresult, stopped 횟수를 찍습니다.
  - 자리 때문에, 또는 지휘가 `r5_dispatch.sh stop <run> requeue <까닭>` 으로 멈춘 run → 결과 없음, 처음부터 다시(q/released.txt). `stop <run> keep <까닭>` 은 다시 넣지 않고 적음(q/stopped.txt); 그 run 은 판정 1 에서 MISSING 이므로 판정 1 은 PASS 가 될 수 없습니다.
  - 밖에서 죽음(make 상태 137, 143) 또는 상태가 124 가 아닌데 results.xml 이 없거나 빈 경우(실패한 시험이 없을 때) → 결과 없음, 한 번만 처음부터 다시. 그 시도는 q/noresult.txt 에만 적고 summary_all.tsv 에는 적지 않으며, 가져온 로그와 xml 은 `<run>.log.noresult.<시각>` 처럼 이름을 바꿔 둡니다. 판정 도구는 통과 여부를 summary_all.tsv 에 남은 시도로 정하되, 앞 시도의 가져온 파일(`.attempt.<시각>`, `.noresult.<시각>`)에 실패가 하나라도 있으면 판정 1 을 막습니다(47 행). 앞의 시도(released, died, noresult, stopped)는 목록과 run 마다의 횟수로 따로 적습니다. 두 번째도 결과 없음이면 summary_all.tsv 에 적히고, 판정 도구는 NO_RESULT 로 적으며 판정 1 은 맞지 않습니다(FAIL 과 같은 결과).
  - 시간 초과(make 상태 124, timeout 90,000 s): FAIL 이며(판정 도구도 BAD) 다시 돌리지 않습니다. 비어 있지 않지만 깨진 results.xml 은 판정 도구에서 NO_RESULT 이며, 분배기는 다시 돌리지 않습니다.
  - FAIL(결과에 실패한 시험이 있음)은 다시 돌려 덮지 않습니다. 두 곳에서 돈 run 이 생기면 결과를 모두 셉니다.
  - 매달림: 로그가 7,200 s 넘게 자라지 않으면 STALL 로 적기만 하고 멈추지 않습니다(test_mbus_300 처럼 시험 하나가 몇 시간 로그 없이 도는 경우가 있음). 멈출지는 지휘가 정하고, 멈추면 위의 stop 규칙을 따릅니다.
- 독립 셈: 지휘가 director_count.py 같은 스크립트로 results.xml 과 q/dispatch.log 를 따로 셉니다(분배기와 판정 도구를 쓰지 않음).

## r5 와 다른 것 (f171a0d3 대 r5_full 도장 판, r6_vs_r5_runs.txt)
- expected_runs_r5.tsv: test_clkfollow 시험 4 → 6, est 273 → 1,302 s; test_pel_step 한 줄 더함(시험 3, est 215 s).
- expected_tests_r5.tsv: test_clkfollow 의 네 행이 r6 의 여섯 행으로(출처가 r5_clkfollow 등록에서 시작 전 시험으로), test_pel_step 세 행 더함. 그 밖의 1,578 행은 같습니다.
- runtimes.tsv: 위 두 run 의 초만. blind_decision_r5.tsv, blind_jobs_r5.tsv: 첫 설명 줄의 커밋 이름만(결정은 같음: test_mbus RERUN 12 시험, 다섯 모듈 EXCLUDE). RULE2B_words_r5.tsv: 행은 같음(첫 줄 commit 만).
- 대조 dry run e80d7aa8(dryrun_e80d7aa8/): r5 커밋에 이 폴더의 도구를 돌리면 r5 표와 test_clkfollow 네 행(출처와 est)만 다릅니다. 도구가 r5 표를 그대로 다시 만든다는 대조입니다.
- 분배기, 판정 도구, 목록 도구, 블라인드 도구: 같은 파일(md5 위). 바뀐 설정: hosts.conf(경로 r6_full, window-mini 줄), slots.conf(자리), b64run.sh(ADD2 판). 새 파일: estimate_r6_end.py(r6 자리, PC 제한 반영), prepare_commit.sh, make_sums.sh, pre_start_tests/.

## 판정 (지휘)
1. expected_runs_r5.tsv 의 run 모두: make 종료 코드 0, results.xml 의 시험 이름 집합이 expected_tests_r5.tsv 와 같고, 기대가 pass 인 시험은 모두 통과, skipped 와 unpicked 인 시험은 skip, FAIL 0. ci_shards.py 의 판정(통과 0 이면 실패)으로도 ok. 결과 없음(NO_RESULT)이나 빠진 run(MISSING)이 하나라도 남으면 1 은 맞지 않습니다.
2'. (r3 ADD3 의 문구) (a) 판정 1 에서 실패나 결과 없음이 아닌 모든 run 의 모든 FWLOAD 줄에서(실패·결과 없음인 run 은 이미 판정 1 을 막으므로 보지 않음), name 이 트리의 펌웨어 파일이면 sha256 앞 16 자가 그 파일 글의 sha256 과 같고, 아니면 name 이 "test text" 나 "<파일>+test text"(파일 여럿을 + 로 이은 것 포함) 입니다. (b) FWLOAD 가 0 인 run 마다 프로그램이 칩에 어떻게 들어가는지를 import 를 따라 소스로 읽어 한 낱말로 적습니다(none, words, prebuilt, 그 밖은 그대로; RULE2B_words_r5.tsv). 낱말이 없는 run 이 있으면 2' 는 PENDING 이고, 펌웨어를 peasm.assemble 로 조립해 싣는데 FWLOAD 가 없는 run 이 하나라도 있으면 FAIL 입니다.
3. 블라인드 73: 결정표(blind_decision_r5.tsv)가 여섯 모듈 모두 EXCLUDE 이면 3 은 "제외" 이고 종합 판정에서 맞은 것으로 셉니다. RERUN 모듈이 있으면 그 모듈들의 동결 시험 수가 blind_jobs_r5.tsv 의 행 수와 같아야 하고, 시험마다 r3 와 같은 규칙(blind4_on_v4/judge_add1.py: TESTS=1 PASS=1 FAIL=0 SKIP=0, 씨앗 일치, make 0)을 summary_all.tsv 에 (PC, 시험) 행이 있는 모든 PC 의 로그에 적용합니다. 되돌린 시도의 로그는 이 통과 규칙에는 넣지 않지만, 그 파일에 실패가 있으면 판정 1 과 같이 그 시험은 통과로 세지 않습니다(47 행). 판정 1 과 2'(a) 의 xml 과 로그도 같은 범위에서 봅니다. 2'(a) 는 블라인드 로그의 FWLOAD 줄에는 적용하지 않습니다.
4. 결과 폴더 `evidence/regression_r6_8c316b21_20261225` 를 넣은 트리에서 tools/sim_gap_check.py 가 `until regression_` 줄 열다섯(`until regression_r6_8c316b21_20261225` 하나, `until regression_r5_8c316b21_20261225` 열넷)을 모두 지운 상태로 SIM_GAP PASS(빈칸 0, 허용은 skipped 줄만). r6 가 같은 run 을 모두 덮으므로 열다섯 줄을 함께 지우고(지휘 00:2x 결정), 저장소의 마지막 줄에는 r6 의 증거 폴더만 남깁니다. r5 의 결과는 저장소 밖에 두며, r6 가 실패할 때의 대비로만 씁니다.
- 넷 모두 맞으면 PASS 입니다. 문구는 "PASS under 1, 2', 3, 4" 이며, 3 이 제외이면 "PASS under 1, 2', 4; 3 excluded by the blind rule" 입니다. 처음 판정한 시험(test_mbus_300_ack)은 결과 문구에 따로 적습니다. FAIL 이 하나라도 있으면 합치지 않고 원인을 먼저 찾습니다.
- 판정 도구: `judge_r5_full.py f171a0d332d74f9721b7136d3202e4d66d1a1f03 tree/tools`(1, 2', 3; 1, 2', 3 이 모두 맞을 때만 종료 코드 0). 4 는 트리에서 sim_gap_check 로.

### 블라인드 73 의 규칙
- 사실: 블라인드 73 은 r3 에서 eb4ff994(1eecfff2 + 48 파일, v4 블라인드 모듈) 위에서 돌았고 판정 3 PASS 였습니다. r4 의 분류(r4_rerun_A classify_rerun_sub2.py)는 블라인드 과제 모듈의 입력이 바뀐 run 을 (가)로 골랐고, 042dc351 에서 (가)는 test_ds1302_edge(시험 파일)와 test_hdq_model(근거 로그에 FWLOAD 없음) 둘이었습니다. 둘 다 동결 73 의 모듈이 아닙니다.
- 규칙: 블라인드 시험의 과제 모듈(test_<과제> 여섯)마다, eb4ff994 와 COMMIT 사이에 입력이 하나라도 다르면 그 모듈의 동결 시험을 모두 등록한 명령(COCOTB_TEST_MODULES=test_<과제> COCOTB_TESTCASE=<시험> COCOTB_RANDOM_SEED=<공식 씨앗>)으로 다시 돌리고, 하나도 다르지 않으면 빼고 그 까닭(입력 표)을 적습니다.
- 입력: 커밋의 tools/sim_gap_check.read_files(시험 모듈, 따라가는 test/·tools/ import, 문자열에 적힌 firmware/*.pe, Makefile)를 두 트리에서 각각 구해 합친 것, test/Makefile, test/*.v·*.sv, pehost 를 부르면 host/pehost/*.py, src/ 와 macro/ 트리, 그리고 r3 블라인드 로그의 FWLOAD 해시. 시뮬레이터와 cocotb 판은 대조하지 않고 check 가 PC 마다 적습니다.
- 도구: blind_check.py COMMIT. 대조(--control): eb4ff994 대 자기 자신은 바뀐 모듈 0, eb4ff994 대 그 부모 1eecfff2(48 파일 없음)는 바뀌지 않은 모듈 0 이어야 합니다.
- f171a0d3 의 결정(blind_check_f171a0d3.out, 대조 PASS, e80d7aa8 과 같음): test_mbus 가 RERUN(test/test_mbus.py 가 바뀜, 동결 12 시험, 공식 실행 시간 합 5.1 h), test_x10_tw523, test_amiga_kbd, test_ds1302, test_hdq, test_cbm_iec 는 EXCLUDE(입력 29~33 개 모두 같음). 판정 3 은 test_mbus 의 12 시험으로 합니다.
- 알아 둘 것: 규칙은 해시로 정해 보수적입니다. test_mbus.py 의 변경은 새 시험 함수 하나를 더한 것이라 동결 12 시험의 코드는 같지만 규칙대로 다시 돕니다. 이때 test_mbus_300 은 test_mbus.p300(기본 씨앗)과 blind.test_mbus_300(공식 씨앗)으로 두 번 돕니다. 지휘가 다르게 정하려면 등록 전에 이 절을 고칩니다.

## 예측
- 1, 2', 4 는 PASS 이고, test_clkfollow 여섯과 test_pel_step 셋은 통과합니다.
- 블라인드 test_mbus 12 시험은 r3 와 같은 결과입니다.
- 가장 걸릴 만한 곳: 고친 clkfollow 펌웨어와 새 test_pel_step 이 회귀 환경(여러 run 이 같이 도는 PC, window-mini)에서 처음 도는 것, test_mbus_300_ack, test_thirdparty 의 실행 장소(fpga-work 가 열린 09:00 뒤).

## 비용 어림 (estimate_r6_end.py, f171a0d3 의 표)
- 일: run 239 의 118.5 h + 블라인드 mbus 12 시험 5.1 h = 123.6 h(fpga-work 초), job 251.
- 자리: window-mini 16-23 과 taehyun 10, 11 은 02:20 부터(모든 자리가 한꺼번에 빈다고 가정; 실제로는 handover.py 가 하나씩 엶), fpga-work 0-6(배율 1.0)은 09:00 부터.
- window-mini 배율은 r5 의 실측 1.10(지휘, 13 run; 채움을 멈추기 전에도 이 값)을 씁니다.

| 시작 | window-mini 배율 | taehyun 배율 | 끝(어림) |
|---|---|---|---|
| 12-25 02:20 | 1.10 | 1.3 | 12-25 13:06 |
| 12-25 02:20 | 1.10 | 0.8 | 12-25 12:29 |
| 12-25 02:20 | 1.10 | 1.6 | 12-25 13:18 |
| 12-25 02:20 | 1.9(hosts.conf 값) | 1.3 | 12-25 15:41 |

- 첫 줄의 출력은 estimate_f171a0d3_0220_wm110.out 입니다. 지휘의 어림(약 12-25 11 ~ 13 시)과 맞습니다.
- taehyun 의 r5 실측은 0.63(7 run, 23:42), fpga-work 는 0.76(30 run)입니다. 판정에는 넣지 않습니다.
- 불확실: 자리가 한꺼번에 비지 않음(r5 의 마지막 run 들), fpga-work 0-6 이 09:00 보다 늦게 열림.

## 등록 때 채울 것 (체크리스트)
- [x] 1. COMMIT = f171a0d332d74f9721b7136d3202e4d66d1a1f03. `bash prepare_commit.sh f171a0d332d74f9721b7136d3202e4d66d1a1f03` 를 돌림(make_runlist --base e80d7aa8, blind_check --control, RULE2B 첫 줄, r6_vs_r5_runs.txt, estimate, 이 글의 자리표시자 치환): run 239, 시험 1,587, HOLE 0, BLIND_CHECK_CONTROL PASS, test_pel_step 3 시험과 test_clkfollow 6 시험이 들어 있음. 커밋을 바꾸면 같은 명령 한 번.
- [x] 2. (지휘 2026-12-25 00:29:52: src = 8c316b21ae05f4262fd10074bb8f46d7e16cbb9e, until 줄은 r6 1, r5 14) src 트리가 8c316b21 인지(`git rev-parse f171a0d332d74f9721b7136d3202e4d66d1a1f03:src`), tools/sim_gap_allow.txt 의 `until regression_r6_8c316b21_20261225` 1 줄(test_pel_step)과 `until regression_r5_8c316b21_20261225` 14 줄을 적음(r6_vs_r5_runs.txt 끝에 셈이 있음). f171a0d3 의 트리에서 sim_gap_check 는 PASS(gaps 0, sim_gap_check_f171a0d3.out).
- [x] 3. RULE2B_words_r5.tsv: 새 run test_pel_step 은 시작 전 시험 로그에 `FWLOAD name=test text` 줄이 셋 있어(pre_start_tests/step_ic1/sim.log) 낱말 행이 필요 없음. 그 밖의 행은 r5 와 같음(새 run 이 test_pel_step 하나뿐).
- [x] 4. (지휘 2026-12-25 00:29:52: 세 PC 모두 check OK, Icarus 11.0, cocotb 2.0.1, dry 의 identity OK. prepare 의 종료 코드 1 은 q/ 가 아직 없어 마지막 줄의 log 가 건너뛰어진 것) 각 PC 의 트리: window-mini 의 전송 제한이 00:12 에 풀렸으므로 window-mini 도 `SSH=$PWD/wm_ssh.sh bash r5_dispatch.sh prepare` 가 바로 트리를 보냅니다(미리 보내기 없음; 23:49 에 두 PC 모두 trees/r6_full 없음). 이어 check(모든 PC OK, Icarus 11.0, cocotb 2.0.1), dry("identity: OK for f171a0d332d74f9721b7136d3202e4d66d1a1f03"); 출력을 prepare_f171a0d3.out, check_f171a0d3.out, dry_f171a0d3.out 으로 둠(make_sums.sh 가 있으면 넣음). 이 단계는 위 '순서' 1 의 PAUSE 셋을 둔 채로 합니다.
- [x] 5. **시작 전 시험(지휘 요구): 바뀐 네 파일의 시험을 두 시뮬레이터로.** 출처는 r6 커밋 준비(f171a0d3 커밋 메시지의 "Tests" 절)이며 로그를 pre_start_tests/ 에 옮겼습니다(sha256 은 pre_start_tests/SHA256_copied.txt; 원본은 지휘 세션 scratchpad 의 r6/out/):
  - test_pel_step(test/test_pel_step.py, test/pel_step_expect.py): Icarus 11 `pre_start_tests/step_ic1/`(TESTS=3 PASS=3 FAIL=0, 215.35 s), Verilator 5.053 `pre_start_tests/step_vl2/`(TESTS=3 PASS=3, 95.93 s).
  - test_clkfollow(test/test_clkfollow.py, test/clkfollow_expect.py, firmware/clkfollow_tx.pe): Icarus 11 `pre_start_tests/clk_ic1/`(TESTS=6 PASS=6, 1,301.65 s, 부하 중), Verilator `pre_start_tests/clk_vl1/`(TESTS=6 PASS=6, 345.52 s).
  - 네 results.xml 에 failure·error 0.
- [x] 6. slots.conf: 처음 판(taehyun 10, 11, window-mini 16-23, fpga-work 0-6 이 열림, linux-mini 닫힘, mem taehyun 4096, window-mini 8192)이 도장 목록에 들어감; 그 뒤는 '순서' 2 ~ 4. DISP_CPUS 는 기본 7,8,9.
- [x] 7. (지휘 2026-12-25 00:29:52) 이 글의 `_DRAFT` 를 떼고 `bash make_sums.sh`(SHA256SUMS_r6_full.txt), 도장(지휘).
- [ ] 8. 시작: '순서' 2 를 한 뒤 `export COMMIT=f171a0d332d74f9721b7136d3202e4d66d1a1f03 SSH=$PWD/wm_ssh.sh; bash r5_dispatch.sh run` 을 run_in_background 로, 이어 handover.py(지휘).

## 정한 것 (지휘, 12-25 00:2x; 앞 초안의 열린 질문)
1. fpga-work 0-6: 줄을 열고 PAUSE_fpga-work 로 막는 방법(앞 초안의 (가)).
2. r5 의 run 이 남은 코어: 위 '자리' 의 순서(PAUSE 셋으로 prepare·check·dry, 두 PC 의 줄을 닫고 run, handover.py 가 하나씩 엶).
3. 판정 4: `until regression_` 줄 열다섯을 함께 지우고 저장소에는 r6 의 증거 폴더만 남김. r5 결과는 저장소 밖의 대비.
4. window-mini 의 전송 제한과 채움 조건은 00:12 에 풀림(ISPD 가 시간 짝을 미룸). 코어 16-23 과 메모리 8 GiB 이하는 그대로.
