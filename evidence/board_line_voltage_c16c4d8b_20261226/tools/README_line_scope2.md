<!-- line_scope 에 F446 가설(H-F446: NUCLEO-F446RE 가 S0 을 끌어내림)을 가르는 기능을 더한 line_scope2 의 설명서(부르는 법, 더한 것, S3 셈법, 판별, 시험, 남은 위험) -->
# line_scope2: F446 가설(H-F446)을 가르는 판

`line_scope/` 의 사본입니다. line_scope 는 그대로 두었습니다. 같은 부분(scope, uwet, uwatch, ADC 근거)은 사본으로 둔 `README_line_scope.md` 를 봅니다.

## 0. 부르는 명령

```
cd $H/line_scope2
PLAN=plan_scope2_f446.tsv PRECHECK_ONLY=1 UNITS_DEV=1 bash run_units.sh    # PRECHECK_PASS 확인함
PLAN=plan_scope2_f446.tsv UNITS_DEV=1 bash run_units.sh                    # 약 21분, 한도 1380 s
python3 -B classify_scope.py <증거폴더>/run_main/scope2_f446.txt
```

계획(한 줄, 칩은 1 Mbaud 8N1)의 차례입니다.
1. 적시기 감시 5분
2. echo 5분
3. `hold 1`: S3 을 PA4 로 low 에 잡습니다.
4. 적시기 감시 5분
5. echo 5분
6. `hold 0`

- 시작할 때와 1분마다 `U_LVL` 을 한 줄씩 남깁니다.
- 앞 절반에서 S0 사건이 나고 뒤 절반에서 나지 않으면 H-F446 의 증거입니다.
- 지휘 안은 "echo 뒤쪽 절반만 hold" 였습니다. 그런데 S0 사건은 쉬는 동안(적시기 감시) 잘 잡히므로, 감시도 앞뒤로 나눴습니다.

## 1. 더한 것

- 펌웨어 `g474/g474_uart_scope2_unit.c`
  - BUILD_PASS, libgcc 없음, RAM 87,452 B 입니다.
  - bin `g474/build/g474_uart_scope2_unit_flash.bin`, 24,105 B, sha256 `31ae425d68e075f6fc5b9f5f71defa595603866e4f76ccb08a771e79c8314d05`
- `ulvl` → `U_LVL s0= s1= s2= s3= s3_pu= s3_pd= vref_mv= hold=` (mV)
  - 채널은 PA7 = ADC2_IN4 (S0), PA6 = IN3 (S1), PA5 = IN13 (S2), PA4 = IN17 (S3) 입니다(DS12288 3971, 3980 줄과 table 13).
  - 12 bit 단일 변환, 샘플 640.5 cycle(17.8 us; 고저항 줄도 가라앉음), 16번 평균입니다.
  - 재는 동안 PA10 을 analog 로 놓아 S1 을 G474 가 몰지 않게 하고, 끝나면 되돌립니다.
  - S3 은 PA4 내부 pull-up(PUPDR 01)과 pull-down(10)을 켜고 300 us 뒤에 다시 잽니다(hold 중에는 `-`).
- `s3hold <0|1>` → `U_HOLD s3= moder=`
  - 1 이면 PA4 를 push-pull 출력 low 로 둡니다. BSRR 로 먼저 0 을 두어 high 펄스가 없습니다.
  - all_off(모든 uart·scope 설정이 부름)도 hold 를 지킵니다.
  - 칩 쪽은 P3 을 몰지 않습니다. uart_echo.pe 가 핀을 바꾸는 줄은 `high TX`, `low TX`, `shout ... TX` 뿐이고 TX = 0 입니다(34·49·54·60·63 줄). BRIEF 표에서도 P3 은 "reads only" 입니다. 그래서 G474 의 low 와 다투는 것이 없습니다.
- `uwet` 의 ADC 순서를 S0, S1, S0, S3 (IN4, IN3, IN4, IN17)으로 바꿨습니다.
  - S0 는 1.64 MS/s, S1·S3 은 0.82 MS/s 입니다.
  - 문턱 감시는 AWD1 대신 **AWD2** 입니다. AWD2CH = 채널 3·4 만이고(ADC_AWD2CR 0xA0, RM 21.7.19), LT2 는 8 bit 코드(ADC_TR2 0x24, 21.7.9), 깃발은 ISR bit 8 입니다.
  - 이렇게 한 까닭은 S3 이 1.6~2.3 V 에 떠 있으면 AWD1(모든 채널)이 늘 섰을 것이기 때문입니다.
  - U_WET 에 `s3_mean_mv / s3_min_mv / s3_below` 와 `hold=` 가 붙고, U_EV 의 순서는 `order=s0s1s0s3` 입니다.
- `pc/uart_scope_pc.py` 에 부분 `hold <0|1>` 을 더했습니다. 시작, 부분 사이, 1분마다 `ulvl` 을 부르고, 끝에 `s3hold 0` 과 `uoff` 를 보냅니다.
  - ulvl 은 남긴 사건을 지우므로, 늘 uev 를 다 읽은 뒤에만 부릅니다.
- `run_units.sh` 사본은 인사 표에 `uart_scope2` 를 더한 것이 전부입니다(`run_units.diff`).

## 2. S3 셈법 (classify 의 `LVL` 줄)

S3 줄을 한 전원 V_open 과 내부 저항 R_th 로 봅니다. G474 내부 풀은 40 kΩ(typ; DS table 54 의 25~55 kΩ)으로 둡니다.

$$R_{th} = 40\,k\Omega \cdot \frac{V_{pu} - V_{open}}{3.3 - V_{pu}} = 40\,k\Omega \cdot \frac{V_{open} - V_{pd}}{V_{pd}}$$

(두 값의 평균을 씁니다.) FPGA 풀업 R_f(3.3 V 로)와 F446 풀다운 R_d(0 V 로)로 나누면 다음과 같습니다.

$$V_{open} = 3.3\,\frac{R_d}{R_f + R_d},\quad R_{th} = R_f \parallel R_d \;\Rightarrow\; R_f = R_{th}\,\frac{3.3}{V_{open}},\quad R_d = R_{th}\,\frac{3.3}{3.3 - V_{open}}$$

- R_d 가 25~55 kΩ 이면 F446 PA14(SWCLK) 내부 풀다운과 맞습니다.
- S3 이 3.3 V 근처이고 R_d 가 아주 크면, F446 풀다운이 없거나 다른 것이 S3 을 몰고 있는 것입니다.
- 남은 가정: FPGA 풀업이 닿는 전원을 3.3 V 로 놓았습니다. 패드의 I/O 전압이 다르면 R_f 는 달라집니다. R_th 와 V_open 은 가정 없이 잰 값입니다.
- 흉내(R_f 30 k, R_d 40 k)에서 30.0 k / 40.1 k 를 되찾았습니다.

## 3. 판별 (classify_scope.py 에 더한 것)

| 표시 | 조건 | 근거 |
|---|---|---|
| w-F446 | 적시기 감시(칩이 S0 에 '1' 을 냄)에서 S0 만 문턱 아래이고, 그 수준이 0.2~1.1 V → "S0 을 누군가 끌어내림(F446 PA13, R30)" | 220 Ω 로 끌면 3.3 × 220 / (220 + 1500) ≈ 0.42 V 입니다. R18 접촉이면 FPGA 의 약한 '1' 만 남아 약 1.35 V 입니다(w-R18 은 1.2~1.5 V). pull-down 감시에서는 줄이 0 V 쪽으로 떨어지므로 이 규칙을 쓰지 않습니다 |
| f446 | echo 에서 S0 가 한 글자보다 오래 low 에 머물고, 그 low 가 0.2~1.1 V | 같음 |

- 감시 사건마다 S3 의 최빈값, 최솟값, 최댓값도 냅니다.
- 다른 분류(w-R18, w-R5, w-rail, w-rx, echo 의 ga…ma)는 line_scope 와 같습니다.

## 4. 시험 (이 PC, 코어 4)

- 흉내 장치에 S3(FPGA 풀업 30 k 대 F446 풀다운 40 k), S2, 단일 변환, AWD2, PA4 hold 를 모형으로 더했습니다.
- 고장 `wpull0` 을 더했습니다. S0 를 0.6 V 로 끌되, PA4 가 S3 을 잡고 있으면 일어나지 않습니다.
- 흉내 장치의 "그 밖의 레지스터" 저장을 해시 256칸에서 map 으로 바꿨습니다. ADC1_ISR 쓰기가 GPIOA_MODER 칸을 덮는 겹침이 있었기 때문이며, line_scope 의 흉내 장치도 같이 고쳤습니다.
- 결과는 `dev/test_emu_out.txt` 입니다.

| 경우 | 결과 |
|---|---|
| wpull | w-F446 2 (0.59 V), S3 1.88 V |
| wpullhold (hold 1 + 같은 고장) | 사건 0 |
| wet0 | w-R18 2 (1.34 V) |
| wetb | w-rail 2 |
| LVL | s3=1886 pu=2311 pd=1320 → R_th 17.2 k, R_f 30.0 k, R_d 40.1 k |

- 나머지 echo·watch 경우는 line_scope 와 같게 맞았습니다.
- PRECHECK: `PRECHECK_PASS run_units 1 rows of plan_scope2_f446.tsv` 입니다.

## 5. 남은 위험

- PA4 로 S3 을 low 에 잡으면 F446 의 SWCLK 가 멈춥니다. 이것이 F446 의 상태(SWD 로 넘어간 뒤의 상태 등)를 바꾸어 가설과 다른 까닭으로 사건이 사라질 수도 있습니다. 앞 절반의 사건 수준(0.4 V 대 1.35 V)과 함께 봅니다.
- S2(PA5)에는 NUCLEO 의 LD2 트랜지스터가 달려 있어, 그 값은 참고용입니다(common.h 주석).
- ulvl 은 1분마다 약 5 ms 동안 PA10 을 놓습니다. 그때 S1 은 풀업만으로 high 입니다.
- 사건 창은 1.41 ms 입니다. S0 는 1.64 MS/s 이고, S3·S1 은 0.82 MS/s 라 짧은 펄스는 놓칠 수 있습니다.
- 이 이미지는 등록되지 않았습니다.
