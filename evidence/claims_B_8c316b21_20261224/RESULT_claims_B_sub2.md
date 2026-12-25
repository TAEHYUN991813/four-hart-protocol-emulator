<!-- v4 claims B 정식 실행의 결과 (sub2, 2026-12-24 06:13:33 KST) -->
# claims B on 7d7cda8e: PASS

- 등록: PREREG_claims_B_v4.md(06:02:15.96), SHA256SUMS_claims_B_v4.txt.ots(06:02:18.16), GO_B 06:02:18.29. 도장은 실행 시작 전에 끝났습니다.
- 실행: 7d7cda8e 의 단일 커밋 사본, linux-mini, taskset -c 9,11,13,14,15, nice 10, 06:02:43 ~ 06:12:24(out/env.txt 의 start 와 CLAIMS_V2_DONE, linux-mini 시계). 지문 SAME 24(A 행은 ADD3 결과를 씀).
- 판정(judge_claims_B_sub2.py, judge.txt): 23 행 모두 기대대로. src_tree, freeze, sources, doc_controls 넷은 등록문의 값(claims.md 는 아직 v2 값), 나머지 19 행은 claims.md 의 끝 줄과 rc(ots_prereg, struct_rev 는 rc 1).
- 두 번째 예비는 0c0dac64(차이는 evidence/MANIFEST.sha256, git_record.json.xz, receipts/private_history_20261210.json 뿐).
- 파일: runs.tsv, logs/, env.txt, qrun.out.
- 정정(2026-12-24, 지휘 확인): 처음에는 실행 시각을 06:03:13 ~ 06:13:14 로 적었는데, 이는 fpga-work 의 진행 기록(progress_B.txt 의 띄운 시각과 done 을 확인한 시각)이었습니다. 도구가 찍은 값으로 바꿨습니다.
