<!-- v4 claims B3 의 덧붙임 ADD1: 마지막 문서 커밋에서 여섯 행 (r5_prep, 2026-12-25 18:19:40 KST) -->
# PREREG ADD1: claims B 여섯 행을 마지막 문서 커밋 65d92aefadd425058c54979433b81c3c482aeb38 에서

- 앞선 등록: PREREG_claims_B3_v4.md(be162494, 도장 2026-12-25 15:48:25). 그 결과는 CLAIMS_B FAIL 이었습니다. 31 행 가운데 30 행은 기대대로였고, doc_controls 만 `DOC_CONTROLS FAIL (26 of 28 planted errors caught; 2 need the development history, not run)` 이었습니다. 까닭은 심는 오류 하나의 앵커(docs/submission_details.md 의 RTL tests 행)가 be162494 에서 정확히 한 번 나오지 않은 것이고, ab117667 이 그 문장을 고쳤습니다. 이 결과는 바꾸지 않고 그대로 공개합니다(evidence/claims_B_be162494_20261225, F 커밋 db9b5034).
- 대상: 65d92aefadd425058c54979433b81c3c482aeb38 의 docs/claims.md 에서 아래 여섯 행입니다. b_rows_inputs.py 로 be162494 와 65d92aefadd425058c54979433b81c3c482aeb38 을 견주어, 입력이 바뀐 B 행이 이 여섯 행이라는 것을 등록 전에 확인합니다(b_rows_inputs_be162494_65d92aef.txt). 여섯이 아니면 이 등록을 쓰지 않고 다시 씁니다.
  - evidence, ledger, readme_numbers, doclinks, doc_controls, phmap
- 나머지 17 행(B)과 A 여덟 행은 다시 돌리지 않습니다. B 17 행은 입력이 be162494 와 같으므로 B3 의 결과가 그대로 맞습니다. A 행의 입력은 claims_fp.py 로 fp_A_ADD8.txt 와 65d92aefadd425058c54979433b81c3c482aeb38 을 견주어 SAME 이어야 합니다(fp_compare_ADD8_65d92aef.txt).
- 실행: 65d92aefadd425058c54979433b81c3c482aeb38 의 단일 커밋 사본(git archive, git init, git add -A -f, 한 커밋), linux-mini, taskset -c 14,15, nice 10, 행마다 차례로(run_claims_B3_ADD1.sh, qrun_B_v4.sh 는 B3 와 같은 파일). 기록은 runs.tsv 와 logs/.
- 기대: 각 행의 rc 0 과 65d92aefadd425058c54979433b81c3c482aeb38 의 claims.md 의 "Last line printed"(… 는 아무 글자)입니다. 등록문이 따로 정하는 예외는 없습니다. doc_controls 는 65d92aefadd425058c54979433b81c3c482aeb38 의 claims.md 대로 28 of 28 이 기대입니다.
- 판정: judge_claims_B3_ADD1.py <65d92aefadd425058c54979433b81c3c482aeb38 의 claims.md> <runs.tsv>. 여섯 행이 모두 기대와 같고, 여섯 행 말고 다른 행이 없으면 PASS 입니다. 판정 도구는 judge_claims_B3.py 의 사본이고, 다른 점은 세는 행이 정확히 이 여섯이라는 것뿐입니다(B3 의 여섯 행 기록에 대어 doc_controls 를 FAIL 로 잡는 것을 등록 전에 확인함).
- 예상: PASS(여섯 행 모두 기대대로)입니다. 시간은 B3 의 같은 여섯 행으로 보아 5 분 남짓입니다.
- 결과를 claims.md 에 넣는 커밋에는 B3 의 첫 실패와 이 덧붙임 실행을 둘 다 적습니다. 덧붙임이 FAIL 이면 그것도 그대로 적고, 다시 돌리려면 새 등록을 씁니다.
