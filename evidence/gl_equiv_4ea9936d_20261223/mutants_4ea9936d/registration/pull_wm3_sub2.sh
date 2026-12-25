#!/bin/bash
# window-mini wm3 결과를 5 분마다 가져와 linux-mini 의 WM_ALIVE(시각)와 WM_DONE(셀 수 있는 변이 이름)을 쓰는 로컬 감시 (sub2, ADD2_sub2.md)
# WM_DONE 에는 window-mini 의 identity 판정이 linux-mini 의 identity 판정과 같을 때만, ERROR 나 TIMEOUT 이 아닌 변이를 적는다. 다르면 WM_MISMATCH 를 쓰고 WM_ALIVE 를 멈춰 lm6 이 이어받게 한다
M=$(cd "$(dirname "$0")" && pwd); P=$M/wm3_pull; mkdir -p $P
LM=jane_formal/eqgl_v4_sub2
verdict() { grep -E "^identity " "$1" 2>/dev/null | tail -1 | awk '{print $2, $3, $4, $NF}'; }
while true; do
  a=$(timeout 120 ssh -o BatchMode=yes -o ConnectTimeout=20 window-mini 'wsl -d Ubuntu-22.04 --cd ~ -- bash -lc "bash ~/jane_formal_sub2/wm3_pack_pull.sh"' 2>/dev/null | tr -d '\r' | grep -o 'ALIVE [0-9]*')
  timeout 120 scp -q "window-mini:C:/Users/Admin/wm3_pull_sub2.tgz" $P/wm3_pull.tgz 2>/dev/null && tar xzf $P/wm3_pull.tgz -C $P 2>/dev/null
  timeout 60 scp -q linux-mini:$LM/mlog/identity.log $P/lm_identity.log 2>/dev/null
  vw=$(verdict $P/mlog5/identity.log); vl=$(verdict $P/lm_identity.log)
  if [ -n "$vw" ] && [ -n "$vl" ] && [ "$vw" != "$vl" ]; then
    echo "$(date '+%F %T') identity differs: window-mini [$vw] linux-mini [$vl]" | tee -a $P/pull.log
    ssh -o BatchMode=yes linux-mini "echo '$(date '+%F %T') window-mini [$vw] linux-mini [$vl]' > $LM/WM_MISMATCH; rm -f $LM/WM_DONE"
    exit 3
  fi
  if [ "$a" != "ALIVE 0" ] && [ -n "$a" ]; then ssh -o BatchMode=yes linux-mini "touch $LM/WM_ALIVE"; fi
  if [ -n "$vw" ] && [ "$vw" = "$vl" ]; then
    grep -h "^[a-z_0-9]* " $P/mlog5/*.log 2>/dev/null | grep -v "^identity \|ERROR\|TIMEOUT" | awk '{print $1}' | sort -u > $P/WM_DONE
    scp -q $P/WM_DONE linux-mini:$LM/WM_DONE
  fi
  grep -q MUT_WM_DONE $P/mut_wm_summary.txt 2>/dev/null && { echo "identity window-mini [$vw] linux-mini [$vl]"; tail -14 $P/mut_wm_summary.txt; [ -n "$vl" ] && exit 0; }
  [ "$a" = "ALIVE 0" ] && ! grep -q MUT_WM_DONE $P/mut_wm_summary.txt 2>/dev/null && { echo "window-mini wm3 runner gone"; tail -8 $P/mut_wm_summary.txt; exit 2; }
  timeout 300 tail -f /dev/null
done
