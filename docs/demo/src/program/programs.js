// 프로그램 시연의 예제 다섯: 프로그램, 컴퓨터가 보내는 것, 상대 장치, 바꿔 볼 것
"use strict";
// same: the file of the repository that assembles to the same words. tries: [button, [[old text, new text] ...], what to look for].
const PROGRAMS = [
  {
    id: "uart", name: "UART", title: "A serial port", same: "firmware/uart.pe", device: "terminal", set: { bit: 2000 },
    pins: ["P0, to the terminal", "P1, from the terminal"], limit: 260000, quiet: 12000, late: true, view: 125000, lead: 2000,
    text: `; A UART. Hart 0 sends, hart 1 receives.
; A hart is one of the four processors of the chip.
.equ BIT, 50            ; one bit: 50 x 40 ns = 2 us
.equ TX, 0              ; pin 0
.equ RX, 1              ; pin 1
.equ BIT15, 75          ; one and a half bits

        high TX         ; the line rests high
tx:     rxb r0          ; take a byte from the computer
        tset BIT        ; from here on, count bit times
        low TX          ; the start bit
        ldi r1, 8
txbit:  twait           ; wait until the bit is over
        shout.lsb r0, TX ; next bit, lowest first
        djnz r1, txbit  ; eight times
        twait
        high TX         ; the stop bit
        twait
        jmp tx

hart1:
rx:     waitp RX, 1
        waitp RX, 0     ; the start bit begins
        tset BIT15      ; to the middle of the first bit
        twait
        tset BIT
        ldi r1, 8
rxbit:  shin.lsb r0, RX ; read a bit
        twait
        djnz r1, rxbit
        txb r0          ; give the byte to the computer
        jmp rx
`,
    tries: [
      ["Send twice as fast", [[".equ BIT, 50 ", ".equ BIT, 25 "], ["50 x 40 ns = 2 us", "25 x 40 ns = 1 us"], [".equ BIT15, 75", ".equ BIT15, 37"]], "Now set the terminal to 1 us per bit as well."],
      ["Highest bit first", [["shout.lsb r0, TX ; next bit, lowest first", "shout r0, TX    ; next bit, highest first"]], "The bits are the same, in another order, so the terminal reads other bytes. A byte that is not a character shows as its number, such as 0x12."],
      ["Forget the stop bit", [["        twait\n        high TX         ; the stop bit\n        twait\n", "        twait\n"]], "The terminal finds no stop bit where it looks for one."],
    ],
  },
  {
    id: "leds", name: "LED strip", title: "A strip of colored LEDs (WS2812B)", same: "firmware/ws2812.pe", device: "leds", set: { count: 8 },
    pins: ["P0, to the first LED"], limit: 430000, quiet: 17000, late: true, view: 32000, lead: 1000,
    text: `; WS2812B LEDs: one wire. The length of a pulse
; is the bit.
; The computer sends the number of bytes, then the
; bytes: green, red, blue of the first LED, and so on.
.equ DIN, 0             ; pin 0
.equ SLOT, 0            ; a setting in the data memory
.equ DEFSLOT, 8         ; a quarter of a bit: 8 x 40 ns
.equ LATCH, 3750        ; twice this is 300 us

        low DIN
        ld r6, SLOT
        test r6, r6
        jnz go
        ldi r6, DEFSLOT
go:     ldi r7, 0

cmd:    rxb r3          ; how many bytes
        test r3, r3
        jz cmd
        mov r4, r3
        ldi r2, 0x20
fill:   rxb r0          ; store them all first, so that
        st r0, [r2]     ; no wait can disturb the bits
        addi r2, 1
        djnz r3, fill

        mov r3, r4
        ldi r2, 0x20
        tsetr r7, r6
        twait
byte:   ld r0, [r2]
        addi r2, 1
        ldi r1, 8
bit:    twait
        high DIN        ; first quarter: high
        twait
        shout r0, DIN   ; second quarter: the bit itself
        twait
        low DIN         ; third and fourth: low
        twait
        djnz r1, bit
        djnz r3, byte

        tset LATCH      ; 300 us low: the LEDs take it
        twait
        twait
        txb r4          ; tell the computer
        jmp cmd
`,
    tries: [
      ["Lowest bit first", [["shout r0, DIN   ;", "shout.lsb r0, DIN ;"]], "The strip reads every color byte backwards."],
      ["Longer pulses", [[".equ DEFSLOT, 8 ", ".equ DEFSLOT, 12"], ["8 x 40 ns", "12 x 40 ns"]], "A 0 is now 480 ns high. For these LEDs that is neither a 0 nor a 1."],
      ["Too fast for the program", [[".equ DEFSLOT, 8 ", ".equ DEFSLOT, 5 "], ["8 x 40 ns", "5 x 40 ns"]], "The pulses are now 200 and 400 ns long, and the LEDs know neither. The step to the next byte does not fit into a quarter any more either: the chip sets its late flag."],
    ],
  },
  {
    id: "i2c", name: "I2C sensor", title: "A temperature sensor on I2C", same: "firmware/i2c_master.pe", device: "sensor", set: { temp: 23.5 },
    pins: ["P0, clock", "P1, data"], limit: 230000, quiet: 9000, late: false, view: 0, lead: 4000,
    text: `; An I2C controller. It only pulls the two wires low
; or lets them go; resistors pull them up.
; The computer sends an address byte, a length and
; the data to write. The answer is A0 (EE if nobody
; acknowledges), then the bytes that were read.
.equ HALF, 30           ; half a clock: 30 x 40 ns
.equ SCL, 0
.equ SDA, 1

        rel SCL
        rel SDA
        tset HALF
main:   rxb r4          ; address byte
        rxb r5          ; length
        ldi r6, 1
        rel SDA
        rel SCL
        twait
        low SDA         ; START: data falls, clock high
        twait
        low SCL
        twait
        mov r0, r4
        call wbyte
        jnz nack
        test r4, r6
        jnz read
wdata:  rxb r0
        call wbyte
        jnz nack
        djnz r5, wdata
        jmp ok
read:   ldi r0, 0xA0
        txb r0
rloop:  call rbyte
        txb r3
        cmpi r5, 1
        jz rnack
        low SDA         ; acknowledge: one more, please
        jmp rack
rnack:  rel SDA         ; last byte: no acknowledge
rack:   twait
        rel SCL
        twait
        low SCL
        twait
        djnz r5, rloop
        jmp stop
ok:     ldi r0, 0xA0
        txb r0
        jmp stop
nack:   ldi r0, 0xEE
        txb r0
stop:   low SDA
        twait
        rel SCL
        waitp SCL, 1
        twait
        rel SDA         ; STOP: data rises, clock high
        twait
        jmp main

wbyte:  ldi r1, 8       ; send a byte, highest bit first
wbit:   shout.od r0, SDA
        twait
        rel SCL
        waitp SCL, 1    ; the other side may hold it low
        twait
        low SCL
        djnz r1, wbit
        rel SDA
        twait
        rel SCL
        waitp SCL, 1
        shin r2, SDA    ; its acknowledge
        twait
        low SCL
        ret

rbyte:  rel SDA         ; read one byte
        ldi r1, 8
rbit:   twait
        rel SCL
        waitp SCL, 1
        shin r3, SDA
        twait
        low SCL
        djnz r1, rbit
        ret
`,
    tries: [
      ["Run the bus three times faster", [[".equ HALF, 30 ", ".equ HALF, 10 "], ["30 x 40 ns", "10 x 40 ns"]], "Same bytes, shorter clock."],
      ["Never acknowledge", [["        low SDA         ; acknowledge: one more, please\n        jmp rack\n", "        jmp rnack\n"]], "The sensor stops after the first byte, and the second one reads FF."],
      ["Drive the data line high", [["shout.od r0, SDA", "shout r0, SDA   "]], "It works here, because the sensor is silent then. On a shared bus two devices would fight over the wire: that is why I2C only pulls low."],
    ],
  },
  {
    id: "spi", name: "SPI flash", title: "Who made this flash memory?", same: "firmware/spi_master.pe", device: "flash", set: {},
    pins: ["P0, clock", "P1, to the flash", "P2, from the flash", "P3, chip select"], limit: 140000, quiet: 9000, late: true, view: 0, lead: 2500,
    text: `; An SPI controller, mode 0. The computer sends a
; length, then the bytes. For each, one comes back.
.equ HALF, 10           ; half a clock: 10 x 40 ns
.equ SCK, 0
.equ MOSI, 1
.equ MISO, 2
.equ CS, 3

        high CS
        low SCK
        low MOSI
next:   rxb r2          ; how many bytes
        low CS          ; select the flash
xfer:   rxb r0
        ldi r1, 8
        ldi r3, 0
        tset HALF
bit:    shout r0, MOSI  ; one bit out, highest first
        twait
        high SCK
        shin r3, MISO   ; one bit in
        twait
        low SCK
        djnz r1, bit
        txb r3          ; the byte that came back
        djnz r2, xfer
        high CS
        jmp next
`,
    tries: [
      ["Lowest bit first", [["shout r0, MOSI  ; one bit out, highest first", "shout.lsb r0, MOSI ; one bit out, lowest first"]], "The flash gets F9 instead of 9F. It does not know that command and stays silent."],
      ["Five times faster", [[".equ HALF, 10 ", ".equ HALF, 2  "], ["10 x 40 ns", "2 x 40 ns"]], "Too fast for this loop. The clock is not even any more, and the late flag is set."],
      ["Forget the chip select", [["        low CS          ; select the flash\n", ""]], "The clock runs, but the flash is not listening."],
    ],
  },
  {
    id: "wave", name: "Two square waves", title: "Two processors, each with its own time", same: null, device: null, set: {},
    pins: ["P0, hart 0", "P1, hart 1"], limit: 9000, quiet: 9000, late: true, view: 12000, lead: 300,
    text: `; Two of the four harts, each with its own wave.
        low 0           ; pin 0 is an output now
        tset 25         ; a period: 25 x 40 ns = 1 us
a:      twait.t 0       ; when it ends, flip pin 0
        jmp a

hart1:  low 1
        tset 10         ; 0.4 us
b:      twait.t 1
        jmp b
`,
    tries: [
      ["Slow hart 1 down", [["        tset 10         ; 0.4 us", "        tset 40         ; 1.6 us"]], "Pin 0 does not notice."],
      ["Give hart 1 more to do", [["b:      twait.t 1\n", "b:      twait.t 1\n        nop\n        nop\n        nop\n        nop\n"]], "The wave stays the same: twait.t waits for a moment, not for a number of instructions."],
      ["Give it too much to do", [["b:      twait.t 1\n", "b:      twait.t 1\n" + "        nop\n".repeat(12)]], "Now the work is longer than the period. The chip sets its late flag."],
    ],
  },
];
if (typeof module !== "undefined") module.exports = { PROGRAMS };
