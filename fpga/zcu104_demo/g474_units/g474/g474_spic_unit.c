// NUCLEO-G474RE 의 USART1 을 동기 SPI slave(선택선 없음)로 써서 칩이 보내는 전송을 받고, TIM3 입력 capture 가 부르는 DMA 로 PA5 에 답의 비트를 내는 플래시 실행 펌웨어
/*
 * Built by build.sh spic (g474_flash.ld). VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Pins (DS12288 table 13, AF7): PA8 = USART1_CK (S1, the chip's SCK), PA9 = USART1_TX pin used as RX with SWAP = 1 (S0, the chip's
 * MOSI). PA10 (the RX pin, TX after the swap) stays analog: it shares S1 with the clock. Every other pin of S0..S3 stays analog.
 * USART1 in synchronous slave mode (RM0440 40.5.14 "Slave mode"): SLVEN = 1, DIS_NSS = 1 (no NSS pin), receiver only, 8 data
 * bits, MSBFIRST, CPOL/CPHA = the SPI mode, FIFO on. Kernel clock PCLK2 = 144 MHz (more than 3 x CK, 40.5.14 note).
 * Without NSS the bit counter is only restarted by UE = 0 / UE = 1 while the clock is idle (40.5.14: enable "between frames while
 * the clock is stable"). The program does that before the first transfer, after every full transfer and after a broken one.
 * Transfer layout (spic_board.py): n bytes, byte 0 = k (the board's transfer number, low byte), bytes 1..n-1 = xorshift32 low bytes
 * of (seed + k). So any transfer can be checked alone, also when the G474 missed earlier ones.
 * MISO (optional, `miso` = 1): not a hardware SPI slave but our own bit engine. PA6 (also on S1) is TIM3_CH1 (AF2) in input
 * capture on the SCK edge at which the slave changes its data (CPHA 0: trailing edge, CPHA 1: leading edge); each capture is
 * a DMA request (DMAMUX1 channel 0, request 61 = TIM3_CH1, RM0440 13.3.2) that makes DMA1 channel 1 write the next word of a
 * table to GPIOA_BSRR, which sets or resets PA5 (S2, push-pull output). The MISO bytes are the same in every transfer: the
 * xorshift32 low bytes of (seed ^ 0xA5A5A5A5), MSB first. CPHA 0: the first bit is put on PA5 when the receiver is restarted.
 * Commands:
 *   yserve <mode 0..3> <n 2..64> <seed hex> <max_ms> <quiet_ms> [miso 0|1]
 *        -> Y_SERVE ms= xfers= partial= rx_bytes= rx_bad= first_bad= ore= ne= fe= idle_to= last_k= miso= dma_left_max= pause_max_us=
 *   ystat -> Y_STAT cr1=0x.. cr2=0x.. isr=0x.. ck=        yoff -> USART1 reset, pins analog, Y_OFF ok
 * Every wait has a limit.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
/* USART1 (RM0440 2.2.2: 0x4001 3800; registers 40.8.1 to 40.8.12) */
#define USART1   0x40013800u
#define U_CR1    REG(USART1 + 0x00)
#define U_CR2    REG(USART1 + 0x04)
#define U_CR3    REG(USART1 + 0x08)
#define U_BRR    REG(USART1 + 0x0C)
#define U_ISR    REG(USART1 + 0x1C)
#define U_ICR    REG(USART1 + 0x20)
#define U_RDR    REG(USART1 + 0x24)
/* CR1 (40.8.1): UE 0, RE 2, FIFOEN 29; M1:M0 = 00: 8 data bits */
#define CR1_UE     (1u << 0)
#define CR1_RE     (1u << 2)
#define CR1_FIFOEN (1u << 29)
/* CR2 (40.8.3): SLVEN 0, DIS_NSS 3, CPHA 9, CPOL 10, SWAP 15, MSBFIRST 19 */
#define CR2_SLVEN   (1u << 0)
#define CR2_DISNSS  (1u << 3)
#define CR2_CPHA    (1u << 9)
#define CR2_CPOL    (1u << 10)
#define CR2_SWAP    (1u << 15)
#define CR2_MSB     (1u << 19)
/* ISR (40.8.9): FE 1, NE 2, ORE 3, RXFNE 5 */
#define ISR_FE     (1u << 1)
#define ISR_NE     (1u << 2)
#define ISR_ORE    (1u << 3)
#define ISR_RXFNE  (1u << 5)
/* ICR (40.8.11): PECF 0, FECF 1, NECF 2, ORECF 3, UDRCF 13 */
#define ICR_ERR    ((1u << 0) | (1u << 1) | (1u << 2) | (1u << 3) | (1u << 13))

/* DMA1 channel 1, DMAMUX1 channel 0 (RM0440 12.6.3 to 12.6.6, 13.6.1), TIM3 (30.5) */
#define DMA1_CCR1   REG(0x40020000u + 0x08)
#define DMA1_CNDTR1 REG(0x40020000u + 0x0C)
#define DMA1_CPAR1  REG(0x40020000u + 0x10)
#define DMA1_CMAR1  REG(0x40020000u + 0x14)
#define DMAMUX_C0CR REG(0x40020800u + 0x00)
#define RCC_AHB1ENR REG(RCC + 0x48)
#define TIM3        0x40000400u
#define T_CR1       REG(TIM3 + 0x00)
#define T_DIER      REG(TIM3 + 0x0C)
#define T_CCMR1     REG(TIM3 + 0x18)
#define T_CCER      REG(TIM3 + 0x20)
#define T_PSC       REG(TIM3 + 0x28)
#define T_ARR       REG(TIM3 + 0x2C)
#define T_CCR1      REG(TIM3 + 0x34)
#define G_BSRR(p)   REG((p) + 0x18)

/* the clock must have stayed at its idle level this long before UE = 1 (the board leaves 20 ms between transfers) */
#define IDLE_US     2000u
/* A broken transfer: no byte for this long although every clock of the transfer has come (the answer table is used up). */
#define PARTIAL_US  3000u
/* While clocks are still missing, wait this long: the chip pauses when Linux on the board pauses between two writes of one
   transfer (3 to 5 ms three times in 4000 transfers, 2026-12-26; pause_max_us tells the longest pause). */
#define STALL_US    500000u

static uint32_t cr2_cfg, ms, quiet, t_last, on, miso_on, nbits;
/* one BSRR word per MISO bit: set PA5 (bit 5) or reset it (bit 21); after the last one the first again (CPHA 0, see miso_arm) */
static uint32_t mtab[64 * 8 + 1];

static uint32_t xs(uint32_t *x) { uint32_t v = *x; v ^= v << 13; v ^= v >> 17; v ^= v << 5; *x = v; return v; }
static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v, int d) { puts_(k); puthex(v, d); }
static uint32_t ck(void) { return (G_IDR(GPIOA) >> 8) & 1u; }

static void tick(void)
{
    if (cyc() - t_last >= US_CYC(1000)) { t_last += US_CYC(1000); ms++; quiet++; }
}

static void all_off(void)
{
    U_CR1 = 0;
    if (miso_on) { DMA1_CCR1 = 0; T_CR1 = 0; T_DIER = 0; T_CCER = 0; miso_on = 0; }
    bus_pins_detach();
    /* USART1RST (7.4.13) */
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);
    on = 0;
}

/* DMA1 channel 1 off, the table again from its start (CPHA 0: bit 0 put on PA5 now), a capture flag left over read away, on.
   A transfer has as many data edges as bits. With CPHA 0 the edge after the last bit has no bit of its own; it puts bit 0 back,
   because a request that found no word left would stay pending and move the next transfer by one bit (board, 2026-12-26). For the
   same reason the timer's request is off (CC1DE) while the channel is set up.
   12.6.3: CNDTR and CMAR are written while EN = 0. DIR 1 (memory to peripheral), MINC, PSIZE = MSIZE = 32 bit, PL high. */
static void miso_arm(void)
{
    uint32_t first = (cr2_cfg & CR2_CPHA) ? 0u : 1u;
    T_DIER = 0;
    DMA1_CCR1 = 0;
    if (first) G_BSRR(GPIOA) = mtab[0];
    (void)T_CCR1;
    DMA1_CPAR1 = GPIOA + 0x18u;
    DMA1_CMAR1 = (uint32_t)&mtab[first];
    DMA1_CNDTR1 = nbits;
    DMA1_CCR1 = (2u << 12) | (2u << 10) | (2u << 8) | (1u << 7) | (1u << 4) | 1u;
    T_DIER = 1u << 9;
}

/* UE = 0, wait until CK has been at the CPOL level for IDLE_US (at most limit_ms), drain the RX FIFO, clear the flags, UE = 1.
   Returns 0 when the clock never rested long enough. */
static int restart(uint32_t limit_ms)
{
    uint32_t idle = (cr2_cfg & CR2_CPOL) ? 1u : 0u, t0 = cyc(), th = cyc();
    U_CR1 = CR1_FIFOEN | CR1_RE;
    while (cyc() - t0 < US_CYC(limit_ms * 1000u)) {
        tick();
        if (ck() != idle) th = cyc();
        else if (cyc() - th >= US_CYC(IDLE_US)) {
            U_ICR = ICR_ERR;
            if (miso_on) miso_arm();
            U_CR1 = CR1_FIFOEN | CR1_RE | CR1_UE;
            return 1;
        }
    }
    U_CR1 = CR1_FIFOEN | CR1_RE | CR1_UE;
    return 0;
}

static void miso_setup(uint32_t mode, uint32_t n, uint32_t seed)
{
    uint32_t x = (seed ^ 0xA5A5A5A5u) ? (seed ^ 0xA5A5A5A5u) : 1u;
    for (uint32_t i = 0; i < n; i++) {
        uint8_t v = (uint8_t)xs(&x);
        for (int b = 7; b >= 0; b--) mtab[i * 8u + (uint32_t)(7 - b)] = ((v >> b) & 1u) ? (1u << 5) : (1u << 21);
    }
    nbits = n * 8u;
    mtab[nbits] = mtab[0];
    /* DMA1EN bit 0, DMAMUX1EN bit 2 (RCC_AHB1ENR); TIM3EN bit 1 (RCC_APB1ENR1, 7.4.17) */
    RCC_AHB1ENR |= (1u << 0) | (1u << 2); (void)RCC_AHB1ENR;
    RCC_APB1ENR1 |= 1u << 1; (void)RCC_APB1ENR1;
    /* DMAREQ_ID 61 = TIM3_CH1 (13.3.2 table 93) */
    DMAMUX_C0CR = 61u;
    /* TIM3: counter free running at 144 MHz, CC1S = 01 (IC1 on TI1), no filter (30.5.7); CC1E, CC1P = 1 / CC1NP = 0 for the falling
       edge, both 0 for the rising edge (30.5.11). The data edge is falling when CPHA == CPOL. CC1DE (30.5.4) is set in miso_arm. */
    T_CR1 = 0; T_PSC = 0; T_ARR = 0xFFFFu;
    T_CCMR1 = 1u;
    T_CCER = 1u | ((((mode >> 1) & 1u) == (mode & 1u)) ? (1u << 1) : 0u);
    T_CR1 = 1u;
    /* PA5 push-pull output, low speed (9.4.1, 9.4.3), because a fast edge on S2 can reach the clock on S1; PA6 AF2 = TIM3_CH1 input (DS12288 table 13), no pull */
    G_OSPEEDR(GPIOA) &= ~(3u << 10);
    pin_od(GPIOA, 5, 0); G_BSRR(GPIOA) = 1u << 5; pin_mode(GPIOA, 5, 1);
    pin_pull(GPIOA, 6, 0); pin_af(GPIOA, 6, 2); pin_mode(GPIOA, 6, 2);
    miso_on = 1;
}

static void serve(uint32_t mode, uint32_t n, uint32_t seed, uint32_t max_ms, uint32_t quiet_ms, uint32_t miso)
{
    uint32_t dma_left_max = 0;
    uint32_t xfers = 0, partial = 0, rx_bytes = 0, rx_bad = 0, first_bad = 0xFFFFFFFFu, ore = 0, ne = 0, fe = 0, idle_to = 0, last_k = 0;
    uint32_t got = 0, t_byte = cyc(), x = 1, pause_max = 0;
    uint8_t k = 0;
    all_off();
    /* USART1EN (7.4.19); USART1SEL = 00: PCLK2 (7.4.26 CCIPR bits 1:0, reset value) */
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;
    RCC_CCIPR &= ~3u;
    U_CR1 = 0;
    U_CR3 = 0;
    /* not used in slave mode; any legal value */
    U_BRR = 16u;
    /* CPOL and CPHA written while UE = 0 (40.5.14 note) */
    cr2_cfg = CR2_SLVEN | CR2_DISNSS | CR2_MSB | CR2_SWAP | ((mode & 2u) ? CR2_CPOL : 0) | ((mode & 1u) ? CR2_CPHA : 0);
    U_CR2 = cr2_cfg;
    /* PA8 CK, PA9 RX (swapped): AF7 inputs, no pull (S0 and S1 have 1.5 k pull-ups); PA10 stays analog (9.4.1, 9.4.4, 9.4.10) */
    pin_pull(GPIOA, 8, 0); pin_pull(GPIOA, 9, 0); pin_af(GPIOA, 8, 7); pin_af(GPIOA, 9, 7);
    pin_mode(GPIOA, 8, 2); pin_mode(GPIOA, 9, 2);
    if (miso) miso_setup(mode, n, seed);
    /* the switch from analog to AF can show a false edge (board 2026-12-26): wait 10 us with UE = 0; restart() clears what came */
    { uint32_t t0 = cyc(); while (cyc() - t0 < US_CYC(10)) { } }
    on = 1;
    ms = quiet = 0; t_last = cyc();
    if (!restart(max_ms)) idle_to++;
    t_byte = cyc();
    while (ms < max_ms && !(xfers && quiet >= quiet_ms)) {
        tick();
        uint32_t s = U_ISR;
        if (s & (ISR_ORE | ISR_NE | ISR_FE)) {
            ore += (s >> 3) & 1u; ne += (s >> 2) & 1u; fe += (s >> 1) & 1u;
            U_ICR = ICR_ERR;
        }
        if (s & ISR_RXFNE) {
            uint8_t v = (uint8_t)U_RDR;
            if (got && cyc() - t_byte > pause_max) pause_max = cyc() - t_byte;
            rx_bytes++; t_byte = cyc();
            if (got == 0) { k = v; x = seed + v; if (!x) x = 1; }
            else if (v != (uint8_t)xs(&x)) { if (first_bad == 0xFFFFFFFFu) first_bad = rx_bytes - 1u; rx_bad++; }
            got++;
            if (got == n) {
                xfers++; quiet = 0; last_k = k; got = 0;
                if (miso_on && DMA1_CNDTR1 > dma_left_max) dma_left_max = DMA1_CNDTR1;
                if (!restart(50)) idle_to++;
                t_byte = cyc();
            }
            continue;
        }
        if (got && cyc() - t_byte > US_CYC((miso_on && DMA1_CNDTR1 > 1u) ? STALL_US : PARTIAL_US)) {
            partial++; got = 0;
            if (!restart(50)) idle_to++;
            t_byte = cyc();
        }
    }
    all_off();
    kv("Y_SERVE ms=", ms); kv(" xfers=", xfers); kv(" partial=", partial); kv(" rx_bytes=", rx_bytes); kv(" rx_bad=", rx_bad);
    puts_(" first_bad="); if (first_bad == 0xFFFFFFFFu) puts_("-1"); else putu(first_bad);
    kv(" ore=", ore); kv(" ne=", ne); kv(" fe=", fe); kv(" idle_to=", idle_to); kv(" last_k=", last_k);
    kv(" miso=", miso); kv(" dma_left_max=", dma_left_max); kv(" pause_max_us=", pause_max / US_CYC(1));
    endl();
}

int main(void)
{
    sys_init();
    all_off();
    puts_("Y_INIT ok usart1 spi slave ck pa8 rx pa9 (swap), pclk_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[6];
        if (word_is(l, "yserve")) {
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || !parse_u(&a, &v[2], 16) || !parse_u(&a, &v[3], 10) ||
                !parse_u(&a, &v[4], 10) || v[0] > 3u || v[1] < 2u || v[1] > 64u || v[3] < 1u || v[3] > 120000u) {
                puts_("Y_SERVE fail usage: yserve <mode 0..3> <n 2..64> <seed hex> <max_ms 1..120000> <quiet_ms> [miso 0|1]"); endl(); continue; }
            if (!parse_u(&a, &v[5], 10)) v[5] = 0;
            serve(v[0], v[1], v[2], v[3], v[4], v[5] ? 1u : 0u);
        } else if (word_is(l, "ystat")) {
            kx("Y_STAT cr1=0x", U_CR1, 8); kx(" cr2=0x", U_CR2, 8); kx(" isr=0x", U_ISR, 8); kv(" ck=", ck()); kv(" on=", on); endl();
        } else if (word_is(l, "yoff")) {
            all_off(); puts_("Y_OFF ok"); endl();
        } else { puts_("Y_ERR unknown command"); endl(); }
    }
}
