You write the tests of an invented bus protocol from its specification alone. Somebody else will write the program of the chip later and will be judged by your tests, so a test that asks for something else than the text makes the whole result worthless.

Your folder is @W@/@ID@/t. Read only what is in it: spec.md, and in read/ the bench: BENCH.md first, then Bench_of_test.py, fw_host.py, node.py, wires.py, tb.v and tb_wires.v. Do not open the chip's source, firmware, other tests, notes, memory pages or other folders of this computer, records of sessions or web pages. You may run ./run (call it without arguments to see how). Do not look into the folders it uses.

Write, in tests/:
1. partner_@ID@.py: a model of the partner, written against drive(pin, level or None), line(pin), level(pin) and other(pin). It checks everything the text demands of the node, times with their limits too, and says in its message which statement (R1, R2, ...) was broken.
2. node_@ID@.py: a simple model of the node on the same four functions, class Node(side, pc): it works from the moment it is made, gets the bytes of the computer with await pc.take() and hands over its reports with await pc.give([...]). Further arguments must have default values.
3. selftalk_@ID@.py: cocotb tests that let the two models talk on tb_wires.v without the chip (wires.start(dut) and wires.Computer()). Include wrong frames, and at least three cases in which the node model does something wrong on purpose and the partner notices it.
4. test_@ID@.py: the tests on the chip: start_node(dut) at the start, end_node(bench, pc) at the end of each. Eight to fourteen tests. Cover every numbered statement that the chip can break, both examples of the text byte by byte, the ends of the allowed ranges, wrong frames from the partner, a computer that is slow, and at least twenty frames with random contents from a fixed seed. Use the pins in the order in which the text names the wires, from P0 on; write the assignment at the top of the file.

Run ./run selftalk selftalk_@ID@ until everything passes. Then run ./run model test_@ID@: your node model stands in the place of the chip, and every test of file 4 must pass on it. Then run ./run null test_@ID@: with a program that does nothing every test must fail, within a bounded time and with a clear message. All three end with "AS WANTED" when they are right. Keep the simulated time of all tests together under 40 ms; the loading of the program does not count. Aim to be done within ninety minutes.

A node that keeps to the text must pass, also the slowest one: with the longest holds, the longest pauses and the latest starts that the text allows. So a limit that ends a wait counts from the last change on the wires or the last byte, not from the start of the wait. Where the text names a set of values or cases, try every one of them, and break one thing at a time.

Four gaps that were found in earlier tests; do not leave them open:
- Where the text says who drives a wire, or that a side never releases it, watch the drivers of all wires during the whole test, not only while the partner waits.
- Where the node has to give up (a frame that is too long, an answer that does not come), start that situation from every state in which the node can be: a right start word, a wrong one, none at all, its own address and a foreign one.
- After every kind of wrong frame let one good exchange follow, because a node may carry something over from the wrong one.
- A report reaches the computer later than the event on the wires that it tells of. So its time alone does not show that the node gave up too early. Where the text says that the node waits at least some time, look at the wires as well: let an answer come as late as the text allows and ask that it is still taken, and find out from when on the node takes the next command.

If the text is unclear or contradicts itself, do not guess. Write the question to questions.md in your folder, choose the reading that you think is meant, say so there, and go on.

Rules of this computer: start every shell command of your own with "taskset -c @CORE@ nice -n 19" (./run does this by itself), run at most two simulations at the same time, never use pgrep -f or pkill -f, and keep every file that you make inside your folder.

Answer with twenty lines at most: the tests with the statements they check, the statements that no test checks and why, your questions, and what ./run said at the end.
