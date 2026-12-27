#!/bin/bash
# 등록된 호스트 이미지와 같은 Zephyr, 응용, 설정에서 SPI 의 DMA 만 끈 펌웨어와, 보내는 DMA 의 요청 번호만 바꾼 펌웨어를 만드는 스크립트 (../../host 는 읽기만 함)
#
#   bash build.sh            builds nodma_700000, nodma_1400000 and nodma_2700000 (nodma.conf: no DMA; log.conf: room for more log lines)
#   bash build.sh paced      builds paced_2700000: with DMA, but the sending channel follows timer 6 (paced.overlay)
#   bash build.sh control    builds the registered image max_1400000 once more here and compares it with host/images (it has to be the same file)
#
# Results: images/<name>/{zephyr.bin,zephyr.elf,zephyr.dts,.config,build.log} and images/SHA256SUMS
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../../host/env.sh"
# everything that a build writes besides its own folder goes here and not to host/
export HOME=$HERE/tmp/home XDG_CACHE_HOME=$HERE/tmp/cache XDG_CONFIG_HOME=$HERE/tmp/config XDG_DATA_HOME=$HERE/tmp/data PYTHONPYCACHEPREFIX=$HERE/tmp/pycache TMPDIR=$HERE/tmp/tmp
mkdir -p "$HOME" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$TMPDIR"
export ZEPHYR_TOOLCHAIN_VARIANT=gnuarmemb
export GNUARMEMB_TOOLCHAIN_PATH=${GNUARMEMB_TOOLCHAIN_PATH:-<home>/85_st/stm32cubeide_2.2.0/plugins/com.st.stm32cube.ide.mcu.externaltools.gnu-tools-for-stm32.14.3.rel1.linux64_1.0.100.202602081740/tools}
DTC=${DTC:-/tools/Xilinx/Vitis/2023.1/bin/dtc}

image() {   # image <name> <highest clock> <configuration files> [<second overlay>]: as host/build.sh, one job on core 7
	local out=$HERE/images/$1 bld=$HERE/tmp/build/$1
	mkdir -p "$out"
	echo "$(date '+%F %T %Z') $1"
	if ! taskset -c 7 nice -n 19 west build -p always -b nucleo_g474re -d "$bld" zephyr/samples/subsys/shell/fs -o=-j1 -- \
		-DEXTRA_DTC_OVERLAY_FILE="$HOSTDIR/sdslot.overlay${4:+;$4}" \
		-DEXTRA_CONF_FILE="$3" \
		-DDTS_EXTRA_CPPFLAGS="-DSDSLOT_HZ=$2" \
		-DDTC="$DTC" > "$out/build.log" 2>&1; then
		tail -20 "$out/build.log"
		echo "FAILED: $1, see $out/build.log"
		exit 1
	fi
	cp "$bld"/zephyr/{zephyr.bin,zephyr.elf,zephyr.dts,.config} "$out/"
}

cd "$HOSTDIR/zws"
if [ "${1:-}" = control ]; then
	image control_1400000 1400000 "$HOSTDIR/sdslot.conf"
	for f in zephyr.bin zephyr.dts .config; do
		cmp "$HERE/images/control_1400000/$f" "$HOSTDIR/images/max_1400000/$f" && echo "$f is the registered one"
	done
else
	if [ "${1:-}" = paced ]; then
		image paced_2700000 2700000 "$HOSTDIR/sdslot.conf" "$HERE/paced.overlay"
	else
		for hz in 700000 1400000 2700000; do
			image nodma_$hz $hz "$HOSTDIR/sdslot.conf;$HERE/nodma.conf;$HERE/log.conf"
		done
	fi
	cd "$HERE/images"
	sha256sum {nodma,paced}_*/zephyr.{bin,elf,dts} {nodma,paced}_*/.config > SHA256SUMS
	grep zephyr.bin SHA256SUMS
fi
echo "$(date '+%F %T %Z') done"
