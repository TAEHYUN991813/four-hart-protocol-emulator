// G474(NUCLEO-G474RE) RAM 실행 펌웨어 둘(g474_can_flood, g474_i2c_host)이 함께 쓰는 레지스터 정의, 144 MHz 클럭(HSE 24 MHz), VCP(LPUART1 115200), 줄 입력, 시간 함수
#ifndef G474_COMMON_H
#define G474_COMMON_H
#include <stdint.h>

#define REG(a) (*(volatile uint32_t *)(a))
/* RCC (RM0440 7.4) */
#define RCC           0x40021000u
#define RCC_CR        REG(RCC + 0x00)
#define RCC_CFGR      REG(RCC + 0x08)
#define RCC_PLLCFGR   REG(RCC + 0x0C)
#define RCC_AHB2ENR   REG(RCC + 0x4C)
#define RCC_APB1ENR1  REG(RCC + 0x58)
#define RCC_APB1ENR2  REG(RCC + 0x5C)
#define RCC_APB1RSTR1 REG(RCC + 0x38)
#define RCC_CCIPR     REG(RCC + 0x88)
#define FLASH_ACR     REG(0x40022000u)
#define PWR_CR3       REG(0x40007008u)
/* GPIO */
#define GPIOA 0x48000000u
#define GPIOB 0x48000400u
#define G_MODER(p)   REG((p) + 0x00)
#define G_OTYPER(p)  REG((p) + 0x04)
#define G_OSPEEDR(p) REG((p) + 0x08)
#define G_PUPDR(p)   REG((p) + 0x0C)
#define G_IDR(p)     REG((p) + 0x10)
#define G_AFRL(p)    REG((p) + 0x20)
#define G_AFRH(p)    REG((p) + 0x24)
/* LPUART1 = ST-LINK VCP on PA2 (TX) / PA3 (RX), AF12 (UM2505: SB17/SB18 default ON) */
#define LPUART1  0x40008000u
#define LPU_CR1  REG(LPUART1 + 0x00)
#define LPU_BRR  REG(LPUART1 + 0x0C)
#define LPU_ISR  REG(LPUART1 + 0x1C)
#define LPU_ICR  REG(LPUART1 + 0x20)
#define LPU_RDR  REG(LPUART1 + 0x24)
#define LPU_TDR  REG(LPUART1 + 0x28)
/* DWT cycle counter for time */
#define DEMCR     REG(0xE000EDFCu)
#define DWT_CTRL  REG(0xE0001000u)
#define DWT_CYC   REG(0xE0001004u)
#define SCB_VTOR  REG(0xE000ED08u)

#define SYSCLK_HZ 144000000u
#define HSE_HZ    24000000u

/* GPIO helpers: mode 0 input, 1 output, 2 alternate, 3 analog */
static inline void pin_mode(uint32_t port, int pin, uint32_t mode)
{
    G_MODER(port) = (G_MODER(port) & ~(3u << (2 * pin))) | (mode << (2 * pin));
}
static inline void pin_af(uint32_t port, int pin, uint32_t af)
{
    if (pin < 8) G_AFRL(port) = (G_AFRL(port) & ~(15u << (4 * pin))) | (af << (4 * pin));
    else G_AFRH(port) = (G_AFRH(port) & ~(15u << (4 * (pin - 8)))) | (af << (4 * (pin - 8)));
}
static inline void pin_od(uint32_t port, int pin, int od) { G_OTYPER(port) = (G_OTYPER(port) & ~(1u << pin)) | ((uint32_t)!!od << pin); }
static inline void pin_pull(uint32_t port, int pin, uint32_t pupd) { G_PUPDR(port) = (G_PUPDR(port) & ~(3u << (2 * pin))) | (pupd << (2 * pin)); }

/* the pins of the shared lines (CHECK_g474_pins.md, version 3, BENCH_FIXED_WIRING 10-2): every one analog (detached) until a
   program takes its own. S0 (J87-2): PA7, PA9 = I2C2_SCL (AF4). S1 (J87-8): PA6, PA10, PA8 = I2C2_SDA (AF4) or FDCAN3_RX (AF11).
   S2 (J55-8): PA5 (LD2 transistor), PA15 = FDCAN3_TX (AF11; JTDI with a pull-up after reset). S3 (J87-4): PA4, PB3 (SWO after reset).
   PB5 (F446 nTRST, held low by R32 when PB5 lets go) and PB13 (not wired) too. PA13/PA14 (SWD) are never touched. */
static inline void bus_pins_detach(void)
{
    static const uint8_t pa[] = {4, 5, 6, 7, 8, 9, 10, 15}, pb[] = {3, 5, 13};
    for (unsigned i = 0; i < sizeof pa; i++) { pin_pull(GPIOA, pa[i], 0); pin_mode(GPIOA, pa[i], 3); }
    for (unsigned i = 0; i < sizeof pb; i++) { pin_pull(GPIOB, pb[i], 0); pin_mode(GPIOB, pb[i], 3); }
}

static inline uint32_t now_us(void) { return DWT_CYC / (SYSCLK_HZ / 1000000u); }   /* wraps every 29.8 s: use differences only */
static inline uint32_t cyc(void) { return DWT_CYC; }
#define US_CYC(us) ((uint32_t)(us) * (SYSCLK_HZ / 1000000u))

extern const void *const vectors[16];                    /* startup_ram.c or startup_flash.c */
static inline void sys_init(void)
{
    SCB_VTOR = (uint32_t)vectors;                        /* the vector table of this image: 0x20000000 (SRAM image) or 0x08000000 (flash image) */
    RCC_APB1ENR1 |= 1u << 28;                            /* PWREN */
    PWR_CR3 |= 1u << 14;                                 /* UCPD1_DBDIS: no 5.1 kOhm pull-down on PB4/PB6 (not bus pins in version 2; kept off anyway) */
    FLASH_ACR = (FLASH_ACR & ~0xFu) | 4u | (1u << 8) | (1u << 9) | (1u << 10);  /* 4 wait states, prefetch, caches */
    while ((FLASH_ACR & 0xFu) != 4u) { }
    RCC_CR |= 1u << 16;                                  /* HSEON: X3, 24 MHz, 20 ppm (UM2505) */
    while (!(RCC_CR & (1u << 17))) { }
    RCC_CR &= ~(1u << 24);                               /* PLL off before it is changed */
    while (RCC_CR & (1u << 25)) { }
    RCC_PLLCFGR = 3u | (5u << 4) | (72u << 8) | (1u << 24);   /* HSE, M = 6, N = 72: VCO 288 MHz, R = 2: 144 MHz, PLLREN */
    RCC_CR |= 1u << 24;
    while (!(RCC_CR & (1u << 25))) { }
    RCC_CFGR = (RCC_CFGR & ~0xF3u) | (8u << 4) | 3u;     /* AHB / 2 for the switch above 80 MHz, SW = PLL */
    while (((RCC_CFGR >> 2) & 3u) != 3u) { }
    DEMCR |= 1u << 24; DWT_CYC = 0; DWT_CTRL |= 1u;
    while (DWT_CYC < 300u) { }                           /* at least 1 us at AHB / 2 */
    RCC_CFGR &= ~0xF0u;                                  /* AHB / 1: 144 MHz, APB1 = APB2 = 144 MHz */
    RCC_AHB2ENR |= 3u;                                   /* GPIOA, GPIOB */
    (void)RCC_AHB2ENR;
    bus_pins_detach();
    RCC_APB1ENR2 |= 1u;                                  /* LPUART1, kernel clock PCLK1 (CCIPR reset value) */
    pin_mode(GPIOA, 2, 2); pin_mode(GPIOA, 3, 2); pin_af(GPIOA, 2, 12); pin_af(GPIOA, 3, 12);
    LPU_BRR = 320000u;                                   /* 256 * 144 MHz / 115200 */
    LPU_CR1 = (1u << 3) | (1u << 2) | 1u;                /* TE, RE, UE */
}

static inline void putc_(char c) { while (!(LPU_ISR & (1u << 7))) { } LPU_TDR = (uint8_t)c; }
static inline void puts_(const char *s) { while (*s) putc_(*s++); }
static inline void putu(uint32_t v) { char b[11]; int n = 0; do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v); while (n) putc_(b[--n]); }
static inline void puthex(uint32_t v, int digits) { static const char h[] = "0123456789ABCDEF"; for (int k = digits - 1; k >= 0; k--) putc_(h[(v >> (4 * k)) & 15]); }
static inline void puthex8(uint8_t v) { static const char h[] = "0123456789abcdef"; putc_(h[v >> 4]); putc_(h[v & 15]); }
static inline void endl(void) { putc_('\r'); putc_('\n'); }      /* one answer line, written out at once (no buffer) */

/* line input from the VCP, without blocking: line_poll() returns 1 when a whole line is in buf */
static char lbuf[96];
static int llen;
static int line_ready_flag;
static inline int line_poll(void)
{
    if (LPU_ISR & (1u << 3)) LPU_ICR = 1u << 3;          /* ORE: an overrun loses characters, not the program */
    while (!line_ready_flag && (LPU_ISR & (1u << 5))) {  /* RXFNE */
        char c = (char)LPU_RDR;
        if (c == '\r' || c == '\n') { if (llen) { lbuf[llen] = 0; line_ready_flag = 1; } }
        else if (llen < (int)sizeof lbuf - 1) lbuf[llen++] = c;
    }
    return line_ready_flag;
}
static inline const char *line_take(void) { line_ready_flag = 0; llen = 0; return lbuf; }
static inline void line_wait(void) { while (!line_poll()) { } }

/* small parsers (no libc) */
static inline const char *skip_sp(const char *s) { while (*s == ' ' || *s == '\t') s++; return s; }
static inline int word_is(const char *s, const char *w) { while (*w) if (*s++ != *w++) return 0; return *s == 0 || *s == ' ' || *s == '\t'; }
static inline const char *next_word(const char *s) { while (*s && *s != ' ' && *s != '\t') s++; return skip_sp(s); }
static inline int parse_u(const char **ps, uint32_t *v, int base)
{
    const char *s = skip_sp(*ps); uint32_t x = 0; int n = 0;
    for (;; s++, n++) {
        int d = (*s >= '0' && *s <= '9') ? *s - '0' : (base == 16 && *s >= 'a' && *s <= 'f') ? *s - 'a' + 10 : (base == 16 && *s >= 'A' && *s <= 'F') ? *s - 'A' + 10 : -1;
        if (d < 0) break;
        x = x * (uint32_t)base + (uint32_t)d;
    }
    *ps = s; *v = x; return n > 0;
}
#endif
