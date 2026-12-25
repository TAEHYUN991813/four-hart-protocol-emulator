// NUCLEO-G474RE 의 I2C2(PA9 SCL, PA8 SDA, open drain, 외부 풀업)를 controller 로 써서 ps_iic_bm 과 같은 줄 단위 명령(write/read/wr_rd)을 VCP 로 받는 RAM 실행 펌웨어
/*
 * Two builds (build.sh): g474_ram.ld (loaded at 0x20000000 over SWD) and g474_flash.ld (written to flash as run_ka.sh does, the original written back after;
 * this is the one i2c/run_i2c_g474.sh uses). VCP (LPUART1, 115200 8N1), one answer line per command, CR LF.
 * Pins (CHECK_g474_pins.md, version 3): PA9 = I2C2_SCL (AF4, open drain) on S0 = J87-2, PA8 = I2C2_SDA (AF4, open drain) on S1 = J87-8;
 * every other pin of the shared lines stays analog (bus_pins_detach), PA15 (the CAN transmitter of version 3) too. No internal pull-up: the external one of each line. Kernel clock PCLK1, 144 MHz
 * (CCIPR I2C2SEL = 00). The SCL timing is the host's: it sends the TIMINGR word (RM0440 I2C_TIMINGR; table 360 gives examples).
 * Commands, one per line (the same words and answers as board_ps_hosts_sub2/bm/ps_iic_bm.c, so its board scripts can drive this one):
 *   cfg <timingr hex>                 resets I2C2 (RCC), TIMINGR, PE                     -> BM_CFG ok timingr=0x........ ker_hz=144000000 scl_est=<Hz>
 *   write <addr hex> <data hex>       START, address + W, the bytes, STOP (AUTOEND)       -> BM_W ok | BM_W fail <why> isr=0x........
 *   read <addr hex> <n>               START, address + R, n bytes, NACK, STOP              -> BM_R ok <hex> | BM_R fail <why> isr=0x........
 *   wr_rd <addr hex> <data hex> <n>   write without STOP, repeated START, read (the order of an at24 random read)  -> BM_WR ok <hex> | BM_WR fail ..
 *   sclk                              -> BM_SCLK <Hz> (scl_est: kernel / ((PRESC + 1) * (SCLL + SCLH + 2)), without the sync and rise times)
 *   status                            -> BM_STATUS isr=0x........ transfers=.. nack=.. berr=.. arlo=.. timeout=..
 *   quit                              -> I2C2 off, pins analog, BM_QUIT; the program then waits for SWD
 * Every transfer has a 2 s limit: if SCL or SDA is held, the answer is "fail timeout", I2C2 is reset (PE cleared and set) and the program goes on
 * (ps_iic_bm exits instead; a reset of the G474 would cost the RAM image).
 */
#include "common.h"

#define I2C2     0x40005800u
#define I_CR1    REG(I2C2 + 0x00)
#define I_CR2    REG(I2C2 + 0x04)
#define I_TIMINGR REG(I2C2 + 0x10)
#define I_ISR    REG(I2C2 + 0x18)
#define I_ICR    REG(I2C2 + 0x1C)
#define I_RXDR   REG(I2C2 + 0x24)
#define I_TXDR   REG(I2C2 + 0x28)
#define KER_HZ   SYSCLK_HZ

#define ISR_TXIS (1u << 1)
#define ISR_RXNE (1u << 2)
#define ISR_NACKF (1u << 4)
#define ISR_STOPF (1u << 5)
#define ISR_TC   (1u << 6)
#define ISR_BERR (1u << 8)
#define ISR_ARLO (1u << 9)
#define ISR_BUSY (1u << 15)

static uint32_t timingr_now;
static unsigned long transfers, nacks, berrs, arlos, timeouts;
static uint32_t t_start;

static void i2c_reset(void)
{
    RCC_APB1RSTR1 |= 1u << 22; RCC_APB1RSTR1 &= ~(1u << 22);   /* I2C2RST (RM0440 7.4.13) */
    RCC_CCIPR &= ~(3u << 14);                            /* I2C2SEL = PCLK1 (bits 15:14) */
    RCC_APB1ENR1 |= 1u << 22; (void)RCC_APB1ENR1;   /* I2C2EN */
    I_CR1 = 0;
    I_TIMINGR = timingr_now;
    I_CR1 = 1u;                                          /* PE; analog filter on (ANFOFF = 0), DNF = 0 */
}

static void pins_i2c(void)
{
    pin_mode(GPIOA, 15, 3);                              /* the CAN transmitter (PA15) stays detached */
    pin_od(GPIOA, 9, 1); pin_od(GPIOA, 8, 1); pin_pull(GPIOA, 9, 0); pin_pull(GPIOA, 8, 0);
    pin_af(GPIOA, 9, 4); pin_af(GPIOA, 8, 4);            /* I2C2_SCL PA9 AF4, I2C2_SDA PA8 AF4 (DS12288 table 13) */
    pin_mode(GPIOA, 9, 2); pin_mode(GPIOA, 8, 2);
}

/* wait until a flag of `want` is set; stop at NACKF, ARLO or the 2 s limit. 0, or the reason.
 * BERR (SDA changed while SCL was high inside a byte) is counted and cleared, and the transfer goes on: the chip moves SDA there
 * on purpose to find the moment of the read. RM0440 (I2C error conditions) names a reaction to such a START only for target mode,
 * and in a capture of 2026-12-26 the controller's clock went on after it. The count is in `status`. */
static const char *wait_flag(uint32_t want)
{
    for (;;) {
        uint32_t s = I_ISR;
        if (s & ISR_BERR) { I_ICR = ISR_BERR; berrs++; }
        if (s & want) return 0;
        if (s & ISR_NACKF) return "nack";
        if (s & ISR_ARLO) return "arlo";
        if (cyc() - t_start > US_CYC(2000000)) return "timeout";
    }
}

static void end_transfer(const char *why)
{
    uint32_t s = I_ISR;
    if (why && why[0] == 'n') { nacks++; wait_flag(ISR_STOPF); }   /* after a NACK the controller sends STOP by itself (AUTOEND) */
    if (s & ISR_BERR) berrs++;
    if (s & ISR_ARLO) arlos++;
    if (why && why[0] == 't') { timeouts++; I_CR1 = 0; I_CR1 = 1u; }
    I_ICR = ISR_NACKF | ISR_STOPF | ISR_BERR | ISR_ARLO | (1u << 10) | (1u << 11) | (1u << 12) | (1u << 13);
    transfers++;
}

static int hexbytes(const char **ps, uint8_t *out, int max)
{
    const char *s = skip_sp(*ps); int n = 0;
    while (*s && *s != ' ' && *s != '\t') {
        uint32_t v = 0;
        for (int k = 0; k < 2; k++, s++) {
            char c = *s; int d = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return -1;
            v = v * 16u + (uint32_t)d;
        }
        if (n >= max) return -1;
        out[n++] = (uint8_t)v;
    }
    *ps = s; return n;
}

static void fail(const char *tag, const char *why) { puts_(tag); puts_(" fail "); puts_(why); puts_(" isr=0x"); puthex(I_ISR, 8); endl(); end_transfer(why); }

/* START + address + W + n bytes; autoend: STOP after them, else wait for TC (a repeated START follows) */
static const char *do_write(uint32_t addr, const uint8_t *d, int n, int autoend)
{
    I_CR2 = ((addr & 0x7Fu) << 1) | ((uint32_t)n << 16) | (autoend ? 1u << 25 : 0) | (1u << 13);
    for (int k = 0; k < n; k++) { const char *w = wait_flag(ISR_TXIS); if (w) return w; I_TXDR = d[k]; }
    return wait_flag(autoend ? ISR_STOPF : ISR_TC);
}

static const char *do_read(uint32_t addr, uint8_t *d, int n)
{
    I_CR2 = ((addr & 0x7Fu) << 1) | (1u << 10) | ((uint32_t)n << 16) | (1u << 25) | (1u << 13);
    for (int k = 0; k < n; k++) { const char *w = wait_flag(ISR_RXNE); if (w) return w; d[k] = (uint8_t)I_RXDR; }
    return wait_flag(ISR_STOPF);
}

static int ready(const char *tag)
{
    if (!timingr_now) { puts_(tag); puts_(" fail no cfg"); endl(); return 0; }
    if (I_ISR & ISR_BUSY) { t_start = cyc(); if (wait_flag(0) && (I_ISR & ISR_BUSY)) { fail(tag, "busy"); i2c_reset(); return 0; } }
    t_start = cyc(); return 1;
}

static uint32_t scl_est(void)
{
    uint32_t t = timingr_now, presc = (t >> 28) + 1u, sum = (t & 0xFFu) + ((t >> 8) & 0xFFu) + 2u;
    return KER_HZ / (presc * sum);
}

int main(void)
{
    sys_init();
    puts_("BM_INIT ok i2c2 pa9 scl, pa8 sda, ker_hz="); putu(KER_HZ); puts_(" (cfg first)"); endl();
    uint8_t d[64], r[64];
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t addr, n;
        if (word_is(l, "cfg")) {
            uint32_t t;
            if (!parse_u(&a, &t, 16) || !t) { puts_("BM_CFG fail usage: cfg <timingr hex>"); endl(); continue; }
            timingr_now = t; pins_i2c(); i2c_reset(); transfers = nacks = berrs = arlos = timeouts = 0;
            puts_("BM_CFG ok timingr=0x"); puthex(I_TIMINGR, 8); puts_(" ker_hz="); putu(KER_HZ); puts_(" scl_est="); putu(scl_est()); endl();
        } else if (word_is(l, "write")) {
            int m;
            if (!parse_u(&a, &addr, 16) || (m = hexbytes(&a, d, 64)) < 0) { puts_("BM_W fail usage"); endl(); continue; }
            if (!ready("BM_W")) continue;
            const char *w = do_write(addr, d, m, 1);
            if (w) fail("BM_W", w); else { puts_("BM_W ok"); endl(); end_transfer(0); }
        } else if (word_is(l, "read")) {
            if (!parse_u(&a, &addr, 16) || !parse_u(&a, &n, 10) || n < 1 || n > 64) { puts_("BM_R fail usage"); endl(); continue; }
            if (!ready("BM_R")) continue;
            const char *w = do_read(addr, r, (int)n);
            if (w) fail("BM_R", w); else { puts_("BM_R ok "); for (uint32_t k = 0; k < n; k++) puthex8(r[k]); endl(); end_transfer(0); }
        } else if (word_is(l, "wr_rd")) {
            int m;
            if (!parse_u(&a, &addr, 16) || (m = hexbytes(&a, d, 64)) < 0 || !parse_u(&a, &n, 10) || n < 1 || n > 64) { puts_("BM_WR fail usage"); endl(); continue; }
            if (!ready("BM_WR")) continue;
            const char *w = do_write(addr, d, m, 0);
            if (!w) w = do_read(addr, r, (int)n);
            if (w) fail("BM_WR", w); else { puts_("BM_WR ok "); for (uint32_t k = 0; k < n; k++) puthex8(r[k]); endl(); end_transfer(0); }
        } else if (word_is(l, "sclk")) {
            puts_("BM_SCLK "); putu(timingr_now ? scl_est() : 0); endl();
        } else if (word_is(l, "status")) {
            puts_("BM_STATUS isr=0x"); puthex(timingr_now ? I_ISR : 0, 8); puts_(" transfers="); putu(transfers); puts_(" nack="); putu(nacks);
            puts_(" berr="); putu(berrs); puts_(" arlo="); putu(arlos); puts_(" timeout="); putu(timeouts); endl();
        } else if (word_is(l, "quit")) {
            I_CR1 = 0; bus_pins_detach(); puts_("BM_QUIT"); endl();
            for (;;) { }
        } else { puts_("BM_ERR unknown command"); endl(); }
    }
}
