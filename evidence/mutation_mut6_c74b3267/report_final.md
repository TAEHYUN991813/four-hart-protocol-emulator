### By module

| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pe_core | 189 | 0 | 170 | 16 | 0 | 17 (+2 pending) | 89.9 % | 89.9 % |
| pe_shm | 164 | 1 | 65 | 1 | 0 | 98 | 39.9 % | 39.9 % |
| pe_host_spi | 128 | 0 | 113 | 4 | 1 | 12 (+2 pending) | 88.3 % | 89.0 % |
| pe_rmii | 107 | 0 | 77 | 0 | 0 | 30 | 72.0 % | 72.0 % |
| pe_usb_fs | 93 | 0 | 71 | 5 | 0 | 20 (+2 pending) | 76.3 % | 76.3 % |
| pe_eth_rx | 84 | 0 | 64 | 4 | 4 | 15 (+1 pending) | 76.2 % | 80.0 % |
| pe_spw | 76 | 0 | 61 | 0 | 0 | 15 | 80.3 % | 80.3 % |
| pe_fifo | 51 | 0 | 42 | 5 | 0 | 8 (+1 pending) | 82.4 % | 82.4 % |
| pe_mbist | 50 | 0 | 41 | 1 | 0 | 9 | 82.0 % | 82.0 % |
| pe_rf | 37 | 0 | 37 | 5 | 0 | 0 | 100.0 % | 100.0 % |
| project | 35 | 0 | 26 | 3 | 3 | 5 (+1 pending) | 74.3 % | 81.2 % |
| pe_mbist_col | 23 | 0 | 22 | 0 | 0 | 1 | 95.7 % | 95.7 % |
| pe_dbg | 15 | 0 | 13 | 0 | 0 | 2 | 86.7 % | 86.7 % |
| pe_pel | 14 | 0 | 12 | 0 | 0 | 1 (+1 pending) | 85.7 % | 85.7 % |
| pe_dly | 14 | 0 | 12 | 1 | 0 | 2 | 85.7 % | 85.7 % |
| pe_capture | 10 | 0 | 10 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_tickgen | 9 | 0 | 9 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_eth_tx | 8 | 0 | 8 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_progmem | 6 | 0 | 6 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_hart_regs | 6 | 0 | 5 | 0 | 0 | 1 | 83.3 % | 83.3 % |
| pe_progmem1k | 4 | 0 | 4 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_sram512bm | 4 | 0 | 4 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_dly_chain | 3 | 1 | 2 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_dly_line | 3 | 0 | 3 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_ffmem | 3 | 0 | 0 | 0 | 3 | 0 | 0.0 % | - |
| **total** | 1136 | 2 | 877 | 45 | 11 | 236 (+10 pending) | 77.3 % | 78.1 % |

### By operator

| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AOR | 39 | 0 | 37 | 1 | 0 | 2 | 94.9 % | 94.9 % |
| BOR | 40 | 0 | 26 | 3 | 0 | 13 (+1 pending) | 65.0 % | 65.0 % |
| COND | 100 | 0 | 93 | 4 | 0 | 7 | 93.0 % | 93.0 % |
| CONST | 384 | 0 | 266 | 7 | 9 | 106 (+3 pending) | 69.3 % | 70.9 % |
| IDX | 163 | 1 | 133 | 10 | 0 | 29 | 82.1 % | 82.1 % |
| LOR | 58 | 0 | 48 | 4 | 0 | 8 (+2 pending) | 82.8 % | 82.8 % |
| ROR | 53 | 0 | 42 | 1 | 0 | 10 (+1 pending) | 79.2 % | 79.2 % |
| SDL | 243 | 1 | 185 | 14 | 1 | 54 (+2 pending) | 76.4 % | 76.8 % |
| SOR | 1 | 0 | 1 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| UOD | 55 | 0 | 46 | 1 | 1 | 7 (+1 pending) | 83.6 % | 85.2 % |
| **total** | 1136 | 2 | 877 | 45 | 11 | 236 (+10 pending) | 77.3 % | 78.1 % |

Mutant and test case pairs: 95171 simulated with the mutant in place, 68205 passed by a shadow or the weak run (the mutant could not change that case).

### Mutants not killed (247)

| id | file:line | operator | change | verdict | cases run / by shadow | class | note |
|---|---|---|---|---|---|---|---|
| t1_pe_core_007 | pe_core.v:215 | COND | `(slot) -> !(slot)` | survived, 494 cases not checked | 182 / 72 |  |  |
| t1_pe_core_038 | pe_core.v:977 | SDL | `delete 'hp_v <= 1'b0;'` | survived, 219 cases not checked | 182 / 347 |  |  |
| t1_pe_core_043 | pe_core.v:217 | COND | `(slot) -> !(slot)` | survived, 458 cases not checked | 182 / 108 |  |  |
| t1_pe_core_044 | pe_core.v:972 | CONST | `8'd0 -> 8'd255` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_core_048 | pe_core.v:981 | LOR | `&& -> \|\|` | survived, 223 cases not checked | 182 / 343 |  |  |
| t1_pe_core_055 | pe_core.v:974 | CONST | `8'd0 -> 8'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_core_058 | pe_core.v:973 | SDL | `delete 'hp_oe <= 8'd0;'` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_core_064 | pe_core.v:214 | COND | `(slot) -> !(slot)` | survived, 494 cases not checked | 182 / 72 |  |  |
| t1_pe_core_070 | pe_core.v:216 | COND | `(slot) -> !(slot)` | survived, 458 cases not checked | 182 / 108 |  |  |
| t1_pe_core_091 | pe_core.v:972 | CONST | `8'd0 -> 8'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_core_095 | pe_core.v:974 | SDL | `delete 'hp_mo <= 8'd0;'` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_core_097 | pe_core.v:973 | CONST | `8'd0 -> 8'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_core_113 | pe_core.v:972 | SDL | `delete 'hp_out <= 8'd0;'` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_core_116 | pe_core.v:974 | CONST | `8'd0 -> 8'd255` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_core_118 | pe_core.v:973 | CONST | `8'd0 -> 8'd255` | survived, 507 cases not checked | 236 / 5 |  |  |
| t2_pe_core_003 | pe_core.v:1043 | IDX | `5 -> 4` | survived, 515 cases not checked | 182 / 51 |  |  |
| t2_pe_core_005 | pe_core.v:1029 | SDL | `delete 'pel_ref_pol <= peer_sel_pol;'` | survived | 183 / 565 | gap | 감염 case 1개를 모두 변이를 넣고 실행했고 모두 통과했습니다.  |
| t1_pe_shm_001 | pe_shm.v:299 | IDX | `16 -> 15` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_002 | pe_shm.v:257 | BOR | `\| -> &` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_008 | pe_shm.v:274 | SDL | `delete 'qw0 <= 6'd0;'` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_009 | pe_shm.v:144 | IDX | `9 -> 8` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_013 | pe_shm.v:152 | SDL | `delete 'qfind = {1'b1, d1};'` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_014 | pe_shm.v:330 | CONST | `2'd2 -> 2'd3` | survived | 208 / 540 | gap | 감염 case 33개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다. |
| t1_pe_shm_017 | pe_shm.v:331 | SDL | `delete 'qd3 <= w_data;'` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_018 | pe_shm.v:151 | IDX | `0 -> 1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_021 | pe_shm.v:258 | UOD | `drop ~` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_024 | pe_shm.v:259 | UOD | `drop ~` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_025 | pe_shm.v:256 | BOR | `& -> \|` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_026 | pe_shm.v:329 | CONST | `2'd1 -> 2'd2` | survived | 208 / 540 | gap | 감염 case 33개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다. |
| t1_pe_shm_028 | pe_shm.v:299 | LOR | `&& -> \|\|` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_029 | pe_shm.v:257 | BOR | `& -> \|` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_035 | pe_shm.v:274 | CONST | `6'd0 -> 6'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_036 | pe_shm.v:144 | IDX | `1 -> 0` | survived | 183 / 565 | gap | 감염 case 1개를 모두 변이를 넣고 실행했고 모두 통과했습니다.  |
| t1_pe_shm_037 | pe_shm.v:141 | ROR | `== -> !=` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_039 | pe_shm.v:153 | IDX | `2 -> 1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_041 | pe_shm.v:330 | IDX | `5 -> 4` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_043 | pe_shm.v:154 | IDX | `3 -> 2` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_044 | pe_shm.v:331 | IDX | `0 -> 1` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_046 | pe_shm.v:255 | LOR | `&& -> \|\|` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_047 | pe_shm.v:258 | BOR | `& -> \|` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_049 | pe_shm.v:259 | BOR | `& -> \|` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_050 | pe_shm.v:256 | UOD | `drop ~` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_051 | pe_shm.v:329 | SDL | `delete 'qw1 <= w_word[5:0];'` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_052 | pe_shm.v:299 | UOD | `drop !` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_053 | pe_shm.v:257 | UOD | `drop ~` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_058 | pe_shm.v:274 | CONST | `6'd0 -> 6'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_059 | pe_shm.v:141 | ROR | `== -> !=` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_061 | pe_shm.v:153 | SDL | `delete 'qfind = {1'b1, d2};'` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_062 | pe_shm.v:152 | IDX | `1 -> 0` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_063 | pe_shm.v:330 | IDX | `0 -> 1` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_065 | pe_shm.v:154 | SDL | `delete 'qfind = {1'b1, d3};'` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_066 | pe_shm.v:331 | IDX | `5 -> 4` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_067 | pe_shm.v:151 | SDL | `delete 'qfind = {1'b1, d0};'` | survived | 208 / 540 | gap | 감염 case 33개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다. |
| t1_pe_shm_069 | pe_shm.v:258 | COND | `(mhit[2]) -> !(mhit[2])` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_070 | pe_shm.v:259 | BOR | `& -> \|` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_071 | pe_shm.v:256 | BOR | `& -> \|` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_072 | pe_shm.v:329 | IDX | `0 -> 1` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_073 | pe_shm.v:299 | LOR | `&& -> \|\|` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_074 | pe_shm.v:257 | COND | `(mhit[1]) -> !(mhit[1])` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_075 | pe_shm.v:142 | CONST | `3'd0 -> 3'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_077 | pe_shm.v:274 | SDL | `delete 'qw2 <= 6'd0;'` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_078 | pe_shm.v:141 | ROR | `> -> >=` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_080 | pe_shm.v:153 | CONST | `1'b1 -> 1'b0` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_081 | pe_shm.v:152 | CONST | `1'b1 -> 1'b0` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_082 | pe_shm.v:330 | SDL | `delete 'qw2 <= w_word[5:0];'` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_084 | pe_shm.v:154 | CONST | `1'b1 -> 1'b0` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_085 | pe_shm.v:331 | SDL | `delete 'qw3 <= w_word[5:0];'` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_086 | pe_shm.v:151 | CONST | `1'b1 -> 1'b0` | survived | 208 / 540 | gap | 감염 case 33개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다. |
| t1_pe_shm_087 | pe_shm.v:255 | LOR | `&& -> \|\|` | survived | 192 / 556 | gap | 감염 case 11개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다. |
| t1_pe_shm_088 | pe_shm.v:258 | BOR | `\| -> &` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_089 | pe_shm.v:259 | COND | `(mhit[3]) -> !(mhit[3])` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_091 | pe_shm.v:329 | IDX | `5 -> 4` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_093 | pe_shm.v:257 | BOR | `& -> \|` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_094 | pe_shm.v:142 | CONST | `3'd0 -> 3'd7` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_096 | pe_shm.v:274 | SDL | `delete 'qw3 <= 6'd0;'` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_097 | pe_shm.v:141 | ROR | `> -> >=` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_098 | pe_shm.v:297 | IDX | `16 -> 15` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_099 | pe_shm.v:330 | SDL | `delete 'qd2 <= w_data;'` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_101 | pe_shm.v:255 | BOR | `\| -> &` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_102 | pe_shm.v:258 | BOR | `& -> \|` | survived, 497 cases not checked | 236 / 15 |  |  |
| t1_pe_shm_103 | pe_shm.v:259 | BOR | `\| -> &` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_104 | pe_shm.v:256 | BOR | `\| -> &` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_105 | pe_shm.v:329 | SDL | `delete 'qd1 <= w_data;'` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_106 | pe_shm.v:299 | IDX | `15 -> 14` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 하트 적재가 쓰기 대기열에서 전달(x_fwd)되는 경우가 없습니다. |
| t1_pe_shm_107 | pe_shm.v:257 | IDX | `1 -> 0` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_109 | pe_shm.v:274 | SDL | `delete 'qw1 <= 6'd0;'` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_110 | pe_shm.v:141 | ROR | `== -> !=` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_112 | pe_shm.v:330 | CONST | `2'd2 -> 2'd1` | survived | 208 / 540 | gap | 감염 case 33개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다. |
| t1_pe_shm_114 | pe_shm.v:255 | IDX | `4 -> 3` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_115 | pe_shm.v:258 | IDX | `2 -> 1` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_116 | pe_shm.v:259 | IDX | `3 -> 2` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_117 | pe_shm.v:256 | IDX | `0 -> 1` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_118 | pe_shm.v:329 | CONST | `2'd1 -> 2'd0` | survived | 208 / 540 | gap | 감염 case 33개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다. |
| t1_pe_shm_119 | pe_shm.v:299 | SDL | `delete 'xq <= x_fwd[15:0];'` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 하트 적재가 쓰기 대기열에서 전달(x_fwd)되는 경우가 없습니다. |
| t1_pe_shm_121 | pe_shm.v:274 | CONST | `6'd0 -> 6'd63` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_122 | pe_shm.v:141 | ROR | `> -> >=` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_123 | pe_shm.v:255 | IDX | `4 -> 3` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다. |
| t1_pe_shm_124 | pe_shm.v:299 | IDX | `0 -> 1` | survived | 182 / 566 | unreached | 748 case 모두 미감염: 하트 적재가 쓰기 대기열에서 전달(x_fwd)되는 경우가 없습니다. |
| t1_pe_shm_125 | pe_shm.v:274 | CONST | `6'd0 -> 6'd63` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_127 | pe_shm.v:274 | CONST | `6'd0 -> 6'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_129 | pe_shm.v:274 | CONST | `6'd0 -> 6'd63` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_131 | pe_shm.v:274 | CONST | `6'd0 -> 6'd63` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_132 | pe_shm.v:141 | CONST | `3'd2 -> 3'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_133 | pe_shm.v:274 | CONST | `6'd0 -> 6'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_134 | pe_shm.v:141 | CONST | `3'd1 -> 3'd0` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_135 | pe_shm.v:141 | CONST | `3'd1 -> 3'd2` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_136 | pe_shm.v:141 | CONST | `3'd3 -> 3'd4` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_137 | pe_shm.v:141 | CONST | `3'd3 -> 3'd2` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_shm_138 | pe_shm.v:141 | CONST | `3'd2 -> 3'd3` | survived, 507 cases not checked | 236 / 5 |  |  |
| t2_pe_shm_001 | pe_shm.v:327 | IDX | `1 -> 0` | survived | 208 / 540 | gap | 감염 case 33개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다. |
| t2_pe_shm_003 | pe_shm.v:324 | SDL | `delete 'qw2 <= qw3;'` | survived | 208 / 540 | gap | 감염 case 33개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다. |
| t2_pe_shm_007 | pe_shm.v:305 | ROR | `== -> !=` | survived, 507 cases not checked | 236 / 5 |  |  |
| t2_pe_shm_009 | pe_shm.v:345 | AOR | `+ -> -` | survived | 211 / 537 | gap | 감염 case 33개를 모두 변이를 넣고 실행했고 모두 통과했습니다.  |
| t2_pe_shm_013 | pe_shm.v:279 | CONST | `16'd0 -> 16'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t2_pe_shm_023 | pe_shm.v:323 | SDL | `delete 'qw1 <= qw2;'` | survived | 208 / 540 | gap | 감염 case 33개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다. |
| t1_pe_host_spi_003 | pe_host_spi.v:409 | SDL | `delete 'cmdf <= 1'b0;'` | survived, 491 cases not checked | 252 / 5 |  |  |
| t1_pe_host_spi_006 | pe_host_spi.v:380 | SDL | `delete 'rx_sr <= 8'd0;'` | survived, 491 cases not checked | 252 / 5 |  |  |
| t1_pe_host_spi_019 | pe_host_spi.v:409 | CONST | `1'b0 -> 1'b1` | survived, 481 cases not checked | 252 / 15 |  |  |
| t1_pe_host_spi_022 | pe_host_spi.v:380 | CONST | `8'd0 -> 8'd255` | survived, 491 cases not checked | 252 / 5 |  |  |
| t1_pe_host_spi_031 | pe_host_spi.v:443 | IDX | `1 -> 0` | survived, 226 cases not checked | 199 / 323 |  |  |
| t1_pe_host_spi_037 | pe_host_spi.v:380 | CONST | `8'd0 -> 8'd1` | survived, 491 cases not checked | 252 / 5 |  |  |
| t1_pe_host_spi_076 | pe_host_spi.v:300 | CONST | `1'b0 -> 1'b1` | equivalent | 199 / 411 | formal |  |
| t2_pe_host_spi_000 | pe_host_spi.v:407 | CONST | `10'd0 -> 10'd1` | survived, 491 cases not checked | 252 / 5 |  |  |
| t2_pe_host_spi_010 | pe_host_spi.v:303 | UOD | `drop !` | survived | 246 / 502 | gap | 감염 case 65개를 모두 변이를 넣고 실행했고 모두 통과했습니다.  |
| t2_pe_host_spi_012 | pe_host_spi.v:523 | CONST | `2'b0 -> 2'b11` | survived, 330 cases not checked | 199 / 219 |  |  |
| t3_pe_host_spi_003 | pe_host_spi.v:351 | IDX | `8 -> 7` | survived | 203 / 545 | gap | 감염 case 4개를 모두 변이를 넣고 실행했고 모두 통과했습니다.  |
| t3_pe_host_spi_008 | pe_host_spi.v:404 | CONST | `48'd0 -> 48'd281474976710655` | survived, 491 cases not checked | 252 / 5 |  |  |
| t3_pe_host_spi_015 | pe_host_spi.v:419 | CONST | `9'd0 -> 9'd511` | survived, 491 cases not checked | 252 / 5 |  |  |
| t1_pe_rmii_001 | pe_rmii.v:290 | CONST | `8'd0 -> 8'd255` | survived | 57 / 691 | gap | 감염 case 2개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t1_pe_rmii_008 | pe_rmii.v:237 | CONST | `4'd1 -> 4'd2` | survived | 57 / 691 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t1_pe_rmii_011 | pe_rmii.v:148 | CONST | `4'd0 -> 4'd15` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_013 | pe_rmii.v:227 | SDL | `delete 'lq <= 8'd0;'` | survived | 57 / 691 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t1_pe_rmii_014 | pe_rmii.v:144 | SDL | `delete 'fq <= 1'b0;'` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_019 | pe_rmii.v:147 | CONST | `2'd0 -> 2'd1` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_021 | pe_rmii.v:145 | CONST | `8'd0 -> 8'd1` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_025 | pe_rmii.v:290 | SDL | `delete 'lq <= 8'd0;'` | survived | 57 / 691 | gap | 감염 case 2개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t1_pe_rmii_028 | pe_rmii.v:248 | CONST | `8'd0 -> 8'd1` | survived | 57 / 691 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t1_pe_rmii_031 | pe_rmii.v:237 | CONST | `4'd1 -> 4'd0` | survived | 57 / 691 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t1_pe_rmii_034 | pe_rmii.v:148 | SDL | `delete 'dv <= 4'd0;'` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_036 | pe_rmii.v:227 | CONST | `8'd0 -> 8'd255` | survived | 57 / 691 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t1_pe_rmii_037 | pe_rmii.v:144 | CONST | `1'b0 -> 1'b1` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_041 | pe_rmii.v:147 | SDL | `delete 'dn <= 2'd0;'` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_043 | pe_rmii.v:145 | SDL | `delete 'lq <= 8'd0;'` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_047 | pe_rmii.v:290 | CONST | `8'd0 -> 8'd1` | survived | 57 / 691 | gap | 감염 case 2개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t1_pe_rmii_053 | pe_rmii.v:148 | CONST | `4'd0 -> 4'd1` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_055 | pe_rmii.v:227 | CONST | `8'd0 -> 8'd1` | survived | 57 / 691 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t1_pe_rmii_058 | pe_rmii.v:147 | CONST | `2'd0 -> 2'd3` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_059 | pe_rmii.v:200 | SDL | `delete 'dv <= tstep ? 4'd0 : dv + 4'd1;'` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_060 | pe_rmii.v:145 | CONST | `8'd0 -> 8'd255` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_rmii_070 | pe_rmii.v:246 | CONST | `7'd127 -> 7'd126` | survived | 57 / 691 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t1_pe_rmii_081 | pe_rmii.v:246 | CONST | `1'b0 -> 1'b1` | survived | 57 / 691 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t2_pe_rmii_000 | pe_rmii.v:170 | SDL | `delete 'rstate <= R_OFF;'` | survived, 524 cases not checked | 170 / 54 |  |  |
| t2_pe_rmii_005 | pe_rmii.v:243 | CONST | `1'b1 -> 1'b0` | survived | 57 / 691 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t2_pe_rmii_013 | pe_rmii.v:257 | IDX | `0 -> 1` | survived | 57 / 691 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다. |
| t2_pe_rmii_017 | pe_rmii.v:171 | SDL | `delete 'done <= 1'b0;'` | survived, 524 cases not checked | 170 / 54 |  |  |
| t2_pe_rmii_019 | pe_rmii.v:154 | SDL | `delete 'cprev <= 1'b0;'` | survived, 524 cases not checked | 170 / 54 |  |  |
| t2_pe_rmii_021 | pe_rmii.v:158 | CONST | `1'b0 -> 1'b1` | survived, 524 cases not checked | 170 / 54 |  |  |
| t2_pe_rmii_022 | pe_rmii.v:156 | SDL | `delete 'hib <= 8'd0;'` | survived, 524 cases not checked | 170 / 54 |  |  |
| t1_pe_usb_fs_001 | pe_usb_fs.v:207 | CONST | `7'd0 -> 7'd1` | survived, 535 cases not checked | 161 / 52 |  |  |
| t1_pe_usb_fs_006 | pe_usb_fs.v:206 | CONST | `16'hFFFF -> 16'h0000` | survived, 535 cases not checked | 161 / 52 |  |  |
| t1_pe_usb_fs_009 | pe_usb_fs.v:291 | CONST | `1'b0 -> 1'b1` | survived | 25 / 723 | gap | 감염 case 9개를 모두 변이를 넣고 실행했고 모두 통과했습니다. SE0 계수(sr)나 tf[4] 의 시작값이 바뀌지만, 시험 SYNC/버스 리셋 길이에서는 판정이 같습니다. |
| t1_pe_usb_fs_015 | pe_usb_fs.v:126 | IDX | `0 -> 1` | survived | 26 / 722 | gap | 감염 case 11개를 모두 변이를 넣고 실행했고 모두 통과했습니다.  |
| t1_pe_usb_fs_019 | pe_usb_fs.v:208 | CONST | `5'd0 -> 5'd1` | survived, 535 cases not checked | 161 / 52 |  |  |
| t1_pe_usb_fs_026 | pe_usb_fs.v:207 | CONST | `7'd0 -> 7'd127` | survived, 535 cases not checked | 161 / 52 |  |  |
| t1_pe_usb_fs_031 | pe_usb_fs.v:206 | CONST | `16'hFFFF -> 16'hFFFE` | survived, 535 cases not checked | 161 / 52 |  |  |
| t1_pe_usb_fs_033 | pe_usb_fs.v:291 | SDL | `delete 'tf[4] <= 1'b0;'` | survived | 25 / 723 | gap | 감염 case 9개를 모두 변이를 넣고 실행했고 모두 통과했습니다. SE0 계수(sr)나 tf[4] 의 시작값이 바뀌지만, 시험 SYNC/버스 리셋 길이에서는 판정이 같습니다. |
| t1_pe_usb_fs_038 | pe_usb_fs.v:208 | CONST | `5'd0 -> 5'd31` | survived, 535 cases not checked | 161 / 52 |  |  |
| t1_pe_usb_fs_043 | pe_usb_fs.v:207 | SDL | `delete 'tl <= 7'd0;'` | survived, 535 cases not checked | 161 / 52 |  |  |
| t1_pe_usb_fs_045 | pe_usb_fs.v:206 | SDL | `delete 'crc <= 16'hFFFF;'` | survived, 535 cases not checked | 161 / 52 |  |  |
| t1_pe_usb_fs_048 | pe_usb_fs.v:332 | CONST | `8'h00 -> 8'h01` | survived | 25 / 723 | gap | 감염 case 9개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 홀수 길이 패킷의 마지막 단어 아래 바이트(채움 바이트)가 바뀌지만, 이 바이트를 확인하는 case 가 없습니다. |
| t1_pe_usb_fs_051 | pe_usb_fs.v:208 | SDL | `delete 'tf <= 5'd0;'` | survived, 535 cases not checked | 161 / 52 |  |  |
| t1_pe_usb_fs_055 | pe_usb_fs.v:332 | CONST | `8'h00 -> 8'hff` | survived | 25 / 723 | gap | 감염 case 9개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 홀수 길이 패킷의 마지막 단어 아래 바이트(채움 바이트)가 바뀌지만, 이 바이트를 확인하는 case 가 없습니다. |
| t3_pe_usb_fs_000 | pe_usb_fs.v:204 | CONST | `8'd0 -> 8'd255` | survived, 535 cases not checked | 161 / 52 |  |  |
| t3_pe_usb_fs_001 | pe_usb_fs.v:98 | CONST | `5'd2 -> 5'd3` | survived, 242 cases not checked | 25 / 481 |  |  |
| t3_pe_usb_fs_007 | pe_usb_fs.v:281 | SDL | `delete 'sr <= 8'd0;'` | survived | 25 / 723 | gap | 감염 case 9개를 모두 변이를 넣고 실행했고 모두 통과했습니다. SE0 계수(sr)나 tf[4] 의 시작값이 바뀌지만, 시험 SYNC/버스 리셋 길이에서는 판정이 같습니다. |
| t3_pe_usb_fs_009 | pe_usb_fs.v:256 | SDL | `delete 'ones <= 3'd0;'` | survived | 26 / 722 | gap | 감염 case 8개를 모두 변이를 넣고 실행했고 모두 통과했습니다.  |
| t3_pe_usb_fs_017 | pe_usb_fs.v:266 | SDL | `delete 'sr <= 8'd0;'` | survived | 25 / 723 | gap | 감염 case 10개를 모두 변이를 넣고 실행했고 모두 통과했습니다. SE0 계수(sr)나 tf[4] 의 시작값이 바뀌지만, 시험 SYNC/버스 리셋 길이에서는 판정이 같습니다. |
| t3_pe_usb_fs_023 | pe_usb_fs.v:199 | CONST | `5'd0 -> 5'd31` | survived, 535 cases not checked | 161 / 52 |  |  |
| t1_pe_eth_rx_002 | pe_eth_rx.v:188 | CONST | `5'd0 -> 5'd31` | survived | 60 / 688 | gap | 감염 case 3개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 교번 계수(alt)의 시작값이나 포화값이 바뀌지만, 시험 프리앰블은 SFD 문턱(ALT_MIN 16)보다 충분히 길어 판정이 같습니다. 문턱 근처 길이의 프리앰블을 보내는 case 가 없습니다. |
| t1_pe_eth_rx_006 | pe_eth_rx.v:126 | SDL | `delete 'sr[4:0] <= 5'd0;'` | survived | 60 / 688 | gap | 감염 case 22개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 교번 계수(alt)의 시작값이나 포화값이 바뀌지만, 시험 프리앰블은 SFD 문턱(ALT_MIN 16)보다 충분히 길어 판정이 같습니다. 문턱 근처 길이의 프리앰블을 보내는 case 가 없습니다. |
| t1_pe_eth_rx_017 | pe_eth_rx.v:188 | SDL | `delete 'sr[4:0] <= 5'd0;'` | survived | 60 / 688 | gap | 감염 case 3개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 교번 계수(alt)의 시작값이나 포화값이 바뀌지만, 시험 프리앰블은 SFD 문턱(ALT_MIN 16)보다 충분히 길어 판정이 같습니다. 문턱 근처 길이의 프리앰블을 보내는 case 가 없습니다. |
| t1_pe_eth_rx_021 | pe_eth_rx.v:126 | CONST | `5'd0 -> 5'd31` | survived | 60 / 688 | gap | 감염 case 22개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 교번 계수(alt)의 시작값이나 포화값이 바뀌지만, 시험 프리앰블은 SFD 문턱(ALT_MIN 16)보다 충분히 길어 판정이 같습니다. 문턱 근처 길이의 프리앰블을 보내는 case 가 없습니다. |
| t1_pe_eth_rx_023 | pe_eth_rx.v:117 | ROR | `>= -> >` | survived, 223 cases not checked | 60 / 465 |  |  |
| t1_pe_eth_rx_027 | pe_eth_rx.v:150 | CONST | `5'd0 -> 5'd1` | survived | 60 / 688 | gap | 감염 case 2개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 교번 계수(alt)의 시작값이나 포화값이 바뀌지만, 시험 프리앰블은 SFD 문턱(ALT_MIN 16)보다 충분히 길어 판정이 같습니다. 문턱 근처 길이의 프리앰블을 보내는 case 가 없습니다. |
| t1_pe_eth_rx_031 | pe_eth_rx.v:188 | CONST | `5'd0 -> 5'd1` | survived | 60 / 688 | gap | 감염 case 3개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 교번 계수(alt)의 시작값이나 포화값이 바뀌지만, 시험 프리앰블은 SFD 문턱(ALT_MIN 16)보다 충분히 길어 판정이 같습니다. 문턱 근처 길이의 프리앰블을 보내는 case 가 없습니다. |
| t1_pe_eth_rx_033 | pe_eth_rx.v:147 | CONST | `5'd0 -> 5'd1` | survived | 60 / 688 | gap | 감염 case 4개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 교번 계수(alt)의 시작값이나 포화값이 바뀌지만, 시험 프리앰블은 SFD 문턱(ALT_MIN 16)보다 충분히 길어 판정이 같습니다. 문턱 근처 길이의 프리앰블을 보내는 case 가 없습니다. |
| t1_pe_eth_rx_035 | pe_eth_rx.v:126 | CONST | `5'd0 -> 5'd1` | survived | 60 / 688 | gap | 감염 case 22개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 교번 계수(alt)의 시작값이나 포화값이 바뀌지만, 시험 프리앰블은 SFD 문턱(ALT_MIN 16)보다 충분히 길어 판정이 같습니다. 문턱 근처 길이의 프리앰블을 보내는 case 가 없습니다. |
| t1_pe_eth_rx_042 | pe_eth_rx.v:54 | CONST | `5'd18 -> 5'd17` | survived, 241 cases not checked | 60 / 447 |  |  |
| t1_pe_eth_rx_053 | pe_eth_rx.v:117 | CONST | `5'd31 -> 5'd30` | survived, 223 cases not checked | 60 / 465 |  |  |
| t1_pe_eth_rx_058 | pe_eth_rx.v:117 | CONST | `5'd30 -> 5'd31` | survived, 223 cases not checked | 60 / 465 |  |  |
| t1_pe_eth_rx_060 | pe_eth_rx.v:138 | CONST | `5'd31 -> 5'd30` | survived | 60 / 688 | gap | 감염 case 19개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 프리앰블 교번 계수(alt)의 시작값이나 포화값이 바뀌지만, 시험 프리앰블은 SFD 문턱(ALT_MIN 16)보다 충분히 길어 판정이 같습니다. 문턱 근처 길이의 프리앰블을 보내는 case 가 없습니다. |
| t1_pe_eth_rx_062 | pe_eth_rx.v:74 | CONST | `5'd1 -> 5'd2` | equivalent | 60 / 468 | formal |  |
| t1_pe_eth_rx_068 | pe_eth_rx.v:117 | CONST | `5'd30 -> 5'd29` | equivalent | 60 / 465 | formal |  |
| t1_pe_eth_rx_069 | pe_eth_rx.v:54 | CONST | `5'd18 -> 5'd19` | survived, 241 cases not checked | 60 / 447 |  |  |
| t1_pe_eth_rx_070 | pe_eth_rx.v:74 | CONST | `5'd31 -> 5'd30` | equivalent | 60 / 465 | formal |  |
| t1_pe_eth_rx_074 | pe_eth_rx.v:74 | CONST | `5'd1 -> 5'd0` | equivalent | 60 / 468 | formal |  |
| t3_pe_eth_rx_000 | pe_eth_rx.v:161 | ROR | `< -> <=` | survived | 60 / 688 | gap | 감염 case 19개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 주소 필터가 7번째 바이트까지 보게 되지만, 그 바이트로 판정이 바뀌는 프레임이 없습니다. |
| t1_pe_spw_002 | pe_spw.v:292 | SDL | `delete 'tcnt <= 4'd0;'` | survived | 26 / 722 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. Null 송신 시작 때 tcnt 시작값이 바뀌지만 첫 Null 뒤 비교되는 출력이 같습니다. |
| t1_pe_spw_008 | pe_spw.v:217 | SDL | `delete 'tcnt <= 4'd0;'` | survived, 542 cases not checked | 152 / 54 |  |  |
| t1_pe_spw_015 | pe_spw.v:333 | SDL | `delete 'rsh <= 8'd0;'` | survived, 542 cases not checked | 152 / 54 |  |  |
| t1_pe_spw_017 | pe_spw.v:217 | CONST | `4'd0 -> 4'd15` | survived, 542 cases not checked | 152 / 54 |  |  |
| t1_pe_spw_020 | pe_spw.v:292 | CONST | `4'd0 -> 4'd1` | survived | 26 / 722 | gap | 감염 case 5개를 모두 변이를 넣고 실행했고 모두 통과했습니다. Null 송신 시작 때 tcnt 시작값이 바뀌지만 첫 Null 뒤 비교되는 출력이 같습니다. |
| t1_pe_spw_026 | pe_spw.v:217 | CONST | `4'd0 -> 4'd1` | survived, 542 cases not checked | 152 / 54 |  |  |
| t2_pe_spw_001 | pe_spw.v:267 | SDL | `delete 'bcp <= 1'b0;'` | survived, 542 cases not checked | 152 / 54 |  |  |
| t2_pe_spw_006 | pe_spw.v:244 | CONST | `3'd0 -> 3'd1` | survived, 542 cases not checked | 152 / 54 |  |  |
| t2_pe_spw_008 | pe_spw.v:208 | SDL | `delete 'nq1 <= 9'd0;'` | survived, 542 cases not checked | 152 / 54 |  |  |
| t2_pe_spw_012 | pe_spw.v:215 | CONST | `14'd0 -> 14'd1` | survived, 542 cases not checked | 152 / 54 |  |  |
| t2_pe_spw_017 | pe_spw.v:216 | CONST | `4'd0 -> 4'd15` | survived, 542 cases not checked | 152 / 54 |  |  |
| t2_pe_spw_020 | pe_spw.v:233 | SDL | `delete 'rflag <= 1'b0;'` | survived, 542 cases not checked | 152 / 54 |  |  |
| t2_pe_spw_029 | pe_spw.v:272 | SDL | `delete 'null_sent <= 1'b0;'` | survived, 542 cases not checked | 152 / 54 |  |  |
| t2_pe_spw_034 | pe_spw.v:197 | CONST | `2'b00 -> 2'b01` | survived, 503 cases not checked | 68 / 177 |  |  |
| t2_pe_spw_042 | pe_spw.v:412 | UOD | `drop !` | survived, 542 cases not checked | 152 / 54 |  |  |
| t1_pe_fifo_000 | pe_fifo.v:32 | CONST | `8'd0 -> 8'd255` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_fifo_006 | pe_fifo.v:34 | CONST | `8'd0 -> 8'd255` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_fifo_011 | pe_fifo.v:35 | CONST | `8'd0 -> 8'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_fifo_014 | pe_fifo.v:32 | CONST | `8'd0 -> 8'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_fifo_017 | pe_fifo.v:33 | CONST | `8'd0 -> 8'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_fifo_029 | pe_fifo.v:33 | CONST | `8'd0 -> 8'd255` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_fifo_032 | pe_fifo.v:34 | CONST | `8'd0 -> 8'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_fifo_036 | pe_fifo.v:35 | CONST | `8'd0 -> 8'd255` | survived, 507 cases not checked | 236 / 5 |  |  |
| t1_pe_mbist_007 | pe_mbist.v:128 | CONST | `3'd0 -> 3'd7` | survived, 502 cases not checked | 243 / 3 |  |  |
| t1_pe_mbist_010 | pe_mbist.v:129 | CONST | `3'd5 -> 3'd6` | survived, 502 cases not checked | 243 / 3 |  |  |
| t1_pe_mbist_011 | pe_mbist.v:131 | AOR | `- -> +` | survived | 190 / 558 | gap | 감염 case 21개를 모두 변이를 넣고 실행했고 모두 통과했습니다. MBIST 의 원소, 연산 순서나 배경 패턴이 바뀌지만, 결함이 없는 SRAM 모델에서는 쓰고 읽는 값이 같아 통과합니다. 이 변화만 드러내는 결함을 넣는 case 가 없습니다. |
| t1_pe_mbist_015 | pe_mbist.v:129 | CONST | `3'd5 -> 3'd4` | survived, 502 cases not checked | 243 / 3 |  |  |
| t1_pe_mbist_019 | pe_mbist.v:131 | ROR | `== -> !=` | survived, 502 cases not checked | 243 / 3 |  |  |
| t1_pe_mbist_022 | pe_mbist.v:131 | CONST | `3'd1 -> 3'd0` | survived | 190 / 558 | gap | 감염 case 21개를 모두 변이를 넣고 실행했고 모두 통과했습니다. MBIST 의 원소, 연산 순서나 배경 패턴이 바뀌지만, 결함이 없는 SRAM 모델에서는 쓰고 읽는 값이 같아 통과합니다. 이 변화만 드러내는 결함을 넣는 case 가 없습니다. |
| t1_pe_mbist_025 | pe_mbist.v:131 | CONST | `3'd1 -> 3'd2` | survived | 190 / 558 | gap | 감염 case 21개를 모두 변이를 넣고 실행했고 모두 통과했습니다. MBIST 의 원소, 연산 순서나 배경 패턴이 바뀌지만, 결함이 없는 SRAM 모델에서는 쓰고 읽는 값이 같아 통과합니다. 이 변화만 드러내는 결함을 넣는 case 가 없습니다. |
| t2_pe_mbist_005 | pe_mbist.v:162 | SDL | `delete 'addr <= 10'd0;'` | survived | 190 / 558 | gap | 감염 case 21개를 모두 변이를 넣고 실행했고 모두 통과했습니다. MBIST 의 원소, 연산 순서나 배경 패턴이 바뀌지만, 결함이 없는 SRAM 모델에서는 쓰고 읽는 값이 같아 통과합니다. 이 변화만 드러내는 결함을 넣는 case 가 없습니다. |
| t2_pe_mbist_011 | pe_mbist.v:146 | LOR | `&& -> \|\|` | survived, 502 cases not checked | 243 / 3 |  |  |
| t1_project_001 | project.v:685 | CONST | `6'd0 -> 6'd1` | equivalent | 236 / 5 | formal |  |
| t1_project_004 | project.v:685 | CONST | `6'd0 -> 6'd63` | equivalent | 236 / 5 | formal |  |
| t2_project_001 | project.v:507 | IDX | `2 -> 1` | survived | 182 / 566 | unreached | 748 case 모두 미감염: core1 run 벡터에서 go[3:2] 와 go[2:1] 이 다른 순간이 없습니다. |
| t2_project_003 | project.v:557 | CONST | `1'b0 -> 1'b1` | equivalent | 236 / 5 | formal |  |
| t2_project_006 | project.v:1074 | LOR | `\|\| -> &&` | survived, 507 cases not checked | 236 / 5 |  |  |
| t2_project_013 | project.v:707 | SDL | `delete 'steal_s <= 1'b0;'` | survived, 492 cases not checked | 222 / 34 |  |  |
| t2_project_015 | project.v:555 | CONST | `1'b0 -> 1'b1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t3_project_001 | project.v:243 | LOR | `&& -> \|\|` | survived, 507 cases not checked | 236 / 5 |  |  |
| t2_pe_mbist_col_012 | pe_mbist_col.v:59 | CONST | `16'h0F0F -> 16'h0F10` | survived | 190 / 558 | gap | 감염 case 8개를 모두 변이를 넣고 실행했고 모두 통과했습니다. MBIST 의 원소, 연산 순서나 배경 패턴이 바뀌지만, 결함이 없는 SRAM 모델에서는 쓰고 읽는 값이 같아 통과합니다. 이 변화만 드러내는 결함을 넣는 case 가 없습니다. |
| t2_pe_dbg_003 | pe_dbg.v:140 | SDL | `delete 'rdata = {6'd0, inj_h};'` | survived | 228 / 520 | gap | 감염 case 44개를 모두 변이를 넣고 실행했고 모두 통과했습니다.  |
| t2_pe_dbg_004 | pe_dbg.v:144 | CONST | `4'd13 -> 4'd12` | survived, 491 cases not checked | 252 / 5 |  |  |
| t2_pe_pel_003 | pe_pel.v:160 | CONST | `17'sd0 -> 17'sd1` | survived, 540 cases not checked | 153 / 55 |  |  |
| t2_pe_dly_005 | pe_dly.v:172 | CONST | `6'd3 -> 6'd4` | survived, 542 cases not checked | 151 / 55 |  |  |
| t2_pe_dly_008 | pe_dly.v:151 | CONST | `1'b0 -> 1'b1` | survived, 542 cases not checked | 151 / 55 |  |  |
| t3_pe_hart_regs_002 | pe_hart_regs.v:54 | CONST | `3'd0 -> 3'd1` | survived, 507 cases not checked | 236 / 5 |  |  |
| t3_pe_ffmem_000 | pe_ffmem.v:32 | UOD | `drop !` | survived | 182 / 566 | equivalent | pe_ffmem 은 칩 어디에서도 인스턴스되지 않습니다(src 에 인스턴스 없음, 파일 목록에만 있음). 변이가 칩 동작을 바꿀 수 없습니다. |
| t3_pe_ffmem_001 | pe_ffmem.v:33 | SDL | `delete 'word <= wdata;'` | survived | 182 / 566 | equivalent | pe_ffmem 은 칩 어디에서도 인스턴스되지 않습니다(src 에 인스턴스 없음, 파일 목록에만 있음). 변이가 칩 동작을 바꿀 수 없습니다. |
| t3_pe_ffmem_002 | pe_ffmem.v:32 | CONST | `1'b0 -> 1'b1` | survived | 182 / 566 | equivalent | pe_ffmem 은 칩 어디에서도 인스턴스되지 않습니다(src 에 인스턴스 없음, 파일 목록에만 있음). 변이가 칩 동작을 바꿀 수 없습니다. |

