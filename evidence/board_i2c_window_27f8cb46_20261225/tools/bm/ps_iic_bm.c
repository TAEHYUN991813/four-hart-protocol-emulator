// PS I2C0 를 embeddedsw iicps_v3_17 드라이버(수정 없음)의 polled master 함수로 다루는 리눅스 사용자 프로그램: 줄 단위 명령 write/read/wr_rd, 명령마다 2 s 감시(ps_hosts I2C v2, zcu_exec mmio 로 root 실행)
/*
 * usage: ps_iic_bm <i2c0_ref Hz> <scl Hz>
 *   maps I2C0 0xFF020000 (one page, nothing else), XIicPs_CfgInitialize (resets the controller), XIicPs_SetSClk,
 *   then one command per line on stdin, one answer line on stdout:
 *     write <addr hex> <data hex>       XIicPs_MasterSendPolled (START, address, bytes, STOP)   -> BM_W ok|fail <status>
 *     read <addr hex> <n>               XIicPs_MasterRecvPolled                                 -> BM_R ok <hex> | BM_R fail <status>
 *     wr_rd <addr hex> <data hex> <n>   repeated START: XIicPs_SetOptions(REP_START), send, ClearOptions, recv
 *                                       (the order of an at24 random read)                      -> BM_WR ok <hex> | BM_WR fail <status>
 *     sclk                              XIicPs_GetSClk                                           -> BM_SCLK <Hz>
 *     quit                              XIicPs_Reset, BM_QUIT
 *   Every command has a 2 s alarm: if the driver does not return (a bus held low), it prints BM_TIMEOUT and exits 9.
 */
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "xiicps.h"
#include "ps_bm_io.h"

static XIicPs iic;

static void on_alarm(int s)
{
	(void)s;
	static const char m[] = "BM_TIMEOUT driver did not return in 2 s\n";
	ssize_t r = write(1, m, sizeof m - 1);
	(void)r;
	_exit(9);
}

static int hexbytes(const char *s, u8 *out, int max)
{
	int n = 0;
	size_t len = strlen(s);
	if (len % 2) return -1;
	for (size_t i = 0; i < len && n < max; i += 2) {
		unsigned v;
		if (sscanf(s + i, "%2x", &v) != 1) return -1;
		out[n++] = (u8)v;
	}
	return n;
}

static void hexout(const u8 *b, int n)
{
	for (int i = 0; i < n; i++) printf("%02x", b[i]);
}

int main(int argc, char **argv)
{
	if (argc != 3) { fprintf(stderr, "usage: ps_iic_bm <i2c0_ref Hz> <scl Hz>\n"); return 2; }
	u32 ref = (u32)strtoul(argv[1], NULL, 0), scl = (u32)strtoul(argv[2], NULL, 0);
	signal(SIGALRM, on_alarm);
	XIicPs_Config cfg;
	memset(&cfg, 0, sizeof cfg);
	cfg.BaseAddress = ps_bm_map(0xFF020000U);
	cfg.InputClockHz = ref;
	alarm(2);
	if (XIicPs_CfgInitialize(&iic, &cfg, cfg.BaseAddress) != XST_SUCCESS) { printf("BM_INIT FAIL CfgInitialize\n"); return 4; }
	if (XIicPs_SetSClk(&iic, scl) != XST_SUCCESS) { printf("BM_INIT FAIL SetSClk\n"); return 5; }
	alarm(0);
	printf("BM_INIT OK ref %u scl asked %u got %u\n", ref, scl, XIicPs_GetSClk(&iic));
	fflush(stdout);
	char line[1200];
	static u8 buf[600];
	while (fgets(line, sizeof line, stdin)) {
		char cmd[16] = "", a1[16] = "", a2[1100] = "", a3[16] = "";
		int na = sscanf(line, "%15s %15s %1099s %15s", cmd, a1, a2, a3);
		u16 addr = (u16)strtoul(a1, NULL, 16);
		alarm(2);
		if (na >= 2 && !strcmp(cmd, "write")) {
			int n = hexbytes(na >= 3 ? a2 : "", buf, (int)sizeof buf);
			s32 st = n > 0 ? XIicPs_MasterSendPolled(&iic, buf, n, addr) : XST_INVALID_PARAM;
			printf("BM_W %s %ld\n", st == XST_SUCCESS ? "ok" : "fail", (long)st);
		} else if (na >= 3 && !strcmp(cmd, "read")) {
			int n = atoi(a2);
			s32 st = (n > 0 && n <= (int)sizeof buf) ? XIicPs_MasterRecvPolled(&iic, buf, n, addr) : XST_INVALID_PARAM;
			if (st == XST_SUCCESS) { printf("BM_R ok "); hexout(buf, n); printf("\n"); }
			else printf("BM_R fail %ld\n", (long)st);
		} else if (na >= 4 && !strcmp(cmd, "wr_rd")) {
			u8 w[16];
			int nw = hexbytes(a2, w, (int)sizeof w), n = atoi(a3);
			s32 st = XST_INVALID_PARAM;
			if (nw > 0 && n > 0 && n <= (int)sizeof buf) {
				XIicPs_SetOptions(&iic, XIICPS_REP_START_OPTION);
				st = XIicPs_MasterSendPolled(&iic, w, nw, addr);
				XIicPs_ClearOptions(&iic, XIICPS_REP_START_OPTION);
				if (st == XST_SUCCESS) st = XIicPs_MasterRecvPolled(&iic, buf, n, addr);
			}
			if (st == XST_SUCCESS) { printf("BM_WR ok "); hexout(buf, n); printf("\n"); }
			else printf("BM_WR fail %ld\n", (long)st);
		} else if (!strcmp(cmd, "sclk")) {
			printf("BM_SCLK %u\n", XIicPs_GetSClk(&iic));
		} else if (!strcmp(cmd, "quit")) {
			XIicPs_Reset(&iic);
			printf("BM_QUIT\n");
			fflush(stdout);
			return 0;
		} else {
			printf("BM_ERR unknown command\n");
		}
		alarm(0);
		fflush(stdout);
	}
	XIicPs_Reset(&iic);
	return 0;
}
