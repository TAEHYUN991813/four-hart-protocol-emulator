// NUCLEO-G474RE 의 SPI1 마스터(하드웨어 CRC8/CRC16, 모드 0~3)로 칩 SPI device 의 레지스터를 읽고 쓰며 CRCERR 와 받은 바이트를 VCP 로 답하는 플래시 실행 펌웨어
/*
 * Built by build_spi.sh (g474_flash.ld), written by run_units.sh. VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Pins (DS12288 table 13, AF5 = SPI1): SCK PA5 (S2), MISO PA6 (S1), MOSI PA7 (S0); NSS PA4 (S3) as a GPIO output (software NSS).
 * Every pin of the shared lines is analog at the start, after soff and before a new spi command.
 * Chip side: fw spi_device_mode_g474.pe, first byte {R/W, A6..A0} (R/W = 1 read), 128 registers, MISO low during the command byte.
 * Commands:
 *   spi <mode 0..3> <br 0..7> <crc 0|8|16>   SPI1 master, SCK = 144 MHz / 2^(br+1), CRCPR 0x07 (CRC8) or 0x8005 (CRC16)
 *                                            -> S_CFG ok mode= br= crc= cr1=0x.. cr2=0x.. sr=0x..
 *   sread <addr hex> <n 1..64> <seed hex>    NSS low, frames 0x80|addr and n times 0x00, then the CRC phase (CRCNEXT), NSS high.
 *                                            The n register bytes are compared with the xorshift32 bytes of seed.
 *                                            -> S_READ n= cmd=<MISO byte of the command frame, hex> bad= first_bad= crc=<received CRC frame(s) hex>
 *                                               crcerr= ovr= modf= rxcrc=0x.. txcrc=0x.. data=<hex>
 *   swrite <addr hex> <n 1..64> <seed hex>   frames addr and the n xorshift32 bytes of seed, then the CRC phase
 *                                            -> S_WRITE n= miso_nonzero=<frames with MISO not 0> crcerr= ovr= modf= txcrc=0x.. rxcrc=0x..
 *   sstat                                    -> S_STAT cr1=0x.. cr2=0x.. sr=0x..
 *   soff                                     SPI1 off, pins analog                                       -> S_OFF ok
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
/* GPIO output data (RM0440 9.4.6) */
#define G_ODR(p)     REG((p) + 0x14)
/* SPI1 (RM0440 2.2.2 memory map: 0x4001 3000; registers 42.9.1 to 42.9.7) */
#define SPI1 0x40013000u
#define S_CR1    REG(SPI1 + 0x00)
#define S_CR2    REG(SPI1 + 0x04)
#define S_SR     REG(SPI1 + 0x08)
#define S_DR8    (*(volatile uint8_t *)(SPI1 + 0x0C))   /* 8-bit access: one frame (42.5.10 data packing) */
#define S_CRCPR  REG(SPI1 + 0x10)
#define S_RXCRCR REG(SPI1 + 0x14)
#define S_TXCRCR REG(SPI1 + 0x18)
#define CR1_CPHA    1u                                   /* 42.9.1 */
#define CR1_CPOL    (1u << 1)
#define CR1_MSTR    (1u << 2)
#define CR1_BR(x)   ((uint32_t)(x) << 3)                 /* BR[2:0]: fPCLK / 2^(BR+1) */
#define CR1_SPE     (1u << 6)
#define CR1_SSI     (1u << 8)
#define CR1_SSM     (1u << 9)
#define CR1_CRCL    (1u << 11)                           /* 1: 16-bit CRC */
#define CR1_CRCNEXT (1u << 12)
#define CR1_CRCEN   (1u << 13)
#define CR2_DS8     (7u << 8)                            /* 42.9.2 DS[3:0] = 0111: 8 bits */
#define CR2_FRXTH   (1u << 12)                           /* RXNE at 8 bits in the RXFIFO */
#define SR_RXNE     1u                                   /* 42.9.3 */
#define SR_TXE      (1u << 1)
#define SR_CRCERR   (1u << 4)                            /* rc_w0 */
#define SR_MODF     (1u << 5)
#define SR_OVR      (1u << 6)
#define SR_BSY      (1u << 7)
#define SR_FRLVL    (3u << 9)
#define SR_FTLVL    (3u << 11)

#define NSS_LEAD_US  5u                                  /* NSS low to the first SCK edge (the chip needs about 0.3 us) */
#define NSS_GAP_US   20u                                 /* NSS high between transfers (the chip needs more than 64 ticks = 2.56 us) */
#define FRAME_LIMIT_US 2000u                             /* one frame at the slowest SCK (562.5 kHz) is 14 us */

static int spi_on, crc_bits;
static uint32_t cr1_cfg;
static uint8_t rxb[72];

static uint32_t next_x(uint32_t x)                       /* xorshift32, as g474_uart_unit.c; the byte is the low byte of the new x */
{
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return x;
}

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v, int d) { puts_(k); puthex(v, d); }
static void wait_us(uint32_t us) { uint32_t t = cyc(); while (cyc() - t < US_CYC(us)) { } }

static void all_off(void)
{
    bus_pins_detach();
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);   /* SPI1RST (7.4.13) */
    spi_on = 0;
}

/* 42.5.9 procedure for disabling the SPI: TX FIFO empty, not busy, SPE = 0, RX FIFO read out */
static void spi_disable(void)
{
    uint32_t t = cyc();
    while ((S_SR & (SR_FTLVL | SR_BSY)) && cyc() - t < US_CYC(FRAME_LIMIT_US)) { }
    S_CR1 &= ~CR1_SPE;
    t = cyc();
    while ((S_SR & SR_FRLVL) && cyc() - t < US_CYC(FRAME_LIMIT_US)) (void)S_DR8;
}

static int spi_cfg(uint32_t mode, uint32_t br, uint32_t crc)
{
    all_off();
    S_CR2 = CR2_DS8 | CR2_FRXTH;
    S_CRCPR = crc == 16 ? 0x8005u : 0x07u;               /* odd polynomial, written while SPE = 0 (42.5.14, 42.9.5) */
    cr1_cfg = (mode & 3u) | CR1_MSTR | CR1_BR(br) | CR1_SSM | CR1_SSI | (crc ? CR1_CRCEN : 0) | (crc == 16 ? CR1_CRCL : 0);
    S_CR1 = cr1_cfg;                                     /* CRCL and CRCEN set before SPE (42.5.14) */
    crc_bits = (int)crc;
    /* NSS: GPIO output high, push-pull. SCK pulled to its idle level while the SPI is off (42.5.6 note) */
    G_ODR(GPIOA) |= 1u << 4; pin_od(GPIOA, 4, 0); pin_mode(GPIOA, 4, 1);
    pin_pull(GPIOA, 5, (mode & 2u) ? 1u : 2u);           /* PUPDR 01 pull-up, 10 pull-down (9.4.4) */
    for (int p = 5; p <= 7; p++) { pin_od(GPIOA, p, 0); pin_af(GPIOA, p, 5); pin_mode(GPIOA, p, 2); }
    G_OSPEEDR(GPIOA) = (G_OSPEEDR(GPIOA) & ~(0x3Fu << 10)) | (0x15u << 10);   /* PA5..PA7 medium speed (9.4.3) */
    S_CR1 = cr1_cfg | CR1_SPE;                           /* SCK goes to the CPOL level */
    wait_us(NSS_GAP_US);
    spi_on = 1;
    return 1;
}

/* one transfer: tx[0..n-1] then the CRC frame(s); rx gets n + crc_bits/8 bytes. Returns the SR seen at the end, or 0xFFFFFFFF on time out. */
static uint32_t transfer(const uint8_t *tx, uint32_t n, uint8_t *rx)
{
    uint32_t nc = (uint32_t)crc_bits / 8u, sent = 0, got = 0, t, sr;
    spi_disable();                                       /* restart the CRC: SPE off, CRCEN off and on, SPE on (42.5.14) */
    S_CR1 = cr1_cfg & ~CR1_CRCEN;
    S_CR1 = cr1_cfg;
    S_SR = ~SR_CRCERR & 0xFFFFu;                         /* CRCERR cleared by writing 0 (42.9.3) */
    S_CR1 = cr1_cfg | CR1_SPE;
    wait_us(2);
    G_ODR(GPIOA) &= ~(1u << 4);                          /* NSS low */
    wait_us(NSS_LEAD_US);
    t = cyc();
    while (got < n + nc) {
        sr = S_SR;
        if (sent < n && (sr & SR_TXE)) {
            S_DR8 = tx[sent++];
            if (sent == n && nc) S_CR1 = cr1_cfg | CR1_SPE | CR1_CRCNEXT;   /* as soon as the last data is written (42.9.1 CRCNEXT note) */
        }
        if (sr & SR_RXNE) { uint8_t v = S_DR8; if (got < sizeof rxb) rx[got] = v; got++; t = cyc(); }
        if (cyc() - t > US_CYC(FRAME_LIMIT_US)) break;
    }
    t = cyc();
    while ((S_SR & SR_BSY) && cyc() - t < US_CYC(FRAME_LIMIT_US)) { }
    sr = S_SR;
    G_ODR(GPIOA) |= 1u << 4;                             /* NSS high */
    S_CR1 = cr1_cfg | CR1_SPE;                           /* CRCNEXT back to 0 for the next transfer */
    wait_us(NSS_GAP_US);
    return got < n + nc ? 0xFFFFFFFFu : sr;
}

static void flags(uint32_t sr)
{
    kv(" crcerr=", (sr >> 4) & 1u); kv(" ovr=", (sr >> 6) & 1u); kv(" modf=", (sr >> 5) & 1u);
    kx(" rxcrc=0x", S_RXCRCR & 0xFFFFu, 4); kx(" txcrc=0x", S_TXCRCR & 0xFFFFu, 4);
}

static void sread(uint32_t addr, uint32_t n, uint32_t seed)
{
    uint8_t tx[65];
    uint32_t x = seed, bad = 0, first = 0, nc = (uint32_t)crc_bits / 8u;
    tx[0] = (uint8_t)(0x80u | addr);
    for (uint32_t i = 1; i <= n; i++) tx[i] = 0;
    uint32_t sr = transfer(tx, n + 1, rxb);
    if (sr == 0xFFFFFFFFu) { puts_("S_READ fail no frame for 2 ms"); endl(); return; }
    for (uint32_t i = 0; i < n; i++) { x = next_x(x); if (rxb[1 + i] != (x & 0xFFu)) { if (!bad) first = i; bad++; } }
    kv("S_READ n=", n); kx(" cmd=", rxb[0], 2); kv(" bad=", bad); if (bad) kv(" first_bad=", first); else puts_(" first_bad=-1");
    puts_(" crc="); for (uint32_t i = 0; i < nc; i++) puthex8(rxb[n + 1 + i]); if (!nc) puts_("-");
    flags(sr);
    puts_(" data="); for (uint32_t i = 0; i < n; i++) puthex8(rxb[1 + i]);
    endl();
}

static void swrite(uint32_t addr, uint32_t n, uint32_t seed)
{
    uint8_t tx[65];
    uint32_t x = seed, nz = 0, nc = (uint32_t)crc_bits / 8u;
    tx[0] = (uint8_t)(addr & 0x7Fu);
    for (uint32_t i = 1; i <= n; i++) { x = next_x(x); tx[i] = (uint8_t)x; }
    uint32_t sr = transfer(tx, n + 1, rxb);
    if (sr == 0xFFFFFFFFu) { puts_("S_WRITE fail no frame for 2 ms"); endl(); return; }
    for (uint32_t i = 0; i < n + 1 + nc; i++) nz += rxb[i] != 0;
    kv("S_WRITE n=", n); kv(" miso_nonzero=", nz);
    flags(sr);
    endl();
}

int main(void)
{
    sys_init();
    RCC_APB2ENR |= 1u << 12; (void)RCC_APB2ENR;          /* SPI1EN (7.4.19); SPI1 clock = PCLK2 = 144 MHz */
    all_off();
    puts_("S_INIT ok spi1 sck pa5 miso pa6 mosi pa7 nss pa4 (gpio), pclk_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[3];
        if (word_is(l, "spi")) {
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || !parse_u(&a, &v[2], 10) || v[0] > 3u || v[1] > 7u ||
                (v[2] != 0u && v[2] != 8u && v[2] != 16u)) { puts_("S_CFG fail usage: spi <mode 0..3> <br 0..7> <crc 0|8|16>"); endl(); continue; }
            spi_cfg(v[0], v[1], v[2]);
            kv("S_CFG ok mode=", v[0]); kv(" br=", v[1]); kv(" crc=", v[2]); kx(" cr1=0x", S_CR1, 4); kx(" cr2=0x", S_CR2, 4); kx(" sr=0x", S_SR, 4); endl();
        } else if (word_is(l, "sread") || word_is(l, "swrite")) {
            int rd = word_is(l, "sread");
            if (!spi_on) { puts_(rd ? "S_READ fail no spi command before" : "S_WRITE fail no spi command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 16) || !parse_u(&a, &v[1], 10) || !parse_u(&a, &v[2], 16) || v[0] > 0x7Fu || v[1] < 1u || v[1] > 64u || !v[2]) {
                puts_(rd ? "S_READ fail usage: sread <addr hex 0..7f> <n 1..64> <seed hex, not 0>" : "S_WRITE fail usage: swrite <addr hex 0..7f> <n 1..64> <seed hex, not 0>");
                endl(); continue; }
            if (rd) sread(v[0], v[1], v[2]); else swrite(v[0], v[1], v[2]);
        } else if (word_is(l, "sstat")) {
            kx("S_STAT cr1=0x", S_CR1, 4); kx(" cr2=0x", S_CR2, 4); kx(" sr=0x", S_SR, 4); kv(" on=", (uint32_t)spi_on); endl();
        } else if (word_is(l, "soff")) {
            if (spi_on) spi_disable();
            all_off(); puts_("S_OFF ok"); endl();
        } else { puts_("S_ERR unknown command"); endl(); }
    }
}
