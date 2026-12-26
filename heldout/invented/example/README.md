# An example, step by step: `inv_cd`

An AI agent that had not seen the chip wrote this protocol down ([its text](../inv_cd/spec.md)). Two of its rules:

1. One bit is one clock pulse. CLK is low for 1250 ns and falls every 2500 ns, each within 100 ns. DATA is read at the fall.
2. A byte takes 9 bits: the data bits, lowest first, then a parity bit that makes the number of ones even.

Another agent wrote the firmware from that text, [191 instructions](../inv_cd/inv_cd.pe). These eleven send one bit (comments added):

```
bit:    twait                   ; wait for the end of the half bit: CLK has been low
        djnz r4, bit            ; CLK stays low for r4 half bits
        high CLK                ; the rise
        ldi r4, 1               ; the next low lasts one half bit
first:  ldi r7, LEAD            ; a short delay, so that DATA changes 640 ns before the fall
wait1:  djnz r7, wait1          ; count it down
        shout.lsb.od r0, DATA   ; next bit: pull DATA low for a 0, let it go for a 1
        twait                   ; wait for the end of the half bit: CLK has been high
        nop                     ; one tick, so the fall comes as late after its wait as the rise
        low CLK                 ; the fall: the partner reads DATA
        djnz r1, more           ; next bit
```

![CLK and DATA of the first request of the test example_1, simulated on the circuit. The chip sends HDR 0x5A and LEN 0x02, each with its parity bit, lowest bit first.](../../../docs/fig/wave_inv_cd.png)

In the frozen test `example_1` CLK is low for 1240 ns, falls every 2480 ns, and DATA changes 640 ns before each fall ([record](../../../evidence/inv_cd_example_8c316b21_20261226/README.md)).

[`make_example.py`](make_example.py) runs this test again, reads the wires and draws the picture; [`docfig.py`](docfig.py) is its drawing helper. All twelve protocols: [the table](../README.md).
