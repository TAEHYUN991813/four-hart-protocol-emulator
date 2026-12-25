# 추첨을 round 뒤 12 시간에 실행한 기록 (2026-12-14 00:4x KST, 지휘)

지연 사유: 지휘 세션이 2026-12-12 10:01 KST 부터 2026-12-14 00:05 KST 까지 멈춰 있었습니다(context-notes.md 마지막 점검 12-12 10:01, 다음 기록 12-14 00:08).
실행: 2026-12-13T15:08:22Z ~ 15:08:28Z (drawday.log), round 6723326 공개 2026-12-13T03:00:00Z.

1. commitment 가 round 전에 고정된 근거: commitment_v4.json 의 SHA-256 8141a502e5368631...dc27ef 가 heldout/freeze_record_v1.json 안에 있고,
   freeze_record_v1 의 OTS 증명은 Bitcoin block 979513 (2026-12-10T05:40:36Z) 에 닿습니다(drawday freeze anchor PASS). round 보다 2 일 21 시간 앞입니다.
   commitment_v4.json.ots 자체(2026-12-10T04:22Z 제출)의 Bitcoin 확정은 이 기록에서 따로 보지 않았습니다(ots 클라이언트가 이 PC 에 없음).
2. 도구와 목록의 해시: tools/heldout.py sha256 3d233b7b...2787, heldout/candidates.tsv sha256 2ea0b1de...d782 가
   commitment_v4.json 의 tool_sha256, list_sha256 과 같습니다(pub_final 43444713 에서 python hashlib 로 계산).
3. 다른 추첨 실행이 없었다는 근거: 작업공간 전체와 세션 임시 폴더에서 2026-12-13 12:00 ~ 2026-12-14 00:07 KST 에 만들어진 record*.json,
   drawday*.log, round_*.json 은 0 건입니다. 대조군으로 끝 시각을 00:10 으로 늘리면 이번 실행의 record.json 한 건이 잡힙니다.
   다른 PC 세 대에는 drawday 가 없고, 그 기간 원격 Jane 작업 수는 0 이었습니다(remote_status).
   이 근거는 이 PC 의 파일 시각이며 제3자가 검증할 수 있는 값은 아닙니다. 결과는 round 값으로만 정해지므로, 누구나 같은 round 로 다시 돌려 같은 picks 를 얻을 수 있습니다.
