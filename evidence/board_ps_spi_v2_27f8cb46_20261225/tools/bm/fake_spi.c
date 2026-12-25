// libps_spi_bm 의 호스트 시험용 SPI0 레지스터 모형: TXD 쓰기를 RX FIFO 로 되돌리고(byte ^ 0xFF), CR 의 slave select 와 ER 를 찍음
#include <stdio.h>
#include "xil_types.h"
#include "xspips_hw.h"
#include "ps_bm_io.h"

static u8 rxq[256];
static int rh, rt;

u32 ps_bm_fake_read(u32 off, u32 v)
{
	if (off == XSPIPS_SR_OFFSET) v = XSPIPS_IXR_TXOW_MASK | (rh != rt ? XSPIPS_IXR_RXNEMPTY_MASK : 0U);
	if (off == XSPIPS_RXD_OFFSET) v = (rh != rt) ? rxq[rh++ & 255] : 0xEEU;
	if (off == 0xFCU) v = 0x00090106U;
	return v;
}

void ps_bm_fake_write(u32 off, u32 v, u32 *pg)
{
	(void)pg;
	if (off == XSPIPS_TXD_OFFSET) rxq[rt++ & 255] = (u8)(v ^ 0xFFU);
	if (off == XSPIPS_CR_OFFSET) fprintf(stderr, "FAKE_CR 0x%08X ss=%u\n", v, (v & XSPIPS_CR_SSCTRL_MASK) >> 10);
	if (off == XSPIPS_ER_OFFSET) fprintf(stderr, "FAKE_ER %u\n", v);
}
