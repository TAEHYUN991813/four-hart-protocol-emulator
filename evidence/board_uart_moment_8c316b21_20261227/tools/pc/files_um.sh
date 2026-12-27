#!/bin/bash
# 시험마다(g474, conv) 쓰는 파일의 목록: 실행기 둘, 등록 문서 도구, 마른 시험이 같은 목록을 씀
# usage: files_um.sh <g474|conv> [table]      names from the folder above this one; with "table" the rows "| file | `SHA-256` |" of the registration
cd "$(dirname "$0")/.." || exit 2
ONE="chip/uart_moment.pe chip/image.json chip/make_image.py board/um_board.py pc/files_um.sh pc/um_set.py pc/um_plan.py judge/judge_um.py judge/um_rec.py judge/um_model.py judge/tolerance.py
  sim/build.sh sim/check_results.sh sim/sim_um.py sim/um_vl.cpp sim/results/sim_um.txt sim/results/tolerance.txt sim/dry/build_dry.sh sim/dry/dry_run.sh sim/dry/drycli.py sim/dry/drypy.py sim/dry/g474_model.h sim/dry/stubs.v sim/dry/tb_bench.v
  sim/dry/tb_uart.v sim/dry/um_dry.cpp"
case ${1:-} in
  g474) F="run_um_g474.sh $ONE pc/um_g474.py pc/bench.py $(ls g474/*.c g474/*.h g474/*.ld g474/build.sh g474/build/*_flash.bin) sim/results/dry_g474.txt" ;;
  conv) F="run_um_conv.sh $ONE pc/um_echo.py pc/test/t_echo.py sim/results/dry_conv.txt" ;;
  *) echo "g474 or conv" >&2; exit 2 ;;
esac
for f in $F; do [ "${2:-}" = table ] && echo "| $f | \`$({ sha256sum < $f; } 2>/dev/null | cut -c1-64)\` |" || echo $f; done
