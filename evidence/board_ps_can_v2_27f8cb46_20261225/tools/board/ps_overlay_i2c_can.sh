#!/bin/bash
# ps_overlay.sh(SPI 등록판)의 I2C·CAN 시험용 새 이름 사본: overlay 를 configfs 로 붙이고(apply) 떼고(remove) 상태를 보는(status) 스크립트, 이름은 ps_spi0 ps_i2c0 ps_i2c0_400k ps_i2c0_pg16 ps_can0 만 허용(zcu_exec mmio 로 root 실행)
set -u
cd "$(dirname "$0")"
O=/sys/kernel/config/device-tree/overlays; cmd=${1:?apply|remove|status}; n=${2:?name}
case $n in ps_spi0|ps_i2c0|ps_i2c0_400k|ps_i2c0_pg16|ps_can0) ;; *) echo "PS_OVL_REFUSE name $n"; exit 2 ;; esac
case $cmd in
  apply)  [ -d $O ] || { echo "PS_OVL_REFUSE no configfs overlays"; exit 3; }
          [ -e $O/$n ] && { echo "PS_OVL_REFUSE $n already applied"; exit 4; }
          mkdir $O/$n && cat $n.dtbo > $O/$n/dtbo; sleep 1
          echo "PS_OVL applied $n status $(cat $O/$n/status 2>/dev/null)"; dmesg | tail -8 | sed 's/^/PS_OVL dmesg /'; ls /dev/spidev* 2>/dev/null | sed 's/^/PS_OVL dev /' ;;
  remove) [ -e $O/$n ] || { echo "PS_OVL $n not applied"; exit 0; }
          rmdir $O/$n && echo "PS_OVL removed $n"; dmesg | tail -4 | sed 's/^/PS_OVL dmesg /' ;;
  status) ls $O 2>/dev/null | sed 's/^/PS_OVL present /'; echo "PS_OVL_STATUS_DONE" ;;
  *) echo usage; exit 2 ;;
esac
