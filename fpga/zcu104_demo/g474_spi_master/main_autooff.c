// main_sweep.c 를 칩이 발사 offset 을 스스로 고르는 측정용으로 바꾼 SPI1 master 펌웨어: VCP 명령마다 잠금 read, read 와 write-back 32 회, 결과 read 를 하고 받은 바이트를 출력
//
// The clock, VCP, SPI1 set-up, mode 0, PA4 GPIO CS and SPE handling are those of main_sweep.c
// (which stays as the G6 evidence); only the transfers differ. K3 plan:
// K3_SELF_OFFSET_PLAN_20261123.md; the byte format is that of spi_device_pel_auto.pe,
// confirmed by its author in simulation on 2026-11-23.
// VCP command '6': SCK fPCLK / 128 = 1.125 MHz (BR 6); '7': fPCLK / 256 = 562.5 kHz (BR 7).
// Each command: SPI1 on (one SCK fall), the 5-byte lock read 0x80 00 00 00 00, about 2 ms;
// then 32 rounds k = 0..31 of a 5-byte read 0x80 00 00 00 00 and a 5-byte write 0x00 with
// the four bytes just received, in the order received; then the result read 0x80 and
// RES_N bytes. Lines:
//   "AUTO BR<b> k=<kk> R: xx xx xx xx xx W: 00 xx xx xx xx\r\n"   per round
//   "AUTO BR<b> RESULT: xx xx xx xx xx xx\r\n"   the result read, raw: command-byte answer,
//   bitmap (bit k of the little-endian 32-bit word is 1 when round k passed), chosen N
// The rounds are counted k = 0..31; the chip launches round k at offset (k - 16) * 4 clocks
// and moves to the next round only when a write arrives, so the lock read and the read of
// round 0 use the same offset (spi_device_pel_auto.pe). 'F' and a round number of two
// digits, 00..31, flip bit 0 of the first written byte in that round of the next '6' or '7'
// only (the control).
// 'R' arms the repeat for the next '6' or '7' only: right after the result read, REPEAT_N
// more 6-byte result reads, GAP_CYCLES apart, compared with the first result; then
//   "AUTO BR<b> REPEAT n=1000 diff=<d> first: xx xx xx xx xx xx\r\n"
// and, if d > 0, "AUTO BR<b> REPEAT first diff at <i>: xx ...\r\n". The reads follow inside
// the same run because the chip clears its state after CS has been high for 491 us or more,
// which the UART output between commands always exceeds; GAP_CYCLES must stay below that.
// The G474 judges nothing: the chip compares what comes back; the bytes are printed for
// reference, and the repeat count is a plain comparison with the first result.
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
#define GPIOA_BSRR    REG(GPIOA + 0x18)
#define SPI1       0x40013000u
#define SPI1_CR1    REG(SPI1 + 0x00)
#define SPI1_CR2    REG(SPI1 + 0x04)
#define SPI1_SR     REG(SPI1 + 0x08)
#define SPI1_DR8    (*(volatile uint8_t *)(SPI1 + 0x0C))
#define LPUART1    0x40008000u
#define LPU_CR1     REG(LPUART1 + 0x00)
#define LPU_BRR     REG(LPUART1 + 0x0C)
#define LPU_ISR     REG(LPUART1 + 0x1C)
#define LPU_RDR     REG(LPUART1 + 0x24)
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

#define ROUNDS 32
#define RES_N 5                                          // result bytes after the command byte
#ifndef GAP_CYCLES
#define GAP_CYCLES 3000                                  // CS high between transfers, about 100 us (under 491 us)
#endif

static uint8_t tx[1 + RES_N];
static uint8_t rx[1 + RES_N];
static uint8_t rd[ROUNDS][5], wr[ROUNDS][5];
static int flip_round = -1;
#define REPEAT_N 1000
static int repeat_armed;
static uint8_t res0[1 + RES_N], diff0[1 + RES_N];
static unsigned rep_diff, rep_first_at;

static void delay_cycles(unsigned n) { for (volatile unsigned i = 0; i < n; i++) { } }
static void spi_master_init(void)
{
    RCC_APB2ENR |= 1u << 12;                             // SPI1EN
    GPIOA_BSRR = 1u << 4;                                // PA4 high (CS idle) before it is an output
    GPIOA_MODER = (GPIOA_MODER & ~(0xFFu << 8)) | (0xA9u << 8);     // PA4 output, PA5, PA6, PA7 alternate
    GPIOA_OSPEEDR |= 0xFFu << 8;                         // very high speed
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFFu << 20)) | (0x555u << 20);  // AF5 on PA5..PA7
}

// SPI1 on at fPCLK / 2^(br + 1). SCK is driven (idle low) only while SPE is set; with SPE
// off the pin floats and the FPGA pad's pull-up takes it high, so switching SPE on gives an
// SCK fall the chip's launcher counts as a reference edge (G6 run of 2026-11-23).
static void spi_on(unsigned br)
{
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);  // reset SPI1: empty FIFOs
    SPI1_CR2 = (7u << 8) | (1u << 12);                   // 8-bit data, RXNE at 8 bits (FRXTH)
    SPI1_CR1 = (1u << 9) | (1u << 8) | (br << 3) | (1u << 2);  // SSM, SSI, BR, MSTR; mode 0 (CPOL 0, CPHA 0)
    SPI1_CR1 |= 1u << 6;                                 // SPE while CS is high: SCK settles at its idle low
    delay_cycles(150);
}

static void spi_off(void) { SPI1_CR1 &= ~(1u << 6); }   // SPE off: SCK released

// one transfer of n bytes of tx with SPI1 on; SCK stays driven low afterwards
static void transfer(unsigned n)
{
    GPIOA_BSRR = 1u << 20;                               // CS low
    delay_cycles(150);                                   // 1 us or more before the first SCK edge
    unsigned t = 0, r = 0;
    while (r < n) {
        uint32_t sr = SPI1_SR;
        if (t < n && (sr & 2u) && t - r < 3) SPI1_DR8 = tx[t++];    // TXE, at most 3 ahead
        if (sr & 1u) rx[r++] = SPI1_DR8;                 // RXNE
    }
    while (SPI1_SR & (1u << 7)) { }                      // BSY
    GPIOA_BSRR = 1u << 4;                                // CS high
}

static void read_cmd(unsigned n)
{
    tx[0] = 0x80;
    for (unsigned i = 1; i < n; i++) tx[i] = 0;
    transfer(n);
}

static void putdec(unsigned v)
{
    char b[10]; unsigned n = 0;
    do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) putc_(b[--n]);
}

static void putdec2(unsigned v) { putc_((char)('0' + v / 10)); putc_((char)('0' + v % 10)); }

static char getc_(void)
{
    while (!(LPU_ISR & (1u << 5))) { }                   // RXNE
    return (char)LPU_RDR;
}

static void run(char c)
{
    unsigned br = (unsigned)(c - '0');
    const char *tag = c == '6' ? "AUTO BR6 " : "AUTO BR7 ";
    spi_on(br);                                          // one SCK fall here, before the lock read
    read_cmd(5);                                         // lock the launcher
    delay_cycles(60000);                                 // about 2 ms, SCK held low
    for (unsigned k = 0; k < ROUNDS; k++) {              // no UART output inside: SPI timing only
        read_cmd(5);
        for (unsigned i = 0; i < 5; i++) rd[k][i] = rx[i];
        delay_cycles(GAP_CYCLES);
        tx[0] = 0x00;                                    // write: the four bytes as received
        for (unsigned i = 1; i < 5; i++) tx[i] = rd[k][i];
        if ((int)k == flip_round) tx[1] ^= 1u;           // control: one bit changed
        for (unsigned i = 0; i < 5; i++) wr[k][i] = tx[i];
        transfer(5);
        delay_cycles(GAP_CYCLES);
    }
    read_cmd(1 + RES_N);
    if (repeat_armed) {                                  // same chip state: CS high under 491 us
        for (unsigned i = 0; i < 1 + RES_N; i++) res0[i] = rx[i];
        rep_diff = 0;
        for (unsigned n = 0; n < REPEAT_N; n++) {
            delay_cycles(GAP_CYCLES);
            read_cmd(1 + RES_N);
            unsigned d = 0;
            for (unsigned i = 0; i < 1 + RES_N; i++) d |= rx[i] ^ res0[i];
            if (d) {
                if (rep_diff == 0) {
                    rep_first_at = n;
                    for (unsigned i = 0; i < 1 + RES_N; i++) diff0[i] = rx[i];
                }
                rep_diff++;
            }
        }
        for (unsigned i = 0; i < 1 + RES_N; i++) rx[i] = res0[i];   // the RESULT line shows the first
    }
    spi_off();
    for (unsigned k = 0; k < ROUNDS; k++) {
        puts_(tag); puts_("k="); putdec2(k); puts_(" R:");
        for (unsigned i = 0; i < 5; i++) { putc_(' '); puthex(rd[k][i]); }
        puts_(" W:");
        for (unsigned i = 0; i < 5; i++) { putc_(' '); puthex(wr[k][i]); }
        puts_("\r\n");
    }
    puts_(tag); puts_("RESULT:");
    for (unsigned i = 0; i < 1 + RES_N; i++) { putc_(' '); puthex(rx[i]); }
    puts_("\r\n");
    if (repeat_armed) {
        puts_(tag); puts_("REPEAT n="); putdec(REPEAT_N); puts_(" diff="); putdec(rep_diff);
        puts_(" first:");
        for (unsigned i = 0; i < 1 + RES_N; i++) { putc_(' '); puthex(res0[i]); }
        puts_("\r\n");
        if (rep_diff) {
            puts_(tag); puts_("REPEAT first diff at "); putdec(rep_first_at); puts_(":");
            for (unsigned i = 0; i < 1 + RES_N; i++) { putc_(' '); puthex(diff0[i]); }
            puts_("\r\n");
        }
    }
    flip_round = -1;
    repeat_armed = 0;
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    uart_init();
    spi_master_init();
    puts_("\r\nG474 SPI1 master for the chip's own offset search (mode 0, PA4 CS; '6' 1.125 MHz, '7' 562.5 kHz, 'F'kk flips round kk, 'R' repeats the result read)\r\n");
    for (;;) {
        char c = getc_();
        if (c == 'F') {
            char a = getc_(), b = getc_();
            unsigned k = (unsigned)(a - '0') * 10u + (unsigned)(b - '0');
            if (a >= '0' && a <= '9' && b >= '0' && b <= '9' && k < ROUNDS) {
                flip_round = (int)k;
                puts_("FLIP round "); putdec2(k); puts_(" armed\r\n");
            }
            continue;
        }
        if (c == 'R') {
            repeat_armed = 1;
            puts_("REPEAT armed\r\n");
            continue;
        }
        if (c == '6' || c == '7') run(c);
    }
}
