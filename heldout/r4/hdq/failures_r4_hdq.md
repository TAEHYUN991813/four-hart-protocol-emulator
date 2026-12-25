# Blind round 4, pick hdq: failures

## Firmware

None. No frozen test and no boundary test has failed on `hdq_host.pe` or `hdq_device.pe`; both files are the first version that was simulated.

## Planted bug D3 was not caught by the test named for it

`notes/prereg_r4_hdq.md` said that a device which keeps the received bits through a break (D3) must fail `test_hdq_device_break`. It passed.

Cause: the bits of that test bring the wrong device back into step before the first answer is judged. With D3 the chip does this (run of 02:13 to 02:21 UTC; the bits followed with a small script):

1. Break, then 3 bits of `write 0x59` (1 0 0), then a break. D3 keeps the 3 bits.
2. Of the 15 bits of the cut `write 0x26, 0xC5`, the first 5 complete a false command: 1 0 0 0 1 1 0 0, a read of 0x31. The next host bit comes 191 us after the fall of the R/W bit, before the chip would answer at 220 us. A host low ends a response, so the chip drops it and starts clean.
3. The next 8 bits are 0 1 1 0 1 0 0 0, a read of 0x16, and the last of the 15 bits ends that one the same way.
4. The following break finds no bits held, and every read after it is right. The chip never pulled the line and stored nothing, so no check sees the fault.

What follows from it:

- A pass of `test_hdq_device_break` does not show that a break clears the bits of a command. The test is not wrong against the source (Break, p. 2); it is weaker here than its docstring ("it drops the bits so far"), and only for a device that lets a host low end its response and answers later than 191 us. `test_hdq_model_faults` has the same fault (`DevNoReset`), and its stand-in is written to fail there because it takes the low that ends a response as the next bit.
- The frozen test was not changed. `test_hdq_ext_device_break_bits` (extra/), written before this result, cuts a write after each of 1 to 15 bits. The D3 copy was run on it after the miss (02:27 to 02:40 UTC) and fails there: the read at the end gets no answer.
