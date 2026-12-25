#!/bin/bash
# 보드 모양 지연에서 두 하트와 한 하트의 정확도를 번갈아 재는 실행: 464 설정(열린 64 + 숨긴 400)을 네 묶음으로 나누어, 어느 때 멈추어도 두 쪽이 같은 설정까지 끝나 있게 함
# usage: run_accuracy.sh <folder with the .pe files> <output folder> [HH:MM, no new part starts after it]
S=$(cd "$(dirname "$0")" && pwd); E4=$1/spi_device_edge_fast6.pe; O=$2; END=${3:-23:59}; export NL_SIM=${NL_SIM:-/dev/shm/jane_fastbits/nl_sim2}; cd "$S"
B="rep=1 restart=1000 pause=2000 gap=100 mf=28.5 mr=100.3 mosi=20"; T=$(mktemp -d /dev/shm/jane_acc.XXXX); rm -f $O/pred_edge2.txt $O/pred_edge1.txt
part() { python3 - "$S/sets_464.txt" $1 $2 <<'PY'
import sys; s = open(sys.argv[1]).read().strip().split(";"); s = [x for x in s if x]; print(";".join(s[int(sys.argv[2]):int(sys.argv[3])]))
PY
}
i=0; for r in "0 164" "164 264" "264 364" "364 464"; do set -- $r; part $1 $2 > $T/set_$i.txt; for h in 2:3 1:1; do n=edge${h%:*}
  [[ $(date +%H:%M) < $END ]] || { echo "stopped before part $i of $n $(date '+%F %T')"; break 2; }
  python3 -B run_fw.py $T/$n.$i "$n=$E4:${h#*:}" @$T/set_$i.txt jit=$((21 + i)) $B && cat $T/$n.$i >> $O/pred_$n.txt; done; i=$((i + 1)); done
rm -rf $T; echo "ALL DONE $(date '+%F %T')"
