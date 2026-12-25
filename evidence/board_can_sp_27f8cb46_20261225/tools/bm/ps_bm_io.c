// /dev/mem 에서 CAN0(0xFF060000) 한 page 만 열고 embeddedsw 드라이버의 물리 주소를 그 page 로 옮기며 page 밖은 거부하는 입출력 shim (board_ps_hosts_sub2/bm/ps_bm_io.c 의 사본에서 SPI0·I2C0 와 SPI 대기 갈고리를 뺀 판, PS_BM_FAKE 면 레지스터 모형)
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
	if (phys != 0xFF060000U) {
		fprintf(stderr, "PS_BM_REFUSE address 0x%08X (only CAN0 0xFF060000)\n", phys);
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

u32 ps_bm_in32(UINTPTR a)
{
	u32 v = *reg(a);
#ifdef PS_BM_FAKE
	v = ps_bm_fake_read((u32)(a - lo), v);
#endif
	return v;
}

void ps_bm_out32(UINTPTR a, u32 v)
{
	*reg(a) = v;
#ifdef PS_BM_FAKE
	ps_bm_fake_write((u32)(a - lo), v, (u32 *)page);
#endif
}
