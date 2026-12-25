// PS SPI0 를 embeddedsw spips_v3_8 드라이버(수정 없음)의 XSpiPs_PolledTransfer 로 다루는 공유 라이브러리(ctypes 용): 열 때 레지스터 값을 남기고, 닫을 때 끄고 되돌림 (ps_hosts SPI v2)
/*
 * ps_spi_open(prescaler code)  maps SPI0 0xFF040000 (one page, nothing else), keeps CR, IMR, ER, DR, SICR, TXWR, RXWR,
 *                              MOD_ID as read, then XSpiPs_CfgInitialize (resets the controller), options MASTER |
 *                              FORCE_SSELECT (manual chip select, mode 0: CPOL 0, CPHA 0), the prescaler, slave 0.
 * ps_spi_xfer(tx, rx, n)       one XSpiPs_PolledTransfer: CS low, n bytes, CS high (the driver enables and disables
 *                              the controller around it).
 * ps_spi_close()               controller disabled (ER 0), CR, DR, SICR, TXWR, RXWR written back, interrupt mask written
 *                              back through IDR (all) and IER (the kept mask); MOD_ID is only read (read-only).
 * ps_spi_saved(i)              the kept values, i = 0..7 in the order above.
 */
#include "xspips.h"
#include "ps_bm_io.h"

static XSpiPs spi;
static u32 saved[8];
static const u32 offs[8] = { XSPIPS_CR_OFFSET, XSPIPS_IMR_OFFSET, XSPIPS_ER_OFFSET, XSPIPS_DR_OFFSET,
			     XSPIPS_SICR_OFFSET, XSPIPS_TXWR_OFFSET, XSPIPS_RXWR_OFFSET, 0xFCU };
static UINTPTR base;

int ps_spi_open(int prescaler)
{
	base = ps_bm_map(0xFF040000U);
	for (int i = 0; i < 8; i++) saved[i] = Xil_In32(base + offs[i]);
	XSpiPs_Config cfg = { 0, (u32)base, 62500000U };
	if (XSpiPs_CfgInitialize(&spi, &cfg, (u32)base) != XST_SUCCESS) return -1;
	if (XSpiPs_SetOptions(&spi, XSPIPS_MASTER_OPTION | XSPIPS_FORCE_SSELECT_OPTION) != XST_SUCCESS) return -2;
	if (XSpiPs_SetClkPrescaler(&spi, (u8)prescaler) != XST_SUCCESS) return -3;
	if (XSpiPs_SetSlaveSelect(&spi, 0) != XST_SUCCESS) return -4;
	return 0;
}

int ps_spi_xfer(u8 *tx, u8 *rx, u32 n)
{
	return (int)XSpiPs_PolledTransfer(&spi, tx, rx, n);
}

u32 ps_spi_saved(int i)
{
	return (i >= 0 && i < 8) ? saved[i] : 0U;
}

u32 ps_spi_reg(int i)
{
	return (i >= 0 && i < 8) ? Xil_In32(base + offs[i]) : 0U;
}

int ps_spi_close(void)
{
	XSpiPs_Disable(&spi);
	Xil_Out32(base + XSPIPS_CR_OFFSET, saved[0]);
	Xil_Out32(base + XSPIPS_DR_OFFSET, saved[3]);
	Xil_Out32(base + XSPIPS_SICR_OFFSET, saved[4]);
	Xil_Out32(base + XSPIPS_TXWR_OFFSET, saved[5]);
	Xil_Out32(base + XSPIPS_RXWR_OFFSET, saved[6]);
	Xil_Out32(base + XSPIPS_IDR_OFFSET, 0xFFFFFFFFU);
	Xil_Out32(base + XSPIPS_IER_OFFSET, saved[1]);
	Xil_Out32(base + XSPIPS_ER_OFFSET, 0U);         /* left disabled (Linux does not use this node) */
	return 0;
}

/* MOD_ID alone: the first access of the development measurement (map, one read, nothing written) */
u32 ps_spi_modid(void)
{
	UINTPTR b = ps_bm_map(0xFF040000U);
	return Xil_In32(b + 0xFCU);
}
