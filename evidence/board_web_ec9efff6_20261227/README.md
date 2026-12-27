# board_web_ec9efff6_20261227

**The registered test failed: 14 of 15 rows passed. What went wrong is listed below.** The chip was the submitted design in an FPGA, not silicon.

**The question.** Do the network stack of Linux, ping, curl and Chrome, all unchanged, accept a program of the chip as a web server, without one wrong byte?

**The chip's side.** [`web.pe`](tools/chip/web.pe), 886 words in one core, does everything from the bits of the serial line up to the page: UART, SLIP, IPv4, ping, TCP and HTTP. After the start nothing else speaks to the chip.

**The partner.** Everything on the PC is code of others, except one small script. It adds and removes the SLIP frame, writes down every packet, and turns single bits in the rows that ask for it.

**What counts.** The rows, their amounts and the rules were [registered](registration/PREREG_web.md) before the run. The judge says `WEB_JUDGE FAIL`; the verdict of the run is **FAIL**.

## What was counted

| Row | Bit rate | Amount | Packets to the chip | From the chip | With a turned bit | No room | Median / longest wait, ms | Verdict |
|---|---|---|---|---|---|---|---|---|
| `ping_921k` | 921,600 | 1,090 pings | 1,091 | 1,091 | 0 | 0 | 4.86 / 10.5 | PASS |
| `ping_3M` | 3,000,000 | 1,090 pings | 1,091 | 1,091 | 0 | 0 | 1.91 / 5.1 | PASS |
| `pages_921k` | 921,600 | 6,000 pages | 24,000 | 18,000 | 0 | 0 | 10.8 / 16 | PASS |
| `pages_2M` | 2,000,000 | 12,000 pages | 48,000 | 36,000 | 0 | 0 | 5.9 / 14 | PASS |
| `pages_3M` | 3,000,000 | 15,000 pages | 60,000 | 45,000 | 0 | 0 | 3.9 / 10 | PASS |
| `eight_3M` | 3,000,000 | 12,000 pages | 48,128 | 36,000 | 0 | 128 | 6.9 / 2059 | PASS |
| `broken_3M` | 3,000,000 | 2,400 pages | 10,075 | 7,199 | 630 | 1 | 3.9 / 2090 | FAIL |
| `chrome_921k` | 921,600 | Chrome | 24 | 16 | 0 | 0 | - | PASS |
| `chrome_2M` | 2,000,000 | Chrome | 24 | 16 | 0 | 0 | - | PASS |
| `chrome_3M` | 3,000,000 | Chrome | 24 | 16 | 0 | 0 | - | PASS |

- **Every packet** from the chip was compared, byte for byte, with the answer that a second description of the rules gives ([`web_model.py`](tools/web_model.py)).
- **Every page** from curl was compared in the same way. In the rows with several clients some requests ask for a page that is not there; the right answer is then a short 404, and it is counted here too. The page shows the number of the visit, counted in the chip, and this number went up by one from page to page.
- **With a turned bit**: the script turned one bit in some packets to the chip. The chip must not answer them, and Linux sends them again.
- **No room**: the chip keeps about four requests. When more come at once it drops them, and Linux sends them again.
- **Chrome** opened the page in a window and clicked the link that sets a pin of the chip ([before](run/chrome_1.png), [after](run/chrome_2.png)).

## The controls

In a control the chip runs a copy of the program with one planted mistake. Linux has to refuse the first four; the judge has to find the last one.

| Row | The mistake | Result |
|---|---|---|
| `ctl_ipsum` | the header checksum of every answer is wrong by one | noticed |
| `ctl_tcpsum` | the TCP checksum of every answer is wrong by one | noticed |
| `ctl_ack` | the acknowledgment number of every answer is one too high (with the right checksum for it) | noticed |
| `ctl_char` | one character of the page is wrong, after its checksum has been made | noticed |
| `ctl_nocheck` | the program does not look at the TCP checksum of the packets that it gets | noticed |

## What did not pass

- `broken_3M`: 2 packets got no answer, the chip counted only 1 without room

### What we found afterwards

The verdict stays FAIL. The registration asks for an answer to every packet that needs one, and the record lacks one. This is what we found afterwards.

The packet without an answer is the last one of the recording of `broken_3M`. It closes the last connection. Linux sent it three times, because our script had turned a bit in the first two copies. The third copy came 0.6 seconds after the last curl had ended. At that time our script `pc/slip_tun.py` had already been told to stop. It still sent the packet, and then ended without waiting for the answer.

The chip had received the packet. There were 7,201 right packets on the line; the chip counted 7,200 as right and 1 without room.

We sent the last packets of the recording, byte for byte, to the simulated chip. It answered all that need an answer, the last one too. With the registered script the simulated chip's answer to that packet was missing from the record in 2 of 2 trials. With a corrected script it was there in 2 of 2 trials (`cause/`).

That the chip on the board sent this answer is likely, not proved: nothing recorded it. All 2,400 pages of this row reached curl right, and all 7,199 recorded answers are right.

## What ran on the board before

These runs came before the registration. No number of theirs is used for a claim.

| Folder in `development/` | Rows that passed |
|---|---|
| `web_dev_ec9efff6_20261227_1714` | 13 of 13 |

## What this run does not show

- One PC, one kernel, one serial converter and one FPGA were used.
- This is not a full TCP. The chip keeps no table of connections, its first sequence number is the client's own (RFC 9293 does not allow that), it never sends again by itself, and it closes after one answer. A bare ACK to a closed port gets no reset.
- A repeated request keeps its visit number only while it is among the last 32.
- The bits were turned before the packets went to the serial line. Errors on the wire itself were not made.
- The pin that the page sets does not leave the FPGA in this build; its level was read from a register.

## How it was done

- The time stamp of the [registration](registration/PREREG_web.md) was made at 17:25:50 on 2026-12-27; the bit was loaded at 17:45 and the judge spoke at 17:54 (KST). Not the only run (not copied here: web_ec9efff6_20261227_1915).
- The same scripts ran before with the simulated chip and the same Linux ([the judge's lines](simulation/judge_sim.txt), [notes, with what failed](simulation/notes.txt)).
- The judge run again on this copy prints the same lines ([`rerun/judge.txt`](rerun/judge.txt)). 17 of 17 files of the registration are the ones that ran ([check](registration/check.txt)).

Count again, in this folder: `mkdir /tmp/web && tar xJf run/records.tar.xz -C /tmp/web && cp run/plan.tsv run/images_web.json /tmp/web && python3 tools/judge_web.py /tmp/web`. The archive holds the pcap file of every row, which Wireshark opens. Addresses, home folders and serial numbers in text files were replaced (`redactions.tsv`; `original_files.sha256` has the hashes from before). The bit is not copied (`bitstream.sha256`).
