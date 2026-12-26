### By module

| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pe_pblock | 600 | 1 | 524 | 19 | 5 | 70 | 87.5 % | 88.2 % |
| pe_core | 150 | 0 | 122 | 13 | 1 | 27 | 81.3 % | 81.9 % |
| pe_sym | 150 | 0 | 132 | 0 | 4 | 14 | 88.0 % | 90.4 % |
| pe_hostif | 130 | 0 | 102 | 4 | 0 | 28 | 78.5 % | 78.5 % |
| project | 100 | 0 | 45 | 2 | 4 | 51 | 45.0 % | 46.9 % |
| pe_frule | 80 | 0 | 69 | 0 | 0 | 11 | 86.2 % | 86.2 % |
| pe_shm | 80 | 0 | 68 | 0 | 0 | 12 | 85.0 % | 85.0 % |
| pe_mbist | 50 | 0 | 43 | 7 | 0 | 7 | 86.0 % | 86.0 % |
| pe_dly | 40 | 0 | 26 | 1 | 2 | 12 | 65.0 % | 68.4 % |
| pe_pel | 40 | 0 | 34 | 0 | 0 | 6 | 85.0 % | 85.0 % |
| pe_pulse | 40 | 0 | 36 | 0 | 0 | 4 | 90.0 % | 90.0 % |
| pe_capture | 30 | 0 | 25 | 0 | 0 | 5 | 83.3 % | 83.3 % |
| pe_dbg | 30 | 0 | 25 | 1 | 0 | 5 | 83.3 % | 83.3 % |
| pe_mbist_col | 30 | 0 | 28 | 0 | 0 | 2 | 93.3 % | 93.3 % |
| pe_tickgen | 20 | 0 | 18 | 0 | 0 | 2 | 90.0 % | 90.0 % |
| pe_fifo | 15 | 0 | 13 | 2 | 0 | 2 | 86.7 % | 86.7 % |
| pe_hart_regs | 15 | 0 | 13 | 1 | 0 | 2 | 86.7 % | 86.7 % |
| pe_pad | 15 | 0 | 14 | 0 | 0 | 1 | 93.3 % | 93.3 % |
| pe_rf | 10 | 0 | 9 | 0 | 0 | 1 | 90.0 % | 90.0 % |
| pe_dly_line | 5 | 0 | 4 | 0 | 1 | 0 | 80.0 % | 100.0 % |
| pe_ffmem | 5 | 0 | 0 | 0 | 1 | 4 | 0.0 % | 0.0 % |
| pe_progmem1k | 5 | 0 | 5 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_progmem | 5 | 0 | 4 | 0 | 1 | 0 | 80.0 % | 100.0 % |
| pe_sram512bm | 4 | 0 | 4 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_dly_chain | 3 | 1 | 2 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| **total** | 1652 | 2 | 1365 | 50 | 19 | 266 | 82.7 % | 83.7 % |

### By operator

| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AOR | 81 | 0 | 72 | 0 | 3 | 6 | 88.9 % | 92.3 % |
| BOR | 59 | 0 | 52 | 0 | 0 | 7 | 88.1 % | 88.1 % |
| COND | 185 | 0 | 167 | 6 | 2 | 16 | 90.3 % | 91.3 % |
| CONST | 312 | 0 | 222 | 7 | 7 | 83 | 71.2 % | 72.8 % |
| IDX | 226 | 1 | 173 | 4 | 2 | 50 | 76.9 % | 77.6 % |
| LOR | 161 | 0 | 132 | 12 | 1 | 28 | 82.0 % | 82.5 % |
| ROR | 148 | 0 | 132 | 3 | 4 | 12 | 89.2 % | 91.7 % |
| SDL | 298 | 1 | 247 | 9 | 0 | 50 | 83.2 % | 83.2 % |
| SOR | 16 | 0 | 15 | 0 | 0 | 1 | 93.8 % | 93.8 % |
| UOD | 166 | 0 | 153 | 9 | 0 | 13 | 92.2 % | 92.2 % |
| **total** | 1652 | 2 | 1365 | 50 | 19 | 266 | 82.7 % | 83.7 % |

Mutant and test case pairs: 234867 simulated with the mutant in place, 187836 passed by a shadow or the weak run (the mutant could not change that case).

### Mutants not killed (285)

| id | file:line | operator | change | verdict | cases run / by shadow | class | note |
|---|---|---|---|---|---|---|---|
| pe_pblock_015 | pe_pblock.v:1300 | SDL | `delete 'midmin <= 8'd0;'` | survived, 1009 cases not checked | 348 / 16 |  |  |
| pe_pblock_031 | pe_pblock.v:1246 | LOR | `\|\| -> &&` | survived, 13 cases not checked | 346 / 1014 |  |  |
| pe_pblock_037 | pe_pblock.v:1649 | SDL | `delete 's_l <= 2'd0;'` | survived, 2 cases not checked | 224 / 1147 |  |  |
| pe_pblock_058 | pe_pblock.v:1217 | IDX | `12 -> 11` | survived, 2 cases not checked | 347 / 1024 |  |  |
| pe_pblock_059 | pe_pblock.v:1942 | CONST | `16'd0 -> 16'd1` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_067 | pe_pblock.v:413 | AOR | `- -> +` | equivalent | 224 / 1149 | formal |  |
| pe_pblock_068 | pe_pblock.v:2000 | IDX | `1 -> 0` | survived, 21 cases not checked | 224 / 1128 |  |  |
| pe_pblock_073 | pe_pblock.v:1182 | CONST | `7'd0 -> 7'd1` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_090 | pe_pblock.v:1907 | UOD | `drop !` | survived, 16 cases not checked | 346 / 1011 |  |  |
| pe_pblock_111 | pe_pblock.v:1298 | SDL | `delete 'ecnt <= 8'd0;'` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_119 | pe_pblock.v:1481 | CONST | `1'b0 -> 1'b1` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_122 | pe_pblock.v:1340 | SDL | `delete 'c_cnt <= 4'd0;'` | survived, 72 cases not checked | 224 / 1077 |  |  |
| pe_pblock_124 | pe_pblock.v:1190 | ROR | `>= -> >` | survived, 59 cases not checked | 224 / 1090 |  |  |
| pe_pblock_125 | pe_pblock.v:1270 | IDX | `4 -> 3` | survived, 24 cases not checked | 347 / 1002 |  |  |
| pe_pblock_136 | pe_pblock.v:1078 | LOR | `&& -> \|\|` | survived, 1022 cases not checked | 346 / 5 |  |  |
| pe_pblock_138 | pe_pblock.v:1480 | CONST | `3'd0 -> 3'd7` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_149 | pe_pblock.v:1810 | CONST | `8'd0 -> 8'd1` | survived, 988 cases not checked | 348 / 37 |  |  |
| pe_pblock_155 | pe_pblock.v:2006 | IDX | `6 -> 5` | survived, 13 cases not checked | 224 / 1136 |  |  |
| pe_pblock_164 | pe_pblock.v:1489 | SDL | `delete 'tflush <= 1'b0;'` | survived, 988 cases not checked | 348 / 37 |  |  |
| pe_pblock_172 | pe_pblock.v:1642 | CONST | `1'b0 -> 1'b1` | survived, 41 cases not checked | 224 / 1108 |  |  |
| pe_pblock_175 | pe_pblock.v:1166 | IDX | `15 -> 14` | survived, 1 cases not checked | 224 / 1148 |  |  |
| pe_pblock_176 | pe_pblock.v:1327 | COND | `(v_lo2) -> !(v_lo2)` | survived, 1002 cases not checked | 350 / 21 |  |  |
| pe_pblock_178 | pe_pblock.v:1956 | SOR | `>> -> <<` | survived, 59 cases not checked | 224 / 1090 |  |  |
| pe_pblock_193 | pe_pblock.v:1738 | CONST | `1'b0 -> 1'b1` | survived, 785 cases not checked | 346 / 242 |  |  |
| pe_pblock_194 | pe_pblock.v:1167 | AOR | `- -> +` | survived, 1 cases not checked | 224 / 1148 |  |  |
| pe_pblock_204 | pe_pblock.v:1922 | CONST | `4'd8 -> 4'd9` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_219 | pe_pblock.v:1088 | AOR | `+ -> -` | survived, 17 cases not checked | 224 / 1132 |  |  |
| pe_pblock_225 | pe_pblock.v:943 | BOR | `^ -> \|` | survived, 23 cases not checked | 224 / 1126 |  |  |
| pe_pblock_226 | pe_pblock.v:1808 | SDL | `delete 'cres <= 32'd0;'` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_233 | pe_pblock.v:1070 | LOR | `&& -> \|\|` | survived, 1022 cases not checked | 346 / 5 |  |  |
| pe_pblock_249 | pe_pblock.v:1959 | CONST | `1'b1 -> 1'b0` | survived, 52 cases not checked | 224 / 1097 |  |  |
| pe_pblock_262 | pe_pblock.v:1960 | UOD | `drop !` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_267 | pe_pblock.v:827 | COND | `(act) -> !(act)` | equivalent | 224 / 1072 | formal |  |
| pe_pblock_279 | pe_pblock.v:1168 | CONST | `15'd0 -> 15'd32767` | survived, 1 cases not checked | 224 / 1148 |  |  |
| pe_pblock_289 | pe_pblock.v:1701 | IDX | `6 -> 5` | survived, 33 cases not checked | 347 / 993 |  |  |
| pe_pblock_291 | pe_pblock.v:868 | CONST | `6'd0 -> 6'd63` | equivalent | 224 / 88 | formal |  |
| pe_pblock_297 | pe_pblock.v:1355 | IDX | `15 -> 14` | survived, 2 cases not checked | 224 / 1147 |  |  |
| pe_pblock_308 | pe_pblock.v:1918 | COND | `(llan) -> !(llan)` | survived, 1012 cases not checked | 350 / 11 |  |  |
| pe_pblock_316 | pe_pblock.v:1356 | CONST | `5'd0 -> 5'd1` | survived, 2 cases not checked | 224 / 1147 |  |  |
| pe_pblock_328 | pe_pblock.v:1683 | LOR | `&& -> \|\|` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_333 | pe_pblock.v:1351 | SDL | `delete 'e_hs <= 16'd0;'` | survived, 1010 cases not checked | 346 / 17 |  |  |
| pe_pblock_343 | pe_pblock.v:1187 | COND | `(c_m1) -> !(c_m1)` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_349 | pe_pblock.v:1362 | UOD | `drop !` | survived, 2 cases not checked | 224 / 1147 |  |  |
| pe_pblock_363 | pe_pblock.v:1941 | CONST | `32'd0 -> 32'd4294967295` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_366 | pe_pblock.v:1144 | BOR | `^ -> \|` | survived | 224 / 1149 |  |  |
| pe_pblock_373 | pe_pblock.v:1482 | CONST | `2'd0 -> 2'd1` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_375 | pe_pblock.v:1239 | COND | `(rx_b[22]) -> !(rx_b[22])` | survived, 1008 cases not checked | 346 / 19 |  |  |
| pe_pblock_386 | pe_pblock.v:2004 | UOD | `drop !` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_388 | pe_pblock.v:833 | CONST | `16'd0 -> 16'd65535` | equivalent | 224 / 30 | formal |  |
| pe_pblock_403 | pe_pblock.v:849 | CONST | `4'd0 -> 4'd1` | equivalent | 224 / 30 | formal |  |
| pe_pblock_432 | pe_pblock.v:325 | IDX | `4 -> 3` | survived | 224 / 1149 |  |  |
| pe_pblock_441 | pe_pblock.v:612 | SDL | `delete 'nx_rrep = rrep;'` | survived, 1022 cases not checked | 346 / 5 |  |  |
| pe_pblock_442 | pe_pblock.v:330 | IDX | `3 -> 2` | survived, 1022 cases not checked | 346 / 5 |  |  |
| pe_pblock_446 | pe_pblock.v:1163 | AOR | `+ -> -` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_454 | pe_pblock.v:1328 | UOD | `drop !` | survived, 1002 cases not checked | 350 / 21 |  |  |
| pe_pblock_463 | pe_pblock.v:1181 | ROR | `>= -> >` | survived, 5 cases not checked | 224 / 1144 |  |  |
| pe_pblock_464 | pe_pblock.v:1803 | UOD | `drop !` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_465 | pe_pblock.v:1127 | LOR | `\|\| -> &&` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_468 | pe_pblock.v:1143 | BOR | `^ -> \|` | survived | 224 / 1149 |  |  |
| pe_pblock_488 | pe_pblock.v:1089 | ROR | `== -> !=` | survived, 17 cases not checked | 224 / 1132 |  |  |
| pe_pblock_491 | pe_pblock.v:1434 | IDX | `2 -> 1` | survived, 8 cases not checked | 224 / 1141 |  |  |
| pe_pblock_494 | pe_pblock.v:1648 | CONST | `1'b0 -> 1'b1` | survived, 2 cases not checked | 224 / 1147 |  |  |
| pe_pblock_506 | pe_pblock.v:1968 | AOR | `- -> +` | survived, 52 cases not checked | 224 / 1097 |  |  |
| pe_pblock_507 | pe_pblock.v:565 | CONST | `10'd0 -> 10'd1` | survived, 988 cases not checked | 348 / 37 |  |  |
| pe_pblock_513 | pe_pblock.v:1646 | CONST | `3'd0 -> 3'd1` | survived, 2 cases not checked | 224 / 1147 |  |  |
| pe_pblock_531 | pe_pblock.v:1647 | LOR | `&& -> \|\|` | survived, 2 cases not checked | 224 / 1147 |  |  |
| pe_pblock_550 | pe_pblock.v:1919 | IDX | `6 -> 5` | survived | 224 / 1149 |  |  |
| pe_pblock_551 | pe_pblock.v:1966 | LOR | `&& -> \|\|` | survived, 52 cases not checked | 224 / 1097 |  |  |
| pe_pblock_557 | pe_pblock.v:1636 | CONST | `1'b0 -> 1'b1` | survived, 27 cases not checked | 224 / 1122 |  |  |
| pe_pblock_571 | pe_pblock.v:1672 | LOR | `&& -> \|\|` | survived, 119 cases not checked | 224 / 1030 |  |  |
| pe_pblock_572 | pe_pblock.v:715 | UOD | `drop !` | survived, 1011 cases not checked | 350 / 12 |  |  |
| pe_pblock_576 | pe_pblock.v:1372 | CONST | `8'd0 -> 8'd255` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_580 | pe_pblock.v:1453 | CONST | `4'd0 -> 4'd1` | survived, 28 cases not checked | 224 / 1121 |  |  |
| pe_pblock_584 | pe_pblock.v:1092 | SDL | `delete 'spmh <= 8'd0;'` | survived, 1011 cases not checked | 346 / 16 |  |  |
| pe_pblock_591 | pe_pblock.v:1979 | CONST | `3'd0 -> 3'd7` | survived, 48 cases not checked | 224 / 1101 |  |  |
| pe_core_006 | pe_core.v:485 | CONST | `7'd0 -> 7'd1` | survived, 108 cases not checked | 358 / 907 |  |  |
| pe_core_008 | pe_core.v:1121 | LOR | `&& -> \|\|` | survived, 987 cases not checked | 356 / 30 |  |  |
| pe_core_010 | pe_core.v:882 | IDX | `6 -> 5` | survived, 958 cases not checked | 356 / 59 |  |  |
| pe_core_019 | pe_core.v:481 | IDX | `7 -> 6` | survived, 53 cases not checked | 358 / 962 |  |  |
| pe_core_024 | pe_core.v:687 | CONST | `1'b1 -> 1'b0` | survived, 213 cases not checked | 362 / 798 |  |  |
| pe_core_028 | pe_core.v:721 | CONST | `8'd0 -> 8'd255` | survived, 107 cases not checked | 360 / 906 |  |  |
| pe_core_033 | pe_core.v:1041 | LOR | `&& -> \|\|` | survived, 976 cases not checked | 356 / 41 |  |  |
| pe_core_035 | pe_core.v:649 | SDL | `delete 'z_d = 1'b1;'` | survived, 80 cases not checked | 358 / 935 |  |  |
| pe_core_038 | pe_core.v:1108 | IDX | `4 -> 3` | survived, 946 cases not checked | 356 / 71 |  |  |
| pe_core_039 | pe_core.v:1034 | CONST | `8'd0 -> 8'd255` | survived, 976 cases not checked | 356 / 41 |  |  |
| pe_core_051 | pe_core.v:683 | CONST | `1'b1 -> 1'b0` | survived, 245 cases not checked | 361 / 767 |  |  |
| pe_core_053 | pe_core.v:728 | SDL | `delete 'z_d = 1'b0;'` | survived, 199 cases not checked | 361 / 813 |  |  |
| pe_core_071 | pe_core.v:618 | IDX | `11 -> 10` | survived, 544 cases not checked | 358 / 471 |  |  |
| pe_core_078 | pe_core.v:423 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| pe_core_080 | pe_core.v:627 | CONST | `7'd0 -> 7'd127` | survived, 426 cases not checked | 360 / 587 |  |  |
| pe_core_090 | pe_core.v:880 | UOD | `drop !` | survived, 976 cases not checked | 356 / 41 |  |  |
| pe_core_099 | pe_core.v:885 | IDX | `0 -> 1` | equivalent | 296 / 1042 | formal |  |
| pe_core_105 | pe_core.v:237 | COND | `(slot) -> !(slot)` | survived, 764 cases not checked | 358 / 251 |  |  |
| pe_core_109 | pe_core.v:1106 | IDX | `8 -> 7` | survived, 987 cases not checked | 356 / 30 |  |  |
| pe_core_110 | pe_core.v:884 | LOR | `&& -> \|\|` | survived, 987 cases not checked | 356 / 30 |  |  |
| pe_core_111 | pe_core.v:619 | SDL | `delete 'frz_d = 1'b0;'` | survived, 544 cases not checked | 358 / 471 |  |  |
| pe_core_115 | pe_core.v:679 | COND | `(ins[10]) -> !(ins[10])` | survived, 130 cases not checked | 358 / 885 |  |  |
| pe_core_124 | pe_core.v:562 | BOR | `\| -> &` | survived, 398 cases not checked | 360 / 615 |  |  |
| pe_core_127 | pe_core.v:973 | SDL | `delete 'oeB_n = hp_oe;'` | survived, 4 cases not checked | 296 / 1073 |  |  |
| pe_core_137 | pe_core.v:985 | ROR | `== -> !=` | survived | 357 / 1016 |  |  |
| pe_core_139 | pe_core.v:901 | IDX | `6 -> 5` | survived, 958 cases not checked | 356 / 59 |  |  |
| pe_core_141 | pe_core.v:373 | ROR | `== -> !=` | survived, 976 cases not checked | 356 / 41 |  |  |
| pe_core_147 | pe_core.v:1062 | CONST | `1'b0 -> 1'b1` | survived, 976 cases not checked | 356 / 41 |  |  |
| pe_sym_001 | pe_sym.v:308 | LOR | `&& -> \|\|` | survived, 28 cases not checked | 347 / 998 |  |  |
| pe_sym_002 | pe_sym.v:316 | CONST | `1'b0 -> 1'b1` | survived | 348 / 1025 |  |  |
| pe_sym_003 | pe_sym.v:372 | CONST | `1'b0 -> 1'b1` | survived, 6 cases not checked | 225 / 1142 |  |  |
| pe_sym_007 | pe_sym.v:277 | SDL | `delete 'm_v <= 1'b0;'` | survived, 1002 cases not checked | 347 / 24 |  |  |
| pe_sym_008 | pe_sym.v:244 | ROR | `< -> <=` | equivalent | 225 / 1148 | formal |  |
| pe_sym_027 | pe_sym.v:192 | ROR | `> -> >=` | equivalent | 225 / 37 | formal |  |
| pe_sym_032 | pe_sym.v:442 | SDL | `delete 'x_rd = lenb;'` | survived, 54 cases not checked | 347 / 972 |  |  |
| pe_sym_053 | pe_sym.v:377 | CONST | `10'd0 -> 10'd1023` | survived, 27 cases not checked | 225 / 1121 |  |  |
| pe_sym_080 | pe_sym.v:251 | LOR | `&& -> \|\|` | survived, 27 cases not checked | 347 / 999 |  |  |
| pe_sym_085 | pe_sym.v:315 | CONST | `1'b0 -> 1'b1` | survived | 348 / 1025 |  |  |
| pe_sym_090 | pe_sym.v:443 | SDL | `delete 'x_rd = tql;'` | survived, 40 cases not checked | 347 / 986 |  |  |
| pe_sym_098 | pe_sym.v:241 | IDX | `4 -> 3` | survived | 225 / 1148 |  |  |
| pe_sym_111 | pe_sym.v:245 | ROR | `< -> <=` | equivalent | 225 / 1148 | formal |  |
| pe_sym_118 | pe_sym.v:292 | ROR | `== -> !=` | survived, 18 cases not checked | 347 / 1008 |  |  |
| pe_sym_124 | pe_sym.v:261 | IDX | `1 -> 0` | survived, 1014 cases not checked | 347 / 12 |  |  |
| pe_sym_142 | pe_sym.v:310 | LOR | `&& -> \|\|` | survived, 28 cases not checked | 347 / 998 |  |  |
| pe_sym_145 | pe_sym.v:190 | ROR | `< -> <=` | equivalent | 225 / 37 | formal |  |
| pe_sym_146 | pe_sym.v:351 | SDL | `delete 'sy_v <= 1'b0;'` | survived, 1003 cases not checked | 347 / 23 |  |  |
| pe_hostif_001 | pe_hostif.v:396 | CONST | `8'h00 -> 8'hff` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_003 | pe_hostif.v:436 | SDL | `delete 'cap_tedge <= 5'd0;'` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_018 | pe_hostif.v:425 | CONST | `10'd0 -> 10'd1023` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_023 | pe_hostif.v:430 | SDL | `delete 'cap_mask <= 8'hFF;'` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_025 | pe_hostif.v:312 | LOR | `&& -> \|\|` | survived, 972 cases not checked | 359 / 42 |  |  |
| pe_hostif_029 | pe_hostif.v:579 | IDX | `7 -> 6` | survived, 24 cases not checked | 364 / 985 |  |  |
| pe_hostif_031 | pe_hostif.v:457 | SDL | `delete 'rx_cancel_r <= 1'b0;'` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_037 | pe_hostif.v:441 | CONST | `8'd0 -> 8'd1` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_042 | pe_hostif.v:327 | ROR | `== -> !=` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_057 | pe_hostif.v:393 | IDX | `7 -> 6` | survived, 40 cases not checked | 365 / 968 |  |  |
| pe_hostif_059 | pe_hostif.v:556 | CONST | `2'b0 -> 2'b11` | survived, 389 cases not checked | 362 / 622 |  |  |
| pe_hostif_061 | pe_hostif.v:453 | SDL | `delete 'eth_start_r <= 1'b0;'` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_062 | pe_hostif.v:633 | SDL | `delete 'state <= S_ERXS_HI;'` | survived, 40 cases not checked | 365 / 968 |  |  |
| pe_hostif_063 | pe_hostif.v:434 | CONST | `8'd0 -> 8'd255` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_070 | pe_hostif.v:577 | IDX | `3 -> 2` | survived, 24 cases not checked | 364 / 985 |  |  |
| pe_hostif_071 | pe_hostif.v:435 | SDL | `delete 'cap_tval <= 8'd0;'` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_076 | pe_hostif.v:427 | SDL | `delete 'cmdf <= 1'b0;'` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_078 | pe_hostif.v:620 | ROR | `<= -> <` | survived, 21 cases not checked | 364 / 988 |  |  |
| pe_hostif_090 | pe_hostif.v:596 | COND | `(cap_rdeep) -> !(cap_rdeep)` | survived, 67 cases not checked | 365 / 941 |  |  |
| pe_hostif_091 | pe_hostif.v:375 | IDX | `8 -> 7` | survived, 719 cases not checked | 359 / 295 |  |  |
| pe_hostif_100 | pe_hostif.v:410 | CONST | `8'd0 -> 8'd1` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_110 | pe_hostif.v:377 | IDX | `7 -> 6` | survived, 28 cases not checked | 362 / 983 |  |  |
| pe_hostif_114 | pe_hostif.v:440 | CONST | `4'd0 -> 4'd1` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_115 | pe_hostif.v:432 | SDL | `delete 'cap_deep <= 1'b0;'` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_117 | pe_hostif.v:402 | CONST | `3'd0 -> 3'd1` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_119 | pe_hostif.v:444 | IDX | `1 -> 0` | survived, 973 cases not checked | 359 / 41 |  |  |
| pe_hostif_121 | pe_hostif.v:359 | LOR | `&& -> \|\|` | survived, 972 cases not checked | 359 / 42 |  |  |
| pe_hostif_124 | pe_hostif.v:341 | COND | `(cap_rdeep) -> !(cap_rdeep)` | survived, 12 cases not checked | 364 / 997 |  |  |
| project_004 | project.v:946 | CONST | `6'd0 -> 6'd63` | equivalent | 296 / 61 | formal |  |
| project_006 | project.v:451 | BOR | `^ -> \|` | survived | 296 / 1077 |  |  |
| project_008 | project.v:272 | UOD | `drop !` | survived, 508 cases not checked | 358 / 507 |  |  |
| project_009 | project.v:643 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_010 | project.v:252 | COND | `(pel_arm0) -> !(pel_arm0)` | survived, 962 cases not checked | 356 / 55 |  |  |
| project_013 | project.v:937 | LOR | `&& -> \|\|` | survived, 430 cases not checked | 360 / 583 |  |  |
| project_014 | project.v:1119 | IDX | `2 -> 1` | survived, 6 cases not checked | 296 / 1071 |  |  |
| project_015 | project.v:330 | CONST | `16'd0 -> 16'd65535` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_016 | project.v:833 | CONST | `4'd0 -> 4'd15` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_017 | project.v:619 | CONST | `6'd0 -> 6'd1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_019 | project.v:620 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_023 | project.v:968 | COND | `(soft_rst) -> !(soft_rst)` | survived, 976 cases not checked | 356 / 41 |  |  |
| project_024 | project.v:894 | CONST | `3'b100 -> 3'b011` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_027 | project.v:1149 | IDX | `5 -> 4` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_029 | project.v:268 | ROR | `!= -> ==` | survived, 937 cases not checked | 357 / 79 |  |  |
| project_030 | project.v:254 | COND | `(pel_arm0) -> !(pel_arm0)` | survived, 962 cases not checked | 356 / 55 |  |  |
| project_031 | project.v:538 | IDX | `0 -> 1` | survived | 296 / 1077 |  |  |
| project_035 | project.v:905 | IDX | `1 -> 0` | survived, 7 cases not checked | 296 / 1070 |  |  |
| project_038 | project.v:940 | CONST | `9'd0 -> 9'd1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_039 | project.v:329 | IDX | `0 -> 1` | survived, 7 cases not checked | 296 / 1070 |  |  |
| project_040 | project.v:209 | LOR | `&& -> \|\|` | survived, 976 cases not checked | 356 / 41 |  |  |
| project_041 | project.v:992 | COND | `(su_rxend) -> !(su_rxend)` | survived, 976 cases not checked | 356 / 41 |  |  |
| project_042 | project.v:931 | LOR | `&& -> \|\|` | survived, 976 cases not checked | 356 / 41 |  |  |
| project_043 | project.v:844 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_044 | project.v:807 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_045 | project.v:360 | IDX | `0 -> 1` | survived, 7 cases not checked | 296 / 1070 |  |  |
| project_046 | project.v:835 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_047 | project.v:202 | COND | `(lm_rx) -> !(lm_rx)` | survived, 976 cases not checked | 356 / 41 |  |  |
| project_049 | project.v:906 | IDX | `1 -> 0` | survived, 7 cases not checked | 296 / 1070 |  |  |
| project_050 | project.v:361 | IDX | `0 -> 1` | survived, 7 cases not checked | 296 / 1070 |  |  |
| project_051 | project.v:612 | CONST | `8'd0 -> 8'd255` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_052 | project.v:228 | LOR | `&& -> \|\|` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_055 | project.v:958 | IDX | `8 -> 7` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_056 | project.v:784 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_058 | project.v:618 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_059 | project.v:984 | SDL | `delete 'su_rxdone <= 1'b0;'` | survived, 975 cases not checked | 356 / 42 |  |  |
| project_060 | project.v:513 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_064 | project.v:838 | CONST | `16'd0 -> 16'd1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_067 | project.v:795 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_072 | project.v:815 | CONST | `1'b0 -> 1'b1` | equivalent | 296 / 61 | formal |  |
| project_075 | project.v:645 | CONST | `11'd0 -> 11'd1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_076 | project.v:637 | CONST | `1'b0 -> 1'b1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_079 | project.v:1123 | IDX | `2 -> 1` | survived, 6 cases not checked | 296 / 1071 |  |  |
| project_081 | project.v:444 | BOR | `^ -> \|` | survived | 296 / 1077 |  |  |
| project_082 | project.v:644 | CONST | `1'b0 -> 1'b1` | equivalent | 296 / 61 | formal |  |
| project_083 | project.v:273 | UOD | `drop !` | survived, 31 cases not checked | 358 / 984 |  |  |
| project_084 | project.v:979 | UOD | `drop !` | survived, 976 cases not checked | 356 / 41 |  |  |
| project_085 | project.v:988 | COND | `(rx_void) -> !(rx_void)` | survived, 976 cases not checked | 356 / 41 |  |  |
| project_089 | project.v:358 | IDX | `0 -> 1` | survived, 7 cases not checked | 296 / 1070 |  |  |
| project_091 | project.v:1124 | IDX | `0 -> 1` | survived, 987 cases not checked | 356 / 30 |  |  |
| project_092 | project.v:377 | IDX | `3 -> 2` | survived, 5 cases not checked | 357 / 1011 |  |  |
| project_093 | project.v:274 | UOD | `drop !` | survived, 976 cases not checked | 356 / 41 |  |  |
| project_095 | project.v:378 | IDX | `3 -> 2` | survived, 5 cases not checked | 357 / 1011 |  |  |
| project_097 | project.v:1195 | COND | `(hcore) -> !(hcore)` | survived, 92 cases not checked | 296 / 985 |  |  |
| project_098 | project.v:233 | LOR | `&& -> \|\|` | equivalent | 296 / 61 | formal |  |
| pe_frule_001 | pe_frule.v:185 | SDL | `delete 'dn <= 4'd0;'` | survived, 982 cases not checked | 347 / 44 |  |  |
| pe_frule_010 | pe_frule.v:194 | SDL | `delete 'okv <= 4'hF;'` | survived, 113 cases not checked | 225 / 1035 |  |  |
| pe_frule_016 | pe_frule.v:186 | SDL | `delete 'okv <= 4'hF;'` | survived, 982 cases not checked | 347 / 44 |  |  |
| pe_frule_021 | pe_frule.v:190 | SDL | `delete 'lcnt <= 8'd0;'` | survived, 982 cases not checked | 347 / 44 |  |  |
| pe_frule_022 | pe_frule.v:187 | SDL | `delete 'ok1 <= 4'hF;'` | survived, 982 cases not checked | 347 / 44 |  |  |
| pe_frule_026 | pe_frule.v:180 | CONST | `4'hF -> 4'h0` | survived, 1003 cases not checked | 347 / 23 |  |  |
| pe_frule_039 | pe_frule.v:182 | CONST | `4'd0 -> 4'd15` | survived, 1003 cases not checked | 347 / 23 |  |  |
| pe_frule_043 | pe_frule.v:193 | SDL | `delete 'dn <= 4'd0;'` | survived, 113 cases not checked | 225 / 1035 |  |  |
| pe_frule_055 | pe_frule.v:179 | CONST | `4'hF -> 4'h0` | survived, 1003 cases not checked | 347 / 23 |  |  |
| pe_frule_059 | pe_frule.v:195 | SDL | `delete 'ok1 <= 4'hF;'` | survived, 113 cases not checked | 225 / 1035 |  |  |
| pe_frule_071 | pe_frule.v:181 | CONST | `1'b0 -> 1'b1` | survived, 1003 cases not checked | 347 / 23 |  |  |
| pe_shm_000 | pe_shm.v:183 | SDL | `delete 's_men = 1'b0;'` | survived, 962 cases not checked | 381 / 30 |  |  |
| pe_shm_004 | pe_shm.v:352 | IDX | `1 -> 0` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_shm_017 | pe_shm.v:185 | CONST | `9'd0 -> 9'd511` | survived, 962 cases not checked | 381 / 30 |  |  |
| pe_shm_023 | pe_shm.v:274 | CONST | `6'd0 -> 6'd63` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_shm_029 | pe_shm.v:346 | SDL | `delete 'a0 <= a0_n;'` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_shm_037 | pe_shm.v:263 | AOR | `+ -> -` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_shm_041 | pe_shm.v:265 | AOR | `- -> +` | survived, 54 cases not checked | 385 / 934 |  |  |
| pe_shm_047 | pe_shm.v:275 | CONST | `16'd0 -> 16'd1` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_shm_056 | pe_shm.v:282 | SDL | `delete 'hf_v <= 1'b0;'` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_shm_060 | pe_shm.v:119 | ROR | `!= -> ==` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_shm_069 | pe_shm.v:348 | SDL | `delete 'c1 <= c2;'` | survived, 54 cases not checked | 385 / 934 |  |  |
| pe_shm_077 | pe_shm.v:358 | CONST | `2'd2 -> 2'd3` | survived, 54 cases not checked | 385 / 934 |  |  |
| pe_mbist_005 | pe_mbist.v:200 | SDL | `delete 'st <= S_IDLE;'` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_mbist_007 | pe_mbist.v:159 | CONST | `1'b1 -> 1'b0` | survived, 9 cases not checked | 333 / 1031 |  |  |
| pe_mbist_011 | pe_mbist.v:225 | IDX | `15 -> 14` | survived, 33 cases not checked | 381 / 959 |  |  |
| pe_mbist_012 | pe_mbist.v:146 | LOR | `&& -> \|\|` | survived, 953 cases not checked | 381 / 39 |  |  |
| pe_mbist_031 | pe_mbist.v:217 | IDX | `8 -> 7` | survived, 932 cases not checked | 381 / 60 |  |  |
| pe_mbist_036 | pe_mbist.v:221 | IDX | `15 -> 14` | survived, 714 cases not checked | 381 / 278 |  |  |
| pe_mbist_040 | pe_mbist.v:196 | SDL | `delete 'func_hold[mac] <= 1'b0;'` | survived, 9 cases not checked | 333 / 1031 |  |  |
| pe_dly_000 | pe_dly.v:198 | COND | `(fine_on) -> !(fine_on)` | equivalent | 137 / 1212 | formal |  |
| pe_dly_001 | pe_dly.v:95 | SDL | `delete 'fine_q <= wdata0[6];'` | survived, 18 cases not checked | 137 / 1218 |  |  |
| pe_dly_002 | pe_dly.v:96 | ROR | `== -> !=` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_dly_003 | pe_dly.v:202 | IDX | `0 -> 1` | equivalent | 137 / 1221 | formal |  |
| pe_dly_005 | pe_dly.v:86 | CONST | `48'd0 -> 48'd1` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_dly_007 | pe_dly.v:160 | SDL | `delete 'cal_ok <= 1'b0;'` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_dly_012 | pe_dly.v:175 | IDX | `7 -> 6` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_dly_014 | pe_dly.v:146 | LOR | `&& -> \|\|` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_dly_016 | pe_dly.v:170 | SDL | `delete 'out_p <= out_in;'` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_dly_018 | pe_dly.v:92 | SDL | `delete 'fine_q <= 1'b0;'` | survived, 939 cases not checked | 381 / 53 |  |  |
| pe_dly_026 | pe_dly.v:190 | LOR | `&& -> \|\|` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_dly_028 | pe_dly.v:93 | CONST | `6'd0 -> 6'd1` | survived, 939 cases not checked | 381 / 53 |  |  |
| pe_dly_038 | pe_dly.v:144 | LOR | `&& -> \|\|` | survived, 26 cases not checked | 382 / 965 |  |  |
| pe_dly_039 | pe_dly.v:97 | ROR | `== -> !=` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_pel_002 | pe_pel.v:177 | CONST | `15'sd0 -> 15'sd32767` | survived, 493 cases not checked | 382 / 498 |  |  |
| pe_pel_004 | pe_pel.v:115 | IDX | `16 -> 15` | survived, 5 cases not checked | 137 / 1231 |  |  |
| pe_pel_018 | pe_pel.v:173 | CONST | `15'sd0 -> 15'sd32767` | survived, 616 cases not checked | 382 / 375 |  |  |
| pe_pel_027 | pe_pel.v:176 | COND | `(e_gap) -> !(e_gap)` | survived, 655 cases not checked | 382 / 336 |  |  |
| pe_pel_030 | pe_pel.v:99 | IDX | `15 -> 14` | survived, 334 cases not checked | 382 / 657 |  |  |
| pe_pel_035 | pe_pel.v:163 | SDL | `delete 'fire_pin <= 3'd0;'` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_pulse_004 | pe_pulse.v:142 | CONST | `1'b0 -> 1'b1` | survived | 226 / 1147 |  |  |
| pe_pulse_011 | pe_pulse.v:120 | CONST | `1'b0 -> 1'b1` | survived, 1004 cases not checked | 347 / 22 |  |  |
| pe_pulse_015 | pe_pulse.v:79 | IDX | `15 -> 14` | survived, 58 cases not checked | 347 / 968 |  |  |
| pe_pulse_032 | pe_pulse.v:127 | SDL | `delete 'pls <= 1'b0;'` | survived, 982 cases not checked | 347 / 44 |  |  |
| pe_capture_004 | pe_capture.v:124 | CONST | `3'd0 -> 3'd1` | survived, 949 cases not checked | 383 / 41 |  |  |
| pe_capture_007 | pe_capture.v:110 | IDX | `5 -> 4` | survived, 949 cases not checked | 383 / 41 |  |  |
| pe_capture_010 | pe_capture.v:119 | SDL | `delete 'dt <= 8'd0;'` | survived, 949 cases not checked | 383 / 41 |  |  |
| pe_capture_021 | pe_capture.v:120 | CONST | `15'd0 -> 15'd32767` | survived, 949 cases not checked | 383 / 41 |  |  |
| pe_capture_029 | pe_capture.v:134 | SDL | `delete 'tpos <= 9'd0;'` | survived, 937 cases not checked | 383 / 53 |  |  |
| pe_dbg_000 | pe_dbg.v:130 | CONST | `1'b0 -> 1'b1` | survived, 939 cases not checked | 381 / 53 |  |  |
| pe_dbg_008 | pe_dbg.v:75 | CONST | `10'd0 -> 10'd1` | survived, 962 cases not checked | 381 / 30 |  |  |
| pe_dbg_014 | pe_dbg.v:141 | IDX | `8 -> 7` | survived, 29 cases not checked | 381 / 963 |  |  |
| pe_dbg_024 | pe_dbg.v:143 | CONST | `4'd12 -> 4'd13` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_dbg_025 | pe_dbg.v:112 | SDL | `delete 'inj_v <= 1'b0;'` | survived, 2 cases not checked | 383 / 988 |  |  |
| pe_mbist_col_021 | pe_mbist_col.v:140 | LOR | `&& -> \|\|` | survived, 953 cases not checked | 381 / 39 |  |  |
| pe_mbist_col_028 | pe_mbist_col.v:77 | LOR | `\|\| -> &&` | survived, 953 cases not checked | 381 / 39 |  |  |
| pe_tickgen_007 | pe_tickgen.v:78 | IDX | `11 -> 10` | survived, 11 cases not checked | 333 / 1029 |  |  |
| pe_tickgen_016 | pe_tickgen.v:72 | CONST | `1'b0 -> 1'b1` | survived, 953 cases not checked | 381 / 39 |  |  |
| pe_fifo_000 | pe_fifo.v:33 | CONST | `8'd0 -> 8'd1` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_fifo_013 | pe_fifo.v:42 | SDL | `delete 'full_q <= 1'b0;'` | survived, 939 cases not checked | 381 / 53 |  |  |
| pe_hart_regs_005 | pe_hart_regs.v:55 | CONST | `7'd0 -> 7'd127` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_hart_regs_014 | pe_hart_regs.v:44 | CONST | `10'd0 -> 10'd1023` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_pad_002 | pe_pad.v:32 | BOR | `^ -> \|` | survived, 48 cases not checked | 382 / 943 |  |  |
| pe_rf_007 | pe_rf.v:31 | LOR | `&& -> \|\|` | survived, 951 cases not checked | 381 / 41 |  |  |
| pe_dly_line_003 | pe_dly.v:234 | AOR | `- -> +` | equivalent | 333 / 0 | formal |  |
| pe_ffmem_000 | pe_ffmem.v:32 | CONST | `1'b0 -> 1'b1` | survived | 333 / 1040 |  |  |
| pe_ffmem_001 | pe_ffmem.v:33 | LOR | `&& -> \|\|` | survived | 333 / 1040 |  |  |
| pe_ffmem_002 | pe_ffmem.v:32 | SDL | `delete 'word <= {WIDTH{1'b0}};'` | survived | 333 / 1040 |  |  |
| pe_ffmem_003 | pe_ffmem.v:33 | AOR | `- -> +` | equivalent | 333 / 1040 | formal |  |
| pe_ffmem_004 | pe_ffmem.v:32 | UOD | `drop !` | survived | 333 / 1040 |  |  |
| pe_progmem_001 | pe_progmem.v:110 | CONST | `16'hFFFF -> 16'hFFFE` | equivalent | 333 / 53 | formal |  |

