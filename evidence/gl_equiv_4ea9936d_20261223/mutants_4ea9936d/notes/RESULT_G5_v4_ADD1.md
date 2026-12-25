<!-- v4 G5 판정 문서의 덧붙임: 판정 뒤에 끝난 등가 변이 재실행의 결과를 끝나는 대로 적음 (지휘, 2026-12-24 02:13:16) -->
# v4 G5 판정 덧붙임 1

RESULT_G5_v4.md(도장 찍음) 2 절은 "도는 재실행 둘이 등가를 증명하면 변이 항목의 PASS 를 거둔다" 고 적었습니다. 그 결과를 여기에 적습니다.

- swap_shmwe (linux-mini, 12-23 21:50:33 ~ 12-24 02:05:36): KILLED-UNDECIDED. 보조 정리는 증명됐고, 본 증명은 14,400 s 에 결론이 없고, BMC 는 900 s 에 65 frame 까지 반례가 없습니다. 등가를 증명하지 않았으므로 PASS 를 거둘 근거가 아닙니다. 근거: linux-mini 의 eqgl_v4_sub2/mlog_rerun/swap_shmwe.log, 지휘가 02:13 에 읽음. 이 변이는 처음부터 14 개의 수에 들어 있지 않습니다.
- and_or_shm1we (fpga-work, 12-23 22:53:00 시작): 02:13 현재 끝나지 않았습니다.
- and_or_shm1we (fpga-work, 12-23 22:53:00 ~ 12-24 03:08:04): KILLED-UNDECIDED. 보조 정리는 증명됐고(proved), 본 증명은 14,400 s 에 결론이 없고, BMC 는 반례가 없습니다. 등가를 증명하지 않았으므로 PASS 를 거둘 근거가 아닙니다. 근거: equiv_gl_v4/mutants/fw_pack_sub2/mlog/and_or_shm1we.log, 지휘가 03:08 에 읽음.

## 끝

재실행 둘이 모두 끝났고 등가 증명은 없습니다. RESULT_G5_v4.md 의 판정 16/16 과 "변이 14/14(스크립트 12, 재생 2), swap_shmwe 는 따로" 는 그대로입니다.
