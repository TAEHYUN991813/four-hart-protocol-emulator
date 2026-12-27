// ARM CMSIS-DAP 펌웨어가 보드마다 하나씩 요구하는 설정 파일: NUCLEO-G474RE 의 핀(PA7, PA6, PA5, PA4)과 클럭을 적음. 프로토콜 코드는 없음
/*
 * CMSIS-DAP (ARM, Apache-2.0) leaves this one file to the maker of a debug unit: which pins, which clock. Everything about SWD and
 * JTAG is in ARM's own files (g474/arm/, unchanged).
 *
 *   wire   pin                 SWD             JTAG       chip
 *   S0     PA7 (and PA9)       SWCLK (or low)  TCK        P0
 *   S1     PA6 (and PA8, 10)   SWDIO           TDO        P1
 *   S2     PA5                 low (or SWCLK)  TDI        P2 (input only)
 *   S3     PA4                 low             TMS        P3 (input only)
 *
 * S0 and S1 have a resistor of 1.5 kOhm to 3.3 V. S2 and S3 have none, so PA5 and PA4 are always driven. SWDIO and TMS share a pin in
 * ARM's file; here they are two pins, and the port that is set up last says which one the "SWDIO_TMS" functions move (dap_tms). SWCLK is on
 * S0, or on S2 with S0 held low: a parameter of the test row that comes over the serial line (dap_swclk, dap_main.c); TCK is always on S0.
 * RM0440: MODER 9.4.1, OTYPER 9.4.2, OSPEEDR 9.4.3, PUPDR 9.4.4, IDR 9.4.5, BSRR 9.4.7.
 */
#ifndef __DAP_CONFIG_H__
#define __DAP_CONFIG_H__
#include <stdint.h>
#include "cmsis_compiler.h"

#define CPU_CLOCK               144000000U
#define IO_PORT_WRITE_CYCLES    2U              // ARM's default for a Cortex-M4
#define DAP_SWD                 1
#define DAP_JTAG                1
#define DAP_JTAG_DEV_CNT        8U              // ARM's default
#define DAP_DEFAULT_PORT        1U
#define DAP_DEFAULT_SWJ_CLOCK   200000U
#define DAP_PACKET_SIZE         512U
#define DAP_PACKET_COUNT        1U              // one command at a time over the serial line
#define SWO_UART                0
#define SWO_UART_DRIVER         0
#define SWO_UART_MAX_BAUDRATE   0U
#define SWO_MANCHESTER          0
#define SWO_BUFFER_SIZE         4096U
#define SWO_STREAM              0
#define TIMESTAMP_CLOCK         144000000U      // DWT_CYCCNT: a transfer can be asked for its time
#define DAP_UART                0
#define DAP_UART_DRIVER         0
#define DAP_UART_RX_BUFFER_SIZE 1024U
#define DAP_UART_TX_BUFFER_SIZE 1024U
#define DAP_UART_USB_COM_PORT   0
#define TARGET_FIXED            0

#define PA_REG(a) (*(volatile uint32_t *)(0x48000000u + (a)))
#define PA_MODER   PA_REG(0x00)
#define PA_OTYPER  PA_REG(0x04)
#define PA_OSPEEDR PA_REG(0x08)
#define PA_PUPDR   PA_REG(0x0C)
#define PA_IDR     PA_REG(0x10)
#define PA_BSRR    PA_REG(0x18)
#define P_CLK 7U                                // SWCLK, TCK
#define P_DIO 6U                                // SWDIO, TDO
#define P_TDI 5U
#define P_TMS 4U
#define HIGH(p) (1u << (p))
#define LOW(p)  (1u << ((p) + 16U))

extern uint32_t dap_tms;                        // port bit that the SWDIO_TMS functions move: PA6 in SWD mode, PA4 in JTAG mode
extern uint32_t dap_tck;                        // port bit that the SWCLK_TCK functions move: PA7, or PA5 for SWCLK on S2
extern uint32_t dap_swclk;                      // which of the two the next SWD port takes

__STATIC_INLINE uint8_t DAP_GetVendorString (char *str) { (void)str; return 0U; }
__STATIC_INLINE uint8_t DAP_GetProductString (char *str)
{
    static const char name[] = "CMSIS-DAP on NUCLEO-G474RE, serial line";
    for (uint32_t i = 0; i < sizeof name; i++) str[i] = name[i];
    return (uint8_t)sizeof name;
}
__STATIC_INLINE uint8_t DAP_GetSerNumString (char *str) { (void)str; return 0U; }
__STATIC_INLINE uint8_t DAP_GetTargetDeviceVendorString (char *str) { (void)str; return 0U; }
__STATIC_INLINE uint8_t DAP_GetTargetDeviceNameString (char *str) { (void)str; return 0U; }
__STATIC_INLINE uint8_t DAP_GetTargetBoardVendorString (char *str) { (void)str; return 0U; }
__STATIC_INLINE uint8_t DAP_GetTargetBoardNameString (char *str) { (void)str; return 0U; }
__STATIC_INLINE uint8_t DAP_GetProductFirmwareVersionString (char *str) { (void)str; return 0U; }

/* the two mode bits of a pin: 0 input, 1 output */
__STATIC_FORCEINLINE void pin_is (uint32_t p, uint32_t mode) { PA_MODER = (PA_MODER & ~(3u << (2U * p))) | mode << (2U * p); }

__STATIC_INLINE void PORT_OFF (void)            // let go: S0 and S1 stay high through their resistors; S2 and S3 low
{
    PA_BSRR = LOW(P_TDI) | LOW(P_TMS);
    pin_is(P_CLK, 0U); pin_is(P_DIO, 0U); pin_is(P_TDI, 1U); pin_is(P_TMS, 1U);
}
__STATIC_INLINE void PORT_SWD_SETUP (void)
{
    dap_tms = P_DIO; dap_tck = dap_swclk;
    PA_BSRR = HIGH(dap_tck) | HIGH(P_DIO) | LOW(P_CLK + P_TDI - dap_tck) | LOW(P_TMS);
    pin_is(P_TDI, 1U); pin_is(P_TMS, 1U); pin_is(P_DIO, 1U); pin_is(P_CLK, 1U);
}
__STATIC_INLINE void PORT_JTAG_SETUP (void)
{
    dap_tms = P_TMS; dap_tck = P_CLK;
    PA_BSRR = HIGH(P_CLK) | HIGH(P_TDI) | HIGH(P_TMS);
    pin_is(P_DIO, 0U); pin_is(P_TDI, 1U); pin_is(P_TMS, 1U); pin_is(P_CLK, 1U);
}

__STATIC_FORCEINLINE uint32_t PIN_SWCLK_TCK_IN (void) { return PA_IDR >> dap_tck & 1u; }
__STATIC_FORCEINLINE void PIN_SWCLK_TCK_SET (void) { PA_BSRR = HIGH(dap_tck); }
__STATIC_FORCEINLINE void PIN_SWCLK_TCK_CLR (void) { PA_BSRR = LOW(dap_tck); }
__STATIC_FORCEINLINE uint32_t PIN_SWDIO_TMS_IN (void) { return PA_IDR >> dap_tms & 1u; }
__STATIC_FORCEINLINE void PIN_SWDIO_TMS_SET (void) { PA_BSRR = HIGH(dap_tms); }
__STATIC_FORCEINLINE void PIN_SWDIO_TMS_CLR (void) { PA_BSRR = LOW(dap_tms); }
__STATIC_FORCEINLINE uint32_t PIN_SWDIO_IN (void) { return PA_IDR >> P_DIO & 1u; }
__STATIC_FORCEINLINE void PIN_SWDIO_OUT (uint32_t bit) { PA_BSRR = bit & 1u ? HIGH(P_DIO) : LOW(P_DIO); }
__STATIC_FORCEINLINE void PIN_SWDIO_OUT_ENABLE (void) { pin_is(P_DIO, 1U); }
__STATIC_FORCEINLINE void PIN_SWDIO_OUT_DISABLE (void) { pin_is(P_DIO, 0U); }
__STATIC_FORCEINLINE uint32_t PIN_TDI_IN (void) { return PA_IDR >> P_TDI & 1u; }
__STATIC_FORCEINLINE void PIN_TDI_OUT (uint32_t bit) { PA_BSRR = bit & 1u ? HIGH(P_TDI) : LOW(P_TDI); }
__STATIC_FORCEINLINE uint32_t PIN_TDO_IN (void) { return PA_IDR >> P_DIO & 1u; }
__STATIC_FORCEINLINE uint32_t PIN_nTRST_IN (void) { return 1U; }                  // no such wire
__STATIC_FORCEINLINE void PIN_nTRST_OUT (uint32_t bit) { (void)bit; }
__STATIC_FORCEINLINE uint32_t PIN_nRESET_IN (void) { return 1U; }                 // no such wire
__STATIC_FORCEINLINE void PIN_nRESET_OUT (uint32_t bit) { (void)bit; }

__STATIC_INLINE void LED_CONNECTED_OUT (uint32_t bit) { (void)bit; }
__STATIC_INLINE void LED_RUNNING_OUT (uint32_t bit) { (void)bit; }
__STATIC_INLINE uint32_t TIMESTAMP_GET (void) { return *(volatile uint32_t *)0xE0001004u; }

/* PA7 to PA4 push-pull at medium speed; every pin on S0 and S1 (PA6 to PA10) with its internal pull-up beside the resistor of the bench, the
   ones that drive nothing (PA8 to PA10) inputs. The clock of the port is on already (startup.c). */
__STATIC_INLINE void DAP_SETUP (void)
{
    PA_BSRR = HIGH(P_CLK) | HIGH(P_DIO) | LOW(P_TDI) | LOW(P_TMS);
    PA_OTYPER &= ~0xF0u;
    PA_OSPEEDR = (PA_OSPEEDR & ~0xFF00u) | 0x5500u;
    PA_PUPDR = (PA_PUPDR & ~0x3FFF00u) | 0x155000u;
    PA_MODER &= ~0x3F0000u;
    PORT_OFF();
}
__STATIC_INLINE uint8_t RESET_TARGET (void) { return 0U; }
#endif
