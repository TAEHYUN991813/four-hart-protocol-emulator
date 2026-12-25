<!-- ADV 0 설정의 su, su_hm, su_pins 를 나눠서 먼저 돌리는 등록 (지휘, 2026-12-24 07:37:04 KST, 시작 전에 씀) -->
# ADD10: run_formal_su_adv0.sh 의 세 부분을 기다리지 않고 따로

- 까닭: su_adv0 스크립트는 su, su_hm, su_pins 를 차례로 돌리고, su 의 귀납이 제한 14400 s 를 다 쓸 것으로 보입니다(ADV 1 의 같은 의무가 3600 s 에 풀리지 않음). z3 첫 실행과 ADD8 의 su_adv0 는 그대로 돕니다.
- 방법: (1) su_pins, su_hm 을 스크립트가 주는 것과 같은 SU_YS 와 제한으로 bitwuzla 로. (2) su 의 ADV 0 모델(ADD8 의 .su.oTke/main.smt2, z3 첫 실행의 .su.nWkW/main.smt2 와 폴더 이름 말고 같음)의 귀납을 ADD6 처럼 성질 52 로 나눔(제한 60 s, 23 과 25 는 여기서 풀리지 않아도 됨), 이어서 23 과 25 를 ADD9 와 같은 768 경우씩(제한 900 s).
- 읽는 법: ADD6, ADD9 와 같음. (1) 은 각 스크립트의 _ALL PASS 로만 PASS. 23, 25 가 아닌 성질이 60 s 제한에 걸리면 "모름" 으로 적고 제한을 늘린 재실행을 따로 등록합니다. sat 이나 FAILED 가 나오면 멈추고 흔적을 봅니다. su 의 ADV 0 에서의 BMC 와 심은 결함은 ADD8 의 su_adv0 가 귀납 뒤에 돌립니다.
- 미리 본 것: ADV 0 모델로 푼 질의는 cover 둘(unsat)뿐입니다.
- 예측: su_pins, su_hm PASS, 성질 50 과 경우 1,536 모두 unsat.
