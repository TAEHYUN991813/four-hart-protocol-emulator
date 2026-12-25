# Failures, blind round 4, pick mbus

No test of `frozen/test_mbus.py` failed with `firmware/mbus.pe`, and I found no error in the frozen tests. What failed is the forecast of two of the seven planted bugs: the preregistration named a frozen test for each, and that test passed with the bug.

## `nofollow` passes `test_mbus_foreign_telegram`

- Bug: a character other than 10h is skipped in place of a start character, so a long frame is not followed by its L field.
- Run: 06:48:40 to 06:58:52 UTC, PASS.
- Cause: the firmware watches the line for the first 11.5 bit times of its answer time and drops the answer when a new character starts. In the test's long frame to slave 9, five more characters follow the 10 40 05 45 16 without a pause, so the copy recognizes the telegram inside the user data and then drops its answer.
- What the L field is needed for: a long frame to another slave that ends in 10 40 05 45 16 (user data 10 40 05, check sum 45h, stop character 16h). `test_mbus_edge_long_faults` has it as its first telegram, and the same bug (`nofollow2`) fails there.

## `stopbit` passes `test_mbus_faults`

- Bug: the stop bit is not checked.
- Run: 06:58:52 to 07:23:00 UTC, PASS.
- Cause: the test puts the stop bit fault only into the last character of the telegram. There the line is still a space when the copy begins its answer time, the same watch takes it for the start of one more character, and the answer is dropped.
- With the fault in an earlier character the copy goes on in step and answers: `test_mbus_edge_every_fault` has that case (`stopbit2`: written down before the run, FAIL at 07:36:31 UTC at "character 0: stop bit a space: the slave sends where no answer is due").

Both are properties of this firmware (two checks that cover the same fault), not errors of the tests: for a slave that does not watch the line before it answers, the two frozen tests do catch these bugs (`no_stop_bit_check` and `looks_for_10h_anywhere` in `mbus_model.BUGS`).
