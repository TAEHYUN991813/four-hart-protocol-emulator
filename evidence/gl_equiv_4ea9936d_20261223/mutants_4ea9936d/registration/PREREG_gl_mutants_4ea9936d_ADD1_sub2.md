<!-- v4 netlist 변이 15 개를 linux-mini 와 window-mini 로 나누는 추가 등록 (sub2, 2026-12-23 15:0x, 변이를 하나도 돌리기 전). OTS 뒤 고치지 않음 -->
# PREREG ADD1: 변이를 두 PC 로 나눔

- 쓴 시점: 15 개 변이 중 어느 것도 시작하지 않았습니다. linux-mini 의 대기 실행기(15 개를 한꺼번에 돌릴 판)는 시작 전에 PID 로 멈췄습니다(mut_summary.txt).
- 본 증명: linux-mini 6,319 s, 최대 RSS 855,168 kB (v2 는 이 PC 에서 2,246 s).

## 나눔 (겹치지 않음)

- linux-mini (코어 8-23 중 빈 것, JOBS 는 등록 규칙, 최대 3, nice 10): IDENTITY 와 tie_uo2, tie_pinoe0_d, nand_nor_st4, swap_st4, xor_xnor_capaddr0, swap_capwe, swap_shmaddr0 (7 개). v2 에서 BMC 없이 증명 단계에서 반례가 나온 짧은 쪽입니다.
- window-mini (WSL Ubuntu-22.04, 코어 16-23, 합해서 8 개까지, nice 19, 메모리 8 GB 아래): nor_nand_uo6, swap_txsr0, swap_gpo, swap_paddr0, swap_p1addr0, swap_shmwe, and_or_shm1we, tie_rsts_d (8 개). v2 에서 3,600 s 를 다 쓰고 BMC 로 반례가 나온 쪽, 미결정이던 swap_shmwe, 그리고 tie_rsts_d 입니다.
- window-mini 는 지휘가 회귀가 끝났다고 알린 뒤 시작합니다. 먼저 변이 하나를 혼자 돌려 최대 RSS 를 재고, JOBS = min(8, floor(7,500 MB / 그 RSS))로 나머지를 돌립니다(첫 변이를 포함해 동시 8 개 이하). 20~22 시 이후 ISPD 의 시간 비교 시험 동안에는 끝난 자리를 바로 다음 변이로 채워 동시 수를 유지합니다(스크립트의 JOBS 큐가 그렇게 함).
- ISPD 가 멈춤을 부탁하면 SIGSTOP 으로 멈추고 SIGCONT 로 이어 갑니다. 멈춘 동안의 시간도 timeout 에 들어가므로, 멈춤 때문에 MUT_TIMEOUT 에 걸린 변이는 판정하지 않고 같은 설정으로 한 번 다시 돌립니다.

## 시간 제한

- 두 PC 모두 MUT_TIMEOUT=14400 s 그대로입니다(등록 그대로, PC 속도에 맞춰 늘리지 않음). window-mini 가 느려 같은 제한에서 결과가 KILLED-UNDECIDED 나 TIMEOUT 으로 바뀌면 그대로 적고 잡은 것으로 세지 않습니다. 그런 변이는 최종 보고 전에 linux-mini 나 fpga-work 에서 같은 설정으로 한 번 더 돌려 두 결과를 모두 적습니다.
- 그 밖의 것(표, 스크립트 sha256 a01ec545..., IDENTITY=1, BMC 설정, 판정 규칙, swap_shmwe 의 UNDECIDED 취급)은 등록 그대로입니다.

## 같은 환경임의 확인 (window-mini, 시작 전)

- yowasp-yosys 0.55.0.0.post944 와 의존 wheel(yowasp-runtime 1.96, wasmtime 47.0.1, click 8.5.1, platformdirs 4.12.4)이 linux-mini venv 와 같은 판입니다. Yosys 0.55 (git sha1 60f126cd0).
- yosys-abc 는 linux-mini 의 OSS CAD Suite 20261106 과 같은 실행 파일과 그 라이브러리 일곱(ABC 1.01, compiled Nov 6 2026).
- md5: netlist 4ea9936d, run_equiv_gl_mutants_4ea9936d.sh 086ff5d4, run_equiv_gl.sh c2a3755a, typ liberty 34e64858. 네 개 모두 linux-mini 와 같습니다. 트리는 VERIFY_SRC PASS.
