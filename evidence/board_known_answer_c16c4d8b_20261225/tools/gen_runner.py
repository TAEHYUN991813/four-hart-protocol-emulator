# run_k3b_v4_rep.sh 의 안전 장치를 글자 그대로 옮기고 달라지는 곳만 바꿔 run_ka.sh 를 만드는 생성기 (바꿀 글자열이 정한 횟수만큼 있어야 함)
import os
H = os.path.dirname(os.path.abspath(__file__))
s = open(os.path.join(H, "..", "board_k3b_v4_repeat_20261224", "run_k3b_v4_rep.sh")).read()


def sub(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:90])
    s = s.replace(a, b)


def cut(a, z, b):
    """a 로 시작하는 곳부터 그 뒤의 첫 z 바로 앞까지를 b 로 바꿈"""
    global s
    assert s.count(a) == 1, (s.count(a), a[:90])
    i = s.index(a); j = s.index(z, i + len(a)); s = s[:i] + b + s[j:]


cut("# K3b v4 반복:", "set -u\n", """# 정답을 아는 시험의 보드 실행기: G474 가 숨긴 설정(클록 주기, 읽는 순간)을 칩이 스스로 찾은 창으로 맞히는지 잼 (run_k3b_v4_rep.sh 의 안전 장치를 그대로 옮김)
# usage: PRECHECK_ONLY=1 bash run_ka.sh   (board untouched)   |   KA_DEV=<n> bash run_ka.sh   (open settings only, before the registration)   |   KA_GO=1 bash run_ka.sh   (the registered run; stop early: touch <O>/run_main/STOP)
""")
sub("# rep: K = the registered folder of the morning run, KR = this one", "# K: k3b_board.py (board side, unchanged), KR: this folder")
cut("REP_S=${REP_S:-28800}", "W=$R/07_WT", "NTRIAL=${NTRIAL:-10000}; DEV=${KA_DEV:-}; export KA_DEV=$DEV   # hidden trials of the registered run; the development run has none\n")
cut("IMG_MAIN=$W/pel_auto", "stop() {", """IMG_MAIN=$W/pel_auto/images_pel_auto2.json                 # the chip firmware of K3b, byte for byte
HOSTBIN=$KR/g474_ka/g474_ka.bin; PREREG=$KR/PREREG_known_answer.md
""")
sub("K3B_STOP", "KA_STOP")
sub("# ---- 1. checks without the board (PREREG 3 절)", "# ---- 1. checks without the board")
cut("want $PRED 9f02", "[ -f $B/$BITF ]", "want $IMG_MAIN fd7b79cc6a92e1cb\n")
cut("[ -f $KR/PREREG_k3b_v4_rep.md.ots ] || { [ -n", "allow_local $B/$BITF", """if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  for a in $KR/PREREG_known_answer_ADD*.md; do [ ! -e "$a" ] || [ -f "$a.ots" ] || stop "$a not stamped"; done
  for f in $IMG_MAIN $HOSTBIN $KR/run_ka.sh $KR/ka_common.py $KR/ka_loop.py $KR/judge_ka.py $KR/g474_ka/main_ka.c $KR/g474_ka/ka_core.h $K/k3b_board.py $B/$BITF; do
    [ -f $PREREG.ots ] || break
    cat $PREREG $KR/PREREG_known_answer_ADD*.md 2>/dev/null | grep -q "$(sha256sum < $f | cut -c1-64)" || stop "$(basename $f) differs from $(basename $PREREG)"
  done
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then
  echo "PRECHECK_PASS run_ka bit $(md5sum < $B/$BITF | cut -c1-32) host $(sha256sum < $HOSTBIN | cut -c1-16) (board, G474 and VCP untouched)"; exit 0
fi
""")
sub("""is held"   # v4: from wait_r4.sh""", 'is held"')
cut('[ -n "${K3B_GO:-}" ]', "# ---- 2. board", '[ -n "${KA_GO:-}$DEV" ] || stop "KA_GO not set: the director starts the board run"\n\n')
sub("# ---- 2. board (PREREG 4 절)", "# ---- 2. board")
cut("O=$R/40_BOARD_EVIDENCE_20261119/k3b_v4_rep_", "RES=$O/RESULT_lines.txt", """O=$R/40_BOARD_EVIDENCE_20261119/known_answer${DEV:+_dev}_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main
cp $0 $KR/ka_common.py $KR/ka_loop.py $KR/judge_ka.py $PREREG* $KR/PREREG_known_answer_ADD*.md* $KR/g474_ka/main_ka.c $KR/g474_ka/ka_core.h $HOSTBIN $K/k3b_board.py $IMG_MAIN $O/05_scripts/ 2>/dev/null
""")
cut('k3b_v4_rep pid $$', "\n", 'known_answer pid $$ (stop: touch $O/run_main/STOP)" > /tmp/jane_zcu104.owner')
sub('"before k3b_v4_rep $BITMD5"', '"before known_answer $BITMD5"')
sub('"after k3b_v4_rep $BITMD5"', '"after known_answer $BITMD5"')
sub("4.3 flash the K3b host firmware and verify, 4.4 PA6 released (SWD register reads)", "4.3 flash the host firmware and verify, 4.4 pins as main_ka.c sets them (SWD register reads)")
sub("-r32 0x48000000 4 -r32 0x48000020 4 -r32 0x40013000 4", "-r32 0x48000000 4 -r32 0x48000020 4")
cut("python3 - $O/03_logs/g474_regs.log <<", "# 4.5 bit with PADS", '''python3 - $O/03_logs/g474_regs.log > $O/03_logs/g474_pins.txt <<'EOF'; PRC=$?
import re, sys
v = [int(x, 16) for x in re.findall(r"0x4[0-9A-Fa-f]{7}\\s*:\\s*([0-9A-Fa-f]{8})", open(sys.argv[1]).read())]
moder, afrl = v[:2]
m = lambda k: (moder >> 2 * k) & 3
ok = m(4) == 1 and m(5) == 2 and m(6) == 0 and m(7) == 1 and (afrl >> 20) & 0xF == 1
print("G474_PINS MODER %08x (PA4 %d PA5 %d PA6 %d PA7 %d) AFRL %08x (PA5 AF%d) -> %s" % (moder, m(4), m(5), m(6), m(7), afrl, (afrl >> 20) & 0xF, "OK" if ok else "NOT OK"))
sys.exit(0 if ok else 1)
EOF
tee -a $RES < $O/03_logs/g474_pins.txt; [ $PRC = 0 ] || stop "G474 pins are not as main_ka.c sets them (PA6 must be an input)"
''')
sub("$K/k3b_board.py $IMG_MAIN $IMG_WIRE $Z:pe_k3b/", "$K/k3b_board.py $IMG_MAIN $Z:pe_k3b/")
cut("# VCP helper: send the commands", "board_up() {", "")
cut("# 4.6 wiring: fixed offset 0", "ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c \"from pe_demo import open_chip; c = open_chip(); print('RTL_REV", '''# 4.6 measurement: one load of the chip firmware; 64 open settings, then the hidden trials (development: open settings only)
board_up pel_auto2 1700 $IMG_MAIN || { sleep 20; board_up pel_auto2 1700 $IMG_MAIN; } || stop "board not ready twice"
timeout 1650 python3 -B $KR/ka_loop.py $VCP $O/run_main $NTRIAL $CUR > $O/run_main/loop.out 2>&1; echo "LOOP_RC $?" >> $O/run_main/loop.out
tail -25 $O/run_main/loop.out | tee -a $RES
board_down
python3 -B $KR/judge_ka.py --tsv $O/run_main/trials.tsv $O/run_main/vcp.txt.gz > $O/run_main/judge.txt 2>&1
if [ -n "$DEV" ]; then grep -v "^KA_JUDGE" $O/run_main/judge.txt | tee -a $RES; else tee -a $RES < $O/run_main/judge.txt; fi
''')
sub("# v4: must be 0x10 (PREREG 6)", "# must be 0x10")
cut('echo "K3B_V4_REP_DONE', "\n", '''echo "KA_BOARD_DONE $O $([ -n "$DEV" ] && echo development || grep -o 'KA_JUDGE [A-Z_]*' $RES | tail -1)" | tee -a $RES''')
open(os.path.join(H, "run_ka.sh"), "w").write(s)
