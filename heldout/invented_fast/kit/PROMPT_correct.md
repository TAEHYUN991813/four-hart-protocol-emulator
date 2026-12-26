The reviewer compared your tests with the specification, and the author of the protocol has made the text clearer. In your folder @W@/@ID@/t you find the new spec.md, whose last section lists the changes, and the review, review.md. Read both.

Correct your tests in tests/:
- Where the review says that something has to change, change it. If the text says otherwise, leave it and write the reason to questions.md.
- Where a change of the text differs from the reading that you had chosen, follow the text.
- Where the review names a statement that no test checks, add the check if it costs little simulated time.
Make no test weaker for any other reason.

Then run the three again: ./run selftalk selftalk_@ID@, ./run model test_@ID@ and ./run null test_@ID@. Each must end with "AS WANTED".

The rules of the computer are the same as before: "taskset -c @CORE@ nice -n 19" before every shell command of your own, at most two simulations at the same time, no pgrep -f or pkill -f, and every file inside your folder.

Answer with ten lines at most: what you changed, what you did not change and why, and what ./run said at the end.
