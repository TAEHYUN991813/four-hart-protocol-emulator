# Invent a protocol, and see whether the chip runs it

On this chip every bus protocol is a program that you load; no block is made for one protocol. So give it a protocol that nobody knew when it was designed. You write one or two pages of plain text about a bus protocol that does not exist. Your own coding agent writes the tests from this text alone, and a second one writes the program. One command then says whether the submitted circuit runs it. A person can take any of these parts.

You need bash, make, python3, Icarus Verilog and cocotb 2.0.1. On Ubuntu, in the folder of this repository:

```sh
sudo apt-get install -y make python3-venv iverilog
python3 -m venv ~/pe-venv && . ~/pe-venv/bin/activate
pip install -r test/requirements.txt
```

Verilator 5.036 or newer is three to five times faster, and is used if it is there. The commands below write to `~/your_protocol`, or to the folder that you name in `YOUR_PROTOCOL_DIR`, and nothing into the repository. `mybus` stands for a name of your own.

## Five steps

```sh
docs/your_protocol/check.sh example         # 1. try the tools: 2 to 5 minutes
docs/your_protocol/new.sh mybus             # 2. then write your text
docs/your_protocol/task.sh tests mybus      # 3. then an agent writes the tests: one to two hours; read its questions.md
docs/your_protocol/task.sh program mybus    # 4. 2 to 5 minutes; then another agent writes the program: half an hour to two hours
docs/your_protocol/check.sh mybus           # 5. the verdict: 5 to 20 minutes
```

1. **Try the tools** with a small protocol that is already there ([its text](example/spec.md)). The last line must be `YOUR_PROTOCOL example PASS 5 of 5`.
2. **Write the text.** The command makes the folder `~/your_protocol/mybus` with an outline that you fill in. If you have no idea, `new.sh mybus --draw` draws the features of a protocol at random.
3. **Let an agent write the tests.** The command makes a folder with your text, the page of limits and the test bench, but without the chip and its manual, and prints the task for the agent. Then read its `questions.md`: what was not clear in your text, and what the tests ask for each statement. Where this is not what you meant, correct the text, call `docs/your_protocol/task.sh tests mybus again` and tell the agent what changed. Only then begin the program.
4. **Let a second agent write the program,** in a new session. The command first tries the tests: they must pass on a simple stand-in for the chip that their author wrote, notice mistakes that are planted in it, and fail on a chip that does nothing. Then it writes down the hashes of your text and of the tests, and prints the task for this agent, who also gets the manual of the chip. In our twelve protocols the program took 27 to 94 minutes.
5. **Ask for the verdict.** With eight tests the last line is `YOUR_PROTOCOL mybus PASS 8 of 8`, or FAIL and the first test that failed.

Steps 3 to 5 also run in one go, for example overnight: `docs/your_protocol/all.sh mybus 'COMMAND OF YOUR AGENT'`. This starts your agent twice, each time in the folder where it has to write and with the task on its standard input; nobody answers its questions or reads `questions.md` in between. We tried it only with a script in place of the agent, which copied the files of the example.

**A trial.** We tried it from the first step to the last with a protocol that an AI agent made up in the role of a doubting judge: 10 of 10 tests pass ([its files](../../evidence/your_protocol_trial_8c316b21_20261227/README.md)). This page and its tools were made clearer during the trial. We have tried one kind of coding agent.

## What the text must contain

Who drives which wire and when; every time with its limits; the frame, field by field, with its check; what the chip does when something goes wrong; what the computer behind the chip sends and gets; two complete examples; and a numbered list of statements that a test can check.

The chip has eight wires. In your protocol two changes on them lie at least 200 ns apart, the chip has 3 us for an answer, and a frame carries up to 64 bytes. It knows high and low only: nothing analog. [All limits on one page](limits.md)

## If it says FAIL

Look up in your text the statement that the message names. The fault lies in one of three places:

- **The test,** if it asks for more than your text. Its author corrects it, and `task.sh program mybus` takes it over and keeps the program.
- **The program,** if the test is right. Give its author the message for another try.
- **The chip,** if your text keeps to the limits and the author of the program can show that no program can do it.

When you tell the result, say how often you tried: the first run of `check.sh` judges the first program. Of [our own twelve protocols](../../heldout/invented/README.md) eleven passed in the first whole run of their tests, and one after a mistake in its program was corrected. None was left out.

## What a PASS shows, and what it does not

It shows that the submitted circuit can run a protocol that did not exist when it was designed, with nothing but a new program. `check.sh` compares the circuit with the hashes of the submitted one, and says whether the text and the tests are as they were before the program.

- **The limits are there because the chip has them.** What we know that it cannot do was ruled out before you began.
- **The tests can be wrong.** They come from the same text as the program. A rule that their author misread or left out is not checked.
- **It is a simulation** of the source of the circuit. There is no silicon yet, and no real wire.
- **It says nothing about high speed.** The limits keep you below 5 million changes a second.

For our own twelve we did more: a public random number drew the features, a third author reviewed the tests, and the tests were frozen with a time stamp before the program was written.
