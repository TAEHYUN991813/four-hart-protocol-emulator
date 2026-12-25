<!-- sdf_official_v4_sub2 진행 기록: 결정과 근거를 덧붙임 (sub2, 2026-12-25) -->
# 진행 기록
- 03:04:55 GDS_logs.zip 받기 끝, sha256 722d1e1d… 일치. final/ 만 ../official_ci_v4_gdslogs_20261225/x/ 에 풂(24 파일). 공식 nl MD5 4ea9936d 일치.
- 03:07 공식·이 PC SDF 비교(sdf_compare_ours_vs_official.txt): 지연 항목 3~4 % 만 바뀜, 최대 46 ps(slow).
- 03:08:42 OTS 도장: PREREG_sdf_official_v4.md.ots, SHA256SUMS_sdf_official_v4.txt.ots.
- 03:09 queue_off.sh 시작(로컬 PID 711551, setsid). 지휘 지시로 코어 13 하나만(slots.conf). 03:09:05 fast_G1 시작, 원격 setsid PID 2971608, vvp 2971763.
- 메모리: vvp VmHWM 582,496 kB(약 0.58 GB), 03:10~03:16 변화 없음(mem_probe_fast_G1.txt). peak_kb.conf = 1,500,000(여유 포함).
- 남은 일: 지휘 알림(04:00 무렵) 뒤 slots.conf 에 12, 14~23 을 더하면 대기열이 5 분 간격으로 나머지 14 run 을 띄움. 08:00 이후 새 시작 없음.

## 결과 문서에 쓸 표현 (지휘 지시, 12-25 03:3x)
- "공식 배치 = 37d62929(공개 사본)의 실행 51475500121 이 만든 배치" 라고 적는다.
- 최종 커밋의 action 이 같은 LibreLane 판이면 배치가 같다는 것은 v2 때의 관찰(바이트까지 같음)에 근거한 예상으로 적는다. 최종 실행이 끝난 뒤 md5 로 확인한다.
- 15 시 이후까지 걸리는 run 은 linux-mini 14, 15 에 두지 않는다(claims B3 자리).
- 12-25 03:5x 지휘: linux-mini 12 는 PS 제어기 시뮬 자리. 자리 개방 알림이 오면 SDF 에는 14-23 만 더한다(12 제외).
- 12-25 04:0x 지휘: SDF 증거 커밋에서 evidence/official_ci_v4_51475500121/README.md 끝의 'GDS_logs (617 MB) ... were not downloaded' 를 고칠 것 — 그 뒤에 내려받았고(GATE/v3v4_20261222/official_ci_v4_gdslogs_20261225/dl/GDS_logs.zip, sha256 722d1e1d…) 거기서 꺼낸 SDF 로 이 시험을 했음.
- 12-25 04:1x: 18 추가, 14-19 는 대조군 STATUS 를 60 초마다 보고 빈 코어를 더하는 반복문(이 세션 background). 20-23 은 sub3 sigrok 이라 넣지 않음. 03:32~04:06 옛 v2 대기열이 코어 8~23 을 함께 써서 fast_G1 의 걸린 시간은 느려진 값.
- 12-25 04:3x: 지휘 — 9, 10, 11 추가(claims A 끝남). 8 은 따로 알림. 14 는 15 시 전에 끝나는 run 만(지금 대기열 run 은 모두 07:30 어림이라 해당).
