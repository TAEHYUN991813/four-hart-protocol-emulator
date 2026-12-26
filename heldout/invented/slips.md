# Where the authors left the rules

Each author worked under written instructions: read only the own folder, run at most two simulations at a time, put a fixed prefix (one processor core, low priority) before every command. The authors were asked to report every slip, and a script listed each path that a session opened outside its folder. This is what the two together show. None of the slips gave an author sight of the chip's source, of another protocol, or of a test or firmware that was not meant for them.

| Protocol | Who | What |
|---|---|---|
| `inv_w1` | specification | printed the notes of the reviewer together with the questions, and did not use them; intermediate files in the temporary folder of its session; the prefix missing on some commands |
| `inv_w1` | tests | deleted two temporary folders of its own stopped runs; the prefix missing on some commands |
| `inv_w1` | review | three simulations at once for nine seconds; the prefix missing on small commands |
| `inv_w1` | firmware | listed the names in the folder above its own once, before reading the rules, and opened nothing there; the prefix missing on that command, and a few early ones began with cd. It also noted that its set-up showed it the index of the notes kept on this computer, which names the contest and says nothing about the chip or the protocol |
| `inv_w2` | review | the prefix missing on small commands; three logs written next to those of the test author |
| `inv_w2` | firmware | listed the names in its folder and in the one above it once, before reading the rules, and opened nothing there; the prefix missing on that command, and a few early ones began with cd |
| `inv_cd` | tests | the prefix missing on small helpers; deleted a temporary folder of its own stopped run |
| `inv_cd` | review | the prefix missing on short commands; three scratch files outside the folder for up to an hour, then deleted |
| `inv_cd` | firmware | listed the names in the folder above its own once, before reading the rules, and opened nothing there; the prefix missing on a few short commands |
| `inv_od` | tests | three simulations at once for about 70 seconds; the prefix missing on small commands |
| `inv_od` | firmware | the prefix missing on three small commands |
| `inv_fd` | tests | helper scripts first lay in the temporary folder of its session; got a deleted script of its own back from the record of its own session, which lies outside its folder; the prefix missing on some commands |
| `inv_fd` | review | searched one old log of the test author and did not use it |
| `inv_fd` | firmware | the prefix missing on four small commands; listed the names in the shared temporary folder once and opened nothing there |
| `inv_dp` | tests | took 97 minutes instead of 90; the prefix missing on the first small commands and some filters |
| `inv_dp` | review | the prefix missing on a few small commands at the start |
| `inv_dp` | firmware | listed the names in the folder above its own once, before reading the rules, and opened nothing there; the prefix missing on that command and on some small ones; one of its own slow runs, paused by it, ended and wrote FAIL into its log, was then repeated and passed; it deleted the temporary folder of the ended run |
| `inv_ds` | review | the prefix missing on helper commands; one copy of the tests lay outside its folder for a moment, then deleted |
| `inv_ds` | firmware | stopped its first run of the tests by hand after three of 14 had passed, because it got an eighth of its core, and ran the same program again (the table counts runs that ended); the prefix missing on the first command and a few later ones; listed the names of its own temporary folders and read the working folder and once the environment of its own simulators, to find their process numbers |
| `inv_q1` | tests | the prefix missing on small commands |
| `inv_q1` | review | three logs written next to those of the test author |
| `inv_q1` | firmware | listed the running processes once, which showed the names of other test modules, and read nothing of them |
| `inv_ra` | specification | the prefix missing on the first command |
| `inv_ra` | tests | listed the shared temporary folder and deleted four leftovers of its own stopped runs there, unopened; one scratch file outside its folder, then deleted; the prefix missing on many small commands |
| `inv_ra` | review | three logs written next to those of the test author; the prefix missing on small commands |
| `inv_ra` | firmware | the prefix missing on three early reading commands; deleted two temporary folders of its own stopped runs |
| `inv_t3` | tests | took 105 minutes instead of 90; one log lay outside its folder for a while; a wildcard showed the last lines of another task's output, which were not used; the prefix missing on several commands |
| `inv_t3` | review | a third short simulation overlapped two others a few times; the prefix missing on a few small commands |
| `inv_t3` | firmware | stopped its first run of the tests by hand in the second test, because the program was very slow (the table counts runs that ended); listed the names of its own temporary folders and deleted one |
| `inv_cb` | firmware | listed the processes of the machine with their working folders and searched the build files in the temporary folders of its own runs, to find and delete what a stopped run had left |
