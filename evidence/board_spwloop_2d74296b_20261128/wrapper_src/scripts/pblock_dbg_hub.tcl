# place_design 직전 hook: 구현 단계에서 생기는 dbg_hub 를 1 호기 표준 pblock(pb_board1)에 넣는 스크립트
set hub [get_cells -quiet dbg_hub]
if {$hub ne ""} { add_cells_to_pblock [get_pblocks pb_board1] $hub; puts "PBLOCK_BOARD1 dbg_hub added" } else { puts "PBLOCK_BOARD1 no dbg_hub" }
