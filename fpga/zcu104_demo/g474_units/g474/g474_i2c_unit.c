// NUCLEO-G474RE 의 I2C2 를 대상(target, clock stretching)으로 두고 칩의 I2C 제어기·SMBus 호스트가 보낸 byte 와 PEC 를 세는 플래시 실행 펌웨어
/*
 * Table rows 3a (I2C, chip = controller) and 3b (SMBus with PEC). VCP (LPUART1, 115200 8N1), one command a line, one answer line a command.
 * Pins: PA9 = I2C2_SCL on S0 (J87-2), PA8 = I2C2_SDA on S1 (J87-8), AF4, open drain, no internal pull (the 1.5 k pull-up of each line).
 * Every other pin of the shared lines stays analog (bus_pins_detach). Kernel clock PCLK1 = 144 MHz.
 * TIMINGR as the earlier board target (main_i2c.c): PRESC 15, SCLDEL 4, SDADEL 2 (RM0440 39.4.5, 39.9.5).
 *
 * Commands:
 *   istat                                    -> I_STAT mode=<off|i2c|smb> cr1=0x.. cr2=0x.. oar1=0x.. timingr=0x.. isr=0x..
 *   icfg <oa hex> <i2c|smb> <dmax_us> <seed hex>
 *        I2C2 reset and set up as target with own address OA1 = oa (7 bit), NOSTRETCH = 0; smb: SBC = 1, PECEN = 1. PE stays 0
 *        (the address is NACKed and both lines are free) until iserve.                -> I_CFG ok cr1=.. oar1=.. timingr=..
 *   iserve <max_ms> <quiet_ms>
 *        PE = 1, serve the bus until max_ms, or until quiet_ms after the last STOP once a message came; then PE = 0.
 *        Before each RXDR read and each TXDR write the program waits a random 0..dmax_us (xorshift32, seed ^ 0x5A5A5A5A), so the
 *        peripheral stretches SCL (RM0440 39.4.8, target with clock stretching).
 *        Write data is compared with the stream W (xorshift32, seed); read data is sent from the stream R (seed ^ 0xA5A5A5A5).
 *        The first message after iserve (the board's probe) is not compared.
 *        -> I_SERVE ms= msgs= aw= ar= rx= rx_bad= first_bad= tx= nackf= berr= arlo= ovr= pecerr= wb= rb= bw= unk= pec_rx= dly_n= dly_max_us=
 *   ioff                                     -> I2C2 off, pins analog, I_OFF
 * SMBus messages (smb mode, command code = first byte written): 0x10 Write Byte (cmd, data, PEC), 0x20 Read Byte (cmd, Sr, data, PEC),
 * 0x30 Block Write (cmd, count N, N data, PEC). NBYTES / RELOAD / PECBYTE as RM0440 39.4.14 (Figures 558 to 561, Table 363).
 * After each STOP PE is cleared and set again: the PEC register is cleared only by PE = 0 (39.9.9).
 */
#include "common.h"

#define I2C2      0x40005800u
#define I_CR1     REG(I2C2 + 0x00)    /* 39.9.1 */
#define I_CR2     REG(I2C2 + 0x04)    /* 39.9.2 */
#define I_OAR1    REG(I2C2 + 0x08)    /* 39.9.3 */
#define I_TIMINGR REG(I2C2 + 0x10)    /* 39.9.5 */
#define I_ISR     REG(I2C2 + 0x18)    /* 39.9.7 */
#define I_ICR     REG(I2C2 + 0x1C)    /* 39.9.8 */
#define I_RXDR    REG(I2C2 + 0x24)    /* 39.9.10 */
#define I_TXDR    REG(I2C2 + 0x28)    /* 39.9.11 */

/* I2C_CR1 (39.9.1) */
#define CR1_PE     (1u << 0)
#define CR1_SBC    (1u << 16)
#define CR1_NOSTR  (1u << 17)
#define CR1_PECEN  (1u << 23)
/* I2C_CR2 (39.9.2): NBYTES 23:16, RELOAD 24, PECBYTE 26 */
#define CR2_NB(n)  ((uint32_t)(n) << 16)
#define CR2_RELOAD (1u << 24)
#define CR2_PECBYTE (1u << 26)
/* I2C_ISR (39.9.7) */
#define ISR_TXIS   (1u << 1)
#define ISR_RXNE   (1u << 2)
#define ISR_ADDR   (1u << 3)
#define ISR_NACKF  (1u << 4)
#define ISR_STOPF  (1u << 5)
#define ISR_TCR    (1u << 7)
#define ISR_BERR   (1u << 8)
#define ISR_ARLO   (1u << 9)
#define ISR_OVR    (1u << 10)
#define ISR_PECERR (1u << 11)
#define ISR_DIR    (1u << 16)
/* I2C_ICR (39.9.8): ADDRCF 3, NACKCF 4, STOPCF 5, BERRCF 8, ARLOCF 9, OVRCF 10, PECCF 11 */
#define TIMINGR_VAL ((15u << 28) | (4u << 20) | (2u << 16))   /* PRESC 15 (111 ns), SCLDEL 4 (556 ns), SDADEL 2 (222 ns), 39.9.5 */
#define OA1EN      (1u << 15)                                  /* 39.9.3 */

static int mode;                     /* 0 off, 1 i2c, 2 smb */
static uint32_t oa, dmax, seed;
static uint32_t xw, xr, xd;          /* streams W, R and the delay generator */
static uint32_t msgs, aw, ar, rx, rx_bad, first_bad, tx, nackf, berr, arlo, ovr, pecerr, wb, rb, bw, unk, pec_rx, dly_n, dly_max;

static uint32_t xs(uint32_t *x) { uint32_t v = *x; v ^= v << 13; v ^= v >> 17; v ^= v << 5; *x = v; return v; }

static void delay_rand(void)
{
    uint32_t us = dmax ? xs(&xd) % (dmax + 1u) : 0, t0 = cyc();
    while (cyc() - t0 < US_CYC(us)) { }
    dly_n++; if (us > dly_max) dly_max = us;
}

static void pins_i2c(void)
{
    pin_od(GPIOA, 9, 1); pin_od(GPIOA, 8, 1); pin_pull(GPIOA, 9, 0); pin_pull(GPIOA, 8, 0);
    pin_af(GPIOA, 9, 4); pin_af(GPIOA, 8, 4);            /* I2C2_SCL PA9 AF4, I2C2_SDA PA8 AF4 (DS12288 table 13) */
    pin_mode(GPIOA, 9, 2); pin_mode(GPIOA, 8, 2);
}

/* PE = 0, at least three APB clocks, PE = 1 (39.4.6); clears the PEC (39.9.9). Bounded wait for PE to read 0. */
static void pe_cycle(void)
{
    I_CR1 &= ~CR1_PE;
    for (int i = 0; i < 1000 && (I_CR1 & CR1_PE); i++) { }
    for (volatile int i = 0; i < 20; i++) { }
    I_CR1 |= CR1_PE;
}

static void i2c_setup(void)
{
    RCC_APB1RSTR1 |= 1u << 22; RCC_APB1RSTR1 &= ~(1u << 22);  /* I2C2RST (7.4.11) */
    RCC_CCIPR &= ~(3u << 14);                                 /* I2C2SEL = 00: PCLK1 (7.4.26) */
    RCC_APB1ENR1 |= 1u << 22; (void)RCC_APB1ENR1;             /* I2C2EN (7.4.17) */
    I_CR1 = 0;                                                /* analog filter on, DNF 0, NOSTRETCH 0 */
    I_TIMINGR = TIMINGR_VAL;
    I_OAR1 = 0;
    I_OAR1 = ((oa & 0x7Fu) << 1) | OA1EN;                     /* OA1[7:1], 7-bit mode, then enable (39.9.3: OA1 written with OA1EN = 0) */
    I_CR1 = mode == 2 ? (CR1_SBC | CR1_PECEN) : 0;            /* SBC and PECEN before PE (39.4.12) */
}

static void put_kv(const char *k, uint32_t v) { puts_(" "); puts_(k); puts_("="); putu(v); }
static void put_kx(const char *k, uint32_t v) { puts_(" "); puts_(k); puts_("=0x"); puthex(v, 8); }

static void serve(uint32_t max_ms, uint32_t quiet_ms)
{
    uint32_t ms = 0, quiet = 0, last = cyc(), idx = 0, cmd = 0, nblk = 0, msg_no = 0, dir = 0;
    msgs = aw = ar = rx = rx_bad = tx = nackf = berr = arlo = ovr = pecerr = wb = rb = bw = unk = pec_rx = dly_n = dly_max = 0;
    first_bad = 0xFFFFFFFFu;
    xw = seed; xr = seed ^ 0xA5A5A5A5u; xd = seed ^ 0x5A5A5A5Au;
    if (!xw) xw = 1;
    if (!xr) xr = 1;
    if (!xd) xd = 1;
    I_ICR = 0x3F38u;
    I_CR1 |= CR1_PE;
    while (ms < max_ms && !(msgs && quiet >= quiet_ms)) {
        if (cyc() - last >= US_CYC(1000)) { last += US_CYC(1000); ms++; quiet++; }
        uint32_t s = I_ISR;
        if (s & ISR_ADDR) {
            dir = (s & ISR_DIR) ? 1u : 0u;
            if (dir) ar++; else { aw++; idx = 0; cmd = 0; }
            if (mode == 2) I_CR2 = dir ? (CR2_NB(2) | CR2_PECBYTE) : (CR2_NB(1) | CR2_RELOAD);   /* Read Byte: data + PEC; write: one byte at a time */
            I_ICR = 1u << 3;                                   /* ADDRCF: the stretch ends (39.4.8) */
            quiet = 0;
            continue;
        }
        if (s & ISR_RXNE) {
            delay_rand();
            uint32_t b = I_RXDR & 0xFFu;
            rx++; idx++;
            int data = mode == 1;
            if (mode == 2) {
                if (idx == 1) cmd = b;
                else if (cmd == 0x10 && idx == 2) data = 1;
                else if (cmd == 0x30 && idx == 2) nblk = b;
                else if (cmd == 0x30 && idx >= 3 && idx < 3 + nblk) data = 1;
                if ((cmd == 0x10 && idx == 3) || (cmd == 0x30 && idx >= 3 && idx == 3 + nblk)) pec_rx++;
            }
            if (data && msg_no > 0) {
                uint32_t e = xs(&xw) & 0xFFu;
                if (b != e) { if (first_bad == 0xFFFFFFFFu) first_bad = rx - 1; rx_bad++; }
            }
            quiet = 0;
            continue;
        }
        if (s & ISR_TCR) {                                     /* smb, RELOAD: decide the rest of the message (Figure 560) */
            if (idx == 1 && cmd == 0x10) I_CR2 = CR2_NB(2) | CR2_PECBYTE;
            else if (idx == 2 && cmd == 0x30) I_CR2 = CR2_NB(nblk + 1u) | CR2_PECBYTE;
            else I_CR2 = CR2_NB(1) | CR2_RELOAD;               /* 0x20 waits for the repeated START; 0x30 waits for its count */
            continue;
        }
        if (s & ISR_TXIS) {
            delay_rand();
            I_TXDR = xs(&xr) & 0xFFu;
            tx++; quiet = 0;
            continue;
        }
        if (s & ISR_NACKF) { I_ICR = 1u << 4; nackf++; }
        if (s & ISR_BERR) { I_ICR = 1u << 8; berr++; }
        if (s & ISR_ARLO) { I_ICR = 1u << 9; arlo++; }
        if (s & ISR_OVR) { I_ICR = 1u << 10; ovr++; }
        if (s & ISR_PECERR) { I_ICR = 1u << 11; pecerr++; }
        if (s & ISR_STOPF) {
            I_ICR = 1u << 5;
            msgs++; msg_no++; quiet = 0;
            if (mode == 2) {
                if (cmd == 0x10) wb++; else if (cmd == 0x20) rb++; else if (cmd == 0x30) bw++; else unk++;
                pe_cycle();                                    /* clears the PEC for the next message */
            }
            cmd = 0; idx = 0;
        }
    }
    I_CR1 &= ~CR1_PE;
    puts_("I_SERVE"); put_kv("ms", ms); put_kv("msgs", msgs); put_kv("aw", aw); put_kv("ar", ar); put_kv("rx", rx); put_kv("rx_bad", rx_bad);
    puts_(" first_bad="); if (first_bad == 0xFFFFFFFFu) puts_("-"); else putu(first_bad);
    put_kv("tx", tx); put_kv("nackf", nackf); put_kv("berr", berr); put_kv("arlo", arlo); put_kv("ovr", ovr); put_kv("pecerr", pecerr);
    put_kv("wb", wb); put_kv("rb", rb); put_kv("bw", bw); put_kv("unk", unk); put_kv("pec_rx", pec_rx); put_kv("dly_n", dly_n); put_kv("dly_max_us", dly_max);
    endl();
}

int main(void)
{
    sys_init();
    bus_pins_detach();
    puts_("I_INIT ok i2c2 target, pa9 scl, pa8 sda (icfg first)"); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        if (word_is(l, "istat")) {
            puts_("I_STAT mode="); puts_(mode == 2 ? "smb" : mode == 1 ? "i2c" : "off");
            put_kx("cr1", mode ? I_CR1 : 0); put_kx("cr2", mode ? I_CR2 : 0); put_kx("oar1", mode ? I_OAR1 : 0);
            put_kx("timingr", mode ? I_TIMINGR : 0); put_kx("isr", mode ? I_ISR : 0); endl();
        } else if (word_is(l, "icfg")) {
            uint32_t o, d, sd; const char *m;
            if (!parse_u(&a, &o, 16) || o > 0x7F) { puts_("I_CFG fail usage: icfg <oa hex> <i2c|smb> <dmax_us> <seed hex>"); endl(); continue; }
            m = skip_sp(a); a = next_word(m);
            if (!(word_is(m, "i2c") || word_is(m, "smb")) || !parse_u(&a, &d, 10) || d > 100000 || !parse_u(&a, &sd, 16)) {
                puts_("I_CFG fail usage: icfg <oa hex> <i2c|smb> <dmax_us> <seed hex>"); endl(); continue;
            }
            oa = o; dmax = d; seed = sd; mode = word_is(m, "smb") ? 2 : 1;
            pins_i2c(); i2c_setup();
            puts_("I_CFG ok"); put_kx("cr1", I_CR1); put_kx("oar1", I_OAR1); put_kx("timingr", I_TIMINGR); put_kv("dmax_us", dmax); put_kx("seed", seed); endl();
        } else if (word_is(l, "iserve")) {
            uint32_t mx, q;
            if (!mode) { puts_("I_SERVE fail no icfg"); endl(); continue; }
            if (!parse_u(&a, &mx, 10) || !parse_u(&a, &q, 10) || !mx || mx > 1800000u) { puts_("I_SERVE fail usage: iserve <max_ms> <quiet_ms>"); endl(); continue; }
            serve(mx, q);
        } else if (word_is(l, "ioff")) {
            I_CR1 = 0; mode = 0; bus_pins_detach(); puts_("I_OFF"); endl();
        } else { puts_("I_ERR unknown command"); endl(); }
    }
}
