# Blind round 4, amiga_kbd: failures and their causes

## F1. The time-out ended after 1 ms instead of 2 (firmware error, fixed)

- Seen: 2026-12-23T01:01:55Z and 01:04:41Z, first version of `amiga_kbd_keyboard.pe`.
  `test_amiga_kbd_keyboard_late_handshake`: "51 KCLK pulses, 41 expected";
  `test_amiga_kbd_keyboard_resync`: "resync clock 1.021 ms after the last clock, before 2 ms (p. 359)".
- Cause: the time-out is a loop of `waitp.to` over periods of 1 ms, one `tsetr` before the loop. I took the timer to go on by itself into the next period, as it does from one `twait` to the next. When a `waitp.to` gives up, it does not: every later `waitp.to` gives up at once. The loop therefore lasted 1 ms for any TOUT_MS. `read/architecture.md` says that a `waitp.to` gives up when the timer ends and that a `twait` starts the next period; it does not say what the timer does after a `waitp.to` gave up. The preregistration names this as a possible first failure.
- Fix: `tsetr` again in every turn of the loop. The four ticks from the end of one period to the start of the next are taken off the period (24,996 instead of 25,000 ticks), so the sum stays exact.
- Not caught by the tests with a time-out of 1 ms (power-up), nor by those that need none (codes, handshake).
- The run of `test_amiga_kbd_keyboard_power_up` on the first version (01:04:41Z) was stopped by me after 48 s, at 1.1 ms of simulated time, when the cause was clear. Its log ends with FAIL without an assertion; it is not a result. The test passed on the corrected file (01:24:29Z).

No other test failed, except the controls, which must. No frozen test looked wrong.
