#!/bin/bash
# 보드 실행기(run_sdcard.sh)의 책상 시험: 보드, ST-LINK, 직렬 포트, ssh 를 모두 대역으로 바꾼 사본을 돌려 흐름, 판정, 원상 복구를 확인 (진짜 장치에는 아무것도 보내지 않음)
# usage: dry_run.sh <plan> <folder with the logs of a rehearsal> [ok | dev | bad_log | board_not_ready | flash_fails | pins_wrong | owner | lock | other_flash | killed | not_stamped]
# What is real: run_sdcard.sh (only its paths are changed, by sed), sdcard_pc.py and truth_pc.py (they talk to a stand-in of the serial port that plays the
# rehearsal's bytes), judge_sdcard.py, recount_sdcard.pl. What is a stand-in: everything that would reach a device. The owner file and the lock are in the
# test folder too. dev: the development mode, all other cases are the registered one. flash_fails: the second image (the first Zephyr one) cannot be written. pins_wrong: one register of the first Zephyr image is not as expected.
# other_flash: the flash of the G474 does not hold the original. killed: the runner gets a SIGTERM in the middle of the first card row, or of the first row with a capture.
set -eu
KR=$(cd "$(dirname "$0")" && pwd); PLAN=$(realpath "$1"); LOGS=$(realpath "$2"); CASE=${3:-ok}
J=<work>; N=$(date +%H%M%S); T=/dev/shm/jane_sdkit/dry_$CASE.$N
[ ! -e "$T" ] || { echo "DRY_RUN refused: $T exists"; exit 1; }
B=02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03; Y=GATE/v2_20261220/zcu104_g_y03; H=BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; K=40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_0739/03_logs
mkdir -p $T/bin $T/py $T/J/$B $T/J/$Y $T/J/$H $T/J/$K $T/J/MORNING_RETEST_20261126 $T/J/PMOD_HEALTH_20261125 $T/J/REGRESS_b1pb_20261126 $T/J/07_WT/v4_pelper_20261222/host/pehost
for f in zcu104_demo_e3_strip.bit strip_e3.out oe_check_e3.txt zcu104_demo_e3.ltx; do ln -s $J/$B/$f $T/J/$B/$f; done
ln -s $J/$K/g474_flash_before.bin $T/J/$K/; touch $T/J/$H/pe_demo.py $T/J/07_WT/v4_pelper_20261222/host/pehost/chip.py $T/J/MORNING_RETEST_20261126/ila_cap2.tcl
echo 'allow_local() { echo "ALLOW_OK stand-in"; }' > $T/J/$Y/allow.sh
echo 'chip_guard() { return 0; }' > $T/J/BOARD_STAGE_PIPELINE/chip_guard.sh; printf 'PIN_GATE_KEY=dry\nPIN_GATE_MASK=dry\n' > $T/J/BOARD_STAGE_PIPELINE/bench_state.env
printf '#!/bin/bash\necho "pin_gate $*" >> %s/calls.log\n' $T > $T/J/$Y/pin_gate_y03.sh
printf '#!/bin/bash\necho "idle_board" >> %s/calls.log; echo IDLE_OK\n' $T > $T/J/$Y/idle_board_y03.sh
printf '#!/bin/bash\necho "g474_state $1" >> %s/calls.log\n' $T > $T/J/REGRESS_b1pb_20261126/g474_state.sh
touch $T/calls.log; grep -v '^#' $PLAN | cut -f1 > $T/rows; echo 0 > $T/at             # the loader is not told the name of the row: the stand-in counts its calls
cat > $T/J/$Y/zcu_exec_y03.sh <<EOF
#!/bin/bash
echo "zcu_exec \$*" | cut -c1-160 >> $T/calls.log
case "\$*" in *sdcard_board.py*) [ $CASE = board_not_ready ] && { echo "no chip"; exit 1; }
    n=\$(( \$(cat $T/at) + 1 )); echo \$n > $T/at; row=\$(sed -n "\${n}p" $T/rows); touch $T/chip_on; for i in \$(seq 6000); do [ -e $T/END ] && break; sleep 0.1; done; rm -f $T/chip_on
    [ -s $T/logs/\${row}_board.txt ] && cat $T/logs/\${row}_board.txt || echo "1.000 READY truth settings [] run bits 1" ;; *RTL_REV*) echo "RTL_REV 0x10" ;; esac
EOF
cat > $T/J/PMOD_HEALTH_20261125/vivado_cs_guard.sh <<EOF
#!/bin/bash
case "\$*" in *ila_series.tcl*) exec python3 -B $KR/test/fake_series.py "\${*: -1}" ;; esac
f=\$(printf '%s\n' "\$@" | grep 's1_idle.csv'); { echo "Sample,pad_in[7:0]"; echo "Radix,HEX"; for i in \$(seq 1200); do echo "\$i,0f"; done; } > "\$f"
EOF
cat > $T/bin/ssh <<EOF
#!/bin/bash
echo "ssh \${*: -1}" | cut -c1-160 >> $T/calls.log
case "\$*" in *"touch ~/pe_k3b/K3B_END"*) touch $T/END ;; *"rm -f ~/pe_k3b/K3B_READY"*) rm -f $T/END ;; *"grep -q"*) [ $CASE != board_not_ready ] ;; *curr2_input*) echo "1	2	3	4" ;; esac
EOF
printf '#!/bin/bash\necho "scp $*" | cut -c1-160 >> %s/calls.log\n' $T > $T/bin/scp
cat > $T/bin/cli <<EOF
#!/bin/bash
echo "cli \$*" | cut -c1-260 >> $T/calls.log
case "\$*" in
  *"-u 0x08000000"*) cp $T/J/$K/g474_flash_before.bin "\${*: -1}"; [ $CASE != other_flash ] || printf x | dd of="\${*: -1}" conv=notrunc 2>/dev/null ;;
  *"-w "*) [ -e $T/chip_on ] && echo "FLASH WRITTEN WHILE THE CHIP RUNS" >> $T/calls.log
           w=\$(sed 's/.*-w \([^ ]*\) .*/\1/' <<< "\$*"); case \$w in *max_*) [ $CASE = flash_fails ] && { echo "Error: stand-in"; exit 1; } ;; esac; echo "\$w" > $T/flash_now; echo "Download verified successfully" ;;
  *"-r32 0x48000000"*) case \$(cat $T/flash_now) in
      *truth*) printf '0x48000000 : EBFFFFAF\n0x48000400 : FFFFFEFF\n' ;;
      *) python3 -I -c "import json; [print('%s : %08X' % (r[1], int(r[3], 16) ^ (0x40000 if '$CASE' == 'pins_wrong' and r[0] == 'GPIOA_MODER' else 0))) for r in json.load(open('$KR/expected_pins.json'))]" ;; esac ;;
esac
EOF
cat > $T/py/serial.py <<'EOF'
# 직렬 포트 대역: 예행에서 이 줄(row)이 받은 바이트를 명령마다 그대로 돌려줌 (셸은 .raw, truth 줄은 .txt)
import os
import re
import sys


class Serial:
    def __init__(self, port, baud, timeout=None, write_timeout=None):
        assert port == "stand-in" and baud == 115200
        self.out, self.blocks, self.boot = b"", {}, b"\r\n"            # an empty line first, as after a late character
        if len(sys.argv) < 3:
            return                                                     # the runner's own check: only an unknown command
        base = os.path.join(os.environ["DRY_LOGS"], os.path.basename(sys.argv[2]))
        if base.endswith(".txt"):
            for b in re.split(r"^# (?:[\d.]+ )?send ", open(base).read(), flags=re.M)[1:]:
                c, t = b.split("\n", 1)
                self.blocks.setdefault(c, []).append("".join(x + "\r\n" for x in t.splitlines() if not x.startswith("#")).encode())
            return
        raw, cut = open(base + ".raw", "rb").read(), []
        for c in re.findall(r"^# [\d.]+ send (.*)$", open(base + ".txt").read(), re.M):
            cut.append((raw.index(c.encode() + b"\r", cut[-1][0] + 1 if cut else 0), c))
        self.boot = raw[:cut[0][0]]
        for (a, c), (b, _) in zip(cut, cut[1:] + [(len(raw), "")]):
            self.blocks.setdefault(c, []).append(raw[a:b])

    def reset_input_buffer(self):
        self.out = self.boot

    def write(self, b):
        c = b.decode().strip()
        q = self.blocks.get(c)
        self.out += q.pop(0) if q else ("TUNE ERR " + c + "\r\n").encode()

    in_waiting = property(lambda s: min(len(s.out), 777))

    def read(self, n):
        r, self.out = self.out[:n], self.out[n:]
        return r

    def readline(self):
        i = self.out.find(b"\n") + 1
        r, self.out = self.out[:i], self.out[i:]
        return r
EOF
chmod +x $T/bin/ssh $T/bin/scp $T/bin/cli
sed -e "s|^R=.*|R=$T/J|" -e "s|^KR=.*; W=.*; DEV=|KR=$KR; W=$(dirname "$KR"); DEV=|" -e "s|/tmp/jane_zcu104|$T/jane_zcu104|g" -e "s|^CLI=.*|CLI=$T/bin/cli|" -e "s|VCP=/dev/serial[^ ;]*|VCP=stand-in|" \
    -e "s|PREREG=\$KR/|PREREG=$T/|" -e "s|^source /tools/Xilinx.*|:|" -e "s|sleep 30$|sleep 1|" -e "s|sleep 20;|sleep 1;|" $KR/run_sdcard.sh > $T/run_dry.sh
! grep -n "/dev/serial\|/tmp/jane\|STM32_Programmer\|settings64\|^R=/mnt\|^VCP" $T/run_dry.sh | grep -v "^[0-9]*:#" || { echo "DRY_RUN refused: a real path is left"; exit 1; }
[ "$(grep -c "$T/jane_zcu104" $T/run_dry.sh)" -ge 4 ] || { echo "DRY_RUN refused: the lock was not moved"; exit 1; }
export PATH=$T/bin:$PATH PYTHONPATH=$T/py DRY_LOGS=$T/logs PYTHONDONTWRITEBYTECODE=1 PLAN; mkdir $T/logs; cp $LOGS/*.txt $LOGS/*.raw $T/logs/; touch $T/jane_zcu104_soak.lock
[ "$(command -v ssh)" = $T/bin/ssh ] && [ "$(command -v scp)" = $T/bin/scp ] || { echo "DRY_RUN refused: ssh is not the stand-in"; exit 1; }
[ $CASE = bad_log ] && sed -i '0,/^00001230  \(..\) /s//00001230  00 /' $(ls $T/logs/find_1328.raw $T/logs/paced_2656_t529_new_1.raw 2>/dev/null | head -1)      # one byte of DATA.BIN comes in wrong
[ $CASE = owner ] && echo "JANE somebody else" > $T/jane_zcu104.owner
[ $CASE = lock ] && { flock $T/jane_zcu104_soak.lock sleep 20 & sleep 0.5; }
{ echo "stand-in of the registration"; PRINT_HASHES=1 bash $T/run_dry.sh; } > $T/PREREG_sdcard.md; [ $CASE = not_stamped ] || touch $T/PREREG_sdcard.md.ots
GO=SDCARD_GO; [ $CASE = dev ] && GO=SDCARD_DEV
env $GO=1 PRECHECK_ONLY=1 bash $T/run_dry.sh | tail -2
set +e; env $GO=1 bash $T/run_dry.sh > $T/run.log 2>&1 & P=$!
[ $CASE = killed ] && { until grep -q "$(grep -q "ila:" $PLAN && echo CAPTURES_READY || echo "sdcard_board.py images_sdcard.json search")" $T/calls.log $T/run.log; do sleep 0.5; done; sleep 9; kill -TERM $P; }
wait $P; RC=$?; set -e
grep -v "^COUNT\|^BOARD\|^ROW \|^ROW_RUN" $T/run.log | cut -c1-260; grep "FAIL" $T/run.log | grep "^ROW " | cut -c1-400 || true
echo "DRY_RUN case $CASE: exit $RC, rows run $(grep -c '^ROW_RUN' $T/run.log || true) of $(wc -l < $T/rows), images written $(grep -c 'cli .*-w ' $T/calls.log || true), resets $(grep -v ' -w ' $T/calls.log | grep -c 'cli .* -rst$' || true), flash written while the chip runs $(grep -c 'FLASH WRITTEN' $T/calls.log || true), owner file left: $([ -e $T/jane_zcu104.owner ] && cat $T/jane_zcu104.owner || echo no), original written back: $(grep -c 'cli .*-w .*g474_flash_before.bin' $T/calls.log || true), current log process gone: $(sleep 1; ps -eo args | grep -c "[r]un_dry.sh.*$N" || true) left ($T)"
