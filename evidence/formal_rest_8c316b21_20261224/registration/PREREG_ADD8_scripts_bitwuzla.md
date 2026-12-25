<!-- 남은 z3 스크립트 다섯을 풀이기만 bitwuzla 로 바꿔 다시 돌리는 등록 (지휘, 2026-12-24 07:30:19 KST, 시작 전에 씀) -->
# ADD8: su, su_rxn, su_ctlrej, su_adv0, su_hm 전체를 bitwuzla 로 기본 인자로

- 첫 결과는 그대로 남깁니다: su 는 도는 중이고 SU_KIND 와 SU_BMC 가 이미 제한 3600 s 에 걸림, su_rxn FAIL(제한), su_ctlrej, su_adv0, su_hm 은 아직 결과 없음. z3 실행은 멈추지 않습니다.
- 방법: ADD5 와 같습니다(감싸기 add5/smtbmc_bw.sh 가 "z3" 만 "bitwuzla" 로 바꿈. 깊이, 제한, 심은 결함, judge.py 그대로). ADD5 의 su_pins 는 07:22:29 에 PASS 였습니다.
- 예측: su_ctlrej, su_adv0, su_hm 은 PASS. su 와 su_rxn 은 귀납(KIND)이 나누지 않은 의무라서 제한에 걸려 스크립트는 FAIL 이고, 나머지 단계(BMC, COVER, 심은 결함)는 통과. 그 귀납은 ADD6, ADD7 이 따로 다룹니다.
- 읽는 법: 스크립트의 PASS 는 judge.py 로만. 반례(FAILED)가 나오면 멈추고 흔적을 봅니다. 귀납만 제한에 걸리면 "스크립트 FAIL, 귀납은 나눠서 풀었다" 고 그대로 적습니다.
- ADD3 의 여섯은 07 시 반 무렵 결과 없이 멈춥니다(같은 의무를 ADD6 이 나눠 풂, 자리를 비우려고). 멈춘 시각은 NOTE 에 적습니다.
