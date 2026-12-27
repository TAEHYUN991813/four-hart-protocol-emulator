VERDICT inv_q1 t09_new_request_in_open_exchange: test

**What the test does.** The test plays the partner: it sends requests, and the chip (the node) must answer each one. In the step that failed it sends a request and wants to repeat it just before the node's reply begins. It guesses that moment from the delay of the node's previous reply, minus 0.3 us. Until 0.03 us before that moment it counts every low D wire of the node as an error.

**What happened on the wires** (times of `wires.txt.xz` in us; D0 to D3 are P0 to P3, A is P4; t0 is the end of a frame)

- 3360.64 to 3409.28: request `01 0C F1 FC`. The node's reply `03 03` begins at 3664.92, which is 255.64 after t0. This is the delay that the test remembers.
- 3848.94 to 3872.92: the partner's good acknowledge `05 05`. It closes the exchange.
- 4022.92 to 4071.24: the next request, `01 B7 B7 01`. Its parity pulses and check byte are right. t0 = 4071.24.
- 4071.24 to 4326.04: no wire changes, all five are high.
- 4326.04: the node pulls D3 low, the right first pulse of a reply with header 03. This is **254.80 us after t0**. The test stops here with its error.
- The partner's repeat was planned for 4326.58 (255.34 after t0) and was never sent. The test would have allowed a pulse of the node only from 4326.55 on, 0.51 us too late for this one.

**The sentence that decides.** Section 5, step 2: "The node begins its reply, with the same s, 150 to 600 us after t0 of the request." 254.80 us is inside this window.

The error message relies on another sentence of section 5: "If a D wire goes low before the node has begun a planned reply, the node receives that frame, and the planned send is cancelled and not counted." Its condition was not met, because no D wire had gone low.

**What the test asks for instead.** The node must not begin earlier than 255.31 us after t0, so its delay may not be more than 0.33 us shorter than the time before. The text nowhere says that the delay stays the same. The four replies in this record began 254.60, 255.64, 255.64 and 254.80 us after t0, all allowed.

**What I tried in order to refute this**

- *A low D wire that I overlooked:* there is none. The test's own list of last changes also shows nothing between the end of the request and the node's pulse.
- *A duty of the node to stay silent:* the request has the same s = 1 as the exchange just closed. The partner rules do not allow that, but for the node section 5 says: "When no exchange is open, every good request is new, whatever its s." If the exchange had still been open, the request would be a repeat, and the same 150 to 600 us would apply.
- *A rule for a constant or predictable delay,* which would make this a case of two readings: I found none. Sections 3 and 5 give only limits.
- *An earlier error of the node in this record:* I found none. All its pulse steps keep the limits of section 2, and its report `81 02 B7 B7` was at the computer 110 us before the reply began, as section 7 demands.
