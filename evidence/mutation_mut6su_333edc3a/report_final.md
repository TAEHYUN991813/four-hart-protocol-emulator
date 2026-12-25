### By module

| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pe_su | 1527 | 7 | 1367 | 270 | 45 | 89 (+19 pending) | 89.9 % | 92.7 % |
| pe_core | 46 | 0 | 46 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| project | 12 | 0 | 9 | 1 | 0 | 3 | 75.0 % | 75.0 % |
| pe_host_spi | 9 | 0 | 8 | 0 | 0 | 1 | 88.9 % | 88.9 % |
| **total** | 1594 | 7 | 1430 | 271 | 45 | 93 (+19 pending) | 90.1 % | 92.7 % |

### By operator

| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AOR | 29 | 0 | 24 | 4 | 5 | 0 | 82.8 % | 100.0 % |
| BOR | 28 | 0 | 28 | 1 | 0 | 0 | 100.0 % | 100.0 % |
| COND | 111 | 0 | 110 | 25 | 1 | 0 | 99.1 % | 100.0 % |
| CONST | 542 | 0 | 438 | 55 | 21 | 83 | 80.8 % | 84.1 % |
| CTRL | 19 | 0 | 0 | 0 | 0 | 0 (+19 pending) | 0.0 % | 0.0 % |
| IDX | 160 | 0 | 160 | 16 | 0 | 0 | 100.0 % | 100.0 % |
| LOR | 149 | 0 | 149 | 63 | 0 | 0 | 100.0 % | 100.0 % |
| ROR | 91 | 0 | 87 | 26 | 4 | 0 | 95.6 % | 100.0 % |
| SDL | 384 | 7 | 353 | 49 | 14 | 10 | 93.6 % | 97.2 % |
| SOR | 8 | 0 | 8 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| UOD | 73 | 0 | 73 | 32 | 0 | 0 | 100.0 % | 100.0 % |
| **total** | 1594 | 7 | 1430 | 271 | 45 | 93 (+19 pending) | 90.1 % | 92.7 % |

Mutant and test case pairs: 35097 simulated with the mutant in place, 19884 passed by a shadow or the weak run (the mutant could not change that case).

### Mutants not killed (138)

| id | file:line | operator | change | verdict | cases run / by shadow | class | note |
|---|---|---|---|---|---|---|---|
| s1_pe_su_063 | pe_su.v:545 | CONST | `4'd0 -> 4'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1008 | pe_su.v:283 | CONST | `4'd15 -> 4'd0` | survived | 31 / 794 | unreached | 825 case 모두 미감염: 비트 연속 계수(run)가 포화값 15 에 닿는 경우가 없습니다(stuffing 문턱 stn 이 그보다 작습니다). |
| s1_pe_su_1014 | pe_su.v:404 | SDL | `delete 'cl = wl;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1020 | pe_su.v:405 | SDL | `delete 'cdr = wdrv;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1027 | pe_su.v:398 | CONST | `16'd0 -> 16'd1` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1030 | pe_su.v:276 | CONST | `8'd0 -> 8'd255` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1038 | pe_su.v:552 | CONST | `2'd0 -> 2'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_105 | pe_su.v:525 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_106 | pe_su.v:551 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1061 | pe_su.v:563 | SDL | `delete 'serr <= 1'b0;'` | survived, 595 cases not checked | 123 / 107 |  |  |
| s1_pe_su_1078 | pe_su.v:454 | CONST | `3'd0 -> 3'd7` | equivalent | 31 / 794 | formal |  |
| s1_pe_su_1116 | pe_su.v:405 | SDL | `delete 'cl = wl;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1117 | pe_su.v:525 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1122 | pe_su.v:398 | SDL | `delete 'pv_hold = 16'd0;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1125 | pe_su.v:276 | CONST | `8'd0 -> 8'd1` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1142 | pe_su.v:403 | SDL | `delete 'cc = cur;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1147 | pe_su.v:558 | SDL | `delete 'run <= 4'd0;'` | survived, 595 cases not checked | 123 / 107 |  |  |
| s1_pe_su_1149 | pe_su.v:550 | CONST | `3'd0 -> 3'd7` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1150 | pe_su.v:544 | CONST | `2'd0 -> 2'd3` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1163 | pe_su.v:505 | CONST | `15'd0 -> 15'd32767` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1171 | pe_su.v:549 | SDL | `delete 'nb_ok <= 1'b0;'` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1187 | pe_su.v:283 | CONST | `4'd15 -> 4'd14` | survived | 31 / 794 | unreached | 825 case 모두 미감염: 비트 연속 계수(run)가 포화값 15 에 닿는 경우가 없습니다(stuffing 문턱 stn 이 그보다 작습니다). |
| s1_pe_su_1192 | pe_su.v:404 | SDL | `delete 'cdr = wdrv;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1197 | pe_su.v:405 | SDL | `delete 'ca = act;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1201 | pe_su.v:398 | SDL | `delete 'pv_seg1 = 16'd0;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1212 | pe_su.v:561 | SDL | `delete 'sv <= 1'b0;'` | survived, 595 cases not checked | 123 / 107 |  |  |
| s1_pe_su_1220 | pe_su.v:403 | SDL | `delete 'cl = wl;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1240 | pe_su.v:548 | SDL | `delete 'sel_r <= 1'b0;'` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1258 | pe_su.v:283 | CONST | `4'd15 -> 4'd14` | survived | 31 / 794 | unreached | 825 case 모두 미감염: 비트 연속 계수(run)가 포화값 15 에 닿는 경우가 없습니다(stuffing 문턱 stn 이 그보다 작습니다). |
| s1_pe_su_126 | pe_su.v:398 | CONST | `16'd0 -> 16'd1` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1261 | pe_su.v:404 | SDL | `delete 'cc = cur;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1264 | pe_su.v:551 | CONST | `2'd0 -> 2'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1267 | pe_su.v:398 | SDL | `delete 'pv_end = 16'd0;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1274 | pe_su.v:552 | CONST | `4'd0 -> 4'd15` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1282 | pe_su.v:403 | SDL | `delete 'cp = 1'b0;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1284 | pe_su.v:559 | SDL | `delete 'tflush <= 1'b0;'` | survived, 595 cases not checked | 123 / 107 |  |  |
| s1_pe_su_1309 | pe_su.v:474 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1311 | pe_su.v:284 | CONST | `4'd0 -> 4'd15` | survived | 31 / 794 | unreached | 825 case 모두 미감염: S_EQ 규칙의 run != 0 비교가 run != 15 로 바뀌지만, 두 비교의 결과가 달라 run_a 가 바뀌는 순간이 없습니다. 원인 판독은 하지 않았습니다. |
| s1_pe_su_1317 | pe_su.v:551 | CONST | `2'd0 -> 2'd3` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1320 | pe_su.v:398 | CONST | `16'd0 -> 16'd1` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1336 | pe_su.v:553 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1347 | pe_su.v:547 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1350 | pe_su.v:474 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1354 | pe_su.v:545 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1356 | pe_su.v:473 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1359 | pe_su.v:398 | CONST | `16'd0 -> 16'd1` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1364 | pe_su.v:552 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1377 | pe_su.v:546 | CONST | `12'd0 -> 12'd4095` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1385 | pe_su.v:472 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1386 | pe_su.v:474 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1389 | pe_su.v:545 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1393 | pe_su.v:398 | CONST | `16'd0 -> 16'd65535` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1398 | pe_su.v:552 | CONST | `2'd0 -> 2'd3` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1405 | pe_su.v:550 | CONST | `3'd0 -> 3'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1406 | pe_su.v:544 | CONST | `4'd0 -> 4'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1415 | pe_su.v:474 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1419 | pe_su.v:408 | CONST | `2'b00 -> 2'b11` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1420 | pe_su.v:473 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1422 | pe_su.v:398 | CONST | `16'd0 -> 16'd65535` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1427 | pe_su.v:552 | CONST | `4'd0 -> 4'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1433 | pe_su.v:553 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1434 | pe_su.v:550 | CONST | `6'd0 -> 6'd63` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1437 | pe_su.v:546 | CONST | `9'd0 -> 9'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1442 | pe_su.v:472 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1445 | pe_su.v:545 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1446 | pe_su.v:408 | CONST | `2'b00 -> 2'b01` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_1447 | pe_su.v:473 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1458 | pe_su.v:546 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1460 | pe_su.v:472 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1462 | pe_su.v:545 | CONST | `4'd0 -> 4'd15` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1463 | pe_su.v:473 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1470 | pe_su.v:544 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1472 | pe_su.v:546 | CONST | `9'd0 -> 9'd511` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1474 | pe_su.v:472 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1476 | pe_su.v:545 | CONST | `4'd0 -> 4'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1477 | pe_su.v:473 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1484 | pe_su.v:546 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1486 | pe_su.v:472 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1495 | pe_su.v:546 | CONST | `12'd0 -> 12'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1496 | pe_su.v:472 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1497 | pe_su.v:545 | CONST | `4'd0 -> 4'd15` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1501 | pe_su.v:544 | CONST | `4'd0 -> 4'd15` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1503 | pe_su.v:472 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_1504 | pe_su.v:473 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_152 | pe_su.v:276 | AOR | `+ -> -` | equivalent | 31 / 794 | formal |  |
| s1_pe_su_192 | pe_su.v:552 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_221 | pe_su.v:411 | CONST | `4'd0 -> 4'd15` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_229 | pe_su.v:308 | SDL | `delete 'nx_kind = wkind;'` | survived, 620 cases not checked | 185 / 20 |  |  |
| s1_pe_su_262 | pe_su.v:553 | CONST | `4'd0 -> 4'd15` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_265 | pe_su.v:550 | CONST | `3'd0 -> 3'd7` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_293 | pe_su.v:535 | AOR | `+ -> -` | equivalent | 31 / 794 | formal |  |
| s1_pe_su_299 | pe_su.v:515 | AOR | `+ -> -` | equivalent | 31 / 794 | formal |  |
| s1_pe_su_345 | pe_su.v:505 | CONST | `15'd0 -> 15'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_369 | pe_su.v:513 | AOR | `+ -> -` | equivalent | 31 / 793 | formal |  |
| s1_pe_su_401 | pe_su.v:533 | AOR | `+ -> -` | equivalent | 31 / 794 | formal |  |
| s1_pe_su_409 | pe_su.v:547 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_421 | pe_su.v:472 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_422 | pe_su.v:474 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_442 | pe_su.v:321 | ROR | `> -> >=` | equivalent | 31 / 794 | formal |  |
| s1_pe_su_455 | pe_su.v:545 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_476 | pe_su.v:473 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_479 | pe_su.v:405 | SDL | `delete 'cc = cur;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_486 | pe_su.v:525 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_499 | pe_su.v:384 | COND | `(act) -> !(act)` | equivalent | 31 / 794 | formal |  |
| s1_pe_su_500 | pe_su.v:398 | CONST | `16'd0 -> 16'd65535` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_516 | pe_su.v:276 | ROR | `== -> !=` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_564 | pe_su.v:273 | CONST | `1'b0 -> 1'b1` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_566 | pe_su.v:403 | CONST | `1'b0 -> 1'b1` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_591 | pe_su.v:553 | CONST | `4'd0 -> 4'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_593 | pe_su.v:550 | CONST | `6'd0 -> 6'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_633 | pe_su.v:331 | ROR | `> -> >=` | equivalent | 31 / 793 | formal |  |
| s1_pe_su_634 | pe_su.v:546 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_644 | pe_su.v:505 | CONST | `15'd0 -> 15'd32767` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_665 | pe_su.v:318 | ROR | `> -> >=` | equivalent | 31 / 794 | formal |  |
| s1_pe_su_685 | pe_su.v:472 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_723 | pe_su.v:473 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_729 | pe_su.v:525 | CONST | `8'd0 -> 8'd255` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_739 | pe_su.v:398 | CONST | `16'd0 -> 16'd65535` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_746 | pe_su.v:276 | CONST | `8'd0 -> 8'd255` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_776 | pe_su.v:411 | CONST | `4'd0 -> 4'd1` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_777 | pe_su.v:273 | CONST | `1'b0 -> 1'b1` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_793 | pe_su.v:623 | CONST | `8'd0 -> 8'd255` | survived | 31 / 794 | gap | 감염 case 21개를 모두 변이를 넣고 실행했고 모두 통과했습니다. 단위 타이머를 다시 적재할 때 분주값 비교(divi == 0)가 divi == 255 로 바뀌지만, 분주값 255 나 0 에서 단위 길이를 확인하는 case 가 없습니다. |
| s1_pe_su_795 | pe_su.v:544 | CONST | `2'd0 -> 2'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_828 | pe_su.v:505 | CONST | `15'd0 -> 15'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_830 | pe_su.v:454 | CONST | `3'd0 -> 3'd1` | equivalent | 31 / 794 | formal |  |
| s1_pe_su_855 | pe_su.v:547 | SDL | `delete 'rx_idle_q <= 1'b0;'` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_861 | pe_su.v:474 | CONST | `8'd0 -> 8'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_895 | pe_su.v:551 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_902 | pe_su.v:398 | SDL | `delete 'pv_bit = 16'd0;'` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_907 | pe_su.v:276 | CONST | `8'd0 -> 8'd1` | equivalent | 31 / 56 | formal |  |
| s1_pe_su_915 | pe_su.v:557 | SDL | `delete 'cst <= 1'b0;'` | survived, 595 cases not checked | 123 / 107 |  |  |
| s1_pe_su_946 | pe_su.v:550 | CONST | `3'd0 -> 3'd1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_985 | pe_su.v:549 | SDL | `delete 'nb_drv <= 1'b0;'` | survived, 620 cases not checked | 149 / 56 |  |  |
| s1_pe_su_991 | pe_su.v:547 | CONST | `1'b0 -> 1'b1` | survived, 620 cases not checked | 149 / 56 |  |  |
| s2_project_000 | project.v:606 | CONST | `8'd0 -> 8'd255` | survived, 563 cases not checked | 256 / 6 |  |  |
| s2_project_002 | project.v:607 | CONST | `1'b0 -> 1'b1` | survived, 563 cases not checked | 256 / 6 |  |  |
| s2_project_007 | project.v:606 | CONST | `8'd0 -> 8'd1` | survived, 563 cases not checked | 256 / 6 |  |  |
| s2_pe_host_spi_000 | pe_host_spi.v:428 | CONST | `1'b0 -> 1'b1` | survived, 546 cases not checked | 273 / 6 |  |  |

