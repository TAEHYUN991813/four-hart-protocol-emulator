# demo_protocols_8c316b21_20261227

The page [`docs/demo/protocols.html`](../../docs/demo/protocols.html) runs 48 protocols in a browser ([what is in it](../../docs/demo/README.md#see-48-protocols)). This folder is its test. It checks the page; no claim about the chip rests on it.

| Question | Result |
|---|---|
| Does the chip model in the page give the outputs that the Verilog gave? | **48 of 48 protocols**: the 24 output bits at every half clock, 30,320,849 clocks, 253,252 changes of an output ([result.tsv](result.tsv)) |
| Does the page notice a wrong program? | **48 of 48**: with one bit of the program flipped, each run differs from its recording ([test_final_files.txt](test_final_files.txt)) |
| Are the boxes under the pins what sigrok reads from the model's own pins? | **48 of 48**: sigrok-cli 0.7.2 read the pins that the model gave and returned the 5,685 boxes of the page ([sigrok_reads_the_model.txt](sigrok_reads_the_model.txt)) |

The recordings were made with Verilator 5.053 from the tests of this repository ([`record.sh`](../../docs/demo/src/protocols/record.sh), [`make.js`](../../docs/demo/src/protocols/make.js)). The first two checks can be made again from a clone, with nothing but node; it takes about seven minutes on one core, and the last line ends with `PASS`:

```sh
node docs/demo/src/protocols/test.js
```

With `sigrok-cli` 0.7.2 installed, `--sigrok` adds the third.

- The first two checks ran on `protocols.html` with the SHA-256 `3505f7c902aa8643efaa42382cb3badd4ded8a643baf0cc69a82c7aa649137a4`, 2026-12-27, in four parts at the same time. After a link to the fourth page was added to its last line (SHA-256 `13f61a323bf50d802c2f31b756c06fcd2e609ce26ae5bb84f708aa52f4a09a67`), both ran again on 2026-12-28 with the same result for all 48.
- The third ran before the texts of two protocols and one first view were changed. The chip, the programs and the recordings were the same.
- The page was also run in Chrome: all 48 gave the recorded outputs. In Firefox three were tried. Safari and phones were not.
- The other side of the wires is a recording. It does not react to what happens in the browser.
- Delays inside a clock are not in the model ([more](../demo_model_8c316b21_20261225/summary.md#what-it-does-not-show)).
