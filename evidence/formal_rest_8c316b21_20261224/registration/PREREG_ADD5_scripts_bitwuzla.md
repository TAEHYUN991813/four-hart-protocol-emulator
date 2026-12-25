<!-- BMC 만 쓰는 스크립트 su_pins, su_fast 의 전체를 bitwuzla 로 다시 돌리는 등록 (지휘, 2026-12-24 07:16:24 KST, 시작 전에 씀) -->
# ADD5: su_pins, su_fast 전체를 풀이기만 bitwuzla 로 바꿔 기본 인자로

- 첫 결과(그대로 남김): su_pins FAIL(27/60 단계에서 3600 s 제한), su_fast 는 SUF_BMC_F2F3 이 제한에 걸림. ADD2(z3, 28800 s)는 계속 돕니다.
- 까닭: ADD4 에서 z3 가 3600 s 에 12 단계까지 간 su_rxn 의 BMC 를 bitwuzla, boolector 가 1 분 남짓에 13 단계까지 갔습니다(07:15 에 봄). bitwuzla 를 고른 것은 그때 가장 앞섰기 때문이고, 이 등록에서는 bitwuzla 하나만 씁니다.
- 방법: rest_v4/tree 의 스크립트와 속성을 고치지 않습니다. 환경 변수 SMTBMC 를 감싸기 smtbmc_bw.sh 로 두어 "-s z3" 만 "-s bitwuzla" 로 바꿉니다. 깊이, 제한(3600 s), 심은 결함, 판정(judge.py)은 그대로입니다. Yosys 0.55.
- 읽는 법: 스크립트의 마지막 줄 <이름>_ALL PASS 와 judge.py 로만 PASS. FAILED 가 나오면(반례) 멈추고 흔적을 봅니다. 제한에 걸리면 그대로 적습니다. 심은 결함이 하나라도 SURVIVED 이면 FAIL 입니다.
- 예측: 둘 다 PASS.
