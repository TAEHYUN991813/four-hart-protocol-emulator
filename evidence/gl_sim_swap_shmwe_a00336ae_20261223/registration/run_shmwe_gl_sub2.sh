#!/bin/bash
# swap_shmwe 게이트 시뮬(PREREG_shmwe_gl_sub2.md): taehyun 의 빈 코어 하나에서 대조(a00336ae) 다음 변이(87db886e)를 test_shm, 코너 none 으로 돌리는 실행기 (sub2, 12-23)
Q=$(cd "$(dirname "$0")" && pwd); J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
export REPO=$J/07_WT/v2_nop0_m2adj_20261221; export FLOW=$REPO/runs/wokwi NL_NAMES_FILE=$J/GATE/v2_20261220/sdf_v2/nl_names_a00336ae_fb0b0655.py
core() { ssh -o BatchMode=yes taehyun 'python3 - <<P
import time
r=lambda:[list(map(int,l.split()[1:])) for l in open("/proc/stat") if l.startswith("cpu") and l[3]!=" "]
a=r(); time.sleep(5); b=r()
print(" ".join(str(i) for i,(x,y) in enumerate(zip(a,b)) if 100*((y[3]+y[4])-(x[3]+x[4]))//max(1,sum(y)-sum(x))>=70))
P'; }
for kind in ctl mut; do
  while true; do c=$(core | awk '{print $1}'); [ -n "$c" ] && break; sleep 60; done
  if [ $kind = ctl ]; then NL=$FLOW/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v; SR=; else NL=$Q/mut/swap_shmwe/netlist.v; SR=HEAD; fi
  echo "$(date '+%F %T') $kind start taehyun core $c netlist $(md5sum < $NL | cut -c1-8)" >> $Q/summary.txt
  NETLIST=$NL SRC_REV=$SR TAG=shmwe_gl_sub2_$kind CPUS=$c bash $Q/remote_gl_tc_pf_taehyun.sh none test_shm < /dev/null > $Q/$kind.log 2>&1
  echo "$(date '+%F %T') $kind $(tail -1 $Q/$kind.log)" >> $Q/summary.txt
done
echo SHMWE_GL_DONE >> $Q/summary.txt
