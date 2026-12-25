/* embeddedsw shim: 이 보드는 Zynq UltraScale+ MPSoC(standalone xplatform_info.h 의 XPLAT_ZYNQ_ULTRA_MP = 0x1) */
#ifndef XPLATFORM_INFO_H
#define XPLATFORM_INFO_H
#include "xil_types.h"
#define XPLAT_ZYNQ_ULTRA_MP_SILICON 0x0
#define XPLAT_ZYNQ_ULTRA_MP 0x1
#define XPLAT_ZYNQ 0x4
static inline u32 XGetPlatform_Info(void) { return XPLAT_ZYNQ_ULTRA_MP; }
#endif
