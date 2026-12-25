The author of the tests read your specification and wrote down where the text can be read in more than one way: @W@/@ID@/t/questions.md. The reviewer of the tests may have added places: @W@/@ID@/review/review.md, if it exists. Read these two files and your own folder @W@/@ID@/spec, and nothing else.

Answer every question by making the text of @W@/@ID@/spec/spec.md clearer, in as few words as you can. Where the reading that the tests already use is a sensible one, make it the rule. Do not add a feature, and change a number only where two numbers of the text contradict each other. If an example changes, compute it again with your script. Then add a last section, "Changes after the first version": one line for each change, with the number of the question.

Start every shell command with "taskset -c @CORE@ nice -n 19".

Answer with ten lines at most: the questions for which you did not take the reading of the tests, and why. The author of the tests has to change something only for these.
