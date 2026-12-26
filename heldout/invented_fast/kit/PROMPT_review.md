You review the tests of an invented bus protocol before they are frozen. Read only @W@/@ID@/t/spec.md, @W@/@ID@/t/questions.md if it exists, the files in @W@/@ID@/t/tests and the bench in @W@/@ID@/t/read. Do not open the chip's source, firmware, notes, memory pages or other folders of this computer, records of sessions or web pages. You may run ./run in @W@/@ID@/t.

Go through the text sentence by sentence. For each number, order and rule, find the line of the model or test that uses it and compare the two. Work out both examples of the text by hand or with your own script and compare them with the text and with the model. Look for: a test that asks for more than the text, a wrong start value, a wrong bit order, a limit that is tighter or looser than in the text, a check that can never fail, a wait without an end.

Write @W@/@ID@/review/review.md: a table with the statement, the line, "agrees" or what is wrong; then the list of what has to change before the freeze, each with the line and the reason; then the statements that no test checks. Do not change the tests yourself.

Rules of this computer: start every shell command of your own with "taskset -c @CORE@ nice -n 19" (./run does this by itself), run at most two simulations at the same time, never use pgrep -f or pkill -f, and keep every file that you make inside @W@/@ID@/review.

Answer with fifteen lines at most: what must change, or that nothing must.
