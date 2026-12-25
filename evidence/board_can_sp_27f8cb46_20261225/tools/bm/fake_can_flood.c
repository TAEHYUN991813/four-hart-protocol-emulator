// ps_can_flood 의 호스트 자체 시험용 CAN0 레지스터 모형: 모드(SRR/MSR -> SR), 64 칸 TX FIFO(TXFLL, 비는 순간 걸리는 TXFEMP 래치), ECR 을 네 번 읽을 때마다(poll 네 번에 한 번, 버스가 FIFO 보다 느리듯) 한 프레임을 보냄(TXOK), FAKE_ACKER=<n> 이면 n 번째 시도마다 ACK 오류(ESR ACKER, ISR ERROR, TEC +8, 다시 보냄)와 TEC 에 따른 passive·bus off
#include <stdio.h>
#include <stdlib.h>
#include "xil_types.h"
#include "xcanps_hw.h"
#include "ps_bm_io.h"

static int count;            /* frames in the TX FIFO */
static int tec, rec_;        /* error counters (TEC above 255 = bus off) */
static int attempt;          /* transmission attempts since reset */
static int period = -1;      /* FAKE_ACKER: every period-th attempt gets no ACK (0 = never) */
static int polls;            /* ECR reads: one attempt every 4th (the bus is slower than the polls, so the FIFO fills) */
static u32 esr, isr;         /* sticky bits, cleared by writing 1 (ESR) or by ICR (ISR) */

static int running(const u32 *pg)
{
	return (pg[XCANPS_SRR_OFFSET / 4] & XCANPS_SRR_CEN_MASK) != 0;
}

static u32 sr_now(const u32 *pg)
{
	if (!running(pg)) return XCANPS_SR_CONFIG_MASK;
	u32 msr = pg[XCANPS_MSR_OFFSET / 4], v;
	v = (msr & XCANPS_MSR_LBACK_MASK) ? 0U : XCANPS_SR_NORMAL_MASK;   /* LBACK: no NORMAL, SLEEP or CONFIG bit */
	u32 e = tec > 255 ? 3U : (tec >= 128 || rec_ >= 128) ? 2U : 1U;
	v |= e << XCANPS_SR_ESTAT_SHIFT;
	if (tec >= 96) v |= XCANPS_SR_ERRWRN_MASK;
	if (count >= 64) v |= XCANPS_SR_TXFLL_MASK;
	return v;
}

/* one attempt of the frame at the head of the FIFO */
static void step(const u32 *pg)
{
	if (period < 0) { const char *e = getenv("FAKE_ACKER"); period = e ? atoi(e) : 0; }
	if (!running(pg) || count == 0 || tec > 255) return;
	attempt++;
	if (period > 0 && attempt % period == 0) {
		esr |= XCANPS_ESR_ACKER_MASK; isr |= XCANPS_IXR_ERROR_MASK;
		tec += 8;
		if (tec > 255) isr |= XCANPS_IXR_BSOFF_MASK;
		return;                                   /* no ACK: the frame stays and is sent again */
	}
	count--; isr |= XCANPS_IXR_TXOK_MASK;
	if (count == 0) isr |= XCANPS_IXR_TXFEMP_MASK;   /* latched when the FIFO becomes empty, as on the board */
	if (tec > 0) tec--;
}

static u32 *pgp;

u32 ps_bm_fake_read(u32 off, u32 v)
{
	if (!pgp) return v;
	switch (off) {
	case XCANPS_SR_OFFSET: return sr_now(pgp);
	case XCANPS_ECR_OFFSET:   /* at most one attempt per poll: a TXOK is never set twice between two clears, as on the bus */
		if (++polls % 4 == 0) step(pgp);
		return (u32)(tec > 255 ? 255 : tec) | ((u32)rec_ << 8);
	case XCANPS_ESR_OFFSET: return esr;
	case XCANPS_ISR_OFFSET:
		return isr | (count >= 64 ? XCANPS_IXR_TXFLL_MASK : 0U);
	default: return v;
	}
}

void ps_bm_fake_write(u32 off, u32 v, u32 *pg)
{
	pgp = pg;
	if (off == XCANPS_SRR_OFFSET && (v & XCANPS_SRR_SRST_MASK)) {
		for (int i = 0; i < 1024; i++) pg[i] = 0;
		count = tec = rec_ = attempt = 0; esr = 0; isr = XCANPS_IXR_TXFEMP_MASK;   /* empty after reset: the latch stands (board, 12-25) */
	}
	if (off == XCANPS_SRR_OFFSET && !(v & XCANPS_SRR_CEN_MASK)) {   /* configuration mode: the counters and FIFO clear */
		count = tec = rec_ = 0; esr = 0;
	}
	if (off == XCANPS_ESR_OFFSET) esr &= ~v;
	if (off == XCANPS_ICR_OFFSET) isr &= ~v;
	if (off == XCANPS_TXFIFO_DW2_OFFSET) {
		if (count >= 64) { fprintf(stderr, "FAKE_TX write to a full FIFO\n"); exit(71); }
		count++;
	}
}
