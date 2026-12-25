// ps_can_bm 의 호스트 시험용 CAN0 레지스터 모형: 모드(SRR/MSR -> SR), TX FIFO 쓰기를 찍고 TXOK 를 세우며, 미리 넣은 수신 프레임 하나를 RX FIFO 로 내줌
#include <stdio.h>
#include "xil_types.h"
#include "xcanps_hw.h"
#include "ps_bm_io.h"

static int rx_left = 1;
static const u32 rx_frame[4] = {
	/* extended 0x1ABCDEF5, data aa bb cc dd 11 22 33 44 (register format of xcanps_hw.h: ID1 31:21, SRR 20, IDE 19, ID2 18:1) */
	((0x1ABCDEF5U >> 18) << 21) | (1U << 20) | (1U << 19) | ((0x1ABCDEF5U & 0x3FFFFU) << 1),
	8U << 28, 0xAABBCCDDU, 0x11223344U };

static void sync_sr(u32 *pg)
{
	u32 srr = pg[XCANPS_SRR_OFFSET / 4], msr = pg[XCANPS_MSR_OFFSET / 4];
	if (!(srr & XCANPS_SRR_CEN_MASK)) pg[XCANPS_SR_OFFSET / 4] = XCANPS_SR_CONFIG_MASK;
	else if (msr == 0) pg[XCANPS_SR_OFFSET / 4] = XCANPS_SR_NORMAL_MASK | (1U << XCANPS_SR_ESTAT_SHIFT);
	else pg[XCANPS_SR_OFFSET / 4] = (msr & 2U) ? (1U << XCANPS_SR_ESTAT_SHIFT) : 0;   /* LBACK: SR with no NORMAL/SLEEP/CONFIG bit reads as loopback */
}

u32 ps_bm_fake_read(u32 off, u32 v)
{
	if (off == XCANPS_ISR_OFFSET && rx_left) v |= XCANPS_IXR_RXNEMP_MASK;
	if (off >= XCANPS_RXFIFO_ID_OFFSET && off <= XCANPS_RXFIFO_DW2_OFFSET && rx_left) {
		v = rx_frame[(off - XCANPS_RXFIFO_ID_OFFSET) / 4];
		if (off == XCANPS_RXFIFO_DW2_OFFSET) rx_left = 0;
	}
	return v;
}

void ps_bm_fake_write(u32 off, u32 v, u32 *pg)
{
	if (off == XCANPS_SRR_OFFSET && (v & XCANPS_SRR_SRST_MASK)) {
		for (int i = 0; i < 1024; i++) pg[i] = 0;
	}
	if (off == XCANPS_SRR_OFFSET || off == XCANPS_MSR_OFFSET) sync_sr(pg);
	if (off == XCANPS_ICR_OFFSET) pg[XCANPS_ISR_OFFSET / 4] &= ~v;
	if (off == XCANPS_TXFIFO_DW2_OFFSET) {
		fprintf(stderr, "FAKE_TX idr=0x%08X dlc=0x%08X dw1=0x%08X dw2=0x%08X brpr=%u btr=0x%03X\n",
			pg[XCANPS_TXFIFO_ID_OFFSET / 4], pg[XCANPS_TXFIFO_DLC_OFFSET / 4], pg[XCANPS_TXFIFO_DW1_OFFSET / 4], v,
			pg[XCANPS_BRPR_OFFSET / 4], pg[XCANPS_BTR_OFFSET / 4]);
		pg[XCANPS_ISR_OFFSET / 4] |= XCANPS_IXR_TXOK_MASK;
	}
}
