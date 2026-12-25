/* embeddedsw shim: 레지스터 읽기·쓰기. 주소는 ps_bm_map 이 /dev/mem 에서 연 한 page 안이어야 함(밖이면 끝냄), PS_BM_FAKE 면 레지스터 모형(ps_hosts bm) */
#ifndef XIL_IO_H
#define XIL_IO_H
#include "xil_types.h"
u32  ps_bm_in32(UINTPTR a);
void ps_bm_out32(UINTPTR a, u32 v);
#define Xil_In32(a)     ps_bm_in32((UINTPTR)(a))
#define Xil_Out32(a, v) ps_bm_out32((UINTPTR)(a), (u32)(v))
#define Xil_EndianSwap32(v) __builtin_bswap32((u32)(v))
#define Xil_EndianSwap16(v) __builtin_bswap16((u16)(v))
#define Xil_In8(a)      ((u8)(ps_bm_in32((UINTPTR)(a) & ~(UINTPTR)3) >> (8 * ((UINTPTR)(a) & 3))))
#endif
