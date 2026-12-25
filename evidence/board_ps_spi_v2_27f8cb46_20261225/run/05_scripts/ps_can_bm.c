// PS CAN0 를 embeddedsw canps_v3_6 드라이버(수정 없음)로 polling 해 줄 단위 명령(send/recv/status)으로 다루는 리눅스 사용자 프로그램(ps_hosts CAN v2, zcu_exec mmio 로 root 실행)
/*
 * usage: ps_can_bm <can0_ref Hz> <kbit/s> [loopback]
 *   loopback: the controller's internal loopback mode (XCANPS_MODE_LOOPBACK: no bus, every sent frame comes back),
 *             for the development measurement before the stamp; otherwise normal mode.
 *   initialises CAN0 at 0xFF060000 (the only page it maps) with XCanPs_CfgInitialize (which resets the
 *   controller), sets the bit timing for a 75 % sample point in configuration mode, enters normal mode,
 *   then reads commands on stdin, one per line, and answers one line each on stdout:
 *     send <id hex> <ide 0|1> <data hex, 0..16 digits>   -> BM_SENT ok|fifo_full|timeout sr=.. ecr=..
 *     recv <ms>                                           -> BM_RECV <id hex> <ide> <dlc> <data hex> | BM_RECV none
 *     status                                              -> BM_STATUS sr=.. estat=<active|passive|busoff|config> tec=.. rec=.. esr=..
 *     quit                                                -> configuration mode (the controller stops), BM_QUIT
 * Only polled driver functions are used; no interrupt is enabled. The data bytes are given to the driver in
 * frame order in memory (the driver swaps each data word for the register, xcanps.c XCanPs_Send / Recv).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "xcanps.h"
#include "ps_bm_io.h"

static XCanPs can;

static double now_ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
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

static void status_line(const char *tag)
{
	u8 rec, tec;
	u32 sr = XCanPs_GetStatus(&can);
	XCanPs_GetBusErrorCounter(&can, &rec, &tec);
	printf("%s sr=0x%08X estat=%s errwrn=%u tec=%u rec=%u esr=0x%02X\n", tag, sr, estat_name(sr),
	       (sr & XCANPS_SR_ERRWRN_MASK) ? 1U : 0U, tec, rec, XCanPs_GetBusErrorStatus(&can));
	fflush(stdout);
}

/* bit timing: tq per bit q = 8..25 and prescaler BRP = 1..256 with the bit rate within 0.5 % of the request
 * (the smallest error first, then the sample point nearest 75 %); sync + TSEG1 = 75 % of the bit, or less
 * when TSEG1 would exceed 16 tq */
static int timing(unsigned long ref, unsigned long rate, u8 *brp, u8 *ts1, u8 *ts2, u8 *sjw, unsigned *nq, double *actual)
{
	double n = (double)ref / (double)rate, best = 1.0, best_sp = 1.0;
	int found = 0;
	for (unsigned q = 25; q >= 8; q--) {
		unsigned long b = (unsigned long)(n / q + 0.5);
		if (b < 1 || b > 256) continue;
		double err = ((double)b * q - n) / n;
		if (err < 0) err = -err;
		unsigned t1 = (unsigned)((q * 3 + 2) / 4) - 1;
		if (t1 > 16) t1 = 16;                          /* TSEG1 at most 16 tq: the sample point moves earlier */
		unsigned t2 = q - 1 - t1;
		if (err > 0.005 || t1 < 1 || t1 > 16 || t2 < 1 || t2 > 8) continue;
		double spd = (t1 + 1.0) / q - 0.75;
		if (spd < 0) spd = -spd;
		if (!found || err < best - 1e-9 || (err < best + 1e-9 && spd < best_sp - 1e-9)) {
			best = err; best_sp = spd; found = 1;
			*brp = (u8)(b - 1); *ts1 = (u8)(t1 - 1); *ts2 = (u8)(t2 - 1);
			*sjw = (u8)((t2 >= 4 ? 4 : t2) - 1);
			*nq = q;
			*actual = (double)ref / ((double)b * q);
		}
	}
	return found ? 0 : -1;
}

static int hexbytes(const char *s, u8 *out)
{
	int n = 0;
	size_t len = strlen(s);
	if (len % 2 || len > 16) return -1;
	for (size_t i = 0; i < len; i += 2) {
		unsigned v;
		if (sscanf(s + i, "%2x", &v) != 1) return -1;
		out[n++] = (u8)v;
	}
	return n;
}

int main(int argc, char **argv)
{
	if (argc != 3 && !(argc == 4 && !strcmp(argv[3], "loopback"))) { fprintf(stderr, "usage: ps_can_bm <can0_ref Hz> <kbit/s> [loopback]\n"); return 2; }
	u8 mode = argc == 4 ? (u8)XCANPS_MODE_LOOPBACK : (u8)XCANPS_MODE_NORMAL;
	unsigned long ref = strtoul(argv[1], NULL, 0), rate = strtoul(argv[2], NULL, 0) * 1000UL;
	u8 brp = 0, ts1 = 0, ts2 = 0, sjw = 0;
	unsigned nq = 0;
	double actual = 0;
	if (timing(ref, rate, &brp, &ts1, &ts2, &sjw, &nq, &actual)) {
		printf("BM_INIT FAIL no bit timing within 0.5 %% for ref %lu Hz and %lu bit/s\n", ref, rate);
		return 3;
	}
	XCanPs_Config cfg = { 0, ps_bm_map(0xFF060000U) };
	if (XCanPs_CfgInitialize(&can, &cfg, cfg.BaseAddr) != XST_SUCCESS) { printf("BM_INIT FAIL CfgInitialize\n"); return 4; }
	XCanPs_EnterMode(&can, XCANPS_MODE_CONFIG);
	double t0 = now_ms();
	while (XCanPs_GetMode(&can) != XCANPS_MODE_CONFIG)
		if (now_ms() - t0 > 100) { printf("BM_INIT FAIL config mode\n"); return 5; }
	if (XCanPs_SetBaudRatePrescaler(&can, brp) != XST_SUCCESS ||
	    XCanPs_SetBitTiming(&can, sjw, ts2, ts1) != XST_SUCCESS) { printf("BM_INIT FAIL timing\n"); return 6; }
	XCanPs_EnterMode(&can, mode);
	t0 = now_ms();
	while (XCanPs_GetMode(&can) != mode)
		if (now_ms() - t0 > 100) { printf("BM_INIT FAIL %s mode (sr 0x%08X)\n", mode == XCANPS_MODE_NORMAL ? "normal" : "loopback", XCanPs_GetStatus(&can)); return 7; }
	printf("BM_INIT OK %s ref %lu rate %lu actual %.1f (%+.3f %%) tq/bit %u brp %u ts1 %u ts2 %u sjw %u (register values) sample point %.3f\n",
	       mode == XCANPS_MODE_NORMAL ? "normal" : "loopback", ref, rate, actual, (actual - rate) * 100.0 / rate, nq, brp, ts1, ts2, sjw, (ts1 + 2.0) / nq);
	status_line("BM_STATUS");
	char line[256];
	while (fgets(line, sizeof line, stdin)) {
		char cmd[16] = "", a1[32] = "", a2[8] = "", a3[40] = "";
		int na = sscanf(line, "%15s %31s %7s %39s", cmd, a1, a2, a3);
		if (na >= 3 && !strcmp(cmd, "send")) {
			u32 id = (u32)strtoul(a1, NULL, 16), ide = (u32)atoi(a2), fr[4] = { 0, 0, 0, 0 };
			u8 d[8];
			int n = hexbytes(na >= 4 ? a3 : "", d);
			if (n < 0) { printf("BM_SENT bad_data\n"); fflush(stdout); continue; }
			fr[0] = ide ? XCanPs_CreateIdValue((id >> 18) & 0x7FFU, 1U, 1U, id & 0x3FFFFU, 0U)
			            : XCanPs_CreateIdValue(id & 0x7FFU, 0U, 0U, 0U, 0U);
			fr[1] = XCanPs_CreateDlcValue((u32)n);
			memcpy((u8 *)&fr[2], d, (size_t)n);
			XCanPs_IntrClear(&can, XCANPS_IXR_TXOK_MASK);
			s32 st = XCanPs_Send(&can, fr);
			const char *res = "ok";
			if (st != XST_SUCCESS) res = "fifo_full";
			else {
				t0 = now_ms();
				while (!(XCanPs_IntrGetStatus(&can) & XCANPS_IXR_TXOK_MASK))
					if (now_ms() - t0 > 200) { res = "timeout"; break; }
				XCanPs_IntrClear(&can, XCANPS_IXR_TXOK_MASK);
			}
			char tag[40];
			snprintf(tag, sizeof tag, "BM_SENT %s", res);
			status_line(tag);
		} else if (na >= 2 && !strcmp(cmd, "recv")) {
			double lim = atof(a1);
			u32 fr[4];
			t0 = now_ms();
			int got = 0;
			while (now_ms() - t0 <= lim)
				if (XCanPs_Recv(&can, fr) == XST_SUCCESS) { got = 1; break; }
			if (!got) { printf("BM_RECV none\n"); fflush(stdout); continue; }
			u32 ide = (fr[0] & XCANPS_IDR_IDE_MASK) ? 1U : 0U;
			u32 id = ide ? (((fr[0] & XCANPS_IDR_ID1_MASK) >> XCANPS_IDR_ID1_SHIFT) << 18) |
			               ((fr[0] & XCANPS_IDR_ID2_MASK) >> XCANPS_IDR_ID2_SHIFT)
			             : (fr[0] & XCANPS_IDR_ID1_MASK) >> XCANPS_IDR_ID1_SHIFT;
			u32 dlc = (fr[1] & XCANPS_DLCR_DLC_MASK) >> XCANPS_DLCR_DLC_SHIFT;
			printf("BM_RECV %08X %u %u ", id, ide, dlc);
			for (u32 i = 0; i < dlc && i < 8; i++) printf("%02x", ((u8 *)&fr[2])[i]);
			printf("\n");
			fflush(stdout);
		} else if (!strcmp(cmd, "status")) {
			status_line("BM_STATUS");
		} else if (!strcmp(cmd, "quit")) {
			XCanPs_EnterMode(&can, XCANPS_MODE_CONFIG);
			printf("BM_QUIT\n");
			fflush(stdout);
			return 0;
		} else {
			printf("BM_ERR unknown command\n");
			fflush(stdout);
		}
	}
	XCanPs_EnterMode(&can, XCANPS_MODE_CONFIG);
	return 0;
}
