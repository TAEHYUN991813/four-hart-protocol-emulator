<!-- 남은 증명 20 개의 덧붙임 ADD2: 시간 제한에 걸린 증명의 재실행 (지휘, 2026-12-24 06:16:31 KST, 재실행 전) -->
# ADD2

- 첫 결과(그대로 남김, linux-mini, z3 4.15.4, 부하 30 안팎): capture 는 05:52:13 에 rc 1 로 FAIL. 본 증명과 도달 셋은 PASS, 심은 결함 19 개 가운데 14 번(deep_on ? 511 -> 510)이 SURVIVED. su 의 SU_KIND, su_rxn 의 SUX_KIND, su_fast 의 SUF_BMC_F2F3 은 ERROR 이고 세 스크립트는 아직 돌고 있음(한 단계가 PASS 가 아니므로 rc 1 로 끝날 것).
- 원인: 세 ERROR 는 smtbmc 가 제한 3600 s 에 끊긴 것(로그에 Status 줄이 없고, su 는 04:56:13 ~ 05:56:53, su_rxn 은 04:56:53 ~ 05:56:57, su_fast 는 04:56:22 ~ 05:57:01). 반례는 없음. capture 14 번은 스크립트의 주석대로 500 clock 이 넘는 trace 가 필요한 결함이고 제한은 dprove -T 600 임. 제한 때문이라는 것은 추정이며 이 재실행으로 가림.
- 앞선 통과: capture 는 2026-11-19, 11-20 에 19 of 19. su 는 2026-11-26(f68dbbba)에 SU_ALL PASS. 그 뒤 pe_pblock(옛 pe_su)의 수신 FIFO 가 2 -> 16 칸이 됨(dc5ccd2f, 534fafba).
- 재실행: 같은 사본(tree.sha256 341 개 같음), 이 PC(fpga-work 코어 0-9, nice 10), Yosys 0.55, z3 5.3.3(formal/README 의 표에 있는 판). 바뀐 것은 PC, z3 판, 제한뿐임.
  - su 20 28800, su_rxn 16 28800, su_fast 16 28800(앞 인자는 기본 깊이 그대로, 뒤가 단계마다의 제한 s)
  - capture: run_formal_capture_long.sh. 원본과 다른 곳은 심은 결함의 dprove 제한 한 줄(900 600 -> 7200 7000)뿐. formal/README 대로 /usr/bin/yosys 와 /usr/bin/yosys-abc 를 씀.
- 판정: judge.py 와 같음. 다만 judge.py 는 capture 의 끝 표지를 CAPTURE_ALL PASS 로 찾는데 스크립트는 CAPTURE_MUTANTS PASS 로 끝남(등록할 때의 잘못). capture 는 첫 결과와 재실행 모두 CAPTURE_MUTANTS PASS 를 표지로 봄. 첫 결과는 어느 쪽으로도 FAIL.
- 본 묶음의 다른 스크립트가 반례 없이 시간 제한만으로 FAIL 하면 같은 규칙(제한 28800 s)으로 다시 돌리고, 그 목록을 NOTE 에 적음. SURVIVED 는 제한에 걸린 것이 로그로 보일 때만 이 규칙을 씀.
- 재실행에서 심은 결함이 다시 SURVIVED 이거나 제한에 걸리면 그대로 적고, "증명됨" 이라고 쓰지 않음. 속성의 반례가 나오면 합치기를 멈추고 봄.
- 결과는 두 번 모두 문서에 적음.
