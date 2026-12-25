# 보드의 QSPI 브리지 데몬을 멈추고, PL 을 바꿔도 되는지(/dev/mem, spidev, uio 사용자 0) 확인하는 게이트 스크립트
# Usage: stop_daemons.sh zcu104|kd240 ...  Exit 0 only when every named board is safe for a PL change.
# The [z]/[k] patterns keep pkill/pgrep from matching the remote shell's own command line;
# the plain pattern killed that shell first, the daemon kept polling /dev/mem, and the next
# PL change hung the PS (both boards, 2026-11-10).
set -u
RC=0
for BOARD in "$@"; do
  case $BOARD in
    zcu104) PAT='[z]cu_mcu_daemon.py --cmd' ;;
    kd240)  PAT='[k]d_cam_daemon.py --cmd' ;;
    *) echo "STOP_UNKNOWN $BOARD"; RC=1; continue ;;
  esac
  OUT=$(timeout 40 ssh "$BOARD" "sudo pkill -INT -f '$PAT'
for i in \$(seq 1 10); do pgrep -f '$PAT' >/dev/null || break; sleep 1; done
pgrep -f '$PAT' >/dev/null && { sudo pkill -KILL -f '$PAT'; sleep 2; }
U=\$(sudo lsof /dev/mem /dev/spidev* /dev/uio* 2>/dev/null | awk 'NR>1{print \$1,\$2}' | sort -u | tr '\n' ' ')
if [ -z \"\$U\" ] && ! pgrep -f '$PAT' >/dev/null; then echo SAFE; else echo \"BUSY [\$U]\"; fi" 2>&1 | tail -1)
  echo "STOP $BOARD $OUT"
  [ "$OUT" = SAFE ] || RC=1
done
exit $RC
