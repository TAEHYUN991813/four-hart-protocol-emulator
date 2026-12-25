<!-- RESULT.md 를 만드는 틀: fill_result.py 가 __자리표시__ 를 final_tables 수치로 채움 -->
# MUT6 결과: 최종 src c74b3267 변이 시험 3차 (2026-11-19 ~ 11-21, sub3)

## 1. 점수

대상은 최종 src c74b3267(통합 tree d2b7a18)이고, 변이는 줄 층별 표본 1,136개입니다. 그중 대조군 10개(`c2_`)를 뺀 1,126개가 점수의 분모입니다.

| 항목 | 수 |
|---|---:|
| 변이(대조군 제외) | 1,126 |
| 실행 불가(invalid) | 2 |
| 잡힘 | __KILLED__ (시간 초과로 잡힘 45 포함) |
| 등가 | 11 (formal 증명 8, 판독 3) |
| 생존: 공백(gap, 감염 case 를 모두 실행했고 모두 통과) | __GAP__ |
| 생존: 미도달(unreached, 748 case 모두 미감염) | __UNR__ |
| 생존: 판정 불가(확인하지 못한 case 가 남음) | __UND__ |
| **원점수** = 잡힘 / (1,126 − invalid 2) = 잡힘 / 1,124 | **__RAW__** |
| **보정 점수** = 잡힘 / (1,126 − invalid 2 − 등가 11) = 잡힘 / 1,113 | **__ADJ__** |

- 판정 불가 __UND__개는 모두 생존으로 셌습니다. 그래서 두 점수는 하한입니다. 이 변이들이 남은 case 에서 잡히면 점수가 오르고, 내려갈 수는 없습니다.
- 1·2차 캠페인(seed 1/2, int2 RTL)은 생존 변이마다 모든 case 를 확인했지만, 이번 3차는 판정 불가가 남아 있습니다. 표본도 바뀐 줄 위주(1층 749)로 뽑았기 때문에 1·2차 점수와 바로 비교할 수 없습니다.

## 2. 층별, 모듈별 표

층은 줄 기준으로 나눴습니다.

- 1층: 834e279 → c74b3267 에서 면적 감소와 선언 순서 수정이 바꾼 줄
- 2층: MUT5 기준 422ec10 이후 바뀌었지만 1층이 아닌 줄(int4~int6 기능)
- 3층: 422ec10 이후 바뀌지 않은 줄

__TABLES__

- pe_shm 의 점수가 낮은 이유는 생존 98개 가운데 미도달 31개와 판정 불가 55개 때문입니다. 미도달 31개는 쓰기 대기열에 두 단어 이상 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우, 그리고 하트 적재가 대기열에서 전달(x_fwd)되는 경우를 만드는 case 가 없어서 생겼습니다. 이것은 시험 공백이며 sub2 의 시험 보강 후보입니다.

## 3. 단계별 경과

| 단계 | 결과 |
|---|---|
| quick(1층 749, 2·3층 377) | 잡힘 684, parked 440, invalid 1, 판정 불가 1 |
| first(강한 시험 묶음 8개) | 잡힘 +179(합 863), 생존 261 |
| verify-timeouts | 시간 초과로 잡힌 45개를 20 × 기준 + 600 s 로 다시 돌림: 실패 41, 멈춤 4, 통과 0 |
| formal(mutequiv) | equivalent 11, not_proven 258, error 2. 그중 BIST_BM 상수 3개(t2_pe_progmem_000/001, t2_pe_progmem1k_002)는 거짓 등가였고 test_mbist_chip 으로 3개 모두 잡혔습니다. 남은 등가는 8개입니다. |
| weak(생존 258, 748 case) | 변이마다 감염 감시기를 붙여 원본을 한 번씩 돌렸습니다. 확인 끝 71, 열린 case 남음 184, 감시기 없음 3 |
| rest 실측(열린 case 1 h 이하 20개) | 잡힘 5, 생존 15 |
| module shadow(지원 모듈의 비 reset 생존 22개, 503 case) | 출력이 갈라진 case 가 많아 shadow 로 닫힌 변이는 적었습니다. |
| 10 s 이하 case 실측(145개) | 잡힘 6, 새로 확인 끝 15 |
| 남은 비용 2 h 이하 실측(3개) | __REST2__ |
| weak-check(잡힌 변이 92쌍) | 잡힌 변이와 그 변이를 잡은 case 92쌍이 모두 weak run 에서 감염으로 기록됐습니다. 미감염인데 잡힌 쌍은 0 이므로, "미감염 case 는 그 변이로 실패할 수 없다"는 판정이 표본에서 어긋나지 않았습니다. |

## 4. 생존 변이의 분류 근거

분류는 `classes.json` 에 변이마다 근거와 함께 적었습니다. 생성 도구는 `make_classes.py` 입니다.

- 등가 3(판독): pe_ffmem 변이 3개입니다. pe_ffmem 은 칩 어디에서도 인스턴스되지 않고 info.yaml 과 Makefile 목록에만 있어서, 변이가 칩 동작을 바꿀 수 없습니다.
- 미도달 32: 748 case 가 모두 미감염입니다.
  - pe_shm 31: 쓰기 대기열에 두 단어 이상 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없고(152-154, 255-259, 329-331행), 하트 적재가 대기열에서 전달(x_fwd)되는 경우가 없습니다(299행).
  - project 1(t2_project_001, project.v 507행 `.run(go[3:2])` IDX): core1 run 벡터에서 go[3:2] 와 go[2:1] 이 다른 순간이 없습니다.
- 공백 __GAP__: 감염 case 를 모두 변이를 넣고 실행했고 모두 통과했습니다. 대표 근거는 다음과 같습니다.
  - pe_eth_rx: 프리앰블 교번 계수(alt)의 시작값과 포화값이 바뀌지만, 시험 프리앰블이 SFD 문턱(ALT_MIN 16)보다 충분히 깁니다. 161행 `len<6 → <=` 는 주소 필터가 7번째 바이트까지 보게 하지만 그 바이트로 판정이 바뀌는 프레임이 없습니다.
  - pe_rmii: 프리앰블 계수(lq/pre)와 dibit 계수의 시작값, 포화값입니다.
  - pe_spw: 292행 Null 송신 시작 때의 tcnt 시작값입니다.
  - pe_usb_fs: 332행 홀수 길이 패킷의 채움 바이트, 266/281행 SE0 계수 sr, 291행 tf[4] 입니다.
  - pe_shm 12: 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기가 바뀝니다. 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어 출력에 닿지 않는 것으로 봅니다.
  - pe_mbist(131/162행), pe_mbist_col(59행): 원소, 연산 순서, 배경 패턴이 바뀌지만, 결함 없는 SRAM 모델에서는 쓰고 읽는 값이 같습니다.
- 판정 불가 __UND__: 변이마다 확인하지 못한 case 가 219~542개(중앙값 507) 남았습니다. 기준 시간으로 합하면 직렬 약 __UNDH__ h 이고, 동시 6 으로도 수백 시간이 걸려 이번 예산 안에서는 돌리지 않았습니다. 변이별로 남은 case 수는 `report_final.md` 의 "Mutants not killed" 표에 "N cases not checked" 로 적혀 있습니다.

## 5. 시간 초과로 잡힌 변이

잡힘 __KILLED__ 가운데 45개는 시간 초과(기준 시간의 4배 + 60 s 안에 끝나지 않음)로 잡혔습니다. 층별로는 1층 29, 2층 10, 3층 6 입니다. verify-timeouts 로 45개를 모두 20 × 기준 + 600 s 로 다시 돌렸고, 41개는 시험의 시간 제한이나 assertion 으로 실패했으며 4개는 그 시간 안에도 끝나지 않았습니다(멈춤). 통과한 것은 없었습니다.

## 6. 대조군

1·2차(seed 1/2)에서 잡혔고 지금 RTL 에도 그대로 있는 줄의 변이 10개(`c2_`)를 mutmap 으로 옮겨 같은 장치로 돌렸습니다. 10개 모두 잡혔고(작업 폴더 ctrl2, 도구 ec7652a), 잡은 case 9개는 원본에서 단독으로 통과했습니다. 대조군은 점수의 분모에서 뺐습니다. 본 work 에는 기록이 없어 `report_final.md` 에는 pending 10 으로 나옵니다.

## 7. 기준(baseline) case

기준은 766 case 가운데 원본에서 통과하는 748 case 입니다. 다음 18개는 뺐습니다.

- 단독으로 돌리면 원본에서도 실패하는 2개(같은 모듈의 앞선 case 에 의존합니다)
  - test_mbist_chip.test_datasheet_rule_at_the_macros: 단독이면 uo_out 이 X 입니다.
  - test_reset_release.test_staggered_release: 'test_first_clock_exposure must run first' 로 실패합니다.
  - 시험 독립성 수정은 회귀 뒤 sub2 가 맡습니다(지휘 배정).
- gate-level 전용 3개: test_sdf.test_sdf_reset_release_arrival, test_sdf_hold_margin, test_sdf_tight_hold 입니다. RTL 에는 SDF 지연이 없어 통과 조건이 성립하지 않습니다.
- 회귀 1ace5f4 에서 skip 된 13개: test_dly 의 SDF tap 2, test_mbist:fault/pdk 의 PDK 변형 10, test_usb_fs.test_usb_fs_fine_sdf 1 입니다.

잡은 case 118종(대조군 제외)은 모두 이 748 pass 집합에 들어 있어서, 원본에서 통과하는 case 로만 잡았습니다.

## 8. 실행 불가와 도구 빈틈

- invalid 2
  - t1_pe_shm_130(pe_shm.v 141행, qhit 대입 삭제): iverilog 가 elaborate 단계의 내부 assert(elaborate.cc:5264)로 멈춰 컴파일되지 않습니다.
  - t2_pe_dly_chain_001(pe_dly.v 250행 IDX 1 → 0): "Output port expression must support continuous assignment" 로 컴파일되지 않습니다.
- mutequiv
  - SRAM 매크로의 상수 입력 핀이 비교 대상으로 드러나지 않습니다. 그래서 BIST_BM 상수 변이 3개가 거짓 등가로 나왔고, 실측으로 3개 모두 잡혔습니다.
  - error 2(c2_pe_fifo_008, t3_pe_ffmem_000): yosys 가 메모리 배열의 비동기 리셋 값을 상수로 풀지 못했습니다("Async reset yields non-constant value"). 둘 다 실측으로 판정했고(c2_pe_fifo_008 잡힘, t3_pe_ffmem_000 은 미인스턴스 등가), 점수에는 영향이 없습니다.
- mutshadow
  - FILES 가 int2 시절 12개 파일이라 다음 10개 모듈이 없습니다: pe_shm, pe_rmii, pe_spw, pe_mbist, pe_mbist_col, pe_dly, pe_dbg, pe_tickgen, pe_rf, pe_progmem1k. chip level 사본도 FILES 만 복사합니다.
  - vparse 가 pe_dly.v 를 읽지 못합니다("initial block outside `ifdef", 72행).
  - SRAM_STATE 가 u_prog, u_capmem 두 개뿐이고 chip_state 의 yosys 입력도 옛 칩 기준입니다. 그래서 새 모듈 reset 변이의 수렴 판정은 건전하지 않습니다.
  - 이번에는 도구를 고치지 않았습니다. 지원 모듈의 비 reset 변이 22개만 module shadow 로 돌렸고, 나머지는 실측과 weak 으로 대신했습니다.
- mutrun weak
  - pe_dly.v 의 generate 안 변이는 감시기를 붙이면 컴파일되지 않습니다(`i` 와 clk 를 묶지 못함). 그래서 weak-check 표본에서 pe_dly.v 변이를 뺐습니다.
  - localparam 변이 5개는 감시기가 없어 모든 case 를 감염으로 셉니다(kind always). 그중 생존 3개(t1_pe_eth_rx_042/069, t3_pe_usb_fs_001)는 판정 불가에 들어 있습니다.
- mutreport: ORDER 에 새 모듈이 없어 모듈별 표에서 빠집니다. 이번 `report_final.md` 는 도구를 고치지 않고 `final_tables.py` 가 ORDER 를 실행 중에 모든 모듈로 바꿔 만들었습니다.

## 9. 파일

작업 폴더는 `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/32_MUT6_20261119` 입니다.

- `RESULT.md`: 이 문서
- `report_final.md`: mutreport 출력(모든 모듈, 연산자별 표, 생존 변이 목록과 분류)
- `final_tables.md`: 대조군을 뺀 모듈별, 층별 표(생존 분류 포함)
- `classes.json`: 생존 변이 분류와 근거(gap, unreached, equivalent)
- `open_cases.json`: 생존 변이마다 열린 case 목록(open_cases.py 출력)
- `work/records.jsonl`: 모든 실행 기록(case, weak, shadow, equiv, final)
- `mutants.json`: 표본 1,136개
- 생성 도구: `open_cases.py`, `make_classes.py`, `final_tables.py`
