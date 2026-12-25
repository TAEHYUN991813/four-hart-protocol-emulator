<!-- English summary of the registration(s) in this folder, written 2026-12-24 after the results; the stamped Korean originals are unchanged and are the record -->
# Summary: PREREG_k3b_v2_sub2.md and ADD1 to ADD5

**What was registered** (2026-12-23, before the board run): the chip's own search for both ends of an STM32G474 host's sampling window (K3b), repeated on the v2 RTL with a new bit (`504654b1`, only the wrapper changed so that MISO can be driven), the same chip images, G474 firmware, command order, judge (`judge_auto2.py`, 1000 repeat reads) and board script as on 2026-11-23. The prediction was the file fixed for 2026-11-23 (`prediction_k3b_20261123.json`), because the v2 simulation output is byte for byte the same as that of the v1 RTL. MISO was on J87-8, not on J55-7 as on 2026-11-23.

**Criteria:** `AUTO2_JUDGE AGREES`: the chip's 48 decisions equal what the G474 read in every round, lo, hi and offset within ±1 clock of the prediction, the negative control (one write-back bit changed in round 37) marked failed by the chip, 1000 repeat reads all the same. A wiring check failure is a wiring problem, not a K3b result. A failed verdict is kept; one rerun only after an addendum that states the cause.

**What happened:** attempts 1 to 4 stopped before any measurement (flash backup limit, a runner condition, a judge expecting 32 rounds instead of 48, a stale ready flag); each cause was written in an addendum (ADD1 to ADD4) stamped before the next attempt; no criterion was changed. ADD5 (after attempt 5) added a host sweep of the same wiring to tell which of two outcomes held.

**Verdict** (`../README.md`): `AUTO2_JUDGE DIFFERS`, and it stands: both ends came earlier than the prediction of the old wiring (BR 6: -24 to +15 against -22 to +21). ADD5: `SWEEP_K3B BR6 MATCHES_R4 BR7 MATCHES_R4`: the host's own sweep agrees with what the chip found, within one clock.
