// NUCLEO-G474RE 의 I2C2 를 SMBus host(controller, PECEN, 하드웨어 PEC)로 두고 칩 SMBus target 에 Write/Read Word·Byte 를 보내 NACK·PECERR·되읽기 불일치를 세어 VCP 로 답하는 플래시 실행 펌웨어
/*
 * Built by build_unit.sh smbt (g474_flash.ld). VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Pins: PA9 = I2C2_SCL on S0, PA8 = I2C2_SDA on S1, AF4 (DS12288 table 13), open drain, no internal pull (1.5 k pull-up per line).
 * Every other pin of the shared lines stays analog (bus_pins_detach). I2CCLK = PCLK1 = 144 MHz (RCC_CCIPR I2C2SEL 00).
 * Chip side: smbus_target_g474.pe (PADS bit 18), own address 0x42: commands 0x00-0x0F word registers, 0x10-0x1F byte registers.
 * Commands:
 *   bcfg <100|400> <addr hex>   I2C2 reset, controller, PECEN, TIMINGR for about 100 or 400 kHz -> B_CFG ok cr1=0x.. timingr=0x.. isr=0x..
 *   bsess <seed hex> <rounds 1..2000>
 *        round k: Write Word cmd k%16 (value: two bytes of the stream, xorshift32 of seed), Read Word cmd k%16 (compared),
 *        Write Byte cmd 0x10 + k%16 (next byte), Read Byte cmd 0x10 + k%16 (compared); hardware PEC on all of them.
 *        -> B_SESS rounds= ww= ww_nack= rw= rw_nack= rw_bad= wb= wb_nack= rb= rb_nack= rb_bad= pecerr= berr= arlo= tmo= first_bad=
 *   bbad <seed hex>
 *        control: Read Word 0x05 and Read Byte 0x15 (before), Write Word 0x05 and Write Byte 0x15 with a software PEC whose bit 0
 *        is turned (PECBYTE = 0, the PEC sent as the last data byte), Read Word 0x05 and Read Byte 0x15 again (after).
 *        -> B_BAD ww_st= ww_sent= wb_st= wb_sent= rw_before=0x.... rw_after=0x.... rb_before=0x.. rb_after=0x.. same= pecerr=
 *           (st: 0 all ACKed, 1 NACK, 2 time out, 3 bus error or arbitration lost; sent = bytes ACKed before the NACK)
 *   bstat -> B_STAT cr1=0x.. cr2=0x.. isr=0x..        boff -> I2C2 off, pins analog, B_OFF ok
 * Before each message PE is cleared and set: the PEC register is cleared only by PE = 0 (39.9.9), so the PEC of a read covers
 * the command phase and the repeated START phase (39.4.15 SMBus controller receiver, Figure 563). Every wait has a 10 ms limit.
 */
#include "common.h"

#define I2C2      0x40005800u
/* 39.9.1 to 39.9.11 */
#define I_CR1     REG(I2C2 + 0x00)
#define I_CR2     REG(I2C2 + 0x04)
#define I_TIMINGR REG(I2C2 + 0x10)
#define I_ISR     REG(I2C2 + 0x18)
#define I_ICR     REG(I2C2 + 0x1C)
#define I_PECR    REG(I2C2 + 0x20)
#define I_RXDR    REG(I2C2 + 0x24)
#define I_TXDR    REG(I2C2 + 0x28)
/* I2C_CR1 (39.9.1): PE 0, PECEN 23 */
#define CR1_PE     (1u << 0)
#define CR1_PECEN  (1u << 23)
/* I2C_CR2 (39.9.2): SADD 9:0, RD_WRN 10, START 13, NBYTES 23:16, AUTOEND 25, PECBYTE 26 */
#define CR2_RD     (1u << 10)
#define CR2_START  (1u << 13)
#define CR2_NB(n)  ((uint32_t)(n) << 16)
#define CR2_AUTOEND (1u << 25)
#define CR2_PECBYTE (1u << 26)
/* I2C_ISR (39.9.7) */
#define ISR_TXIS   (1u << 1)
#define ISR_RXNE   (1u << 2)
#define ISR_NACKF  (1u << 4)
#define ISR_STOPF  (1u << 5)
#define ISR_TC     (1u << 6)
#define ISR_BERR   (1u << 8)
#define ISR_ARLO   (1u << 9)
#define ISR_PECERR (1u << 11)
#define ISR_BUSY   (1u << 15)
/* I2C_ICR (39.9.8): ADDRCF 3, NACKCF 4, STOPCF 5, BERRCF 8, ARLOCF 9, OVRCF 10, PECCF 11, TIMOUTCF 12, ALERTCF 13 */
#define ICR_ALL    0x3F38u
/* TIMINGR (39.9.5): PRESC 31:28, SCLDEL 23:20, SDADEL 19:16, SCLH 15:8, SCLL 7:0; t = (x + 1) (PRESC + 1) / 144 MHz.
   100 kHz: PRESC 15 (111 ns), SCLL 47 (5.33 us), SCLH 38 (4.33 us), SDADEL 2, SCLDEL 4.
   400 kHz: PRESC 8 (62.5 ns), SCLL 22 (1.44 us), SCLH 13 (0.875 us), SDADEL 3 (188 ns), SCLDEL 5 (375 ns). */
#define T100 ((15u << 28) | (4u << 20) | (2u << 16) | (38u << 8) | 47u)
#define T400 ((8u << 28) | (5u << 20) | (3u << 16) | (13u << 8) | 22u)
#define LIMIT_US 10000u

static uint32_t taddr, on;
static uint32_t c_pecerr, c_berr, c_arlo;

static uint32_t xs(uint32_t *x) { uint32_t v = *x; v ^= v << 13; v ^= v >> 17; v ^= v << 5; *x = v; return v; }
static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v, int d) { puts_(k); puthex(v, d); }

static uint8_t crc8(const uint8_t *d, uint32_t n)
{
    uint8_t c = 0;
    for (uint32_t i = 0; i < n; i++) {
        c ^= d[i];
        for (int k = 0; k < 8; k++) c = (c & 0x80u) ? (uint8_t)((c << 1) ^ 0x07u) : (uint8_t)(c << 1);
    }
    return c;
}

static void all_off(void)
{
    I_CR1 = 0;
    bus_pins_detach();
    /* I2C2RST (7.4.11) */
    RCC_APB1RSTR1 |= 1u << 22; RCC_APB1RSTR1 &= ~(1u << 22);
    on = 0;
}

/* PE = 0, at least three APB clocks, PE = 1 (39.4.6); clears the PEC (39.9.9) */
static void pe_cycle(void)
{
    I_CR1 &= ~CR1_PE;
    for (int i = 0; i < 1000 && (I_CR1 & CR1_PE); i++) { }
    for (volatile int i = 0; i < 20; i++) { }
    I_CR1 |= CR1_PE;
}

static void cfg(uint32_t khz, uint32_t addr)
{
    all_off();
    /* I2C2SEL = 00: PCLK1 (7.4.26); I2C2EN (7.4.17) */
    RCC_CCIPR &= ~(3u << 14);
    RCC_APB1ENR1 |= 1u << 22; (void)RCC_APB1ENR1;
    /* analog filter on, DNF 0, PE 0; TIMINGR written while PE = 0 (39.4.5) */
    I_CR1 = 0;
    I_TIMINGR = khz == 400u ? T400 : T100;
    /* PECEN before PE (39.4.12) */
    I_CR1 = CR1_PECEN;
    pin_od(GPIOA, 9, 1); pin_od(GPIOA, 8, 1); pin_pull(GPIOA, 9, 0); pin_pull(GPIOA, 8, 0);
    pin_af(GPIOA, 9, 4); pin_af(GPIOA, 8, 4);
    pin_mode(GPIOA, 9, 2); pin_mode(GPIOA, 8, 2);
    /* the switch from analog to AF can show a false edge (board 2026-12-26): wait 10 us with PE = 0, then PE = 1 */
    { uint32_t t0 = cyc(); while (cyc() - t0 < US_CYC(10)) { } }
    I_ICR = ICR_ALL;
    I_CR1 = CR1_PECEN | CR1_PE;
    taddr = addr & 0x7Fu;
    on = 1;
}

/* wait for STOPF (AUTOEND ends every message), then clear the flags. Returns 0 or 2 (time out). */
static int wait_stop(void)
{
    uint32_t t0 = cyc();
    while (!(I_ISR & ISR_STOPF)) if (cyc() - t0 > US_CYC(LIMIT_US)) return 2;
    return 0;
}

static void end_msg(void)
{
    uint32_t s = I_ISR;
    c_pecerr += (s >> 11) & 1u; c_berr += (s >> 8) & 1u; c_arlo += (s >> 9) & 1u;
    I_ICR = ICR_ALL;
    I_CR2 = 0;
}

/* write message: n bytes from w, then the hardware PEC if hw_pec. *sent = bytes ACKed (the address not counted).
   Returns 0 all ACKed, 1 NACK, 2 time out, 3 bus error or arbitration lost. */
static int wr_msg(const uint8_t *w, uint32_t n, int hw_pec, uint32_t *sent)
{
    uint32_t i = 0, t0 = cyc(), st = 0;
    pe_cycle();
    I_ICR = ICR_ALL;
    I_CR2 = (taddr << 1) | CR2_NB(n + (hw_pec ? 1u : 0u)) | (hw_pec ? CR2_PECBYTE : 0) | CR2_AUTOEND | CR2_START;
    for (;;) {
        uint32_t s = I_ISR;
        if (s & (ISR_BERR | ISR_ARLO)) { st = 3; break; }
        if (s & ISR_NACKF) { st = 1; break; }
        if (s & ISR_STOPF) break;
        if ((s & ISR_TXIS) && i < n) { I_TXDR = w[i++]; t0 = cyc(); }
        if (cyc() - t0 > US_CYC(LIMIT_US)) { st = 2; break; }
    }
    /* after a NACK the controller sends the STOP by itself (AUTOEND, 39.4.9) */
    if (st != 2 && wait_stop()) st = 2;
    *sent = st == 1 ? (i ? i - 1u : 0u) : i;
    end_msg();
    return (int)st;
}

/* read message: command byte, repeated START, nr data bytes and the PEC (checked by the hardware: PECERR). */
static int rd_msg(uint8_t cmd, uint32_t nr, uint8_t *r)
{
    uint32_t i = 0, t0 = cyc(), st = 0;
    pe_cycle();
    I_ICR = ICR_ALL;
    /* phase 1: one byte, software end (AUTOEND 0): TC after it (39.4.9) */
    I_CR2 = (taddr << 1) | CR2_NB(1) | CR2_START;
    for (;;) {
        uint32_t s = I_ISR;
        if (s & (ISR_BERR | ISR_ARLO)) { st = 3; break; }
        if (s & ISR_NACKF) { st = 1; break; }
        if (s & ISR_TXIS) { I_TXDR = cmd; t0 = cyc(); }
        if (s & ISR_TC) break;
        if (cyc() - t0 > US_CYC(LIMIT_US)) { st = 2; break; }
    }
    if (!st) {
        /* phase 2: repeated START, read nr + 1 bytes, the last is the PEC, NACK and STOP after it (39.4.15, Figure 563) */
        I_CR2 = (taddr << 1) | CR2_RD | CR2_NB(nr + 1u) | CR2_PECBYTE | CR2_AUTOEND | CR2_START;
        t0 = cyc();
        for (;;) {
            uint32_t s = I_ISR;
            if (s & (ISR_BERR | ISR_ARLO)) { st = 3; break; }
            if (s & ISR_NACKF) { st = 1; break; }
            if (s & ISR_RXNE) { uint8_t v = (uint8_t)I_RXDR; if (i < nr) r[i] = v; i++; t0 = cyc(); }
            if (s & ISR_STOPF) break;
            if (cyc() - t0 > US_CYC(LIMIT_US)) { st = 2; break; }
        }
    }
    if (st != 2 && wait_stop()) st = 2;
    if (!st && i < nr + 1u) st = 2;
    end_msg();
    return (int)st;
}

static void sess(uint32_t seed, uint32_t rounds)
{
    uint32_t x = seed ? seed : 1u, ww = 0, ww_n = 0, rw = 0, rw_n = 0, rw_bad = 0, wb = 0, wb_n = 0, rb = 0, rb_n = 0, rb_bad = 0, tmo = 0;
    uint32_t first_bad = 0xFFFFFFFFu, sent;
    uint8_t w[3], r[2];
    int st;
    c_pecerr = c_berr = c_arlo = 0;
    for (uint32_t k = 0; k < rounds; k++) {
        uint32_t v = xs(&x);
        w[0] = (uint8_t)(k & 15u); w[1] = (uint8_t)v; w[2] = (uint8_t)(v >> 8);
        st = wr_msg(w, 3, 1, &sent); ww++; ww_n += st == 1; tmo += st == 2;
        st = rd_msg(w[0], 2, r); rw++; rw_n += st == 1; tmo += st == 2;
        if (!st && (r[0] != w[1] || r[1] != w[2])) { rw_bad++; if (first_bad == 0xFFFFFFFFu) first_bad = 2u * k; }
        v = xs(&x);
        w[0] = (uint8_t)(0x10u + (k & 15u)); w[1] = (uint8_t)v;
        st = wr_msg(w, 2, 1, &sent); wb++; wb_n += st == 1; tmo += st == 2;
        st = rd_msg(w[0], 1, r); rb++; rb_n += st == 1; tmo += st == 2;
        if (!st && r[0] != w[1]) { rb_bad++; if (first_bad == 0xFFFFFFFFu) first_bad = 2u * k + 1u; }
    }
    kv("B_SESS rounds=", rounds); kv(" ww=", ww); kv(" ww_nack=", ww_n); kv(" rw=", rw); kv(" rw_nack=", rw_n); kv(" rw_bad=", rw_bad);
    kv(" wb=", wb); kv(" wb_nack=", wb_n); kv(" rb=", rb); kv(" rb_nack=", rb_n); kv(" rb_bad=", rb_bad);
    kv(" pecerr=", c_pecerr); kv(" berr=", c_berr); kv(" arlo=", c_arlo); kv(" tmo=", tmo);
    puts_(" first_bad="); if (first_bad == 0xFFFFFFFFu) puts_("-1"); else putu(first_bad);
    endl();
}

static void bad(uint32_t seed)
{
    uint32_t x = seed ? seed : 1u, v = xs(&x), sent_w = 0, sent_b = 0;
    uint8_t rwb[2] = {0, 0}, rwa[2] = {0, 0}, rbb = 0, rba = 0, w[5];
    int sw, sb;
    c_pecerr = c_berr = c_arlo = 0;
    rd_msg(0x05, 2, rwb);
    rd_msg(0x15, 1, &rbb);
    /* PEC over the address byte (write form) and the data bytes (SMBus 6.4), bit 0 turned */
    w[0] = (uint8_t)(taddr << 1); w[1] = 0x05; w[2] = (uint8_t)v; w[3] = (uint8_t)(v >> 8);
    w[4] = crc8(w, 4) ^ 1u;
    sw = wr_msg(&w[1], 4, 0, &sent_w);
    w[1] = 0x15; w[2] = (uint8_t)(v >> 16);
    w[3] = crc8(w, 3) ^ 1u;
    sb = wr_msg(&w[1], 3, 0, &sent_b);
    rd_msg(0x05, 2, rwa);
    rd_msg(0x15, 1, &rba);
    kv("B_BAD ww_st=", (uint32_t)sw); kv(" ww_sent=", sent_w); kv(" wb_st=", (uint32_t)sb); kv(" wb_sent=", sent_b);
    kx(" rw_before=0x", (uint32_t)rwb[1] << 8 | rwb[0], 4); kx(" rw_after=0x", (uint32_t)rwa[1] << 8 | rwa[0], 4);
    kx(" rb_before=0x", rbb, 2); kx(" rb_after=0x", rba, 2);
    kv(" same=", (uint32_t)(rwb[0] == rwa[0] && rwb[1] == rwa[1] && rbb == rba)); kv(" pecerr=", c_pecerr);
    endl();
}

int main(void)
{
    sys_init();
    all_off();
    puts_("B_INIT ok i2c2 controller scl pa9 sda pa8, pclk_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[2];
        if (word_is(l, "bcfg")) {
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || (v[0] != 100u && v[0] != 400u) || v[1] > 0x7Fu) {
                puts_("B_CFG fail usage: bcfg <100|400> <addr hex>"); endl(); continue; }
            cfg(v[0], v[1]);
            kx("B_CFG ok cr1=0x", I_CR1, 8); kx(" timingr=0x", I_TIMINGR, 8); kx(" isr=0x", I_ISR, 8); endl();
        } else if (word_is(l, "bsess") || word_is(l, "bbad")) {
            int s = word_is(l, "bsess");
            if (!on) { puts_(s ? "B_SESS fail no bcfg before" : "B_BAD fail no bcfg before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 16) || (s && (!parse_u(&a, &v[1], 10) || v[1] < 1u || v[1] > 2000u))) {
                puts_(s ? "B_SESS fail usage: bsess <seed hex> <rounds 1..2000>" : "B_BAD fail usage: bbad <seed hex>"); endl(); continue; }
            if (s) sess(v[0], v[1]); else bad(v[0]);
        } else if (word_is(l, "bstat")) {
            kx("B_STAT cr1=0x", I_CR1, 8); kx(" cr2=0x", I_CR2, 8); kx(" isr=0x", I_ISR, 8); kv(" on=", on); endl();
        } else if (word_is(l, "boff")) {
            all_off(); puts_("B_OFF ok"); endl();
        } else { puts_("B_ERR unknown command"); endl(); }
    }
}
