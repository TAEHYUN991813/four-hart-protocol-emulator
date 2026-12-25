#!/bin/bash
# QSPI 브리지 데몬을 멈추고 KD240에 pe-host 앱(AXI IIC/Quad SPI host 비트+overlay)을 올려 /dev/i2c-*, /dev/spidev* 를 확인하는 적재 스크립트 (복구는 restore_bridge.sh 를 따로 호출)
set -u
B=${FPGA_BUILD:-$(realpath "$(dirname "$0")/..")/build}/kd240_host
APP=pe-host

for f in kd240_host.bit.bin pe_host.dtbo shell.json; do
    [ -s $B/$f ] || { echo "missing $B/$f"; exit 1; }
done

echo "--- stop kd240 bridge daemon"
bash $(dirname "$(realpath "$0")")/stop_daemons.sh kd240 || { echo "ABORT: a daemon or /dev/mem user is still alive; PL left unchanged"; exit 2; }

echo "--- copy app files"
timeout 30 ssh kd240 'rm -rf /tmp/pe_host && mkdir -p /tmp/pe_host' || exit 1
scp -q $B/kd240_host.bit.bin $B/pe_host.dtbo $B/shell.json kd240:/tmp/pe_host/ || exit 1

echo "--- kd240 load $APP"
timeout 60 ssh kd240 "sudo mkdir -p /lib/firmware/xilinx/$APP && sudo cp /tmp/pe_host/* /lib/firmware/xilinx/$APP/ && md5sum /lib/firmware/xilinx/$APP/*
sudo xmutil unloadapp; sudo xmutil loadapp $APP; sudo xmutil listapps | grep -E '$APP|qspi'
sudo modprobe spi-xilinx; sudo modprobe spidev
sleep 1
echo '--- dmesg'; sudo dmesg | grep -iE 'xiic|i2c@a0000000|xilinx_spi|spi@a0010000|spidev|a0010000|a0000000|pe_host' | tail -20
echo '--- devices'
for d in /sys/bus/i2c/devices/i2c-*; do echo \$(basename \$d) \$(cat \$d/name) \$(readlink -f \$d/device 2>/dev/null); done
ls -l /dev/i2c-* /dev/spidev* 2>&1
ls /sys/bus/spi/devices/ 2>&1
# fallback when spidev did not bind by compatible: force the driver on the PL SPI device
for s in /sys/bus/spi/devices/spi*; do
    case \$(readlink -f \$s) in *a0010000*)
        [ -e \$s/driver ] || { echo spidev | sudo tee \$s/driver_override >/dev/null; echo \$(basename \$s) | sudo tee /sys/bus/spi/drivers/spidev/bind >/dev/null; echo forced spidev on \$(basename \$s); } ;;
    esac
done
ls -l /dev/spidev* 2>&1"
echo "HOST_LOAD_END (run restore_bridge.sh afterwards; it removes pe-peer only, also rm -rf /lib/firmware/xilinx/$APP if wanted)"
