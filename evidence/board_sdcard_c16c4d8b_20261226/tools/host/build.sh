#!/bin/bash
# 변경하지 않은 Zephyr v4.5.1 셸 예제에 sdslot.overlay 와 sdslot.conf 만 더해 클럭별 펌웨어 네 개를 다시 만드는 스크립트
#
#   bash build.sh            builds all four images
#   bash build.sh 1400000    builds one of them
#
# Results: images/<name>/{zephyr.bin,zephyr.elf,zephyr.dts,.config,build.log} and images/SHA256SUMS
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"

export ZEPHYR_TOOLCHAIN_VARIANT=gnuarmemb
export GNUARMEMB_TOOLCHAIN_PATH=${GNUARMEMB_TOOLCHAIN_PATH:-<home>/85_st/stm32cubeide_2.2.0/plugins/com.st.stm32cube.ide.mcu.externaltools.gnu-tools-for-stm32.14.3.rel1.linux64_1.0.100.202602081740/tools}
DTC=${DTC:-/tools/Xilinx/Vitis/2023.1/bin/dtc}

cd "$HOSTDIR/zws"
for hz in ${@:-700000 1400000 2700000 5400000}; do
	name=max_$hz
	out=$HOSTDIR/images/$name
	bld=$HOSTDIR/build/$name
	mkdir -p "$out"
	echo "$(date '+%F %T %Z') $name"
	if ! $RUN west build -p always -b nucleo_g474re -d "$bld" zephyr/samples/subsys/shell/fs -o=-j2 -- \
		-DEXTRA_DTC_OVERLAY_FILE="$HOSTDIR/sdslot.overlay" \
		-DEXTRA_CONF_FILE="$HOSTDIR/sdslot.conf" \
		-DDTS_EXTRA_CPPFLAGS="-DSDSLOT_HZ=$hz" \
		-DDTC="$DTC" > "$out/build.log" 2>&1; then
		tail -20 "$out/build.log"
		echo "FAILED: $name, see $out/build.log"
		exit 1
	fi
	cp "$bld"/zephyr/{zephyr.bin,zephyr.elf,zephyr.dts,.config} "$out/"
done
cd "$HOSTDIR/images"
sha256sum max_*/zephyr.bin max_*/zephyr.elf max_*/zephyr.dts max_*/.config > SHA256SUMS
grep zephyr.bin SHA256SUMS
echo "$(date '+%F %T %Z') done"
