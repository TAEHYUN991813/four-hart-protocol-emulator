// g474/dap_main.c 의 사본(직렬 선으로 온 DAP 명령을 ARM 의 CMSIS-DAP 코드에 넘김)에 두 가지를 더한 것: 대상의 응답이 떨어진 때를 타이머로 적기, ARM 코드가 SWDIO 를 읽는 때를 이 마이크로컨트롤러 혼자 재기
/*
 * ARM's firmware expects somebody to bring the packets: on ready-made probes that is USB, here it is LPUART1 (115200 8N1, startup.c).
 *
 *   PC -> G474   'D' 'Q'  n (2 bytes, low first)  n bytes: one CMSIS-DAP command       CRC (2 bytes, low first)
 *                'D' 'W'  1                       which wire the next SWD port uses for SWCLK: 0 S0, 1 S2 (then S0 stays low)  CRC
 *   G474 -> PC   'D' 'R'  n (2 bytes)             4 bytes: clocks of 1/144 us that the command took, then n - 4 bytes: its answer    CRC
 *                'D' 'E'  4                       4 bytes: number of broken frames so far                                            CRC
 *
 * What this copy adds. None of it touches a file of ARM, and nothing runs beside ARM's code but a timer and four DMA transfers:
 *
 *   'D' 'T'  1     the timer on (1) or off (0; the pins are then those of dap_main.c)
 *   In the answer to 'Q' the clocks are bits 0 to 21. Bits 22 to 31: only for a DAP_Transfer that is one read of DPIDR, how many clocks after
 *   the last fall of SWCLK the reply fell from 1 to 0 (1023: no fall was seen). TIM2 starts again at each fall of SWCLK (PA15 on S2) and
 *   notes its count at the fourth fall of SWDIO (PA10 on S1). Three falls belong to the request 1 0 1 0 0 1 0 1, the fourth is the reply's.
 *   'D' 'M'  6     the moment at which ARM's code reads SWDIO, without any target: first (2 bytes), step, count, length (2 bytes).
 *   For each of count values d = first, first + step ... TIM1 pulls S1 low (PA8, open drain) d clocks after its start, for length clocks,
 *   while ARM's SWD_Transfer reads DPIDR. Answer for each: the clocks as above (2 bytes) and what SWD_Transfer returned (1 byte):
 *   0 = both bits were read after the fall, 1 or 8 = the first before it and the second after it, 3 = both before it.
 *
 * The CRC is CRC-16/CCITT (start 0xFFFF, polynomial 0x1021) over n and the bytes. One command at a time. A frame whose bytes stop for
 * 100 ms is thrown away.
 */
#include "DAP_config.h"
#include "DAP.h"

#define LPU_REG(a) (*(volatile uint32_t *)(0x40008000u + (a)))
#define LPU_ISR LPU_REG(0x1C)
#define LPU_ICR LPU_REG(0x20)
#define LPU_RDR LPU_REG(0x24)
#define LPU_TDR LPU_REG(0x28)
#define CYCLES  (*(volatile uint32_t *)0xE0001004u)
#define GAP     14400000u                               /* 100 ms */
#define NOTHING 0x100u

#define REG(a)     (*(volatile uint32_t *)(a))
#define T2(a)      REG(0x40000000u + (a))               /* TIM2 (RM0440 29) */
#define T1(a)      REG(0x40012C00u + (a))               /* TIM1 (RM0440 28) */
#define DMA(a)     REG(0x40020000u + (a))               /* DMA1 channel 1 (RM0440 12) */
#define PA_AFRH    PA_REG(0x24)
#define CC4E       (1u << 12)
#define NO_FALL    1023u

uint32_t dap_tms = P_DIO, dap_tck = P_CLK, dap_swclk = P_CLK;
static uint32_t broken, kind;
static uint8_t question[DAP_PACKET_SIZE + 4], reply[DAP_PACKET_SIZE + 64];

static uint32_t get(uint32_t patience)                  /* a byte, or NOTHING after so many clocks (0: wait for ever) */
{
    uint32_t t = CYCLES;
    for (;;) {
        uint32_t s = LPU_ISR;
        if (s & (1u << 3)) LPU_ICR = 1u << 3;           /* ORE: bytes were lost, the CRC will tell */
        if (s & (1u << 5)) return LPU_RDR & 0xFFu;      /* RXFNE */
        if (patience && CYCLES - t > patience) return NOTHING;
    }
}
static void put(uint32_t b) { while (!(LPU_ISR & (1u << 7))) { } LPU_TDR = b & 0xFFu; }        /* TXFNF */

static uint32_t crc(uint32_t c, uint32_t b)
{
    c ^= (b & 0xFFu) << 8;
    for (uint32_t i = 0; i < 8; i++) c = c & 0x8000u ? (c << 1 ^ 0x1021u) & 0xFFFFu : c << 1;
    return c;
}
static void send(uint32_t kind, uint32_t word, const uint8_t *p, uint32_t n)
{
    uint32_t c = 0xFFFFu, all = n + 4u;
    put('D'); put(kind);
    put(all); c = crc(c, all);
    put(all >> 8); c = crc(c, all >> 8);
    for (uint32_t i = 0; i < 4; i++) { put(word >> 8 * i); c = crc(c, word >> 8 * i); }
    for (uint32_t i = 0; i < n; i++) { put(p[i]); c = crc(c, p[i]); }
    put(c); put(c >> 8);
}
static uint32_t frame(void)                             /* the number of bytes in question, or 0 for a broken frame */
{
    uint32_t b, n, c = 0xFFFFu;
    do { while (get(0) != 'D') { } kind = get(GAP); } while (kind != 'Q' && kind != 'W' && kind != 'T' && kind != 'M');
    b = get(GAP); if (b == NOTHING) return 0;
    c = crc(c, b); n = b;
    b = get(GAP); if (b == NOTHING) return 0;
    c = crc(c, b); n |= b << 8;
    if (n == 0 || n > DAP_PACKET_SIZE) return 0;
    for (uint32_t i = 0; i < n; i++) {
        b = get(GAP); if (b == NOTHING) return 0;
        question[i] = (uint8_t)b; c = crc(c, b);
    }
    b = get(GAP);
    return b == (c & 0xFFu) && get(GAP) == c >> 8 ? n : 0;
}

static uint32_t timer;
static volatile uint32_t noted[4];

static void timer_on(uint32_t on)
{
    REG(0x40021048u) |= 1u | 1u << 2;                   /* clocks of DMA1 and DMAMUX1 */
    REG(0x40021058u) |= 1u;                             /* TIM2 */
    REG(0x40021060u) |= 1u << 11; (void)REG(0x40021060u);                       /* TIM1 */
    T2(0x00) = 0; T2(0x0C) = 0; DMA(0x08) = 0;
    pin_is(8, 0U); pin_is(10, 0U); pin_is(15, 3U);
    timer = on;
    if (!on) return;
    T2(0x18) = 1u | 3u << 4;                            /* TI1 is SWCLK; a new level counts after 8 clocks without a change */
    T2(0x1C) = 1u << 8 | 3u << 12;                      /* channel 4 takes TI4, SWDIO, with the same filter */
    T2(0x20) = 1u << 1 | 1u << 13;                      /* both at the fall */
    T2(0x08) = 5u << 4 | 4u;                            /* reset mode, trigger TI1FP1 */
    T2(0x2C) = 0xFFFFFFFFu;
    REG(0x40020800u) = 59u;                             /* DMAMUX: TIM2_CH4 */
    DMA(0x10) = 0x40000040u; DMA(0x14) = (uint32_t)noted;                       /* from CCR4 */
    PA_AFRH = (PA_AFRH & ~0xF0000F00u) | 1u << 28 | 10u << 8;                   /* PA15 TIM2_CH1, PA10 TIM2_CH4 */
    pin_is(15, 2U); pin_is(10, 2U);
    T2(0x00) = 1u;
}
static void watch(void)                                 /* note the next four falls of SWDIO, and no other */
{
    T2(0x0C) = 0; T2(0x20) &= ~CC4E; DMA(0x08) = 0;
    (void)T2(0x40); T2(0x10) = 0;
    DMA(0x0C) = 4; DMA(0x08) = 2u << 8 | 2u << 10 | 1u << 7 | 1u;
    T2(0x20) |= CC4E; T2(0x0C) = 1u << 12;
}
static uint32_t fall(void) { return DMA(0x0C) || noted[3] >= NO_FALL ? NO_FALL : noted[3]; }

static uint32_t moments(void)                           /* 'M': the answer goes into reply */
{
    uint32_t d = question[0] | (uint32_t)question[1] << 8, len = question[4] | (uint32_t)question[5] << 8, k, data;
    T1(0x00) = 0; T1(0x34) = 0xFFFFu;
    T1(0x18) = 7u << 4; T1(0x44) = 1u << 15;            /* PWM mode 2: active from CCR1 on; MOE */
    T1(0x20) = 1u << 1 | 1u;                            /* active is low */
    T1(0x24) = 0;
    PA_OTYPER |= 1u << 8; PA_AFRH = (PA_AFRH & ~0xFu) | 6u; pin_is(8, 2U);      /* PA8 TIM1_CH1, open drain */
    for (k = 0; k < question[3]; k++, d += question[2]) {
        T1(0x34) = d; T1(0x2C) = d + len;
        watch();
        T1(0x00) = 1u << 3 | 1u;                        /* one pulse, start */
        reply[3 * k + 2] = SWD_Transfer(DAP_TRANSFER_RnW, &data);
        while (T1(0x00) & 1u) { }
        reply[3 * k] = (uint8_t)fall(); reply[3 * k + 1] = (uint8_t)(fall() >> 8);
    }
    pin_is(8, 0U); PA_OTYPER &= ~(1u << 8);
    return 3u * k;
}

int main(void)
{
    DAP_Setup();
    for (;;) {
        uint32_t n = frame(), t;
        if (!n) { send('E', ++broken, 0, 0); continue; }
        if (kind == 'W') { dap_swclk = question[0] ? P_TDI : P_CLK; DAP_Setup(); send('R', 0, question, 1); continue; }
        if (kind == 'T') { timer_on(question[0]); send('R', 0, question, 1); continue; }
        if (kind == 'M') { n = n == 6 && timer && question[3] <= 160u ? moments() : 0; send('R', 0, reply, n); continue; }
        uint32_t dpidr = timer && n == 4 && question[0] == ID_DAP_Transfer && question[2] == 1 && question[3] == DAP_TRANSFER_RnW;
        if (dpidr) watch();
        t = CYCLES;
        n = DAP_ExecuteCommand(question, reply) & 0xFFFFu;
        t = CYCLES - t;
        send('R', (t & 0x3FFFFFu) | (dpidr ? fall() : NO_FALL) << 22, reply, n);
    }
}
