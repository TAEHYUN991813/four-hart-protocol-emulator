<!-- 결정 2: MUT6 빠진 41 case 의 weak 결과와 감염 쌍 실변이 비용 추정(실행하지 않음) -->
# 결정 2 비용 추정 (2026-11-21 23:4x)

- 관문: 빠진 41 case 를 mut6m41(src c74b3267, list_tests 수정 416ca85) sandbox 에서 단독으로 돌렸고, 41/41 pass 입니다(3,742 s).
- baseline: MUT6 baseline 766 항목(748 pass)에 41 을 더해 807 항목(789 pass)으로 만들었습니다(work/baseline.json). MUT6 원래 파일은 건드리지 않았습니다.
- weak: 대상 127개 × 41 case 를 돌렸고, 41 case 모두 원 설계에서 pass 입니다. 감시가 붙은 변이는 126개이고, t3_pe_usb_fs_001 은 늘 감염(always)으로 셌습니다.
- 감염된 변이는 100개입니다(판정 불가 99개 전부, 공백 1개). 감염 쌍은 4,009개입니다.
- 41 case 어디에서도 감염되지 않은 변이는 27개(공백 26, 미도달 1)입니다. 이 27개는 41 case 를 더해도 분류가 그대로입니다.
- 실변이 비용(감염 쌍의 기준 시간 합, 끝까지 생존한다고 본 상한)은 102.8 CPU-h 이고, 기준 100 CPU-h 를 넘어 실행하지 않았습니다.
  - case 기준 시간 300 s 이하만: 3,712쌍, 68.7 CPU-h
  - 120 s 이하만: 3,118쌍, 31.4 CPU-h
  - 60 s 이하만: 2,424쌍, 15.8 CPU-h
  - 비싼 case: can_gen_limit 12.8 h, can_gen_rates 12.0 h, mdio_sta_speed 9.4 h, swdg_host_max_swclk 7.3 h
- 실제 시간은 첫 실패에서 멈추므로 상한보다 짧습니다. 동시 6 이면 102.8 CPU-h 는 벽시계 약 17 h 입니다.
- 파일: targets.json(대상 127), infected_pairs.json(변이별 감염 case), infected_cost.py
