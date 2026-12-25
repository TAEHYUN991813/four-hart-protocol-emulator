// 칩 uart_gen 의 상대로 G474 USART1(SWAP: RX PA9, TX PA10)을 형식마다 설정해 칩이 보낸 문자와 PE/FE/NE/ORE 플래그를 기록하고, 명령에 따라 정해진 문자를 칩에 보내는 펌웨어
//
// Wiring A (WIRING_ORDER_20261124.md): chip P0 TX -> J55-5 -> PA9, chip P1 RX <- J55-7 <- PA10
// (PA8 shares the P1 column and stays analog). Pull-ups 1.5 k on P0 and P1 keep both idle high.
// G474 pins (CubeMX DB GPIO-STM32G47x): PA9 USART1_TX AF7, PA10 USART1_RX AF7; CR2.SWAP = 1
// exchanges them (RM0440 40.8.2), so PA9 receives and PA10 sends. USART1 kernel clock PCLK2
// 144 MHz (CCIPR reset), OVER8 0, FIFO mode on. The formats come from uart_fmt.h
// (gen_fmt.py from uart_cases.json): CR1 M1/M0 (word length includes the parity bit), PCE,
// PS, CR2 STOP, BRR.
// VCP "F<k>": format k, clears the record, prints "UART FMT <k>".
// VCP "T": sends the format's bytes back to back, prints "UART TX <n>" when TC is set.
// Received characters are kept with their flags read from ISR before RDR (bit 0 PE, 1 FE,
// 2 NE, 3 ORE) and printed 20 ms after the last one: "UART RX <n>: xx/f ...", "UART IDLE <n>".
#include <stdint.h>

#define REG(a) (*(volatile uint32_t *)(a))
#define RCC        0x40021000u
#define RCC_CR      REG(RCC + 0x00)
#define RCC_CFGR    REG(RCC + 0x08)
#define RCC_PLLCFGR REG(RCC + 0x0C)
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_AHB2ENR REG(RCC + 0x4C)
#define RCC_APB1ENR2 REG(RCC + 0x5C)
#define RCC_APB2ENR REG(RCC + 0x60)
#define FLASH_ACR   REG(0x40022000u)
#define GPIOA      0x48000000u
#define GPIOA_MODER   REG(GPIOA + 0x00)
#define GPIOA_OSPEEDR REG(GPIOA + 0x08)
#define GPIOA_AFRL    REG(GPIOA + 0x20)
#define SPI1       0x40013000u
#define SPI1_CR1    REG(SPI1 + 0x00)
#define SPI1_CR2    REG(SPI1 + 0x04)
#define SPI1_SR     REG(SPI1 + 0x08)
#define SPI1_DR8    (*(volatile uint8_t *)(SPI1 + 0x0C))
#define LPUART1    0x40008000u
#define LPU_CR1     REG(LPUART1 + 0x00)
#define LPU_BRR     REG(LPUART1 + 0x0C)
#define LPU_ISR     REG(LPUART1 + 0x1C)
#define LPU_TDR     REG(LPUART1 + 0x28)


static void clock_144mhz(void)
{
    FLASH_ACR = (FLASH_ACR & ~0xFu) | 4u | (1u << 8) | (1u << 9) | (1u << 10);  // 4 WS, prefetch, I and D cache
    while ((FLASH_ACR & 0xFu) != 4u) { }
    RCC_CR |= 1u << 8;                                   // HSION
    while (!(RCC_CR & (1u << 10))) { }                   // HSIRDY
    RCC_PLLCFGR = 2u | (3u << 4) | (72u << 8) | (1u << 24);   // HSI16, M = 4, N = 72, R = 2, PLLREN
    RCC_CR |= 1u << 24;                                  // PLLON
    while (!(RCC_CR & (1u << 25))) { }                   // PLLRDY
    RCC_CFGR = (RCC_CFGR & ~0xF3u) | (8u << 4) | 3u;     // AHB / 2 for the switch above 80 MHz, SW = PLL
    while (((RCC_CFGR >> 2) & 3u) != 3u) { }
    for (volatile int i = 0; i < 200; i++) { }           // at least 1 us at AHB / 2
    RCC_CFGR &= ~0xF0u;                                  // AHB / 1: 144 MHz
}

static void uart_init(void)
{
    RCC_APB1ENR2 |= 1u;                                  // LPUART1EN, kernel clock PCLK1 (CCIPR reset value)
    GPIOA_MODER = (GPIOA_MODER & ~(0xFu << 4)) | (0xAu << 4);       // PA2, PA3 alternate
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFu << 8)) | (0xCCu << 8);      // AF12
    LPU_BRR = 320000u;                                   // 256 * 144 MHz / 115200
    LPU_CR1 = (1u << 3) | (1u << 2) | 1u;                // TE, RE, UE
}

static void putc_(char c)
{
    while (!(LPU_ISR & (1u << 7))) { }                   // TXFNF
    LPU_TDR = (uint8_t)c;
}

static void puts_(const char *s) { while (*s) putc_(*s++); }

static void puthex(uint8_t v)
{
    static const char h[] = "0123456789abcdef";
    putc_(h[v >> 4]); putc_(h[v & 15]);
}

static void putdec(unsigned v)
{
    char b[10]; int n = 0;
    do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) putc_(b[--n]);
}



#include "uart_fmt.h"

#define NRX 32
#define LPU_RDR_ REG(LPUART1 + 0x24)
#define GPIOA_AFRH REG(GPIOA + 0x24)
#define USART1     0x40013800u
#define U1_CR1  REG(USART1 + 0x00)
#define U1_CR2  REG(USART1 + 0x04)
#define U1_BRR  REG(USART1 + 0x0C)
#define U1_ISR  REG(USART1 + 0x1C)
#define U1_ICR  REG(USART1 + 0x20)
#define U1_RDR  REG(USART1 + 0x24)
#define U1_TDR  REG(USART1 + 0x28)

static uint8_t rxv[NRX], rxf[NRX];
static unsigned nrx, fmt_k;

static void usart_set(unsigned k)
{
    const struct fmt *f = &fmts[k];
    U1_CR1 = 0;                                          // UE 0: M, PCE, PS, SWAP, STOP writable
    U1_CR2 = f->cr2 | (1u << 15);                        // STOP, SWAP
    U1_BRR = f->brr;
    U1_CR1 = f->cr1 | (1u << 29);                        // M1/M0, PCE, PS, FIFOEN
    U1_CR1 |= (1u << 3) | (1u << 2) | 1u;                // TE, RE, UE
    U1_ICR = 0xFu;                                       // clear PE, FE, NE, ORE
    while (U1_ISR & (1u << 5)) (void)U1_RDR;             // drop what came before
    fmt_k = k; nrx = 0;
}

static void print_rx(void)
{
    puts_("UART RX "); putdec(nrx); putc_(':');
    for (unsigned i = 0; i < nrx && i < NRX; i++) { putc_(' '); puthex(rxv[i]); putc_('/'); putdec(rxf[i]); }
    puts_("\r\nUART IDLE "); putdec(nrx); puts_("\r\n");
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    RCC_APB2ENR |= 1u << 14;                             // USART1EN
    uart_init();
    GPIOA_AFRH = (GPIOA_AFRH & ~(0xFFu << 4)) | (0x77u << 4);       // PA9, PA10 AF7
    GPIOA_MODER = (GPIOA_MODER & ~(0xFu << 18)) | (0xAu << 18);     // PA9, PA10 alternate
    usart_set(0);
    puts_("\r\nG474 USART1 (SWAP: RX PA9, TX PA10) for uart_gen; 'F<k>' format, 'T' send\r\n");
    unsigned idle = 0, want_k = 0, ntx = 0, sending = 0;
    for (;;) {
        if (LPU_ISR & (1u << 5)) {
            char c = (char)LPU_RDR_;
            if (want_k && c >= '0' && c < (char)('0' + NFMT)) {
                usart_set((unsigned)(c - '0'));
                puts_("UART FMT "); putdec(fmt_k); puts_("\r\n");
            }
            want_k = (c == 'F');
            if (c == 'T') { sending = 1; ntx = 0; }
        }
        if (sending) {
            if (ntx < fmts[fmt_k].ntx) {
                if (U1_ISR & (1u << 7)) U1_TDR = fmts[fmt_k].tx[ntx++];     // TXFNF
            } else if (U1_ISR & (1u << 6)) {                                 // TC
                sending = 0;
                puts_("UART TX "); putdec(ntx); puts_("\r\n");
            }
        }
        uint32_t isr = U1_ISR;
        if (isr & (1u << 5)) {                           // RXFNE
            uint8_t fl = (uint8_t)(isr & 0xFu);
            uint8_t v = (uint8_t)(U1_RDR & fmts[fmt_k].mask);
            if (fl) U1_ICR = fl;
            if (nrx < NRX) { rxv[nrx] = v; rxf[nrx] = fl; }
            nrx++; idle = 0;
            continue;
        }
        if (nrx && ++idle == 2000000u) print_rx();       // about 20 ms after the last character
    }
}
