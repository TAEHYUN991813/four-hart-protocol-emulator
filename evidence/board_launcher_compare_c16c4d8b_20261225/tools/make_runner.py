# 첫 정답을 아는 시험의 실행기(run_ka.sh)를 읽어, 발사기가 있는 펌웨어와 없는 펌웨어를 번갈아 재는 실행기(run_cmp.sh)로 바꾸는 도구 (바꾼 곳은 모두 아래 표에 있음)
# usage: make_runner.py <run_ka.sh> <out>
import sys
s = open(sys.argv[1], encoding="utf8").read()
R = [
 ("# 정답을 아는 시험의 보드 실행기: G474 가 숨긴 설정(클록 주기, 읽는 순간)을 칩이 스스로 찾은 창으로 맞히는지 잼 (run_k3b_v4_rep.sh 의 안전 장치를 그대로 옮김)",
  "# 예측 발사기가 있는 펌웨어(L)와 없는 펌웨어(E)를 같은 G474 호스트의 숨긴 설정으로 번갈아 재는 보드 실행기 (run_ka.sh 에서 make_runner.py 로 만듦)"),
 ("# usage: PRECHECK_ONLY=1 bash run_ka.sh   (board untouched)   |   KA_DEV=<n> bash run_ka.sh   (open settings only, before the registration)   |   KA_GO=1 bash run_ka.sh   (the registered run; stop early: touch <O>/run_main/STOP)",
  "# usage: PRECHECK_ONLY=1 bash run_cmp.sh   (board untouched)   |   CMP_GO=1 bash run_cmp.sh   (the registered run; stop early: touch <O>/STOP)"),
 ("NTRIAL=${NTRIAL:-10000}; DEV=${KA_DEV:-}; export KA_DEV=$DEV   # hidden trials of the registered run; the development run has none",
  "NTRIAL=1250; ORDER=\"L E E L L E E L\"   # hidden trials of a block, and the firmware of each block"),
 ("IMG_MAIN=$W/pel_auto/images_pel_auto2.json                 # the chip firmware of K3b, byte for byte",
  "IMG_L=$W/pel_auto/images_pel_auto2.json; KEY_L=pel_auto2   # the chip firmware of K3b and of the first known-answer test, byte for byte\nIMG_E=$KR/images_edge_auto2.json; KEY_E=edge_auto2         # the same search without the predictive launcher"),
 ("HOSTBIN=$KR/g474_ka/g474_ka.bin; PREREG=$KR/PREREG_known_answer.md", "HOSTBIN=$KR/g474_ka/g474_ka.bin; PREREG=$KR/PREREG_launcher_compare.md"),
 ('stop() { echo "KA_STOP $*"; exit ${2:-2}; }', 'stop() { echo "CMP_STOP $*"; exit ${2:-2}; }'),
 ("want $IMG_MAIN fd7b79cc6a92e1cb", "want $IMG_L fd7b79cc6a92e1cb; want $HOSTBIN 9b43dd389b2f145f; unset KA_DEV KA_DEV_SPEED"),
 ('if [ -z "$DEV" ]; then\n', ''),
 ("$KR/PREREG_known_answer_ADD*.md; do", "$KR/PREREG_launcher_compare_ADD*.md; do"),
 ("  for f in $IMG_MAIN $HOSTBIN $KR/run_ka.sh $KR/ka_common.py $KR/ka_loop.py $KR/judge_ka.py $KR/g474_ka/main_ka.c $KR/g474_ka/ka_core.h $K/k3b_board.py $B/$BITF; do",
  "  for f in $IMG_L $IMG_E $HOSTBIN $KR/run_cmp.sh $KR/ka_common.py $KR/ka_loop.py $KR/judge_cmp.py $KR/g474_ka/main_ka.c $KR/g474_ka/ka_core.h $K/k3b_board.py $B/$BITF; do"),
 ("    cat $PREREG $KR/PREREG_known_answer_ADD*.md 2>/dev/null | grep -q", "    cat $PREREG $KR/PREREG_launcher_compare_ADD*.md 2>/dev/null | grep -q"),
 ("|| stop \"$(basename $f) differs from $(basename $PREREG)\"\n  done\nfi\n", "|| stop \"$(basename $f) differs from $(basename $PREREG)\"\n  done\n"),
 ('echo "PRECHECK_PASS run_ka bit', 'echo "PRECHECK_PASS run_cmp bit'),
 ('[ -n "${KA_GO:-}$DEV" ] || stop "KA_GO not set: the director starts the board run"', '[ -n "${CMP_GO:-}" ] || stop "CMP_GO not set: the director starts the board run"'),
 ("known_answer${DEV:+_dev}_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main",
  "launcher_compare_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts"),
 ("$KR/judge_ka.py $PREREG* $KR/PREREG_known_answer_ADD*.md* $KR/g474_ka/main_ka.c", "$KR/judge_cmp.py $PREREG* $KR/PREREG_launcher_compare_ADD*.md* $KR/g474_ka/main_ka.c"),
 ("$K/k3b_board.py $IMG_MAIN $O/05_scripts/ 2>/dev/null", "$K/k3b_board.py $IMG_L $IMG_E $O/05_scripts/ 2>/dev/null"),
 ("known_answer pid $$ (stop: touch $O/run_main/STOP)", "launcher_compare pid $$ (stop: touch $O/STOP)"),
 ('"before known_answer $BITMD5"', '"before launcher_compare $BITMD5"'),
 ("scp -q $HP/pe_demo.py $K/k3b_board.py $IMG_MAIN $Z:pe_k3b/", "scp -q $HP/pe_demo.py $K/k3b_board.py $IMG_L $IMG_E $Z:pe_k3b/"),
 ('''# 4.6 measurement: one load of the chip firmware; 64 open settings, then the hidden trials (development: open settings only)
board_up pel_auto2 1700 $IMG_MAIN || { sleep 20; board_up pel_auto2 1700 $IMG_MAIN; } || stop "board not ready twice"
timeout 1650 python3 -B $KR/ka_loop.py $VCP $O/run_main $NTRIAL $CUR > $O/run_main/loop.out 2>&1; echo "LOOP_RC $?" >> $O/run_main/loop.out
tail -25 $O/run_main/loop.out | tee -a $RES
board_down
python3 -B $KR/judge_ka.py --tsv $O/run_main/trials.tsv $O/run_main/vcp.txt.gz > $O/run_main/judge.txt 2>&1
if [ -n "$DEV" ]; then grep -v "^KA_JUDGE" $O/run_main/judge.txt | tee -a $RES; else tee -a $RES < $O/run_main/judge.txt; fi
''', '''# 4.6 measurement: eight blocks; every block loads its firmware anew, measures the 64 open settings and then $NTRIAL hidden trials
n=0
for f in $ORDER; do
  n=$((n + 1)); r=$O/run_${n}_$f; mkdir -p $r
  [ ! -e $O/STOP ] || { echo "BLOCK $n $f not run: STOP file" | tee -a $RES; break; }
  if [ $f = L ]; then key=$KEY_L img=$IMG_L; else key=$KEY_E img=$IMG_E; fi
  board_up $key 400 $img || { sleep 20; board_up $key 400 $img; } || stop "board not ready twice (block $n)"
  timeout 380 python3 -B $KR/ka_loop.py $VCP $r $NTRIAL $CUR > $r/loop.out 2>&1; rc=$?
  board_down
  echo "BLOCK $n $f $key rc $rc $(date '+%F %T') $(tail -1 $r/loop.out)" | tee -a $RES
  [ $rc = 0 ] || break
done
python3 -B $KR/judge_cmp.py $O > $O/judge.txt 2>&1; tee -a $RES < $O/judge.txt
'''),
 ('"after known_answer $BITMD5"', '"after launcher_compare $BITMD5"'),
 ('''echo "KA_BOARD_DONE $O $([ -n "$DEV" ] && echo development || grep -o 'KA_JUDGE [A-Z_]*' $RES | tail -1)" | tee -a $RES''',
  '''echo "CMP_BOARD_DONE $O $(grep -o 'CMP_JUDGE [A-Z_]*' $RES | tail -1)" | tee -a $RES'''),
]
for a, b in R:
    n = s.count(a)
    if n != 1: sys.exit("FAIL %d times: %s" % (n, a[:110]))
    s = s.replace(a, b)
for w in ("$DEV", "run_main", "IMG_MAIN", "judge_ka", "known_answer"):
    if w in s: sys.exit("left over: %s in %r" % (w, [l[:160] for l in s.split("\n") if w in l]))
open(sys.argv[2], "w", encoding="utf8").write(s)
print("OK", len(R), "changes ->", sys.argv[2])
