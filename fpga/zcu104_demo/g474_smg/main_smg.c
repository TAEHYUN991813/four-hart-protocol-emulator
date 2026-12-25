// 칩 spi_master_gen 의 SPI 모드 0~3(와 LSB first)를 G474 SPI1 slave(하드웨어 NSS)가 같은 모드로 받아 MOSI 바이트, SCK idle 수준, edge 수를 기록하고 정해진 MISO 바이트를 돌려주는 펌웨어
//
// Wiring of K3 (no change), chip as SPI master with PADS bit 17: chip P2 SCK -> J55-8 -> PA5,
// P3 CS -> J55-2 -> PA4, P0 MOSI -> J55-5 -> PA7, P1 MISO <- J55-7 <- PA6.
// G474: PA4 SPI1_NSS, PA5 SCK, PA6 MISO, PA7 MOSI, all AF5. SPI1 slave, SSM = 0 (NSS pin),
// 8 bits, RXNE at 8 bits. VCP "M<d>" (d = 0..4) sets the mode: bit 0 CPHA, bit 1 CPOL,
// bit 2 LSB first (as the chip's MODE byte), clears the record and prints "SMG MODE <d>".
// MISO byte i of a frame is (3Ch + 40h * d + 11h * i) & FFh; the TX FIFO is refilled while
// it is not full. Per frame (CS low) the firmware keeps: the SCK level (IDR bit 5) when it
// saw CS fall and when it saw CS rise, the number of SCK edges (EXTI line 5, rising and
// falling, pending bit polled) and the MOSI bytes. 20 ms after the last CS rise it prints
// "SMG FRAME <k> mode <d> idle_fall <l> idle_rise <l> edges <n> rx: xx ...", then
// "SMG IDLE <frames>". The G474 judges nothing; judge_smg.py compares with the prediction.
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



#define NFR 8
#define RCC_AHB1ENR REG(RCC + 0x48)
#define GPIOA_IDR   REG(GPIOA + 0x10)
#define EXTI_IMR1  REG(0x40010400u)
#define EXTI_RTSR1 REG(0x40010408u)
#define EXTI_FTSR1 REG(0x4001040Cu)
#define EXTI_PR1   REG(0x40010414u)
#define LPU_RDR_ REG(LPUART1 + 0x24)

struct frame { uint8_t lf, lr, n; uint16_t edges; uint8_t b[16]; };
static struct frame fr[NFR];
static unsigned nfr, mode, txi;

static uint8_t tx_byte(unsigned i) { return (uint8_t)(0x3Cu + 0x40u * mode + 0x11u * i); }

static void refill(void)
{
    while (((SPI1_SR >> 11) & 3u) != 3u) SPI1_DR8 = tx_byte(txi++);    // FTLVL not full
}

static void spi_slave_init(void)
{
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);     // reset SPI1: FIFOs and bit counter
    SPI1_CR2 = (7u << 8) | (1u << 12);                   // 8-bit data, RXNE at 8 bits
    SPI1_CR1 = (mode & 1u) | (((mode >> 1) & 1u) << 1) | (((mode >> 2) & 1u) << 7);   // slave, SSM 0, CPHA, CPOL, LSBFIRST
    txi = 0;
    refill();                                            // MISO bytes 0..3 before SPE
    SPI1_CR1 |= 1u << 6;                                 // SPE
}

static void print_all(void)
{
    for (unsigned k = 0; k < nfr; k++) {
        puts_("SMG FRAME "); putdec(k); puts_(" mode "); putdec(mode);
        puts_(" idle_fall "); putdec(fr[k].lf); puts_(" idle_rise "); putdec(fr[k].lr);
        puts_(" edges "); putdec(fr[k].edges); puts_(" rx:");
        for (unsigned i = 0; i < fr[k].n && i < 16; i++) { putc_(' '); puthex(fr[k].b[i]); }
        puts_("\r\n");
    }
    puts_("SMG IDLE "); putdec(nfr); puts_("\r\n");
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    RCC_APB2ENR |= 1u << 12;                             // SPI1EN
    uart_init();
    GPIOA_MODER = (GPIOA_MODER & ~(0xFFu << 8)) | (0xAAu << 8);     // PA4..PA7 alternate
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFFFu << 16)) | (0x5555u << 16); // AF5: SPI1 NSS, SCK, MISO, MOSI
    EXTI_RTSR1 |= 1u << 5;                               // PA5 both edges (EXTICR reset value: port A)
    EXTI_FTSR1 |= 1u << 5;
    EXTI_IMR1 |= 1u << 5;                                // pending bit only, no NVIC
    mode = 0;
    spi_slave_init();
    puts_("\r\nG474 SPI1 slave for spi_master_gen (hardware NSS PA4; 'M<d>' sets the mode)\r\n");
    unsigned idle = 0, wantdigit = 0;
    for (;;) {
        if (LPU_ISR & (1u << 5)) {
            char c = (char)LPU_RDR_;
            if (wantdigit && c >= '0' && c <= '4') {
                mode = (unsigned)(c - '0'); nfr = 0; spi_slave_init();
                puts_("SMG MODE "); putdec(mode); puts_("\r\n");
            }
            wantdigit = (c == 'M');
        }
        if (GPIOA_IDR & (1u << 4)) {                     // CS high
            if (nfr && ++idle == 2000000u) print_all();  // about 20 ms
            continue;
        }
        idle = 0;
        struct frame f = {0, 0, 0, 0, {0}};
        f.lf = (uint8_t)((GPIOA_IDR >> 5) & 1u);
        EXTI_PR1 = 1u << 5;
        while (!(GPIOA_IDR & (1u << 4))) {               // CS low
            if (EXTI_PR1 & (1u << 5)) { EXTI_PR1 = 1u << 5; f.edges++; }
            if (SPI1_SR & 1u) { uint8_t v = SPI1_DR8; if (f.n < 16) f.b[f.n] = v; f.n++; }
            refill();
        }
        f.lr = (uint8_t)((GPIOA_IDR >> 5) & 1u);
        if (EXTI_PR1 & (1u << 5)) { EXTI_PR1 = 1u << 5; f.edges++; }
        while (SPI1_SR & 1u) { uint8_t v = SPI1_DR8; if (f.n < 16) f.b[f.n] = v; f.n++; }
        spi_slave_init();
        if (nfr < NFR) fr[nfr++] = f;
    }
}
