<!-- v4 netlist 변이의 배치를 바꾼 등록 덧붙임 ADD2 (sub2, 2026-12-23 17:4x, 결과를 보기 전). 판정 규칙과 시간 제한은 PREREG_gl_mutants_4ea9936d_sub2.md 와 ADD1 그대로 -->
# ADD2: window-mini 와 linux-mini 로 나눠 돌리기

- 아직 아무 변이도 결과가 없습니다(window-mini 의 첫 tie_rsts_d 둘은 설정 오류와 WSL 재시작으로 결과 없음, NOTE_place_sub2.md).
- linux-mini (lm6, 18:00 뒤): identity 와 tie_uo2, tie_pinoe0_d, nand_nor_st4, swap_st4, xor_xnor_capaddr0, swap_capwe, swap_shmaddr0.
- window-mini (wm3, 지금): identity 와 tie_rsts_d, nor_nand_uo6, swap_txsr0, swap_gpo, swap_paddr0, swap_p1addr0, swap_shmwe 를 함께 시작하고, and_or_shm1we 는 자리가 나면 넣습니다. 코어 16-23, nice 19, vvp 와 이 실행의 합 8 이하, 이 실행의 RSS 합이 6,000 MB 아래일 때만 하나를 더 넣습니다.
- **window-mini 의 변이 결과는 window-mini 의 identity 판정(lemma, main, bmc 열과 verdict)이 linux-mini 의 identity 판정과 같을 때만 셉니다.** 다르면 window-mini 의 결과는 모두 공개만 하고, 그 여덟은 linux-mini 에서 다시 돌려 그것을 셉니다.
- window-mini 가 꺼지거나 실행기가 사라지면(20 분 동안 생존 표시 없음) 끝나지 않은 변이는 linux-mini 의 lm6 이 이어서 돌립니다. ERROR 나 TIMEOUT 으로 끝난 window-mini 의 변이도 linux-mini 에서 다시 돌립니다.
- 두 곳의 도구: linux-mini 는 venv 의 yowasp-yosys 와 jane_formal/bin/yosys-abc, window-mini 는 같은 판의 wheel 로 만든 yowasp-yosys 와 wm_pack_sub2/abc. 같은 판인지는 identity 의 판정으로 봅니다.
