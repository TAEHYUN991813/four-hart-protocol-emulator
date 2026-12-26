| | mutants | invalid | killed | (by timeout) | equivalent (formal) | gap | unreached | undecided | pending | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| pe_pblock | 600 | 1 | 524 | 19 | 5 | 1 | 3 | 66 | 0 | 87.5 % | 88.2 % |
| pe_core | 150 | 0 | 121 | 12 | 1 | 1 | 0 | 27 | 0 | 80.7 % | 81.2 % |
| pe_sym | 150 | 0 | 132 | 0 | 4 | 2 | 1 | 11 | 0 | 88.0 % | 90.4 % |
| pe_hostif | 130 | 0 | 102 | 4 | 0 | 0 | 0 | 28 | 0 | 78.5 % | 78.5 % |
| project | 100 | 0 | 45 | 2 | 4 | 0 | 3 | 48 | 0 | 45.0 % | 46.9 % |
| pe_frule | 80 | 0 | 69 | 0 | 0 | 0 | 0 | 11 | 0 | 86.2 % | 86.2 % |
| pe_shm | 80 | 0 | 68 | 0 | 0 | 0 | 0 | 12 | 0 | 85.0 % | 85.0 % |
| pe_mbist | 50 | 0 | 43 | 7 | 0 | 0 | 0 | 7 | 0 | 86.0 % | 86.0 % |
| pe_dly | 40 | 0 | 25 | 0 | 2 | 0 | 0 | 13 | 0 | 62.5 % | 65.8 % |
| pe_pel | 40 | 0 | 34 | 0 | 0 | 0 | 0 | 6 | 0 | 85.0 % | 85.0 % |
| pe_pulse | 40 | 0 | 36 | 0 | 0 | 1 | 0 | 3 | 0 | 90.0 % | 90.0 % |
| pe_capture | 30 | 0 | 25 | 0 | 0 | 0 | 0 | 5 | 0 | 83.3 % | 83.3 % |
| pe_dbg | 30 | 0 | 25 | 1 | 0 | 0 | 0 | 5 | 0 | 83.3 % | 83.3 % |
| pe_mbist_col | 30 | 0 | 28 | 0 | 0 | 0 | 0 | 2 | 0 | 93.3 % | 93.3 % |
| pe_tickgen | 20 | 0 | 18 | 0 | 0 | 0 | 0 | 2 | 0 | 90.0 % | 90.0 % |
| pe_fifo | 15 | 0 | 13 | 2 | 0 | 0 | 0 | 2 | 0 | 86.7 % | 86.7 % |
| pe_hart_regs | 15 | 0 | 13 | 1 | 0 | 0 | 0 | 2 | 0 | 86.7 % | 86.7 % |
| pe_pad | 15 | 0 | 14 | 0 | 0 | 0 | 0 | 1 | 0 | 93.3 % | 93.3 % |
| pe_rf | 10 | 0 | 9 | 0 | 0 | 0 | 0 | 1 | 0 | 90.0 % | 90.0 % |
| pe_dly_line | 5 | 0 | 4 | 0 | 1 | 0 | 0 | 0 | 0 | 80.0 % | 100.0 % |
| pe_ffmem | 5 | 0 | 0 | 0 | 1 | 0 | 4 | 0 | 0 | 0.0 % | 0.0 % |
| pe_progmem1k | 5 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_progmem | 5 | 0 | 4 | 0 | 1 | 0 | 0 | 0 | 0 | 80.0 % | 100.0 % |
| pe_sram512bm | 4 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_dly_chain | 3 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| **total** | 1652 | 2 | 1363 | 48 | 19 | 5 | 11 | 252 | 0 | 82.6 % | 83.6 % |
| **total without pe_ffmem** | 1647 | 2 | 1363 | 48 | 18 | 5 | 7 | 252 | 0 | 82.9 % | 83.8 % |

Kills by an error of the case 3: ['pe_progmem1k_000', 'pe_progmem_000', 'pe_sram512bm_000']. Timeout and error kills not settled by the rerun 0: none.

Formal check ended by an error of yosys, counted as not proven 6: ['pe_ffmem_004', 'project_001', 'project_003', 'project_029', 'project_039', 'project_084'].

Cases of the baseline 1373; CPU time of cases 503.0 h; timeout and error kills that passed when run again 2 (counted as undecided).
Killing cases 211; not passing on the original in the weak run: none.
gap and unreached are assigned by rule (every infected case run and passed; no case infected), not by reading.
