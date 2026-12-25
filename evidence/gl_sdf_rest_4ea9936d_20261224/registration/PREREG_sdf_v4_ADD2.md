<!-- PREREG_sdf_v4 의 추가 등록 2: 로컬로 옮겼던 8 run 을 linux-mini 로 다시 옮기는 실행 장소 변경. 시험 목록, corner, 판정, 예측은 그대로 (sub3, 2026-12-23, 지휘 지시 09:49) -->
# PREREG sdf_v4 ADD2: 실행 장소만 바꿉니다

## 이유 (지휘, 09:49 실측)
- linux-mini 의 vvp 는 CPU 를 100 % 받습니다. 이 PC 는 블라인드 펌웨어 세션들이 저녁까지 코어를 나눠 씁니다.
- 로컬에서 13 시 뒤에 시작하면 23 시를 넘기고, 가장 긴 네 run 을 10 시에 linux-mini 에서 시작하면 20 시 무렵 끝납니다.
- 지휘가 linux-mini 의 회귀 몫을 4 에서 1 로 줄였습니다. 한 시간쯤 코어 16 개에 vvp 17~19 개가 되는 것은 지휘가 받아들였습니다(메모리 여유 26 GB).

## 09:50 현재
- 시작한 v4 run: linux-mini 4(fast_G10, fast_G6, fast_G7, fast_G8), taehyun 3(fast_G3, slow_G10, slow_G3). 그대로 둡니다.
- ADD1 의 linux-mini 대기열(queue_v4_lm_list_add1.txt)과 로컬 대기열(queue_v4_local_list.txt)은 아무것도 시작하지 않았습니다(로컬은 LOCAL_SDF_CAP 이 없어 0).

## 바꾸는 것
| 무엇 | 목록 | 실행기 | run |
|---|---|---|---|
| 지금 바로, vvp 수 조건 없이 1 분 간격 | queue_v4_lm_now_add2.txt | start_now_add2.sh | typ_G8, slow_G8, slow_G7, typ_G7 |
| 그 뒤 linux-mini vvp 14 미만일 때(v2 의 7 개가 끝나는 13 시 무렵부터) | queue_v4_lm_list_add2.txt | queue_v4_lm.sh(무수정) | slow_G6, typ_G10, slow_F, fast_F, 그다음 짧은 10 개(ADD1 의 linux-mini 목록 그대로) |
| taehyun | queue_v4_th_list_add1.txt | queue_v4_th.sh, 돌고 있는 그대로 | 13 개, 바뀌지 않음 |
| 이 PC | 없음 | queue_v4_local.sh 는 멈춤 | 0 개 |

- 멈추는 것: ADD1 의 linux-mini 대기열 반복 bash(PID 188753)와 로컬 대기열 반복 bash(PID 188922). 둘 다 sub3 가 띄웠고, 시작한 run 이 없습니다. 목록 파일은 제자리에서 고치지 않았습니다.
- 한 run 은 한 목록에만 있습니다. 시작한 7 개와 위 세 목록(4 + 14 + taehyun 남은 10)을 합치면 35 개이고 중복은 0 입니다.
- 실행기 `remote_gl_tc_pf_v4.sh`, REPO, TAG, 이름표는 ADD1 과 같습니다.
- 이 PC 의 동일성 확인(v2 slow_G9 를 로컬에서 다시 돌림, `sdf_v2/local_identity_g9.sh`)은 그대로 돌려 둡니다. 결과가 같으면 밤에 남은 짧은 run 을 이 PC 로 옮기는 데 쓰고, 그때는 ADD3 으로 적습니다.

## 바꾸지 않는 것
- 시험 목록(35), corner, 판정(PREREG_sdf_v4 3 절), 예측(4 절), G2 를 따로 등록하는 것.

## 끝 시각 어림 (v1 의 linux-mini 실측)
- 지금 시작하는 네 run(v1 32,000~35,800 s): 첫 한 시간은 vvp 가 코어보다 많아 느려지므로 20 시 무렵 끝납니다.
- 13 시 무렵 넣는 slow_G6, typ_G10(약 30,000 s)은 21 시 반 무렵 끝나고, F 둘(약 16,500 s)은 17 시 반 무렵 끝납니다. 짧은 10 개는 그사이 빈 자리에서 끝납니다.
- taehyun 13 개는 ADD1 어림대로 20~21 시입니다.
- 전체는 21 시 반 무렵에 끝납니다(ADD1 어림 23 시).
