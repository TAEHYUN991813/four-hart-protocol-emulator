// NUCLEO-G474RE 의 USART1 을 한 선 반이중(HDSEL, PA9 열린 드레인)·9 data bit·4800 baud 로 두고 칩 seatalk1.pe 가 보내는 datagram 을 받아 시드와 견주거나 시드의 datagram 을 보내 VCP 로 답하는 플래시 실행 펌웨어
/*
 * Built by build.sh (g474_flash.ld). VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Line: S0 (1.5 kOhm pull-up) = chip P0 (seatalk1.pe LINE, open drain) = PA9, USART1_TX (AF7, DS12288 table 13) in single-wire
 * half-duplex mode (RM0440 40.5.15: TX and RX connected inside, TX released when nothing is sent, so the pin is alternate
 * function open drain), no swap. Every pin of the shared lines is analog at the start, after soff and before a new st.
 * SeaTalk character (SeaTalk Technical Reference, Part 1): start 0, 8 data bits LSB first, command bit (1 on the first
 * character of a datagram only), stop 1 = a 9-bit USART frame (M = 01, PCE = 0, 40.8.1 Table 376), RDR/TDR bit 8 = command bit.
 * Datagram k of a seed (gen(), the same rule in board/stk_board.py and judge_lottery5.py): x = xorshift32 of the last x (the
 * seed at first); L = 3 + (x & 15); D1 = x >> 8; D2 = (x >> 16 & 0xF0) | (L - 3); D3.. = the low byte of each next x.
 * Commands:
 *   st <brr>                   USART1 on (BRR = kernel clocks a bit, 30000 for 4800)       -> S_CFG ok brr= cr1= cr3= isr=
 *   srecv <ms> <n> <seed>      receives for up to <ms> ms or until n datagrams are whole; a command character opens a datagram
 *                              (an open one is counted as cut), data characters fill it (none open: stray); each whole datagram
 *                              is compared with the next one of the seed
 *     -> S_RECV dg= right= bad= first_bad= chars= cmdch= cut= stray= fe= ne= ore= idle_min_x10=<shortest mark before a command
 *        character, tenths of a bit> gap_max_x10=<longest mark between two characters of a datagram> fnv=<FNV-1a 32 of every
 *        character received, low byte then bit 8> us=
 *   ssend <n> <seed> <gap_us>  sends n datagrams of the seed, gap_us of mark between them; every character is read back (the
 *                              echo of half-duplex mode) and compared
 *     -> S_SEND dg= chars= echo_bad= fe= ne= ore= us=
 *   soff                       USART1 off, pins analog                                     -> S_OFF ok
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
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
/* 40.8.1: M[1:0] = 01 (M0): 9 data bits with PCE = 0 */
#define CR1_M0     (1u << 12)
#define CR1_TE     (1u << 3)
#define CR1_RE     (1u << 2)
#define CR1_UE     1u
/* 40.8.4: HDSEL bit 3 */
#define CR3_HDSEL  (1u << 3)
#define RQR_RXFRQ  (1u << 3)
/* 40.8.10 (FIFO off); FE, NE, ORE, TC at the same places in ICR (40.8.11) */
#define ISR_FE     (1u << 1)
#define ISR_NE     (1u << 2)
#define ISR_ORE    (1u << 3)
#define ISR_RXNE   (1u << 5)
#define ISR_TC     (1u << 6)
#define ISR_TXE    (1u << 7)
#define ISR_TEACK  (1u << 21)
#define ISR_REACK  (1u << 22)
#define ICR_ALL    (ISR_FE | ISR_NE | ISR_ORE | ISR_TC | 1u)

static int st_on;
static uint32_t gx;
static uint8_t want[18], got[18];

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 8); }

static void all_off(void)
{
    bus_pins_detach();
    /* USART1RST (7.4.13) */
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);
    st_on = 0;
}

static uint32_t xs(uint32_t x) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return x; }

/* the next datagram of the seed into want[], returns L */
static uint32_t gen(void)
{
    gx = xs(gx);
    uint32_t L = 3u + (gx & 15u);
    want[0] = (uint8_t)(gx >> 8);
    want[1] = (uint8_t)(((gx >> 16) & 0xF0u) | (L - 3u));
    for (uint32_t j = 2; j < L; j++) { gx = xs(gx); want[j] = (uint8_t)gx; }
    return L;
}

static int st_cfg(uint32_t brr)
{
    all_off();
    /* USART1SEL = 00: PCLK2 (7.4.26) */
    RCC_CCIPR &= ~3u;
    U_BRR = brr;
    U_CR2 = 0;
    /* HDSEL with LINEN, CLKEN, SCEN, IREN 0 (40.5.15), written with UE = 0 */
    U_CR3 = CR3_HDSEL;
    U_CR1 = CR1_M0;
    U_CR1 |= CR1_UE;
    U_CR1 |= CR1_TE | CR1_RE;
    uint32_t t = cyc();
    while ((U_ISR & (ISR_TEACK | ISR_REACK)) != (ISR_TEACK | ISR_REACK)) if (cyc() - t > US_CYC(1000)) return 0;
    /* PA9: alternate function open drain, no pull (the line has its own 1.5 kOhm), AF7 (9.4.2, 9.4.4, 9.4.10) */
    pin_od(GPIOA, 9, 1); pin_pull(GPIOA, 9, 0); pin_af(GPIOA, 9, 7); pin_mode(GPIOA, 9, 2);
    /* a pin that leaves analog while its line is high can make a false edge: wait 20 us, then drop what came */
    t = cyc(); while (cyc() - t < US_CYC(20)) { }
    U_RQR = RQR_RXFRQ;
    U_ICR = ICR_ALL;
    st_on = 1;
    return 1;
}

static void srecv(uint32_t ms, uint32_t n, uint32_t seed)
{
    uint32_t dg = 0, right = 0, bad = 0, first_bad = 0xFFFFFFFFu, chars = 0, cmdch = 0, cut = 0, stray = 0, fe = 0, ne = 0, ore = 0;
    uint32_t idle_min = 0xFFFFFFFFu, gap_max = 0, len = 0, need = 0, t_last = 0, have_last = 0, brr = U_BRR, fnv = 2166136261u;
    uint32_t t0 = cyc();
    gx = seed;
    U_RQR = RQR_RXFRQ;
    U_ICR = ICR_ALL;
    while (dg < n && cyc() - t0 < (ms > 29000u ? US_CYC(29000000u) : US_CYC(ms * 1000u))) {
        uint32_t s = U_ISR;
        if (s & ISR_ORE) { ore++; U_ICR = ISR_ORE; }
        if (!(s & ISR_RXNE)) continue;
        uint32_t now = cyc();
        fe += (s >> 1) & 1u; ne += (s >> 2) & 1u;
        U_ICR = s & (ISR_FE | ISR_NE);
        uint32_t v = U_RDR & 0x1FFu;
        chars++;
        fnv = (fnv ^ (v & 0xFFu)) * 16777619u;
        fnv = (fnv ^ (v >> 8)) * 16777619u;
        /* the mark before this character: from the end of the last stop bit to this start bit, in tenths of a bit (RXNE comes
           in the stop bit of each 11-bit character: the same offset on both ends, so the mark is the time between them less 11 bits) */
        uint32_t d = now - t_last, mark = 0xFFFFFFFFu;
        if (have_last && d < 400000000u) mark = d * 10u / brr > 110u ? d * 10u / brr - 110u : 0u;
        t_last = now; have_last = 1;
        if (v & 0x100u) {
            cmdch++;
            if (len) cut++;
            if (mark < idle_min) idle_min = mark;
            got[0] = (uint8_t)v; len = 1; need = 0;
            continue;
        }
        if (!len) { stray++; continue; }
        if (mark != 0xFFFFFFFFu && mark > gap_max) gap_max = mark;
        got[len++] = (uint8_t)v;
        if (len == 2) need = 3u + (v & 15u);
        if (len >= 2 && len == need) {
            uint32_t L = gen(), same = L == len;
            for (uint32_t j = 0; same && j < L; j++) same = got[j] == want[j];
            if (same) right++; else { bad++; if (first_bad == 0xFFFFFFFFu) first_bad = dg; }
            dg++;
            len = 0;
        }
    }
    kv("S_RECV dg=", dg); kv(" right=", right); kv(" bad=", bad); puts_(" first_bad="); if (first_bad == 0xFFFFFFFFu) puts_("-1"); else putu(first_bad);
    kv(" chars=", chars); kv(" cmdch=", cmdch); kv(" cut=", cut); kv(" stray=", stray); kv(" fe=", fe); kv(" ne=", ne); kv(" ore=", ore);
    puts_(" idle_min_x10="); if (idle_min == 0xFFFFFFFFu) puts_("-1"); else putu(idle_min);
    kv(" gap_max_x10=", gap_max); kx(" fnv=0x", fnv); kv(" us=", (cyc() - t0) / (SYSCLK_HZ / 1000000u)); endl();
}

/* one character out and its echo back; returns 0 on a time-out */
static int put9(uint32_t v, uint32_t *echo_bad, uint32_t *fe, uint32_t *ne, uint32_t *ore)
{
    uint32_t t = cyc();
    while (!(U_ISR & ISR_TXE)) if (cyc() - t > US_CYC(10000)) return 0;
    U_TDR = v;
    t = cyc();
    for (;;) {
        uint32_t s = U_ISR;
        if (s & ISR_ORE) { (*ore)++; U_ICR = ISR_ORE; }
        if (s & ISR_RXNE) {
            *fe += (s >> 1) & 1u; *ne += (s >> 2) & 1u;
            U_ICR = s & (ISR_FE | ISR_NE);
            if ((U_RDR & 0x1FFu) != v) (*echo_bad)++;
            return 1;
        }
        if (cyc() - t > US_CYC(10000)) return 0;
    }
}

static void ssend(uint32_t n, uint32_t seed, uint32_t gap_us)
{
    uint32_t dg, chars = 0, echo_bad = 0, fe = 0, ne = 0, ore = 0, t0 = cyc();
    gx = seed;
    U_RQR = RQR_RXFRQ;
    U_ICR = ICR_ALL;
    for (dg = 0; dg < n; dg++) {
        uint32_t L = gen();
        for (uint32_t j = 0; j < L; j++) {
            if (!put9(want[j] | (j ? 0u : 0x100u), &echo_bad, &fe, &ne, &ore)) { puts_("S_SEND fail no TXE or echo"); kv(" dg=", dg); endl(); return; }
            chars++;
        }
        uint32_t t = cyc(); while (cyc() - t < US_CYC(gap_us)) { }
    }
    kv("S_SEND dg=", dg); kv(" chars=", chars); kv(" echo_bad=", echo_bad); kv(" fe=", fe); kv(" ne=", ne); kv(" ore=", ore);
    kv(" us=", (cyc() - t0) / (SYSCLK_HZ / 1000000u)); endl();
}

int main(void)
{
    sys_init();
    /* USART1EN (7.4.19) */
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;
    all_off();
    puts_("S_INIT ok usart1 half-duplex 9 bit on pa9, ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[3];
        if (word_is(l, "st")) {
            if (!parse_u(&a, &v[0], 10) || v[0] < 16u || v[0] > 65535u) { puts_("S_CFG fail usage: st <brr 16..65535>"); endl(); continue; }
            int ok = st_cfg(v[0]);
            puts_(ok ? "S_CFG ok" : "S_CFG fail no TEACK or REACK");
            kv(" brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr3=0x", U_CR3); kx(" isr=0x", U_ISR); endl();
        } else if (word_is(l, "srecv") || word_is(l, "ssend")) {
            int rx = l[1] == 'r';
            if (!st_on) { puts_(rx ? "S_RECV fail no st command before" : "S_SEND fail no st command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], rx ? 10 : 16) || !parse_u(&a, &v[2], rx ? 16 : 10)) {
                puts_(rx ? "S_RECV fail usage: srecv <ms> <n> <seed hex>" : "S_SEND fail usage: ssend <n> <seed hex> <gap_us>"); endl(); continue;
            }
            if (rx) srecv(v[0], v[1], v[2]); else ssend(v[0], v[1], v[2] > 1000000u ? 1000000u : v[2]);
        } else if (word_is(l, "soff")) {
            all_off(); puts_("S_OFF ok"); endl();
        } else { puts_("S_ERR unknown command"); endl(); }
    }
}
