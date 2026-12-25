<!-- v4 netlist 4ea9936d 등가 증명의 변이 대조 15 개 사전 등록(sub2, 2026-12-23). 셀 표를 결과 전에 고정. OTS 뒤 고치지 않음 -->
# PREREG: v4 netlist 4ea9936d 의 변이 대조 (sub2, 2026-12-23)

v2 의 변이 대조(GATE/v2_20261220/gl_mutants_a00336ae/PREREG_gl_mutants_a00336ae_sub2.md 와 ADD1, ADD2)와 같은 규칙입니다. 대상과 셀만 바뀝니다.

- 대상: v4 netlist md5 4ea9936d (src 8c316b21). 본 증명의 등록은 ../PREREG_equiv_gl_v4_sub2.md 입니다.
- 스크립트: run_equiv_gl_mutants.sh (sha256 a01ec54546cf4046...) 입니다. v2 판(a00336ae 표가 든 사본)에 4ea9936d 표와 그 ALL 줄만 더했습니다.
- 셀 고르기: v2 와 같은 pick_v2.py (sha256 be6e18cd4995457a..., nlcone.py 의 cone, 깊이 8)를 v4 netlist 에 그대로 돌렸습니다(pick_v4.out). 깊이 8 안에 그 종류가 없는 곳은 swap_p1addr0 하나입니다. v2 의 선례(같은 연산을 가장 가까운 셀에 둠)대로 A1/B1 이 있는 가장 가까운 셀 o21ai \_39965\_ (깊이 2, 출력 \u_prog1.addr[0])에 두었습니다. v2 에서 대체했던 swap_gpo 와 and_or_shm1we 는 v4 에서 제 종류가 깊이 8 안에 있어 대체하지 않았습니다(o21ai \_22619\_, and3 \_43019\_ -> or3). tie_uo2 는 buf_4 wire13212(깊이 2), tie_rsts_d 는 dfrbpq_2 입니다.

| 변이 | 셀 | 종류 | 연산 |
|---|---|---|---|
| tie_uo2 | wire13212 | buf_4 | A -> 1'b1 |
| tie_pinoe0_d | _45422_ | dfrbpq_1 | D -> 1'b1 |
| nand_nor_st4 | _40776_ | nand2_1 | -> nor2_1 |
| swap_st4 | _41131_ | a22oi_1 | A1 <-> B1 |
| nor_nand_uo6 | _39462_ | nor2_1 | -> nand2_1 |
| swap_txsr0 | _25062_ | o21ai_1 | A1 <-> B1 |
| swap_gpo | _22619_ | o21ai_1 | A1 <-> B1 |
| swap_paddr0 | _24273_ | o21ai_1 | A1 <-> B1 |
| swap_p1addr0 | _39965_ | o21ai_1 | A1 <-> B1 (대체) |
| xor_xnor_capaddr0 | _26141_ | xor2_1 | -> xnor2_1 |
| swap_capwe | _38503_ | o21ai_1 | A1 <-> B1 |
| swap_shmaddr0 | _23186_ | a21oi_1 | A1 <-> B1 |
| swap_shmwe | _22620_ | nand2b_1 | A_N <-> B |
| and_or_shm1we | _43019_ | and3_1 | -> or3_1 |
| tie_rsts_d | _44955_ | dfrbpq_2 | D -> 1'b1 |

- 드라이런(증명 없음, dry.out): 15 개의 사본에서 각각 인스턴스 하나만 바뀌었습니다(diff 2 또는 4 줄). identity 사본은 원본과 같습니다(diff 0 줄). 이름이 없거나 종류가 다른 셀이 있으면 스크립트가 멈추므로, 걸리지 않은 변이는 없습니다.
- 대조군: IDENTITY=1. identity 가 PROVED 가 아니면 실행 전체를 무효로 합니다.
- 실행: linux-mini 이고, v2 SDF 가 끝난 뒤 2~3 코어에서 돌립니다. JOBS 는 본 증명에서 잰 최대 RSS 로 정하며, 가용 메모리 8 GB 이상을 유지합니다. MUT_TIMEOUT=14400 s 는 처음부터입니다(v2 는 3,600 s 로 시작해 ADD1 에서 14,400 s 로 바꿨습니다). BMC_FRAMES=300, BMC_TIME 은 스크립트 기본값을 씁니다. 전용 yowasp 캐시를 씁니다.
- 판정: 스크립트의 판정 그대로입니다(KILLED-CEX, KILLED-UNDECIDED, SURVIVED, ERROR). KILLED-UNDECIDED 는 잡음으로 세지 않습니다. swap_shmwe 는 결론이 없으면 v2 와 같이 UNDECIDED 로 적습니다. SURVIVED 가 나오면 그대로 보고하고 셀을 바꾸지 않습니다. ERROR 는 같은 설정으로 한 번만 다시 돌립니다.
- 기대(예측이지 판정 조건은 아님): identity PROVED, 14 개 KILLED-CEX, swap_shmwe 는 KILLED-UNDECIDED 일 수 있음, SURVIVED 0.
