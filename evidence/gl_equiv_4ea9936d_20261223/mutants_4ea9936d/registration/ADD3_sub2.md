<!-- v4 netlist 변이 등록의 덧붙임 ADD3: 미결정 둘의 재실행 자리와 보충 재생 (sub2, 2026-12-23 22:44:40 KST, 두 재실행의 결과 전) -->
# ADD3: swap_shmwe 와 and_or_shm1we 의 재실행

- 상태(count_mutants_sub2.sh, 22:5x): KILLED-CEX 12, KILLED-UNDECIDED 2(window-mini 의 swap_shmwe 13,458 s, and_or_shm1we 14,593 s, 둘 다 lemma proved, main undecided, BMC no trace), 도는 것 1(swap_shmaddr0, linux-mini).
- 판정 조건은 바꾸지 않습니다(지휘 21:49, and_or_shm1we 결과 전에 정함). swap_shmwe 를 뺀 14 개가 모두 잡혀야 G5_VERDICT 를 냅니다. 스크립트의 "all as expected" 는 CEX 와 UNDECIDED 를 함께 기대로 받는 문구이고, 검출이라는 뜻이 아닙니다.
- ADD1 규칙(window-mini 의 미결정은 최종 보고 전에 다른 곳에서 같은 설정으로 다시 돌리고 두 결과를 모두 적음)에 따라:
  - swap_shmwe: linux-mini 에서 21:50:33 시작(remote_mut_v4_shmwe_rerun_sub2.sh, lm6 의 run1 과 같은 명령, 출력 mutants_rerun_shmwe/).
  - and_or_shm1we: fpga-work 에서(지휘 지시, ADD1 이 허용한 곳). G8 셋이 끝난 뒤 코어 0-9 의 빈 코어 하나, nice 10, 단독, JOBS=1, MUT_TIMEOUT=14400, BMC 설정 그대로(run_fw_rerun_and_or_sub2.sh).
- fpga-work 의 도구가 linux-mini 와 같음(시작 전 확인): yowasp-yosys 0.55.0.0.post944 와 의존 패키지 넷(click 8.5.1, platformdirs 4.12.4, wasmtime 47.0.1, yowasp-runtime 1.96)을 linux-mini venv 에서 그대로 옮겼고 파일 md5 목록의 md5 가 같습니다(9c6422d8). yosys -V 가 같습니다(Yosys 0.55, git sha1 60f126cd0). yosys-abc 는 linux-mini 의 OSS CAD Suite 20261106 실행 파일(md5 314f2567)과 그 로더, 라이브러리 여섯을 옮겨 같은 방식으로 부르고, 판이 같습니다(ABC 1.01, compiled Nov 6 2026 07:19:44). 트리는 linux-mini 사본 그대로(git 9cae4381, src 8c316b21, VERIFY_SRC PASS), md5: netlist 4ea9936d, run_equiv_gl_mutants_4ea9936d.sh 086ff5d4, run_equiv_gl.sh c2a3755a, typ liberty 34e64858.
- 결과는 칸을 나눠 적습니다: 스크립트의 판정(window-mini), 재실행의 판정, 재생으로 찾은 반례(아래, 보충). 합쳐서 하나의 수로 적지 않습니다.
- 보충(등록된 판정이 아님, 따로 등록): 지연 없는 게이트 시뮬레이션에서 바뀐 사본과 원본이 갈라지는 시험의 입력 핀을 클럭 edge 마다 뽑아, 등가 증명에 쓴 같은 miter AIG 에 리셋부터 재생합니다. miter 출력이 1 이 되면 리셋에서 시작하는 실제 반례로 적고, 입력 제약을 어기지 않는지와 identity miter 에서 0 인지를 함께 봅니다.
