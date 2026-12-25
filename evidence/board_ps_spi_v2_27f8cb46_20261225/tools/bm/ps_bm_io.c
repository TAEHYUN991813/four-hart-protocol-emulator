// /dev/mem 에서 허용된 PS 주변장치 한 page(SPI0 0xFF040000, CAN0 0xFF060000, I2C0 0xFF020000 중 하나)만 열고, embeddedsw 드라이버가 쓰는 물리 주소를 그 page 로 옮기며 page 밖은 거부하는 입출력 shim (PS_BM_FAKE 면 레지스터 모형)
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>
#include "xil_types.h"
#include "ps_bm_io.h"

static volatile u32 *page;
static UINTPTR lo, hi;      /* the physical window the driver addresses: [phys, phys + 0x1000) */

#ifdef PS_BM_FAKE
static u32 fake[1024];
#endif

UINTPTR ps_bm_map(u32 phys)
{
	if (phys != 0xFF040000U && phys != 0xFF060000U && phys != 0xFF020000U) {
		fprintf(stderr, "PS_BM_REFUSE address 0x%08X (only SPI0 0xFF040000, CAN0 0xFF060000, I2C0 0xFF020000)\n", phys);
		exit(64);
	}
#ifdef PS_BM_FAKE
	page = fake;
#else
	int fd = open("/dev/mem", O_RDWR | O_SYNC);
	if (fd < 0) { perror("PS_BM /dev/mem"); exit(65); }
	void *m = mmap(NULL, 0x1000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, (off_t)phys);
	close(fd);
	if (m == MAP_FAILED) { perror("PS_BM mmap"); exit(66); }
	page = (volatile u32 *)m;
#endif
	/* the driver gets the physical address (spips keeps it in a u32) and every access is moved here */
	lo = (UINTPTR)phys; hi = lo + 0x1000;
	return lo;
}

static volatile u32 *reg(UINTPTR a)
{
	if (a < lo || a + 4 > hi || (a & 3)) {
		fprintf(stderr, "PS_BM_REFUSE access 0x%lx outside the mapped page\n", (unsigned long)a);
		exit(67);
	}
	return page + (a - lo) / 4;
}

/* SPI0 only (the driver is not changed): XSpiPs_PolledTransfer takes TXOW (TX FIFO below the watermark) in SR as
 * the end of the transfer, reads the RX FIFO and raises the manual chip select at once, while the last byte may
 * still be on the line. On the first SR read with TXOW after a TXD write, this shim waits ps_spi_wait_us (default 40,
 * env PS_SPI_WAIT_US, or ps_spi_set_wait) before it returns SR, and keeps the time from the first TXD write to that
 * read and the SR seen there (ps_spi_meas). Director's decision 12-25 08:02. */
#include <time.h>
static int spi_armed;
static double spi_t0, spi_txow_us;
static u32 spi_sr_at, spi_sr_after;
static long spi_wait_us = -1;

static double now_us(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1e6 + t.tv_nsec / 1e3;
}

void ps_spi_set_wait(long us) { spi_wait_us = us; }

void ps_spi_meas(double *txow_us, u32 *sr_at, u32 *sr_after, long *wait_us)
{
	*txow_us = spi_txow_us; *sr_at = spi_sr_at; *sr_after = spi_sr_after; *wait_us = spi_wait_us;
}

static u32 rd_raw(UINTPTR a)
{
	u32 v = *reg(a);
#ifdef PS_BM_FAKE
	v = ps_bm_fake_read((u32)(a - lo), v);
#endif
	return v;
}

u32 ps_bm_in32(UINTPTR a)
{
	u32 v = rd_raw(a);
	if (lo == 0xFF040000U && a - lo == 0x04U && spi_armed && (v & 0x04U)) {   /* SPI0 SR, TXOW */
		spi_armed = 0;
		spi_txow_us = now_us() - spi_t0;
		spi_sr_at = v;
		if (spi_wait_us < 0) {
			const char *e = getenv("PS_SPI_WAIT_US");
			spi_wait_us = e ? atol(e) : 40;
		}
		if (spi_wait_us > 0) {
			double end = now_us() + spi_wait_us;
			while (now_us() < end) { }
			v = rd_raw(a);
		}
		spi_sr_after = v;
	}
	return v;
}

void ps_bm_out32(UINTPTR a, u32 v)
{
	if (lo == 0xFF040000U && a - lo == 0x1CU && !spi_armed) {   /* SPI0 TXD: the first byte of a transfer */
		spi_armed = 1;
		spi_t0 = now_us();
	}
	*reg(a) = v;
#ifdef PS_BM_FAKE
	ps_bm_fake_write((u32)(a - lo), v, (u32 *)page);
#endif
}
