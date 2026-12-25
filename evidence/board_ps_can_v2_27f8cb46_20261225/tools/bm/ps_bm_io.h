/* ps_bm_io.c 의 선언: 허용 page 매핑과 (PS_BM_FAKE 일 때) 레지스터 모형 갈고리 */
#ifndef PS_BM_IO_H
#define PS_BM_IO_H
#include "xil_types.h"
UINTPTR ps_bm_map(u32 phys);
#ifdef PS_BM_FAKE
u32 ps_bm_fake_read(u32 off, u32 v);
void ps_bm_fake_write(u32 off, u32 v, u32 *page);
#endif
#endif
