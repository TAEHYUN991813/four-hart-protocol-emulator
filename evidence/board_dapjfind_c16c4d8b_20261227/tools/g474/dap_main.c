// 직렬 선(ST-LINK 가상 직렬 포트)으로 온 DAP 명령 하나를 ARM 의 CMSIS-DAP 코드(DAP_ExecuteCommand)에 넘기고 답을 돌려보내는 전달 부분. SWD 나 JTAG 를 아는 줄은 없음
/*
 * ARM's firmware expects somebody to bring the packets: on ready-made probes that is USB, here it is LPUART1 (115200 8N1, startup.c).
 *
 *   PC -> G474   'D' 'Q'  n (2 bytes, low first)  n bytes: one CMSIS-DAP command       CRC (2 bytes, low first)
 *                'D' 'W'  1                       which wire the next SWD port uses for SWCLK: 0 S0, 1 S2 (then S0 stays low)  CRC
 *   G474 -> PC   'D' 'R'  n (2 bytes)             4 bytes: clocks of 1/144 us that the command took, then n - 4 bytes: its answer    CRC
 *                'D' 'E'  4                       4 bytes: number of broken frames so far                                            CRC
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
    do { while (get(0) != 'D') { } kind = get(GAP); } while (kind != 'Q' && kind != 'W');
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

int main(void)
{
    DAP_Setup();
    for (;;) {
        uint32_t n = frame(), t;
        if (!n) { send('E', ++broken, 0, 0); continue; }
        if (kind == 'W') { dap_swclk = question[0] ? P_TDI : P_CLK; DAP_Setup(); send('R', 0, question, 1); continue; }
        t = CYCLES;
        n = DAP_ExecuteCommand(question, reply) & 0xFFFFu;
        t = CYCLES - t;
        send('R', t, reply, n);
    }
}
