You invent a bus protocol. Read exactly two files, @W@/@ID@/spec/limits.md and @W@/@ID@/spec/features.txt, and nothing else: no other file of this computer, none of its notes or memory pages, no web page, no other tool. Do not ask anybody. Then write the specification to @W@/@ID@/spec/spec.md, in plain English, at most 2,000 words without the two examples, as limits.md asks.

Check your own text before you end. Compute both examples with a short script (python3, only the standard library) that you write from your own text, put the script's output into the examples, and keep the script as @W@/@ID@/spec/example.py. Every number that a tester needs must be in the text: times with their limits, orders, start values, what counts as an error and what is reported.

Start every shell command with "taskset -c @CORE@ nice -n 19".

Answer with ten lines at most: the name of the protocol, how you joined features that did not fit together, and what you find hardest in it.
