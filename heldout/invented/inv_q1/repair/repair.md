# Repair of inv_q1 (the FourDrop node)

Start Sun Dec 27 05:45:51 UTC 2026, end Sun Dec 27 07:09:32 UTC 2026. The two new tests let go of the wire A shortly before and shortly after the limit of the rule. Icarus: `rule_old.log` both fail, `rule_new.log` both pass, `round_new.log` all 10 tests of the round pass.

**The rule.** A partner sends a request over five wires. The node has to begin its reply 150 to 600 us after the end of the request, and only when all five wires have been high for 150 us. If something holds the fifth wire, A, low in this time, that is no fault as long as the reply can still begin in time (`spec.md`, section 4, third fault). So A may be low until 450 us after the request. When no acknowledge comes, the node sends its reply again; there the same rule gives 3150 us after the last frame.

**When it happens.** In normal use nobody pulls A there. Something has to pull it low before the reply begins (about 0.25 ms after the request) and let go of it just before the limit: a partner that releases A much too late, or a disturbance.

**The old program** gave up 4.4 us too early, and 18 us too early before a repeated reply. It reported a wire fault (`84 04`) to the computer. The reply came only after the partner had repeated its request, or about 3 ms later. No data were lost. My first notes did not name the second gap; the head of the new program says 3131 us for it, which was the planned end of the old timer, but measured it was 3132.0 us.

**The new program** waits up to the limit. While A was low, the old one looked at it about every 0.5 us and kept a reserve for that. Now a wait instruction ends in the very step of 0.04 us in which A goes high, and the 150 us are counted from there.

| measured on a faster model of the same circuit (Verilator) | old | new |
|---|---|---|
| last release of A that still gets a reply, after the request | 445.6 us | 450.00 us |
| the same before a repeated reply, after the last frame | 3132.0 us | 3149.94 to 3150.00 us |
| from the release of A to the reply | 151.3 to 151.8 us | 150.00 to 150.03 us |
| size in words (of 1024) | 429 | 432 |

**Cost.** Three words. The normal reply is not slower: 252 us after the request, with the old program 254 us. A real fault of this kind is reported 4.4 us later (18 us before a repeated reply). When the computer does not take its reports, the reply begins 451 us after the request instead of 446 us. The text allows all of this.

**Still not met.** If A goes low less than 0.8 us before the limit and is high again before it, the program can still report a fault, because it looks at the wires only every 0.2 to 0.5 us while they are high. A signal of the protocol holds A low for at least 1 us, so only a very short disturbance can do this. A program could close this gap too, for example by always waiting for the limit first, but then more replies would begin late; I have not tried it. Before a repeated reply up to 0.06 us are missing: a program sees the wires only in steps of 0.04 us.

**Answer.** The chip can keep the rule, the old program just gave up too early. The new one keeps it for every low on A of 1 us or longer, except for the last 0.06 us before a repeated reply.
