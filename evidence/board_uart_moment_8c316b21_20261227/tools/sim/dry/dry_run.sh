#!/bin/bash
# 보드 실행기(run_um_g474.sh 또는 run_um_conv.sh)를 처음부터 끝까지 마르게 돌리는 시험: 사본에서 "outside" 묶음만 가짜(ssh, scp, 보드 접근, 핀 관문, 디버거)로 바꾸고 칩과 상대 자리에 시뮬레이터를 둠. 보드, JTAG, 진짜 직렬 포트를 열지 않음
# usage: bash sim/dry/dry_run.sh <g474|conv> [GO|HOT|REFUSE]        CORES=<cpu list>
#   GO      the registered path with a stand-in registration and a short plan; must end with PASS, and everything must be put back.
#           Then sim/results/dry_<part>.txt and the records in sim/results/dry_<part>/ are written, which PRECHECK asks for
#           (sim/check_results.sh). About 15 minutes for g474, 10 for conv, twice as long on a busy core
#   HOT     7 A after the load: the runner must stop before the chip is used, and put everything back
#   REFUSE  no registration, a registration without its time stamp, for the other part, or with a changed file: the runner must not start
# last line DRY_PASS or DRY_FAIL <why>
set -u
S=$(cd "$(dirname "$0")" && pwd); K=$(cd "$S/../.." && pwd); PART=${1:?g474 or conv}; M=${2:-GO}; W=/dev/shm/jane_tmp/um/dry_${PART}_$M; RUN=run_um_$PART.sh; SIMPID=
export CORES=${CORES:-9}; TASK="taskset -c $CORES nice -n 19"
fail() { echo "DRY_FAIL $PART $M: $1"; exit 1; }
finish() { [ -z "$SIMPID" ] || { python3 -I -c "import socket, sys; s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); s.sendall(b'Q\n'); s.recv(9)" $W/sock 2>/dev/null; sleep 1; kill $SIMPID 2>/dev/null; wait $SIMPID 2>/dev/null; SIMPID=; }; }
trap finish EXIT
case $PART in g474|conv) ;; *) fail "g474 or conv";; esac
[ -x $S/build/dry_$PART ] || fail "no simulator: bash sim/dry/build_dry.sh"
rm -rf $W; mkdir -p $W/bin $W/board $W/evidence $W/y03 $W/by-id $W/hwmon/hwmon0 $W/hwmon/hwmon1 $W/kit; X=$W/kit
( cd $K && cp -r run_um_*.sh chip board pc judge g474 $X/ && mkdir -p $X/sim && cp -r sim/*.* $X/sim/ && mkdir -p $X/sim/dry $X/sim/results && cp sim/dry/*.* $X/sim/dry/ && cp sim/results/*.txt $X/sim/results/ 2>/dev/null )
# what is tested here and by nothing else, by hash: the record names these, so that PRECHECK sees a later change. The plan and the judge have tests of their
# own in PRECHECK, and the judge has to read the records of this dry run again there
[ $PART = g474 ] && MINE="pc/um_g474.py pc/bench.py g474/uart_echo_moment.c g474/startup.c g474/console.h g474/console_g474.h g474/console_text.h g474/build/uart_echo_moment_flash.bin" || MINE=pc/um_echo.py
( cd $K && sha256sum $RUN board/um_board.py chip/image.json pc/um_set.py judge/um_rec.py $MINE sim/dry/*.* ) > $W/sha.txt
( cd $X && sha256sum --quiet -c $W/sha.txt ) || fail "the copy is not the same"
[ $M = HOT ] && echo 7000 > $W/hwmon/hwmon0/curr2_input || echo 4500 > $W/hwmon/hwmon0/curr2_input; echo 750 > $W/hwmon/hwmon1/curr2_input
# ---- the block "outside" of the copy
python3 -I - $X/$RUN $W $S $PART <<'E' || fail "the block outside was not replaced"
import re, sys
p, w, s, part = sys.argv[1:]
t = open(p, encoding="utf-8").read()
a, b = t.index("# ---- outside:"), t.index("# ---- end of outside")
old = t[a:b]
get = lambda n: re.search(r"(?:^|; )%s=([^;\n]*)" % n, old, re.M).group(1)
new = "# ---- outside: the dry run\nR=%s; PLAN_ARG=dry\nB=%s; BIT=%s; LTX=$B/zcu104_demo_e3.ltx\n" % (get("R"), get("B"), get("BIT"))
new += "Y03=%s/y03; ZE=$Y03/zcu_exec_y03.sh; GUARD=$Y03/chip_guard.sh; BENCH=$Y03/bench_state.env\nHP=%s; V=%s\n" % (w, get("HP"), get("V"))
new += "BYID=%s/by-id; LOCK=%s/lock; EV=%s/evidence\n" % (w, w, w)
new += "ECHO_ARG=--no-counters\n" if part == "conv" else "CLI='python3 -B %s/drycli.py'; HOLD=$Y03/g474_state.sh; ORIG=%s\nILA_DIR=%s; ILA='bash %s/y03/ila.sh'\n" % (s, get("ORIG"), w, w)
open(p, "w", encoding="utf-8").write(t[:a] + new + t[b:])
print("DRY %d lines of the runner replaced, %d stay as they are" % (old.count("\n"), t.count("\n") - old.count("\n")))
E
value() { bash -c "$(sed -n '/^# ---- outside/,/^# ---- end of outside/p' $X/$RUN)"$'\n'"echo \"\${$1:-}\""; }      # a name that the block sets
BIT=$(value BIT); ORIG=$(value ORIG); [ -s "$BIT" ] && { [ $PART = conv ] || [ -s "$ORIG" ]; } || fail "no bit or no original image"
# ---- stand-ins
echo 'allow_local() { echo "ALLOW_OK dry"; }' > $W/y03/allow.sh; echo 'chip_guard() { echo "CHIP_GUARD_OK dry"; }' > $W/y03/chip_guard.sh; echo 'PIN_GATE_KEY=dry; PIN_GATE_MASK=' > $W/y03/bench_state.env
echo "echo \"GATE \$*\" | tee -a $W/gate.log" > $W/y03/pin_gate_y03.sh; echo "echo IDLE_BIT dry | tee -a $W/idle.log" > $W/y03/idle_board_y03.sh; echo "echo G474_STATE \$1 | tee -a $W/hold.log" > $W/y03/g474_state.sh
cat > $W/y03/ila.sh <<'E'
# stand-in for the capture: a file with S1 at 1; the first try writes none, as it happens on the bench
[ -e "$2.tried" ] || { : > "$2.tried"; exit 1; }
rm "$2.tried"; { echo 'Sample in Buffer,Sample in Window,TRIGGER,pad_in[7:0],pad_oe[7:0]'; echo 'Radix - UNSIGNED,UNSIGNED,UNSIGNED,HEX,HEX'; for i in $(seq 0 1100); do echo "$i,$i,0,ff,00"; done; } > "$2"
E
cat > $W/y03/zcu_exec_y03.sh <<E
# stand-in: loadon compares the bit, mmio runs the board script in the folder of the board on the simulator
Z=\${ZCU_HOST:-user@board}
case \$1 in
  loadon) cmp -s $BIT $W/board/\${2#/home/user/} || { echo "no bit"; exit 4; }; echo "BS_LOADED dry" ;;
  mmio) echo "BS_MMIO_OK dry"; cd $W/board/\$2 && shift 3 && DRY_SOCKET=$W/sock exec python3 $S/drypy.py "\$@" ;;
esac
E
cat > $W/bin/ssh <<E
#!/bin/bash
# stand-in for ssh: the last argument is run in the folder of the board
while [ \$# -gt 1 ]; do case \$1 in -o) shift 2 ;; *) shift ;; esac; done
c=\${1//\/sys\/class\/hwmon/$W/hwmon}; cd $W/board && HOME=$W/board exec bash -c "\$c"
E
cat > $W/bin/scp <<E
#!/bin/bash
# stand-in for scp: "host:path" is a path in the folder of the board
a=(); for x in "\$@"; do case \$x in -q) ;; *@*:*) a+=("$W/board/\${x#*:}") ;; *) a+=("\$x") ;; esac; done; exec cp "\${a[@]}"
E
chmod +x $W/bin/*
# ---- records and a registration that fit the copy
python3 -B -c "import os, shutil, sys; sys.path.insert(0, sys.argv[1] + '/judge'); import judge_um; d = sys.argv[1] + '/sim/results/dry_' + sys.argv[2]; shutil.rmtree(d, 1); judge_um.fake(sys.argv[2], d); os.path.exists(d + '/tmp') and os.remove(d + '/tmp')" $X $PART || fail "no stand-in for the records"
for f in sim_um.txt dry_$PART.txt; do { echo "ALL_PASS stand-in"; ( cd $X && sha256sum chip/image.json board/um_board.py pc/um_plan.py judge/um_rec.py judge/judge_um.py | sed 's/^\([0-9a-f]*\)  /SHA \1 /' ); } > $X/sim/results/$f; done
prereg() { { echo "Parts registered here: $1"; for p in g474 conv; do TABLE=1 bash $X/run_um_$p.sh; done; } > $X/PREREG_uart_moment.md; : > $X/PREREG_uart_moment.md.ots; }
go() { PATH=$W/bin:$PATH DRY_SOCKET=$W/sock DRY_ORIG=$ORIG DRY_FLASH=$W/flash.log UM_DRY=1 UM_GO=${1-1} $TASK bash $X/$RUN; }
if [ $M = REFUSE ]; then
  want() { local o; o=$(go "${3-1}" 2>&1 | tail -1); case "$o" in *"$1"*) echo "refused as it must be: $2: $o";; *) fail "$2: $o";; esac; }
  want "not stamped" "no registration"
  prereg "g474, conv"; rm $X/PREREG_uart_moment.md.ots; want "not stamped" "a registration without its time stamp"
  prereg "$([ $PART = g474 ] && echo conv || echo g474)"; want "does not register this part" "a registration for the other part"
  prereg "g474, conv"; echo "# one more line" >> $X/pc/files_um.sh; want "pc/files_um.sh differs from" "a file that was changed after the registration"
  cp $K/pc/files_um.sh $X/pc/; prereg "g474, conv"; sed -i '/outside\/pe_demo.py/d' $X/PREREG_uart_moment.md; want "pe_demo.py differs from" "another host library than the registered one"
  prereg "g474, conv"; sed -i '/outside\/zcu104_demo_/d' $X/PREREG_uart_moment.md; want "_strip.bit differs from" "another bit than the registered one"
  prereg "g474, conv"; want "UM_GO not set" "nobody said go" ""
  touch $W/lock.owner; want "the board has an owner" "somebody else has the board"
  [ ! -e $W/gate.log ] && [ -z "$(ls $W/evidence)" ] || fail "something was done to the board"
  echo "DRY_PASS $PART REFUSE"; exit 0
fi
prereg "g474, conv"
$TASK $S/build/dry_$PART $W/sock $W/port $W/sim.log late=1.9 ppm=12 > $W/sim.out 2>&1 & SIMPID=$!
for i in $(seq 100); do [ -S $W/sock ] && break; sleep 0.1; done; [ -S $W/sock ] || fail "the simulator did not start: $(tail -1 $W/sim.out)"
[ $PART = g474 ] && ln -s $W/port $W/by-id/usb-STMicroelectronics_STLINK-V3_DRY-if02 || ln -s $W/port $W/by-id/usb-Xilinx_JTAG+3Serial_DRY-if03-port0
t0=$(date +%s); go > $W/run.out 2>&1; rc=$?; finish
last=$(tail -1 $W/run.out); echo "DRY $PART $M: rc $rc after $(( $(date +%s) - t0 )) s, last line: ${last:0:200}"
# ---- everything put back?
[ "$(wc -l < $W/idle.log)" = 1 ] && [ ! -e $W/lock.owner ] || fail "no idle bit, or the owner file is still there"
[ $PART = conv ] || { [ "$(tail -1 $W/flash.log | cut -d' ' -f1)" = orig ] && [ "$(cat $W/hold.log)" = "G474_STATE hold" ]; } || fail "the microcontroller does not have its original program"
if [ $M = HOT ]; then
  case "$last" in *"current after the load too high"*|*IDLE*|*G474_RESTORE*) ;; *) fail "it did not stop at the current";; esac
  /usr/bin/grep -q "UM_STOP current after the load too high" $W/run.out && [ -z "$(ls $W/evidence/*/run_main)" ] || fail "it did not stop at the current"
  echo "DRY_PASS $PART HOT"; exit 0
fi
[ $rc = 0 ] && [ "$(wc -l < $W/gate.log)" = 2 ] || fail "rc $rc, or not two pin gates"
case "$last" in "UM_DONE "*"UM_JUDGE $PART PASS") ;; *) fail "the judge did not say PASS";; esac
O=$(ls -d $W/evidence/*); D=sim/results/dry_$PART; mkdir -p $K/sim/results; rm -rf $K/$D; mkdir -p $K/$D/run_main; cp $O/plan.tsv $K/$D/; cp $O/run_main/*.txt $K/$D/run_main/
( cd $K && sha256sum $D/plan.tsv $D/run_main/*.txt ) >> $W/sha.txt
{ echo "ALL_PASS dry run of $RUN $(date '+%F %T'), short plan, partner's rise 1.9 steps late, its clock +12 ppm"; cat $O/RESULT_lines.txt | sed "s#$W#<work folder>#g"; cat $W/sim.log
  sed 's/^\([0-9a-f]*\)  /SHA \1 /' $W/sha.txt; } > $K/sim/results/dry_$PART.txt
echo "DRY_PASS $PART GO, record sim/results/dry_$PART.txt, evidence $O"
