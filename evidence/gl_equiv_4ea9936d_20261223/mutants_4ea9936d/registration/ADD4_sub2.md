<!-- v4 netlist 변이 등록의 덧붙임 ADD4: 미결정 셋의 더 깊은 BMC 와 재생 (sub2, 2026-12-23 23:31:52 KST, 두 방법의 결과가 하나도 없을 때) -->
# ADD4: 더 깊은 BMC (재생은 따로 덧붙임)

- 근거: 지휘의 결정 DECISION_undecided_director.md(파일 2026-12-23 23:28:32, 도장 23:28:34, sha256 0a333033...). 스크립트의 판정(KILLED-CEX 12, KILLED-UNDECIDED 3: swap_shmwe, and_or_shm1we, swap_shmaddr0)은 바꾸지 않고 공개합니다. swap_shmaddr0 는 같은 증명을 다시 돌리지 않습니다.
- 대상: swap_shmaddr0, and_or_shm1we, swap_shmwe. 곳: window-mini(WSL, 코어 16-23, nice 19). 처음 실행의 *.aig 는 KEEP=0 으로 지워졌으므로 miter 를 다시 만듭니다.
- 명령: tree/formal_deep/ 은 formal/ 의 사본이고, 그 안의 run_equiv_gl.sh 만 바꿨습니다(md5 c2a3755a -> bf482731). 바뀐 것은 둘입니다. lemma PDR 한 줄(321)을 뺐고, 323 행에서 write_aiger reduced.aig 뒤의 dprove 를 빼고 exit 3 으로 끝냅니다. 변이 스크립트 run_equiv_gl_mutants_4ea9936d.sh(086ff5d4)는 사본 그대로이고, env JOBS=1 MUT_TIMEOUT=14400 BMC_TIME=10800 BMC_FRAMES=300 KEEP=1 로 부릅니다. 그러면 스크립트의 BMC 단계가 같은 reduced.aig 에 bmc3 -F 300 -T 10800 -v 를 돌립니다(스크립트 298-299 행, 원래는 -T 900). 실행기 deep_bmc/deep_bmc_wm_sub2.sh.
- 확인: 새로 만든 netlist 사본의 md5 를 처음 실행의 mutation.txt 와 비교해 적습니다(swap_shmaddr0 67b37b70, and_or_shm1we ef3ed318, swap_shmwe d4c7dab6). 다르면 그 결과는 세지 않습니다.
- 자원: window-mini 의 Jane 합 8 은 vvp 수와 도는 깊은 BMC 수(deep_running 표지)의 합으로 셉니다. 셋을 RSS 합 4.5 GB 미만일 때 하나씩 시작합니다. 그동안 r3 의 window-mini 새 run 을 멈추고(PAUSE_window-mini), 블라인드 73 은 run_blind2.sh(run_blind.sh 의 사본에 같은 합 8 미만 관문만 더함)로 돌립니다. run_blind.sh 는 아무 시험도 시작하기 전에 멈췄습니다.
- 셈: bmc_deep.log 에 반례(asserted)가 나오면 그 변이는 "더 깊은 BMC 로 검출" 칸에 적습니다. 결과 표는 스크립트, 재실행(and_or_shm1we fpga-work, swap_shmwe linux-mini), 더 깊은 BMC, 재생을 서로 다른 칸에 둡니다.
- 재생(게이트 시뮬레이션 자극을 miter 에 넣기)은 입력 열과 명령을 정한 뒤 따로 덧붙임으로 적고 도장을 찍은 다음 시작합니다. 대조 셋(identity miter 는 0 유지, swap_gpo 는 1, 입력 제약 위반 0)을 먼저 통과시킵니다.
