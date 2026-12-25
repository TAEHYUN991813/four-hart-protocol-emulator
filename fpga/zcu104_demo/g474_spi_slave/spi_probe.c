// NUCLEO-G474RE 의 ADC 로 PA5(SCK, LD2 가 달린 선)와 PA4(CS, 대조)의 전압을 재어 VCP 로 출력하는 진단 펌웨어(24 h SPI MISO 틀림 분석 B1)
//
// Both pins are put in analog mode (high impedance, as the SPI input they are otherwise) and
// read with ADC2: PA5 = ADC2_IN13, PA4 = ADC2_IN17 (RM0440, ADC1/2 channel table); VREFINT
// with ADC1_IN18. Sampling 640.5 ADC clocks per conversion (the lines are held only by the
// FPGA's weak pull-up when the chip releases them), ADC clock HCLK / 4 = 36 MHz, 12 bits.
// On 'A' from the VCP: 64 conversions of each pin, one line
//   "PROBE PA5 avg <raw> min <raw> max <raw> = <mV> mV PA4 ... VREFINT <raw> CAL <raw>\r\n"
// mV assumes VDDA = 3300 mV (NUCLEO regulator); the VREFINT reading and the factory value at
// 0x1FFF75AA (VREFINT_CAL, measured at 3.0 V; address of the STM32G4 data sheet, printed
// raw so that it can be checked) let the line be recalibrated afterwards.
// Clock, VCP and the rest are those of main.c.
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

static void putdec(unsigned v)
{
    char b[10]; int n = 0;
    do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) putc_(b[--n]);
}


#define ADC1 0x50000000u
#define ADC2 0x50000100u
#define ADC12_CCR REG(0x50000308u)
#define ADC_ISR(a)   REG((a) + 0x00)
#define ADC_CR(a)    REG((a) + 0x08)
#define ADC_SMPR1(a) REG((a) + 0x14)
#define ADC_SMPR2(a) REG((a) + 0x18)
#define ADC_SQR1(a)  REG((a) + 0x30)
#define ADC_DR(a)    REG((a) + 0x40)
#define LPU_RDR_    REG(LPUART1 + 0x24)
#define VREFINT_CAL (*(volatile uint16_t *)0x1FFF75AAu)

static void delay(unsigned n) { for (volatile unsigned i = 0; i < n; i++) { } }

static void adc_on(uint32_t a)
{
    ADC_CR(a) &= ~(1u << 29);                            // DEEPPWD off
    ADC_CR(a) |= 1u << 28;                               // ADVREGEN
    delay(10000);                                        // > 20 us regulator start-up
    ADC_CR(a) |= 1u << 31;                               // ADCAL, single ended
    while (ADC_CR(a) & (1u << 31)) { }
    delay(100);
    ADC_ISR(a) = 1u;                                     // clear ADRDY
    ADC_CR(a) |= 1u;                                     // ADEN
    while (!(ADC_ISR(a) & 1u)) { }
    ADC_SMPR1(a) = 0x3FFFFFFFu;                          // 640.5 cycles, channels 0..9
    ADC_SMPR2(a) = 0x07FFFFFFu;                          // 640.5 cycles, channels 10..18
}

static unsigned conv(uint32_t a, unsigned ch)
{
    ADC_SQR1(a) = ch << 6;                               // one conversion, SQ1 = ch
    ADC_ISR(a) = 1u << 2;                                // clear EOC
    ADC_CR(a) |= 1u << 2;                                // ADSTART
    while (!(ADC_ISR(a) & (1u << 2))) { }
    return ADC_DR(a) & 0xFFFu;
}

static void pin(const char *name, unsigned ch)
{
    unsigned sum = 0, lo = 4095, hi = 0;
    for (int i = 0; i < 64; i++) {
        unsigned v = conv(ADC2, ch);
        sum += v; if (v < lo) lo = v; if (v > hi) hi = v;
    }
    unsigned avg = sum / 64;
    puts_(" "); puts_(name); puts_(" avg "); putdec(avg); puts_(" min "); putdec(lo); puts_(" max "); putdec(hi);
    puts_(" = "); putdec(avg * 3300u / 4095u); puts_(" mV");
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u | (1u << 13);                      // GPIOAEN, ADC12EN
    uart_init();
    GPIOA_MODER |= 0xFu << 8;                            // PA4, PA5 analog
    ADC12_CCR = (3u << 16) | (1u << 22);                 // CKMODE HCLK / 4, VREFEN
    adc_on(ADC1);
    adc_on(ADC2);
    puts_("\r\nG474 pin probe ready (PA5 SCK, PA4 CS; 'A' measures)\r\n");
    for (;;) {
        if (!(LPU_ISR & (1u << 5))) continue;
        if ((char)LPU_RDR_ != 'A') continue;
        puts_("PROBE");
        pin("PA5", 13);
        pin("PA4", 17);
        unsigned vr = 0;
        for (int i = 0; i < 16; i++) vr += conv(ADC1, 18);
        puts_(" VREFINT "); putdec(vr / 16); puts_(" CAL "); putdec(VREFINT_CAL);
        puts_("\r\n");
    }
}
