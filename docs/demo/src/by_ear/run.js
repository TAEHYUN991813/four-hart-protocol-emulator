// 쪽 뒤에서 도는 한 판: 장치의 여덟 메시지를 칩에 들려주고, 배운 규칙으로 만든 프로그램을 같은 칩에 실어 말하기와 알아듣기를 시킴 (examples/by_ear/run.py 를 한 메시지씩 하도록 옮김)
// SPDX-License-Identifier: Apache-2.0
"use strict";
// One chip, one device, one lesson: the way of examples/by_ear/run.py, one message at a time. In the page it runs in a worker.
// tell(what) is called with every step: heard, learned, spoke, understood.
function makeRun(model, assemble, tell) {
  const rng = seed => () => {                                 // the jitter of the device: numbers from 0 to below 1
    seed = seed + 0x6D2B79F5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 2 ** 32;
  };
  const chip = makeEar(model, assemble);
  let set, slot, random, jitter, gap;
  const rest = () => Object.entries(Device.rest(set)).map(([pin, level]) => [chip.now(), +pin, level]);
  // the changes of single pins since the last call, and the levels before them
  function wires() {
    const log = chip.log.splice(0, chip.log.length - 1), all = [...log, chip.log[0]], changes = [];
    all.slice(1).forEach(([t, now], i) => { for (let pin = 0; pin < 8; pin++) if ((now ^ all[i][1]) >> pin & 1) changes.push([t, pin, now >> pin & 1]); });
    return { levels: all[0][1], changes };
  }
  // what the record of the chip says about the wires: [t in ns, pin, level], the first change at 0
  function rebuilt({ entries, trigger, prescale }) {
    const changes = [], levels = entries[trigger ? trigger - 1 : entries.length - 1][0];
    let t = 0, last = levels;
    entries.slice(trigger === null ? entries.length : trigger).forEach(([pins, dt], i) => {
      const filler = dt === 255 && pins === last;
      if (i) t += (filler ? 256 * 2 ** prescale : dt * 2 ** prescale + 1) * 20;
      for (let pin = 0; pin < 8; pin++) if ((pins ^ last) >> pin & 1) changes.push([t, pin, pins >> pin & 1]);
      last = pins;
    });
    return { levels, changes };
  }
  return {
    chip,
    lesson(sheet, payloads, { seed, jitter: j, gap: g }) {
      set = sheet; slot = sheet.slot_ns; random = rng(seed); jitter = j; gap = g;
      const times = payloads.map(() => 0);
      chip.device(rest()); chip.wait(45 * slot);
      const hear = (i, prescale) => {
        if (times[i]++ === 4) throw new Error(`message ${i} was already sent four times`);
        chip.listen(prescale);
        const { changes, end } = Device.send(set, payloads[i], chip.now() + slot, random, jitter);
        chip.device(changes);
        chip.until(end + gap * slot);
        const record = chip.heard(prescale);
        tell({ step: "heard", i, prescale, ...rebuilt(record) });
        return record;
      };
      const { sheet: found, notes } = Learn.learn(hear, payloads);
      const words = found && chip.load(Program.speak(found), Program.understand(found), 0);
      tell({ step: "learned", sheet: found, notes, words, clocks: chip.clocks });
      return found;
    },
    speak(payload) {                                          // the chip says it, the device reads and judges it
      chip.device(set.pins.map(pin => [chip.now(), pin, null]));
      chip.run(3); chip.wait(45 * slot); wires();
      chip.send([payload.length, ...payload]);
      const answer = chip.get(1, 0, (Device.message(set, payload).slots + 200) * slot + 1e6);
      chip.wait(2 * slot);
      const { levels, changes } = wires(), got = Device.read(set, changes, levels), { ok, why, off } = Device.judge(set, payload, changes, levels);
      const said = { step: "spoke", payload, levels, changes, read: got.payload, ok: ok && answer[0] === payload.length, why, off };
      tell(said);
      return said;
    },
    understand(payload, damage) {                             // the device says it, the chip answers: status, n, n bytes (status 0 = right, 1 = damaged, 2 = not a message)
      chip.run(0); chip.device(rest()); chip.run(12); chip.wait(45 * slot); wires();
      const { changes, end } = Device.send(set, payload, chip.now() + slot, random, jitter, damage);
      chip.device(changes); chip.until(end);
      const said = chip.get(2, 1, 200 * slot + 1e6);
      if (said.length === 2) said.push(...chip.get(said[1], 1));
      const heard = { step: "understood", payload, damage, ...wires(), said };
      chip.wait(gap * slot);
      tell(heard);
      return heard;
    },
  };
}
// the protocol that the page shows first, and the payloads of its lesson
const FIRST = {
  sheet: { pins: [3], idle: 1, slot_ns: 1030, head: [0x5A], length: "none", mask: 0xAE, check: { kind: "crc8", cover: "all", poly: 0x9B, init: 0xC6, mirror: false, xorout: 0 }, order: "lsb", parity: "none", stuff: "none", code: "halves", start: [1, 1, 1, 1, 1, 1, 3, 2], tail: 2, one: "10" },
  lesson: ["C41D77", "5F", "0A8E3391F2607BD415", "E8264C", "93B1", "7042D6190F", "2BFE58A7613C", "D90537"].map(x => x.match(/../g).map(b => parseInt(b, 16))), seed: 1,
};
if (typeof importScripts === "function") {                    // the worker of the page
  let run;
  onmessage = ({ data: { job, args } }) => {
    try {
      run ||= makeRun(makeChip(), assemble, postMessage);
      run[job](...args);
    } catch (e) { postMessage({ step: "failed", why: e.message }); }
  };
}
