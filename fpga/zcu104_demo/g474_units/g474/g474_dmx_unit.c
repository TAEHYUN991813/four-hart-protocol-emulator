// NUCLEO-G474RE 의 USART1(8N2, 250 kbit/s, SWAP)로 칩 DMX512 controller 의 packet 을 받아 세고, GPIO break 와 USART 글자로 칩 fixture 에 packet 을 보내는 플래시 실행 펌웨어
/*
 * Built by build_dmx.sh (g474_flash.ld), written by run_units.sh. VCP (LPUART1, 115200 8N1): one command a line, one answer
 * line a command, CR LF.
 * Pins (DS12288 table 13, AF7 = USART1) with TX and RX swapped (CR2.SWAP): RX on PA9 (S0 = chip P0, dmx512_tx.pe),
 * TX on PA10 (S1 = chip P1, dmx512_rx.pe). PA10 is a GPIO output (high) between packets and during the break and the
 * mark after break of dsend; it is the USART TX (AF7) only while the slots go out.
 * Every pin of the shared lines is analog at the start, after doff and before a new dmx command.
 * Commands:
 *   dmx <brr>                                  USART1 on: 8 data bits, 2 stop bits, no parity, FIFO off, bit time <brr>
 *                                              periods of PCLK2 = 144 MHz (250 kbit/s: 576)
 *                                              -> D_CFG ok brr=.. cr1=0x.. cr2=0x.. cr3=0x.. isr=0x..
 *   drecv <npkt> <seed hex> <nslot>            receives what the chip sends on S0. A break is a frame with FE and data 0.
 *                                              A packet is what comes between two breaks (bytes before the first break
 *                                              are only counted in pre). Each byte of a packet is compared with the
 *                                              universe of the seed: byte 0 (start code) with 0, byte k (slot k) with the
 *                                              k-th xorshift32 byte of the seed. Ends when npkt packets are closed by a
 *                                              break, or after npkt * 40 ms + 200 ms.
 *     -> D_RECV pkts= short= long= brk= fe_other= ne= ore= sc_bad= bad= first_bad=<packet>:<byte>|-1 pre= per_min= per_max= us=
 *        pkts: packets of exactly nslot + 1 bytes; short, long: packets of fewer or more; brk: breaks; fe_other: FE with
 *        data not 0; sc_bad: start codes not 0; bad: bytes different from the universe (in every closed packet, up to
 *        byte nslot); per_min, per_max: break to break in us; us: first break to last.
 *   dsend <npkt> <seed hex> <nslot> <brk_us> <mab_us> <sc hex>
 *                                              npkt packets on S1: PA10 low for brk_us (break), high for mab_us (mark after
 *                                              break), then the start code sc and nslot slots (xorshift32 of the seed, the
 *                                              same universe as drecv) back to back by the USART, then 50 us high
 *     -> D_SEND pkts= bytes= brk_meas= mab_meas= us=   (brk_meas, mab_meas: longest measured, in 1/144 us)
 *   dstat                                      -> D_STAT brr=.. cr1=0x.. cr2=0x.. isr=0x.. on=..
 *   doff                                       USART1 off, pins analog                                     -> D_OFF ok
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
/* GPIO bit set/reset register (RM0440 9.4.7): bits 0..15 set, 16..31 reset */
#define G_BSRR(p)    REG((p) + 0x18)
/* USART1 (RM0440 2.2.2 memory map 0x4001 3800; registers 40.8.1 to 40.8.13) */
#define USART1 0x40013800u
#define U_CR1  REG(USART1 + 0x00)
#define U_CR2  REG(USART1 + 0x04)
#define U_CR3  REG(USART1 + 0x08)
#define U_BRR  REG(USART1 + 0x0C)
#define U_RQR  REG(USART1 + 0x18)
#define U_ISR  REG(USART1 + 0x1C)
#define U_ICR  REG(USART1 + 0x20)
#define U_RDR  REG(USART1 + 0x24)
#define U_TDR  REG(USART1 + 0x28)
/* 40.8.1: M[1:0] = 00 (8 data bits), PCE = 0, FIFOEN = 0 */
#define CR1_TE     (1u << 3)
#define CR1_RE     (1u << 2)
#define CR1_UE     1u
/* 40.8.3: STOP[1:0] = 10, two stop bits; 40.5.6: only the first stop bit is checked for a framing error */
#define CR2_STOP2  (2u << 12)
#define CR2_SWAP   (1u << 15)
/* 40.8.8 */
#define RQR_RXFRQ  (1u << 3)
/* 40.8.10 (FIFO off); FE, NE, ORE, TC have the same places in ICR (40.8.11) */
#define ISR_FE     (1u << 1)
#define ISR_NE     (1u << 2)
#define ISR_ORE    (1u << 3)
#define ISR_RXNE   (1u << 5)
#define ISR_TC     (1u << 6)
#define ISR_TXE    (1u << 7)
#define ISR_TEACK  (1u << 21)
#define ISR_REACK  (1u << 22)

static int dmx_on;

/* xorshift32, as g474_lin_unit.c; the byte is the low byte of the new x */
static uint32_t next_x(uint32_t x)
{
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return x;
}

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 8); }

static void wait_cyc(uint32_t n) { uint32_t t = cyc(); while (cyc() - t < n) { } }

static void all_off(void)
{
    bus_pins_detach();
    /* USART1RST (7.4.13) */
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);
    dmx_on = 0;
}

/* PA10: 1 = GPIO output (level from ODR), 2 = AF7 USART1 TX (9.4.1) */
static void pa10_mode(uint32_t m) { pin_mode(GPIOA, 10, m); }

static int dmx_cfg(uint32_t brr)
{
    all_off();
    /* USART1SEL = 00: PCLK2 (7.4.26) */
    RCC_CCIPR &= ~3u;
    /* OVER8 = 0: BRR = kernel clocks a bit (40.5.7) */
    U_BRR = brr;
    U_CR2 = CR2_SWAP | CR2_STOP2;
    U_CR3 = 0;
    /* the bits above are written with UE = 0, TE and RE after UE (40.5.5) */
    U_CR1 = CR1_UE;
    U_CR1 |= CR1_TE | CR1_RE;
    uint32_t t = cyc();
    while ((U_ISR & (ISR_TEACK | ISR_REACK)) != (ISR_TEACK | ISR_REACK)) if (cyc() - t > US_CYC(1000)) return 0;
    /* PA10: output high first (ODR 9.4.6 via BSRR 9.4.7), push-pull, medium speed (9.4.2, 9.4.3), AF7 chosen for later */
    G_BSRR(GPIOA) = 1u << 10;
    pin_od(GPIOA, 10, 0); G_OSPEEDR(GPIOA) = (G_OSPEEDR(GPIOA) & ~(3u << 20)) | (1u << 20);
    pin_af(GPIOA, 10, 7); pa10_mode(1);
    pin_af(GPIOA, 9, 7); pin_mode(GPIOA, 9, 2);
    /* a pin that leaves analog while its line is high can make a false edge: wait 20 us, then drop what came */
    wait_cyc(US_CYC(20));
    U_RQR = RQR_RXFRQ;
    U_ICR = ISR_FE | ISR_NE | ISR_ORE | ISR_TC;
    dmx_on = 1;
    return 1;
}

static void drecv(uint32_t npkt, uint32_t seed, uint32_t nslot)
{
    uint32_t pkts = 0, shrt = 0, lng = 0, brk = 0, fe_other = 0, ne = 0, ore = 0, sc_bad = 0, bad = 0, pre = 0;
    uint32_t fb_pkt = 0, fb_byte = 0, fb = 0, per_min = 0xFFFFFFFFu, per_max = 0;
    uint32_t n = 0, x = seed, t_brk = 0, t_first = 0, t_ms, ms = 0, lim_ms = 40u * npkt + 200u;
    int in_pkt = 0;
    U_RQR = RQR_RXFRQ;
    U_ICR = ISR_FE | ISR_NE | ISR_ORE;
    t_ms = cyc();
    while (pkts + shrt + lng < npkt) {
        uint32_t s = U_ISR, now = cyc();
        /* milliseconds counted in 32 bits (the cycle counter wraps after 29.8 s) */
        if (now - t_ms >= US_CYC(1000)) { t_ms += US_CYC(1000); ms++; }
        if (ms > lim_ms) break;
        if (s & ISR_ORE) { ore++; U_ICR = ISR_ORE; }
        if (!(s & ISR_RXNE)) continue;
        /* the flags belong to the byte in RDR: cleared before it is read */
        if (s & (ISR_FE | ISR_NE)) U_ICR = s & (ISR_FE | ISR_NE);
        ne += (s >> 2) & 1u;
        uint8_t v = (uint8_t)U_RDR;
        if ((s & ISR_FE) && v == 0) {
            brk++;
            if (in_pkt) {
                uint32_t per = (now - t_brk) / (SYSCLK_HZ / 1000000u);
                if (per < per_min) per_min = per;
                if (per > per_max) per_max = per;
                if (n == nslot + 1) pkts++; else if (n < nslot + 1) shrt++; else lng++;
            } else t_first = now;
            in_pkt = 1; t_brk = now; n = 0; x = seed;
            continue;
        }
        if (s & ISR_FE) fe_other++;
        if (!in_pkt) { pre++; continue; }
        if (n <= nslot) {
            uint32_t want = 0;
            if (n) { x = next_x(x); want = x & 0xFFu; }
            if (v != want) {
                bad++;
                if (!n) sc_bad++;
                if (!fb) { fb = 1; fb_pkt = pkts + shrt + lng; fb_byte = n; }
            }
        }
        n++;
    }
    kv("D_RECV pkts=", pkts); kv(" short=", shrt); kv(" long=", lng); kv(" brk=", brk); kv(" fe_other=", fe_other);
    kv(" ne=", ne); kv(" ore=", ore); kv(" sc_bad=", sc_bad); kv(" bad=", bad);
    if (fb) { kv(" first_bad=", fb_pkt); kv(":", fb_byte); } else puts_(" first_bad=-1");
    kv(" pre=", pre); kv(" per_min=", per_max ? per_min : 0); kv(" per_max=", per_max);
    kv(" us=", brk > 1 ? (t_brk - t_first) / (SYSCLK_HZ / 1000000u) : 0);
    endl();
}

static void dsend(uint32_t npkt, uint32_t seed, uint32_t nslot, uint32_t brk_us, uint32_t mab_us, uint32_t sc)
{
    uint32_t bytes = 0, brk_meas = 0, mab_meas = 0, p, t0 = cyc(), t_end = t0;
    for (p = 0; p < npkt; p++) {
        uint32_t x = seed, t, ta, tb;
        /* break and mark after break on the GPIO output (BSRR, 9.4.7) */
        G_BSRR(GPIOA) = 1u << 26;
        ta = cyc(); while (cyc() - ta < US_CYC(brk_us)) { }
        G_BSRR(GPIOA) = 1u << 10;
        tb = cyc(); if (tb - ta > brk_meas) brk_meas = tb - ta;
        while (cyc() - tb < US_CYC(mab_us)) { }
        /* the USART TX idles high (40.5.5): the change to AF7 makes no edge */
        pa10_mode(2);
        t = cyc(); if (t - tb > mab_meas) mab_meas = t - tb;
        for (uint32_t k = 0; k <= nslot; k++) {
            uint32_t v = sc;
            if (k) { x = next_x(x); v = x & 0xFFu; }
            t = cyc();
            while (!(U_ISR & ISR_TXE)) if (cyc() - t > US_CYC(1000)) { puts_("D_SEND fail TXE stays 0"); endl(); pa10_mode(1); return; }
            U_TDR = v; bytes++;
        }
        t = cyc();
        while (!(U_ISR & ISR_TC)) if (cyc() - t > US_CYC(1000)) { puts_("D_SEND fail TC stays 0"); endl(); pa10_mode(1); return; }
        pa10_mode(1);
        t_end = cyc();
        wait_cyc(US_CYC(50));
    }
    kv("D_SEND pkts=", p); kv(" bytes=", bytes); kv(" brk_meas=", brk_meas); kv(" mab_meas=", mab_meas);
    kv(" us=", (t_end - t0) / (SYSCLK_HZ / 1000000u)); endl();
}

int main(void)
{
    sys_init();
    /* USART1EN (7.4.19) */
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;
    all_off();
    puts_("D_INIT ok usart1 8n2 rx pa9 tx pa10 (swap), ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[6];
        if (word_is(l, "dmx")) {
            if (!parse_u(&a, &v[0], 10) || v[0] < 16u || v[0] > 65535u) { puts_("D_CFG fail usage: dmx <brr 16..65535>"); endl(); continue; }
            puts_(dmx_cfg(v[0]) ? "D_CFG ok" : "D_CFG fail no TEACK or REACK");
            kv(" brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" cr3=0x", U_CR3); kx(" isr=0x", U_ISR); endl();
        } else if (word_is(l, "drecv")) {
            if (!dmx_on) { puts_("D_RECV fail no dmx command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || !parse_u(&a, &v[2], 10) || v[0] < 1u || v[0] > 1000u || !v[1] || v[2] < 1u || v[2] > 512u) {
                puts_("D_RECV fail usage: drecv <npkt 1..1000> <seed hex, not 0> <nslot 1..512>"); endl(); continue; }
            drecv(v[0], v[1], v[2]);
        } else if (word_is(l, "dsend")) {
            if (!dmx_on) { puts_("D_SEND fail no dmx command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || !parse_u(&a, &v[2], 10) || !parse_u(&a, &v[3], 10) || !parse_u(&a, &v[4], 10) ||
                !parse_u(&a, &v[5], 16) || v[0] < 1u || v[0] > 1000u || !v[1] || v[2] < 1u || v[2] > 512u || v[3] < 1u || v[3] > 1000u ||
                v[4] < 1u || v[4] > 1000u || v[5] > 255u) {
                puts_("D_SEND fail usage: dsend <npkt 1..1000> <seed hex, not 0> <nslot 1..512> <brk_us 1..1000> <mab_us 1..1000> <sc hex>"); endl(); continue; }
            dsend(v[0], v[1], v[2], v[3], v[4], v[5]);
        } else if (word_is(l, "dstat")) {
            kv("D_STAT brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" isr=0x", U_ISR); kv(" on=", (uint32_t)dmx_on); endl();
        } else if (word_is(l, "doff")) {
            all_off(); puts_("D_OFF ok"); endl();
        } else { puts_("D_ERR unknown command"); endl(); }
    }
}
