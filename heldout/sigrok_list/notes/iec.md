<!-- sigrok 행 iec(Commodore 직렬 버스, 칩 = 장치)의 출처·판정·속도·실패 기록 (묶음 E) -->
# iec (계획 4 절 32 행, 지금 있는 펌웨어에 sigrok 판정을 더함)

- 칩의 역할: 버스의 장치 하나(주소 8). listener 로 받고(DATA 로 ready for data, EOI 응답, data accepted), talker 로 보냅니다(CLK 와 DATA 로 비트). ATN 은 구동하지 않습니다. 컨트롤러(Commodore 64)는 저장소 시험의 모델입니다.
- 펌웨어: `fw/iec.pe` = `firmware/cbm_iec.pe` 그대로(cmp 같음), 심은 오류: `fw/iec_bug.pe` = `firmware/cbm_iec_bug_tv.pe` 그대로(data valid TV 를 65 us 에서 50 us 로; 저장소 기록상 `test_cbm_iec_talk` 가 잡는 오류, `heldout/planted_bugs_r4.md:48`).
- 시험: `heldout/sigrok_list/test/test_iec.py`. 저장소 `test/test_cbm_iec.py` 의 `ChipRig`, `case_session`, `SESSION` 을 바꾸지 않고 불러 씁니다. 세션은 KERNAL 순서대로 채널 2 열기, "HI" 보내기, "OK\r" 읽기, 닫기이고, 버스 위 14 바이트가 SESSION 표와 같아야 합니다. 모델이 시간표의 모든 시간과 보고를 판정하고, sigrok 은 바깥 판독기로만 씁니다.
- 출처: 이 펌웨어의 저장소 문서 페이지는 `docs/` 에 따로 없습니다(`docs/` 에 cbm_iec 이름의 페이지 없음, 확인 `find docs -iname '*iec*'`). 펌웨어 설명은 `firmware/cbm_iec.pe` 머리 주석, 기록은 `heldout/r4/cbm_iec/`(사전 등록·결과·실패·모델 검토)와 `heldout/result_r4_cbm_iec.md`, `docs/flexibility.md:45`, `:58` 입니다. 펌웨어와 모델을 쓴 원문: Commodore 64 Programmer's Reference Guide (1982) 인쇄 362 ~ 366 쪽(그림 6-4, SERIAL BUS TIMING 표와 주 4·5), 둘째 원문 KERNAL_C64_03 `serial4.0`·`open`·`save`(`docs/sources.tsv:27-31`). sigrok 디코더 소스는 기대 글자의 꼴(항목 = 16 진 두 글자, GPIB 이름, EOI)과 정렬 순서를 맞추는 데만 봤습니다.
- 속도: 규격(시간표의 typ 값 근처: 펌웨어 TS 70 us, TV 65 us 등; 모델 C64 는 `c64(ATN_WAIT=1000)`).
- 디코더가 보지 않는 것: 시간을 전혀 재지 않습니다(TS, TV, TNE, TYE, TF 등은 edge 순서만 따짐). 바이트 뒤 listener 의 data accepted(DATA low)를 보지 않아 frame error 를 모릅니다. EOI 는 "ready for data 뒤 CLK 가 high 인 채 DATA 가 low 로 감" 만 보고 200 us 를 세지 않습니다. 주소가 이 장치인지, 보고(호스트 FIFO)는 보지 않습니다. SRQ 는 쓰지 않았습니다.
- 단어 수(peasm): 205 (`FWLOAD ... words=205`, sim.log). 심은 오류 사본도 205.

## 확인 결과

| 확인 | 결과 |
|---|---|
| `run_row.sh iec` (01:47 시작) | PASS (rc 0, TESTS=1 PASS=1, 시뮬레이션 23.36 ms, 벽시계 839 s, `@no_late_at_end` 통과 = 끝의 late flag 0) |
| `judge_row.py iec` | AGREES (decoded 42 of 42 expected, match True, flipped record differs True, via vcd) |
| 뒤집은 기록 | DATA(p2), t 11,550,160 ns 부터 136,640 ns 동안 = $4F 의 비트 0 한 칸. 디코드는 23, 24 번째 글자만 `4E`, `N` 으로 바뀝니다(나머지 40 개 같음) |
| `FW=iec_bug.pe run_row.sh iec` (02:03 시작) | FAIL (rc 2, TESTS=1 PASS=0 FAIL=1, 벽시계 627 s): `AssertionError: 24 errors: ['11671.64 us: TV = 50.04 us, G p. 365 allows 60 to inf us byte 7 on the bus, bit 0', ...]` |

- 칩이 모델에게서 잰 시간(sim.log `IEC session: us` 줄): TS 71.6 us, TV 65.4 us, TNE 40.2 us, TYE 251.0 us, TEI 100.2 us, TDA 101.5 us, TBB 111.7 us, TRY 30.3 us, TF 0.51 us.
- 조건별: (1) 있음, 칩이 talker 로 보낸 $4F $4B $0D(EOI) 의 비트를 칩이 CLK·DATA 로 냈고 디코더가 그대로 읽음, listener 쪽 EOI 응답(DATA low)도 칩이 냄. (2) 있음(42 of 42). (3) 있음(위 뒤집기). (4) 있음(TV 오류 사본이 모델의 시간 판정에서 FAIL). (5) 있음. 속도: 규격.
- 심은 오류에 대해: 이 오류(TV 50 us)는 시간만 틀리고 비트는 맞으므로 sigrok iec 는 잡지 못할 것으로 봅니다(디코더가 시간을 재지 않음, 돌려 보지는 않음). 잡은 것은 시험의 모델입니다. 오류 실행은 시험이 실패해 expect.json 을 쓰지 않았으므로 judge_row 로 읽지 않았습니다.
- 처음 실패와 까닭: 없음. 첫 실행이 PASS, 첫 판정이 AGREES 였습니다. 기대 글자에서 디코더가 빈 칸으로 내는 eoi 는 `" "` 이고, judge_row.py 가 같은 시작 표본의 세 주석을 글자 순으로 정렬하므로 바이트마다 세 글자를 정렬해 적었습니다(첫 실행 전에 judge_row.py 소스를 보고 정함).
- 참고: sim.log 의 `FWLOAD name=firmware/cbm_iec.pe` 는 peasm 이 글자가 같은 저장소 파일 이름을 찾아 적은 것입니다(`tools/peasm.py:350-357`). 실제로 불러온 것은 `ROW_FW` = `fw/iec.pe` 이고, 오류 실행은 `name=firmware/cbm_iec_bug_tv.pe sha256=7c73ca24095e100a` 로 다른 글자를 불렀습니다.
- 앞선 바깥 판정과의 차이: 저장소 기록(`heldout/result_r4_cbm_iec.md`)의 바깥 판정기는 DSView 의 iec 디코더(3b027abe, matched 를 비트 마스크로 바꾸는 하위 클래스)였습니다. 이번 판정은 계획 2 절의 libsigrokdecode 0.5.3 순정 iec 디코더이고, 하위 클래스 없이 돌았습니다.
