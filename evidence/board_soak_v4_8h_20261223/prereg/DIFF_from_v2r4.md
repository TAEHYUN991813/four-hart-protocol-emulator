<!-- v2 soak r4 의 실행기 묶음과 v4 soak 묶음의 차이를 줄마다 이유와 함께 적은 표 (하위 에이전트, 2026-12-23) -->
# v2 r4 와 다른 줄과 이유

원문 diff 는 `DIFF_from_v2r4.txt` 에 있습니다. `mon_eval.py`, `soak_v2r4_lib.sh`, `c2_image.json`, `build_c2_image.py` 는 바이트까지 같습니다.

## soak_v4.sh (원본 soak_v2r4.sh)

| 바꾼 줄 | 내용 | 이유 | 판정에 주는 영향 |
|---|---|---|---|
| 2, 3 행 | 역할 주석, 사용법 | 새 파일 이름 | 없음 |
| `S=`, `V2S=` | 작업 폴더를 soak_v4 로, v2 문서 폴더를 따로 둠 | 새 폴더에만 씀 | 없음 |
| `BITR=`, `BITA=`, `BITMD5=` | 재생과 C2 PADS 모두 v4 재생 비트 8ead8296 | v4 의 시연 비트(b9921653 에 해당)가 없음. 재생 비트에 같은 PADS 모형과 MMIO 가 들어 있음 | C2 의 합격 기준은 같음. 비트 종류가 둘에서 하나로 줄어듦 |
| `ROWS5=` | 055, 000 에 v4 세 행을 더함 | v4 의 새 기능(pelper, dummy 읽기)을 순환에 넣음 | 엄해짐 |
| `source` 행 | soak_v4_lib.sh | 판정기 이름 | 없음 |
| pre: `SHA_OK`, `BIT_OK` | 등록 파일 해시와 비트 md5 32 자리를 시작 때 확인 | 허용 목록에는 비트가 여러 개라 md5 를 따로 고정함 | 엄해짐 |
| pre: 허용 목록, `BIT_ACCEPTED` | 8ead8296 만 확인 | 비트가 하나임 | 없음 |
| pre: C2, 재생 사전 검사 | v4 사본과 행 표 v4_rows_r2.tsv 를 부름 | 위와 같음 | 없음 |
| pre: tests_r3 의 판정기 이름, `V4_ROWS_SELFTEST` 6 경우 | 새 행의 판정 자체 시험 | 행을 더했으므로 시험도 더함 | 없음 |
| `SOAK_V4_PRECHECK_*` | 출력 문구 | 이름 | 없음 |
| `.ots` 확인 | 도장이 없으면 시작하지 않음 | V4A_R2_GO 와 같은 방식 | 엄해짐 |
| 소유 표시 확인 | `/tmp/jane_zcu104.owner` 가 있으면 시작하지 않음 | r4 는 알리기만 하고 덮어썼음. 오늘은 블라인드 보드 재생이 앞에 있음 | 엄해짐 |
| `O=`, `cp`, 소유 표시 문구 | 증거 폴더 soak_v4_<시각>, 복사할 파일 이름 | 새 이름 | 없음 |
| `fin()` 의 한 줄 | PASS 로 끝나려 할 때 STOP 파일이 있으면 STOP(종료 코드 6)으로 바꿈 | r4 의 코드에는 마지막 단계가 끝난 직후의 과전류가 PASS 로 끝나는 틈이 있었음(시험 `late_old_fin` 에서 재현). r4 의 실제 실행에는 STOP 파일이 없어 그 결과에는 영향이 없음 | 엄해짐 |
| `real_replay`, C2 단계 | v4 사본을 부름 | 위와 같음 | 없음 |

8 시간, 주기 구성(C2 PADS 뒤 재생), 전류 8,000 mA, 온도 85.0 C, 경보, LINK 3 번, 30 초 간격, PL 상태 다시 읽기 6 번, INFRA_RETRY 한도 5, 종료 코드는 바꾸지 않았습니다.

## 나머지 파일

| 파일 | 바꾼 것 | 이유 |
|---|---|---|
| judge_replay_v4.py | `ROWS` 에 v4_pel_host, v4_pel_rate, v4_dummy 를 더함, 설명 글 | 새 행도 모두 PASS 여야 함. 규칙은 같음 |
| soak_v4_lib.sh | 부르는 판정기 이름 두 곳, 주석 | 판정기 이름 |
| run_c2_pads_soak_v4.sh | 비트와 탐침 이름의 기본값, `D=` 폴더 | v4 재생 비트와 soak_v4 의 c2_pads.py 를 씀 |
| c2_pads.py | `rev != 0x0E` 를 `rev != 0x10` 으로 | v4 의 RTL_REV |
| run_replay_v4_soak.sh | run_replay_v4_r3_y03.sh 의 ILA 무장 전 재시도 조건에서 `Labtoolstcl 44-199` 를 뺌(기다림 조건, 재시도 조건, 기록 문구의 세 줄) | v2 r4 의 재생 실행기에는 이 재시도가 없었음. 그대로 두면 케이블 끊김이 INFRA_RETRY 로 세어지지 않아 r4 보다 느슨해짐 |

run_replay_v4_r3_y03.sh 는 정리 단계의 칩 정지 명령을 고친 판입니다(RESULT_soak_v2_ADD1 의 1 번).
