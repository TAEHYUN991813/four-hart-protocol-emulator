# Places where the texts do not agree, or leave something open

No frozen test contradicts the specification as far as I found. Two notes:

1. Model against text, not reached by any test. frozen/spec.md, Section 8: "If W has not been high for 1500 at any time within 100 ms
   (counted from B, or for a repeat from the end of receiving), the node decides code 07". frozen/node_inv_w1.py, Node._may_start: a
   repeat ends with 07 as soon as max(rise + 1500, b) lies after the 100 ms, so also when W has been high all the time and only the
   computer was away for more than 100 ms after the lost start (b = the moment the 11 or 21 is sent). By the text there is no 07 then and
   the repeat starts when the report has been sent. The firmware follows the text (extra/test_extra_inv_w1.py, x_away_and_free).
2. Open in the text. W was high for 1500 within the 100 ms, but it is low again when the computer finally takes the 11 or 21, and stays
   low. By the words of Section 8 this command can never get 07, and without a start it would never get its final report (Section 10).
   The firmware begins another 100 ms whenever W was free in the last ones: no 07 as long as W was free within them, and still
   an end if the wire is stuck for good (x_free_then_low tests the first half).
