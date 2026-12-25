// ps_iic_bm 의 x86 모형판용 I2C0 레지스터 모형: 메모리 page 그대로(전송은 흉내 내지 않음), 초기화와 SCL 분주 계산(XIicPs_SetSClk/GetSClk)만 보는 데 씀
#include "xil_types.h"
#include "ps_bm_io.h"
u32 ps_bm_fake_read(u32 off, u32 v) { (void)off; return v; }
void ps_bm_fake_write(u32 off, u32 v, u32 *page) { (void)off; (void)v; (void)page; }
