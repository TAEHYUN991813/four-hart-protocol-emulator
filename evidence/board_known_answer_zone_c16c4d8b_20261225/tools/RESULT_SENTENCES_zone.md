<!-- 문서의 "A second run for that window is being prepared." 를 바꿀 결과 문장 두 벌(AGREES 용, DIFFERS 용)을 숨긴 시험 전에 미리 적어 둔 것. <...> 는 결과의 숫자로 채움 -->
# Result sentences for the zone test, written before the hidden trials

Replaces: "A second run for that window is being prepared."

## If the judge says AGREES

A second sealed run then hid settings only inside that window, where an ordinary SPI host reads, in <N> trials (<F> false envelopes). The chip's map matched the host's map in every trial. Its early end stayed within 2.5 clocks of the line for every true envelope (slope <slope_lo>), and from the early end alone the read moment came out within <max_lo> ns (mean absolute error <mean_lo> ns). The late end came <mean_hi> clocks late on average, up to <max_hi> clocks, within the registered +4.5-clock limit. Every false envelope was rejected. So near the host's own SCK rise only the late end of the window is delayed; the early end still tracks the host's read moment.

## If the judge says DIFFERS

A second sealed run then hid settings only inside that window, where an ordinary SPI host reads, in <N> trials (<F> false envelopes). It did not meet its registered criteria: <what failed, e.g. "in <k> of <T> true envelopes the late end was more than 4.5 clocks late (largest <max_hi>)" / "the early-end slope was <slope_lo>, outside 1 ± 1 %" / "<k> false envelopes were accepted" / "the chip's map differed from the host's in <k> trials">. So within this window the chip's answer did not stay inside the limits we registered, and we do not claim that it tracks the host's read moment there.
