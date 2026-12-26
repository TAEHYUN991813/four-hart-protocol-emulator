// NUCLEO-G474RE 의 USART1 을 smartcard 모드(ISO 7816-3 T=0 단말)로 써서 칩 카드를 활성화하고 ATR 과 T=0 명령을 VCP 명령으로 주고받는 플래시 실행 펌웨어
/*
 * Built by build_card.sh (g474_flash.ld), written by run_units.sh. VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Pins (DS12288 table 13, AF7): USART1_TX = PA9 (S0 = card I/O, open drain, the 1.5 k pull-up of S0), USART1_CK = PA8 (S1, push-pull).
 * RST = PA4 (S3), GPIO push-pull. Every pin of the shared lines is analog at the start and after koff.
 * The card (iso7816_card.pe) times its etu from its own clock (2232 ticks of 40 ns = 89.28 us) and does not use CK; CK is given as
 * ISO 7816-3 asks. BRR 12856 makes the G474 etu 89.278 us (144 MHz / 12856); in smartcard mode CK is not tied to the baud rate (40.5.17).
 * Commands:
 *   kcfg [brr] [psc] [gt] [scarcnt]   USART1 smartcard on, RST low. Defaults 12856 17 2 2: CK = 144 MHz / (2 x 17) = 4.235 MHz
 *                                     -> K_CFG ok brr= psc= gt= scarcnt= ck_hz= cr1=0x.. cr2=0x.. cr3=0x.. gtpr=0x.. isr=0x..
 *   kreset <low_us>                   RST low for low_us (100 .. 100000), then high; the ATR is read and parsed (TS within 40 000 CK,
 *                                     each next character within 9600 etu)
 *                                     -> K_ATR ok n= atr=<hex> tck=<none|ok|bad> hist=<hex> ts_ck= pe= fe=   | K_ATR fail <why> n= atr=<hex> pe= fe=
 *   kapdu <hex>                       one T=0 command: CLA INS P1 P2 P3 [data]; data in the command means data to the card (case 3, 4).
 *                                     NULL 60, INS (all), ~INS (one), 6C xx (header again, P3 = xx) and 61 xx (GET RESPONSE C0) are followed
 *                                     -> K_APDU ok sw=<4 hex> procs=<hex> n= data=<hex> pe= fe=   | K_APDU fail <why> procs=<hex> n= data=<hex> pe= fe=
 *   kstat                             -> K_STAT cfg= brr= cr1=0x.. cr2=0x.. cr3=0x.. gtpr=0x.. isr=0x.. rx= bit7= pe= fe= ne= ore= txfe= timeouts=
 *   koff                              USART1 off, pins analog -> K_OFF ok
 * Counts in kstat are totals since kcfg. pe: characters from the card delivered with PE (after SCARCNT NACKs, 40.8.4); txfe: characters
 * to the card still NACKed after SCARCNT repetitions (FE on the transmitter side, 40.5.17). A command that fails answers "... fail <why>".
 * Every wait has a limit.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
#define G_BSRR(p)    REG((p) + 0x18)                     /* 9.4.7 */
/* USART1 (RM0440 40.8) */
#define USART1 0x40013800u
#define U_CR1  REG(USART1 + 0x00)
#define U_CR2  REG(USART1 + 0x04)
#define U_CR3  REG(USART1 + 0x08)
#define U_BRR  REG(USART1 + 0x0C)
#define U_GTPR REG(USART1 + 0x10)
#define U_RQR  REG(USART1 + 0x18)
#define U_ISR  REG(USART1 + 0x1C)
#define U_ICR  REG(USART1 + 0x20)
#define U_RDR  REG(USART1 + 0x24)
#define U_TDR  REG(USART1 + 0x28)
#define CR1_M0     (1u << 12)                            /* 40.8.2: M[1:0] = 01, 9 bits; with PCE the 9th is the parity */
#define CR1_PCE    (1u << 10)                            /* 40.8.2: PS = 0, even parity */
#define CR1_TE     (1u << 3)
#define CR1_RE     (1u << 2)
#define CR1_UE     1u
#define CR2_STOP15 (3u << 12)                            /* 40.8.3: STOP = 11, 1.5 stop bits (smartcard, 40.5.17) */
#define CR2_CLKEN  (1u << 11)                            /* 40.8.3: CK pin enabled */
#define CR3_SCEN   (1u << 5)                             /* 40.8.4 */
#define CR3_NACK   (1u << 4)                             /* 40.8.4: NACK on a parity error */
#define CR3_SCARCNT_SH 17                                /* 40.8.4: bits 19:17 */
#define RQR_RXFRQ  (1u << 3)                             /* 40.8.8 */
#define ISR_PE     1u                                    /* 40.8.10 (FIFO off); PECF, FECF, NECF, ORECF, TCCF at the same places in ICR (40.8.11) */
#define ISR_FE     (1u << 1)
#define ISR_NE     (1u << 2)
#define ISR_ORE    (1u << 3)
#define ISR_RXNE   (1u << 5)
#define ISR_TC     (1u << 6)
#define ISR_TXE    (1u << 7)
#define ISR_TEACK  (1u << 21)
#define ISR_REACK  (1u << 22)
#define ERRS       (ISR_PE | ISR_FE | ISR_NE | ISR_ORE)

#define WWT_ETU 9600u                                    /* waiting time for each character from the card */

static int on;
static uint32_t etu_cyc, ck_div;                         /* one etu and one CK period in CPU clocks (kernel clock = SYSCLK = 144 MHz) */
static uint32_t n_rx, n_bit7, n_pe, n_fe, n_ne, n_ore, n_txfe, n_to;
static uint32_t c_pe, c_fe;                              /* per command */
static int last_rx;
static uint8_t rxb[64];
static uint32_t nrxb;

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 8); }
static void khex(const char *k, const uint8_t *b, uint32_t n) { puts_(k); if (!n) putc_('-'); for (uint32_t i = 0; i < n; i++) puthex8(b[i]); }
static void wait_cyc(uint32_t c) { uint32_t t = cyc(); while (cyc() - t < c) { } }

static void all_off(void)
{
    bus_pins_detach();
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);   /* USART1RST (7.4.13) */
    on = 0;
}

static int card_cfg(uint32_t brr, uint32_t psc, uint32_t gt, uint32_t scarcnt)
{
    all_off();
    n_rx = n_bit7 = n_pe = n_fe = n_ne = n_ore = n_txfe = n_to = 0;
    G_BSRR(GPIOA) = 1u << (16 + 4);                      /* RST low first (9.4.7), then PA4 output push-pull, no pull */
    pin_od(GPIOA, 4, 0); pin_pull(GPIOA, 4, 0); pin_mode(GPIOA, 4, 1);
    RCC_CCIPR &= ~3u;                                    /* USART1SEL = 00: PCLK2 = 144 MHz (7.4.26) */
    U_BRR = brr;                                         /* OVER8 = 0: one bit = BRR kernel clocks (40.5.7) */
    U_CR1 = CR1_M0 | CR1_PCE;                            /* 8 data bits + even parity (40.5.17), FIFO off */
    U_CR3 = CR3_SCEN | CR3_NACK | (scarcnt << CR3_SCARCNT_SH);   /* LINEN, HDSEL, IREN stay 0 (40.5.17) */
    U_GTPR = (gt << 8) | psc;                            /* CK = ker / (2 x PSC), GT in etu (40.8.6) */
    U_CR2 = CR2_STOP15 | CR2_CLKEN;                      /* order of 40.8.3 CLKEN note: UE = 0, SCEN, GTPR, CLKEN, UE */
    U_CR1 |= CR1_UE;
    U_CR1 |= CR1_TE | CR1_RE;                            /* RE stays on: the NACK is read in transmission (40.5.6, 1.5 stop bits) */
    uint32_t t = cyc();
    while ((U_ISR & (ISR_TEACK | ISR_REACK)) != (ISR_TEACK | ISR_REACK)) if (cyc() - t > US_CYC(1000)) return 0;
    pin_od(GPIOA, 9, 1); pin_pull(GPIOA, 9, 0);          /* TX open drain (40.5.17), the line's own pull-up (9.4.2, 9.4.4) */
    pin_af(GPIOA, 9, 7); pin_mode(GPIOA, 9, 2);
    pin_od(GPIOA, 8, 0); pin_pull(GPIOA, 8, 0);
    G_OSPEEDR(GPIOA) = (G_OSPEEDR(GPIOA) & ~(3u << 16)) | (1u << 16);   /* PA8 medium speed (9.4.3) */
    pin_af(GPIOA, 8, 7); pin_mode(GPIOA, 8, 2);
    etu_cyc = brr; ck_div = 2u * psc;
    wait_cyc(US_CYC(200));                               /* the lines settle */
    U_RQR = RQR_RXFRQ; U_ICR = ERRS | ISR_TC;
    last_rx = 0; on = 1;
    return 1;
}

/* one character to the card: TXE, TDR, TC (after the guard time), then the echo of the own character flushed */
static int tx(uint8_t v)
{
    if (last_rx) wait_cyc(etu_cyc);                      /* turnaround: 1 etu after a received character (>= 12 etu start to start) */
    uint32_t t = cyc();
    while (!(U_ISR & ISR_TXE)) if (cyc() - t > US_CYC(10000)) return 0;
    U_ICR = ISR_TC;
    U_TDR = v;
    t = cyc();
    while (!(U_ISR & ISR_TC)) if (cyc() - t > 64u * etu_cyc) return 0;   /* 4 attempts of 13.5 etu at most, + guard time */
    if (U_ISR & ISR_FE) n_txfe++;                        /* still NACKed after SCARCNT repetitions (40.5.17) */
    U_RQR = RQR_RXFRQ;                                   /* the receiver read the own character from the line */
    U_ICR = ERRS;
    last_rx = 0;
    return 1;
}

/* one character from the card within lim CPU clocks; -1: none */
static int rx(uint32_t lim)
{
    uint32_t t = cyc(), s;
    while (!((s = U_ISR) & ISR_RXNE)) if (cyc() - t > lim) { n_to++; return -1; }
    int v = (int)(U_RDR & 0xFFu);                        /* bit 8 is the parity bit (40.8.12) */
    if (s & ISR_PE) { n_pe++; c_pe++; }
    if (s & ISR_FE) { n_fe++; c_fe++; }
    if (s & ISR_NE) n_ne++;
    if (s & ISR_ORE) n_ore++;
    U_ICR = s & ERRS;
    n_rx++; if (v & 0x80) n_bit7++;
    if (nrxb < sizeof rxb) rxb[nrxb++] = (uint8_t)v;
    last_rx = 1;
    return v;
}

static int rxw(void) { return rx(WWT_ETU * etu_cyc); }

static void atr_end(const char *why, uint32_t n, uint32_t tck, uint32_t k, uint32_t ts_ck)
{
    puts_("K_ATR "); puts_(why);
    kv(" n=", n); khex(" atr=", rxb, n);
    if (why[0] == 'o') {                                /* "ok" */
        puts_(tck == 0 ? " tck=none" : tck == 1 ? " tck=ok" : " tck=bad");
        khex(" hist=", rxb + n - k - (tck != 0), k); kv(" ts_ck=", ts_ck);
    }
    kv(" pe=", c_pe); kv(" fe=", c_fe); endl();
}

static void card_reset(uint32_t low_us)
{
    c_pe = c_fe = 0; nrxb = 0;
    G_BSRR(GPIOA) = 1u << (16 + 4);                      /* RST low */
    wait_cyc(US_CYC(low_us));
    U_RQR = RQR_RXFRQ; U_ICR = ERRS;
    G_BSRR(GPIOA) = 1u << 4;                             /* RST high */
    uint32_t t0 = cyc();
    int v = rx(40000u * ck_div + 12u * etu_cyc);         /* TS within 40 000 CK, + the character itself */
    if (v < 0) { atr_end("fail no TS", 0, 0, 0, 0); return; }
    uint32_t dt = cyc() - t0, ts_ck = dt > 11u * etu_cyc ? (dt - 11u * etu_cyc) / ck_div : 0;   /* RXNE comes about 11 etu after the start bit */
    if ((v = rxw()) < 0) { atr_end("fail no T0", nrxb, 0, 0, 0); return; }
    uint32_t y = (uint32_t)v >> 4, k = (uint32_t)v & 15u, need_tck = 0;
    for (;;) {
        for (uint32_t bit = 1; bit < 8; bit <<= 1)
            if ((y & bit) && rxw() < 0) { atr_end("fail broke off", nrxb, 0, 0, 0); return; }
        if (!(y & 8)) break;
        if ((v = rxw()) < 0) { atr_end("fail broke off", nrxb, 0, 0, 0); return; }
        if (v & 15) need_tck = 1;                        /* a T other than 0: TCK follows */
        y = (uint32_t)v >> 4;
        if (nrxb > 40) { atr_end("fail too long", nrxb, 0, 0, 0); return; }
    }
    for (uint32_t i = 0; i < k + need_tck; i++)
        if (rxw() < 0) { atr_end("fail broke off", nrxb, 0, 0, 0); return; }
    uint32_t x = 0;
    for (uint32_t i = 1; i < nrxb; i++) x ^= rxb[i];
    atr_end("ok", nrxb, need_tck ? (x == 0 ? 1u : 2u) : 0u, k, ts_ck);
}

static uint8_t procs[32];
static uint32_t nprocs;
static void proc_add(uint8_t p) { if (nprocs < sizeof procs) procs[nprocs++] = p; }

static void apdu_end(const char *why, uint32_t sw)
{
    puts_("K_APDU "); puts_(why);
    if (why[0] == 'o') { puts_(" sw="); puthex(sw, 4); }
    khex(" procs=", procs, nprocs); kv(" n=", nrxb); khex(" data=", rxb, nrxb); kv(" pe=", c_pe); kv(" fe=", c_fe); endl();
}

static void apdu(uint8_t *h, const uint8_t *d, uint32_t nd)
{
    uint32_t to_card = nd > 0, left = to_card ? nd : h[4], di = 0;
    c_pe = c_fe = 0; nrxb = 0; nprocs = 0;
    for (int hdrs = 0; hdrs < 4; hdrs++) {               /* the header again after 6C or 61, at most 3 times */
        for (int i = 0; i < 5; i++) if (!tx(h[i])) { apdu_end("fail tx", 0); return; }
        for (;;) {
            uint32_t keep = nrxb;
            int p = rxw();
            if (p < 0) { apdu_end("fail timeout", 0); return; }
            nrxb = keep;                                 /* procedure bytes are not data */
            if (p == 0x60) { proc_add(0x60); continue; }
            if ((p == h[1] || p == (h[1] ^ 0xFF)) && left > 0) {
                proc_add((uint8_t)p);
                uint32_t k = p == h[1] ? left : 1u;
                for (uint32_t i = 0; i < k; i++) {
                    if (to_card) { if (!tx(d[di++])) { apdu_end("fail tx data", 0); return; } }
                    else if (rxw() < 0) { apdu_end("fail timeout in data", 0); return; }
                }
                left -= k;
                continue;
            }
            if ((p >> 4) != 6 && (p >> 4) != 9) { proc_add((uint8_t)p); apdu_end("fail not a procedure byte", 0); return; }
            int s2 = rxw();
            nrxb = keep;
            if (s2 < 0) { proc_add((uint8_t)p); apdu_end("fail no SW2", 0); return; }
            proc_add((uint8_t)p); proc_add((uint8_t)s2);
            if (p == 0x6C) { h[4] = (uint8_t)s2; left = (uint32_t)s2; break; }
            if (p == 0x61) { h[1] = 0xC0; h[2] = 0; h[3] = 0; h[4] = (uint8_t)s2; left = (uint32_t)s2; to_card = 0; break; }
            apdu_end("ok", ((uint32_t)p << 8) | (uint32_t)s2);
            return;
        }
    }
    apdu_end("fail too many headers", 0);
}

static int hexval(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }

int main(void)
{
    sys_init();
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;          /* USART1EN (7.4.19) */
    all_off();
    puts_("K_INIT ok usart1 smartcard io pa9 ck pa8 rst pa4, ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[4] = {12856u, 17u, 2u, 2u};
        if (word_is(l, "kcfg")) {
            for (int i = 0; i < 4 && *a; i++) parse_u(&a, &v[i], 10);
            if (v[0] < 16u || v[0] > 65535u || v[1] < 1u || v[1] > 31u || v[2] > 255u || v[3] > 7u) {
                puts_("K_CFG fail usage: kcfg [brr 16..65535] [psc 1..31] [gt 0..255] [scarcnt 0..7]"); endl(); continue; }
            puts_(card_cfg(v[0], v[1], v[2], v[3]) ? "K_CFG ok" : "K_CFG fail no TEACK or REACK");
            kv(" brr=", v[0]); kv(" psc=", v[1]); kv(" gt=", v[2]); kv(" scarcnt=", v[3]); kv(" ck_hz=", SYSCLK_HZ / (2u * v[1]));
            kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" cr3=0x", U_CR3); kx(" gtpr=0x", U_GTPR); kx(" isr=0x", U_ISR); endl();
        } else if (word_is(l, "kreset")) {
            if (!on) { puts_("K_ATR fail no kcfg before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || v[0] < 100u || v[0] > 100000u) { puts_("K_ATR fail usage: kreset <low_us 100..100000>"); endl(); continue; }
            card_reset(v[0]);
        } else if (word_is(l, "kapdu")) {
            if (!on) { puts_("K_APDU fail no kcfg before"); endl(); continue; }
            uint8_t b[40]; uint32_t n = 0; int bad = 0;
            while (*a && *a != ' ' && n < sizeof b) {
                int h = hexval(a[0]), g = a[1] ? hexval(a[1]) : -1;
                if (h < 0 || g < 0) { bad = 1; break; }
                b[n++] = (uint8_t)(h * 16 + g); a += 2;
            }
            if (bad || n < 5 || (*a && *a != ' ') || (n > 5 && n - 5 != b[4])) {
                puts_("K_APDU fail usage: kapdu <CLA INS P1 P2 P3 [P3 data bytes], hex, 5..37 bytes>"); endl(); continue; }
            apdu(b, b + 5, n - 5);
        } else if (word_is(l, "kstat")) {
            kv("K_STAT cfg=", (uint32_t)on); kv(" brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" cr3=0x", U_CR3);
            kx(" gtpr=0x", U_GTPR); kx(" isr=0x", U_ISR); kv(" rx=", n_rx); kv(" bit7=", n_bit7); kv(" pe=", n_pe); kv(" fe=", n_fe);
            kv(" ne=", n_ne); kv(" ore=", n_ore); kv(" txfe=", n_txfe); kv(" timeouts=", n_to); endl();
        } else if (word_is(l, "koff")) {
            all_off(); puts_("K_OFF ok"); endl();
        } else { puts_("K_ERR unknown command"); endl(); }
    }
}
