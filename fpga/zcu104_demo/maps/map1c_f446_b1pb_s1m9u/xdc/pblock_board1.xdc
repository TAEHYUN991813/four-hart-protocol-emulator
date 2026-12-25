# 1 호기 보드 표준 배치(11-26 밤, 지휘 결정): 칩·ILA 를 아래 clock region(X1Y0~X3Y3)에 둠. 나쁜 판 3f4ad474 는 위쪽 X0Y4~X1Y5 에서만 깨졌고 정상 판 8개는 모두 Y0~Y2
create_pblock pb_board1
add_cells_to_pblock [get_pblocks pb_board1] [get_cells u_chip]
add_cells_to_pblock [get_pblocks pb_board1] [get_cells u_ila]
resize_pblock [get_pblocks pb_board1] -add {CLOCKREGION_X1Y0:CLOCKREGION_X3Y3}
