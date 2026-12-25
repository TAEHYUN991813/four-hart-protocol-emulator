// PS CAN0 를 embeddedsw canps_v3_6 드라이버(수정 없음)로 다루며, 칩의 ACK bit 위치 탐색 동안 평범한 데이터 프레임을 TX FIFO 가 비지 않게 넣고 오류 카운터·상태를 세는 리눅스 사용자 프로그램(board_can_sp, zcu_exec mmio 로 root 실행)
/*
 * usage: ps_can_flood [loopback]
 *   loopback: the controller's internal loopback mode (no bus), for development only; otherwise normal mode.
 *   Maps CAN0 at 0xFF060000 only (ps_bm_io.c refuses any other page), resets the controller with XCanPs_CfgInitialize
 *   and stays in configuration mode until "cfg". No clock register is touched; the CAN reference clock is whatever the
 *   system set. Only polled driver functions are used; no interrupt is enabled.
 * Commands on stdin, one per line; every answer is one line on stdout, flushed at once:
 *   cfg <brp> <ts1> <ts2> <sjw>   numbers of tq (the register fields hold one less): brp 1..256, ts1 1..16, ts2 1..8,
 *                                 sjw 1..4 (the ranges of BRPR and BTR, checked here before the driver's assertions).
 *                                 XCanPs_Reset first (TX FIFO, TEC, REC and the bus off state start from zero for every
 *                                 setting; xcanps.h: bus off needs a reset), then configuration mode,
 *                                 XCanPs_SetBaudRatePrescaler, XCanPs_SetBitTiming, then normal mode.
 *                                 -> CF_CFG ok brpr=0x.. btr=0x.. (both read back from the registers) | CF_CFG FAIL <why>
 *   go <seed> <dlc_max>           -> CF_GO, then data frames with a random standard or extended id, a random length
 *                                 0..dlc_max and random bytes (xorshift32 from seed) go to XCanPs_Send whenever the TX
 *                                 FIFO has room, until the next line arrives on stdin; that line is then read as a command.
 *   stop                          puts no new frame in, polls until txok == queued (every queued frame sent), at most
 *                                 500 ms, then
 *                                 -> CF_STOP queued=.. left=.. tec=.. rec=.. tec_max=.. rec_max=.. passive=.. busoff=..
 *                                    acker=.. other_err=.. txok=.. isr_error=.. arblst=.. fifo_empty=0|1
 *   status                        -> CF_STATUS sr=.. estat=<active|passive|busoff|config> errwrn=.. tec=.. rec=.. esr=..
 *   quit                          -> configuration mode (the controller stops), CF_QUIT
 *
 * What is counted, from the start of the last "go" (one poll = one pass of the loop, a few microseconds; a frame at
 * 1 Mbit/s or slower takes at least 44 us, so a poll sees each event of the bus at most once in practice):
 *   tec_max, rec_max  the largest TEC and REC read from ECR at any poll.
 *   passive, busoff   how many times SR ESTAT went into error passive / bus off from another state (a stay counts once).
 *   acker, other_err  ESR is sticky and written 1 to clear: at each poll the set bits are counted (ACKER into acker;
 *                     BERR, STER, FMER, CRCER each into other_err) and then cleared with XCanPs_ClearBusErrorStatus.
 *                     Two errors of the same kind between two polls count as one, so these are lower bounds.
 *   txok, isr_error, arblst  the same for the ISR bits TXOK, ERROR, ARBLST (cleared with XCanPs_IntrClear after each poll).
 *   left              queued - txok: the frames put in the TX FIFO and not yet sent (exact while no two TXOK fall between
 *                     two polls). fifo_empty is the ISR TXFEMP bit, which latches when the FIFO becomes empty and is
 *                     cleared at "go": 1 means the FIFO was empty at some moment after go (on the board the bit stood
 *                     already at go, so the first stop did not wait; 2026-12-25).
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <time.h>
#include <unistd.h>
#include "xcanps.h"
#include "ps_bm_io.h"

static XCanPs can;
static u8 run_mode = (u8)XCANPS_MODE_NORMAL;

static double now_ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static void out(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
#include <stdarg.h>
static void out(const char *fmt, ...)
{
	va_list ap;
	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	fputc('\n', stdout);
	fflush(stdout);
}

/* stdin without stdio buffering, so that "is a line waiting?" (select) and the lines read agree */
static char ibuf[1024];
static size_t ilen;
static int ieof;

static int line_ready(void)
{
	return memchr(ibuf, '\n', ilen) != NULL;
}

static void fill(int wait)
{
	if (ieof || ilen >= sizeof ibuf - 1) return;
	fd_set s;
	FD_ZERO(&s);
	FD_SET(0, &s);
	struct timeval tv = { 0, 0 };
	if (select(1, &s, NULL, NULL, wait ? NULL : &tv) <= 0) return;
	ssize_t n = read(0, ibuf + ilen, sizeof ibuf - 1 - ilen);
	if (n <= 0) { if (n == 0 || errno != EINTR) ieof = 1; return; }
	ilen += (size_t)n;
}

/* a line waiting now (no wait), or -1 */
static int poll_line(void)
{
	if (!line_ready()) fill(0);
	return line_ready() || (ieof && ilen) ? 1 : (ieof ? -1 : 0);
}

/* the next line (blocking); 0 at the end of input */
static int get_line(char *dst, size_t cap)
{
	while (!line_ready() && !ieof) fill(1);
	if (!ilen) return 0;
	char *nl = memchr(ibuf, '\n', ilen);
	size_t n = nl ? (size_t)(nl - ibuf) + 1 : ilen;
	size_t c = n < cap - 1 ? n : cap - 1;
	memcpy(dst, ibuf, c);
	dst[c] = 0;
	memmove(ibuf, ibuf + n, ilen - n);
	ilen -= n;
	return 1;
}

static const char *estat_name(u32 sr)
{
	if (sr & XCANPS_SR_CONFIG_MASK) return "config";
	switch ((sr & XCANPS_SR_ESTAT_MASK) >> XCANPS_SR_ESTAT_SHIFT) {
	case 1: return "active";
	case 2: return "passive";
	case 3: return "busoff";
	default: return "unknown";
	}
}

static int wait_mode(u8 m)
{
	double t0 = now_ms();
	while (XCanPs_GetMode(&can) != m)
		if (now_ms() - t0 > 100) return -1;
	return 0;
}

static void status_line(void)
{
	u8 rec, tec;
	u32 sr = XCanPs_GetStatus(&can);
	XCanPs_GetBusErrorCounter(&can, &rec, &tec);
	out("CF_STATUS sr=0x%08X estat=%s errwrn=%u tec=%u rec=%u esr=0x%02X", sr, estat_name(sr),
	    (sr & XCANPS_SR_ERRWRN_MASK) ? 1U : 0U, tec, rec, XCanPs_GetBusErrorStatus(&can));
}

static void cmd_cfg(const char *args)
{
	unsigned brp, ts1, ts2, sjw;
	if (sscanf(args, "%u %u %u %u", &brp, &ts1, &ts2, &sjw) != 4) { out("CF_CFG FAIL usage: cfg <brp> <ts1> <ts2> <sjw> (tq)"); return; }
	if (brp < 1 || brp > 256) { out("CF_CFG FAIL brp %u outside 1..256", brp); return; }
	if (ts1 < 1 || ts1 > 16) { out("CF_CFG FAIL ts1 %u outside 1..16", ts1); return; }
	if (ts2 < 1 || ts2 > 8) { out("CF_CFG FAIL ts2 %u outside 1..8", ts2); return; }
	if (sjw < 1 || sjw > 4) { out("CF_CFG FAIL sjw %u outside 1..4", sjw); return; }
	XCanPs_Reset(&can);   /* frames left from the last setting do not go out before the next go; TEC, REC, bus off cleared */
	XCanPs_EnterMode(&can, XCANPS_MODE_CONFIG);
	if (wait_mode(XCANPS_MODE_CONFIG)) { out("CF_CFG FAIL configuration mode not reached (sr 0x%08X)", XCanPs_GetStatus(&can)); return; }
	if (XCanPs_SetBaudRatePrescaler(&can, (u8)(brp - 1)) != XST_SUCCESS) { out("CF_CFG FAIL XCanPs_SetBaudRatePrescaler"); return; }
	if (XCanPs_SetBitTiming(&can, (u8)(sjw - 1), (u8)(ts2 - 1), (u8)(ts1 - 1)) != XST_SUCCESS) { out("CF_CFG FAIL XCanPs_SetBitTiming"); return; }
	u32 brpr = XCanPs_ReadReg(can.CanConfig.BaseAddr, XCANPS_BRPR_OFFSET);
	u32 btr = XCanPs_ReadReg(can.CanConfig.BaseAddr, XCANPS_BTR_OFFSET);
	XCanPs_EnterMode(&can, run_mode);
	if (wait_mode(run_mode)) { out("CF_CFG FAIL %s mode not reached (sr 0x%08X)", run_mode == XCANPS_MODE_NORMAL ? "normal" : "loopback", XCanPs_GetStatus(&can)); return; }
	out("CF_CFG ok brpr=0x%02X btr=0x%03X", brpr, btr);
}

/* counters of the last "go" */
static unsigned long queued, txok, isr_err, arblst, acker, other_err, passive, busoff;
static unsigned tec_max, rec_max;
static unsigned last_estat;

static u32 rng;
static u32 xs(void)
{
	rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
	return rng;
}

static void poll_counters(void)
{
	u8 rec, tec;
	XCanPs_GetBusErrorCounter(&can, &rec, &tec);
	if (tec > tec_max) tec_max = tec;
	if (rec > rec_max) rec_max = rec;
	u32 sr = XCanPs_GetStatus(&can);
	unsigned e = (sr & XCANPS_SR_ESTAT_MASK) >> XCANPS_SR_ESTAT_SHIFT;
	if (e != last_estat) {
		if (e == 2) passive++;
		if (e == 3) busoff++;
		last_estat = e;
	}
	u32 esr = XCanPs_GetBusErrorStatus(&can);
	if (esr) {
		if (esr & XCANPS_ESR_ACKER_MASK) acker++;
		other_err += !!(esr & XCANPS_ESR_BERR_MASK) + !!(esr & XCANPS_ESR_STER_MASK) + !!(esr & XCANPS_ESR_FMER_MASK) + !!(esr & XCANPS_ESR_CRCER_MASK);
		XCanPs_ClearBusErrorStatus(&can, esr);
	}
	u32 isr = XCanPs_IntrGetStatus(&can) & (XCANPS_IXR_TXOK_MASK | XCANPS_IXR_ERROR_MASK | XCANPS_IXR_ARBLST_MASK);
	if (isr) {
		txok += !!(isr & XCANPS_IXR_TXOK_MASK);
		isr_err += !!(isr & XCANPS_IXR_ERROR_MASK);
		arblst += !!(isr & XCANPS_IXR_ARBLST_MASK);
		XCanPs_IntrClear(&can, isr);
	}
}

static void cmd_go(const char *args)
{
	unsigned long seed;
	unsigned dlc_max;
	if (sscanf(args, "%lu %u", &seed, &dlc_max) != 2 || dlc_max > 8) { out("CF_GO FAIL usage: go <seed> <dlc_max 0..8>"); return; }
	u32 sr = XCanPs_GetStatus(&can);
	if (sr & XCANPS_SR_CONFIG_MASK) { out("CF_GO FAIL the controller is in configuration mode (cfg first)"); return; }
	rng = (u32)seed ? (u32)seed : 1U;
	queued = txok = isr_err = arblst = acker = other_err = passive = busoff = 0;
	tec_max = rec_max = 0;
	last_estat = (sr & XCANPS_SR_ESTAT_MASK) >> XCANPS_SR_ESTAT_SHIFT;
	XCanPs_ClearBusErrorStatus(&can, XCanPs_GetBusErrorStatus(&can));
	XCanPs_IntrClear(&can, XCANPS_IXR_TXOK_MASK | XCANPS_IXR_ERROR_MASK | XCANPS_IXR_ARBLST_MASK | XCANPS_IXR_TXFEMP_MASK);
	out("CF_GO");
	u32 fr[4];
	int have = 0;
	while (!poll_line()) {
		if (!have) {
			u32 ext = xs() & 1U, id = xs(), n = dlc_max ? xs() % (dlc_max + 1) : 0;
			fr[0] = ext ? XCanPs_CreateIdValue((id >> 18) & 0x7FFU, 1U, 1U, id & 0x3FFFFU, 0U)
			            : XCanPs_CreateIdValue(id & 0x7FFU, 0U, 0U, 0U, 0U);
			fr[1] = XCanPs_CreateDlcValue(n);
			fr[2] = xs();
			fr[3] = xs();
			have = 1;
		}
		if (XCanPs_Send(&can, fr) == XST_SUCCESS) { queued++; have = 0; }
		poll_counters();
	}
}

static void cmd_stop(void)
{
	double t0 = now_ms();
	poll_counters();
	while (txok < queued && now_ms() - t0 < 500)
		poll_counters();
	u8 rec, tec;
	XCanPs_GetBusErrorCounter(&can, &rec, &tec);
	u32 femp = (XCanPs_IntrGetStatus(&can) & XCANPS_IXR_TXFEMP_MASK) ? 1U : 0U;
	out("CF_STOP queued=%lu left=%ld tec=%u rec=%u tec_max=%u rec_max=%u passive=%lu busoff=%lu acker=%lu other_err=%lu txok=%lu isr_error=%lu arblst=%lu fifo_empty=%u",
	    queued, (long)queued - (long)txok, tec, rec, tec_max, rec_max, passive, busoff, acker, other_err, txok, isr_err, arblst, femp);
}

int main(int argc, char **argv)
{
	if (argc > 2 || (argc == 2 && strcmp(argv[1], "loopback"))) { fprintf(stderr, "usage: ps_can_flood [loopback]\n"); return 2; }
	if (argc == 2) run_mode = (u8)XCANPS_MODE_LOOPBACK;
	XCanPs_Config cfg = { 0, ps_bm_map(0xFF060000U) };
	if (XCanPs_CfgInitialize(&can, &cfg, cfg.BaseAddr) != XST_SUCCESS) { out("CF_INIT FAIL CfgInitialize"); return 4; }
	XCanPs_EnterMode(&can, XCANPS_MODE_CONFIG);
	if (wait_mode(XCANPS_MODE_CONFIG)) { out("CF_INIT FAIL configuration mode"); return 5; }
	out("CF_INIT ok %s (configuration mode until cfg)", run_mode == XCANPS_MODE_NORMAL ? "normal" : "loopback");
	char line[256];
	while (get_line(line, sizeof line)) {
		char cmd[16] = "";
		int off = 0;
		if (sscanf(line, "%15s %n", cmd, &off) < 1) continue;
		const char *args = line + off;
		if (!strcmp(cmd, "cfg")) cmd_cfg(args);
		else if (!strcmp(cmd, "go")) cmd_go(args);
		else if (!strcmp(cmd, "stop")) cmd_stop();
		else if (!strcmp(cmd, "status")) status_line();
		else if (!strcmp(cmd, "quit")) {
			XCanPs_EnterMode(&can, XCANPS_MODE_CONFIG);
			out("CF_QUIT");
			return 0;
		} else out("CF_ERR unknown command %s", cmd);
	}
	XCanPs_EnterMode(&can, XCANPS_MODE_CONFIG);
	return 0;
}
