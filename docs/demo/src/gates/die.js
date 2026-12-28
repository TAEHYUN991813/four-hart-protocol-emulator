// 배치 그림: 모든 셀을 실제 크기와 자리로 그리고, 출력이 바뀐 셀을 밝히며, 확대·이동하고, 누른 곳의 셀을 찾음
"use strict";
const COLOR = { core0: [31, 111, 208], pblock0: [232, 89, 12], core1: [88, 166, 245], pblock1: [245, 159, 91], delay: [106, 76, 226], capture: [0, 184, 148], launcher: [214, 0, 0], rest: [138, 138, 138], clock: [240, 200, 30], none: [70, 74, 80] };
const MEMORIES = { "u_prog.u_sram": "Program memory core 0", "u_shm.u_sram.u_sram": "Shared memory core 0", "u_capmem.u_sram": "Capture memory", "u_shm1.u_sram.u_sram": "Shared memory core 1", "u_prog1.u_sram": "Program memory core 1" };

// The picture is computed pixel by pixel into two buffers: base has the cells at rest, frame has them with their light.
function makeDie(canvas, t) {
  const [WIDE, HIGH] = t.die, SITE = t.site, ROW = t.row, ctx = canvas.getContext("2d"), n = t.n, STEPS = 32, STILL = 0xff130e0b;
  const width = Uint8Array.from(t.kind, k => t.kinds[k][3]), heat = new Float32Array(n), seen = new Uint32Array(n);
  const sites = Math.ceil(WIDE / SITE), rows = Math.ceil(HIGH / ROW), place = new Uint16Array(sites * rows);      // which cell stands here (number + 1)
  for (let c = 0; c < n; c++) if (width[c]) place.fill(c + 1, t.y[c] * sites + t.x[c], t.y[c] * sites + t.x[c] + width[c]);
  const fillers = [];                                         // [site, row, width]: between two cells always the widest filler that fits
  for (const [a, b, r0, r1] of t.spans) for (let r = r0; r <= r1; r++) for (let x = a; x < b;) {
    if (place[r * sites + x]) { x += width[place[r * sites + x] - 1]; continue; }
    let gap = 1;
    while (x + gap < b && !place[r * sites + x + gap]) gap++;
    while (gap) { const w = t.fill.find(f => f[1] <= gap)[1]; fillers.push([x, r, w]); x += w; gap -= w; }
  }
  const mix = (a, b, f) => a.map((v, i) => Math.round(v + (b[i] - v) * f)), rgba = c => 0xff000000 | c[2] << 16 | c[1] << 8 | c[0], BACK = [11, 14, 19], WHITE = [255, 255, 255];
  const REST = [[.2, .32], [.44, .66]];                       // how much color a cell has at rest: [logic, flip-flop] while the chip runs, and before
  const ramp = t.blocks.map(b => new Uint32Array(STEPS).map((_, k) => {      // the light: the color of the block, then almost white
    const f = k / (STEPS - 1);
    return rgba(f < .5 ? mix(mix(BACK, COLOR[b], .45), COLOR[b], f / .5) : mix(COLOR[b], WHITE, (f - .5) / .5 * .85));
  })), quiet = REST.map(l => l.map(f => t.blocks.map(b => rgba(mix(BACK, COLOR[b], f))))), FILLER = rgba([18, 22, 28]), DIM = rgba([30, 34, 40]);
  let W = 0, H = 0, image, base, frame, view = { x: 0, y: 0, zoom: 1 }, only = null, chosen = null, broken = null, mems = [], dirty = true, bright = true;

  const scale = () => W / WIDE * view.zoom, X = v => (v - view.x) * scale(), Y = v => H - (v - view.y) * scale();
  function box(to, x, y, w, h, color) {                       // a rectangle in nm; at least one pixel, and a gap to the next one if there is room
    const s = scale(), x0 = Math.round((x - view.x) * s), y1 = Math.round(H - (y - view.y) * s);
    let a = x0, b = Math.round((x + w - view.x) * s), c = Math.round(H - (y + h - view.y) * s), d = y1;
    if (b - a > 3) b--;
    if (d - c > 4) d--;
    if (b <= a) b = a + 1;
    if (d <= c) d = c + 1;
    a = Math.max(a, 0); b = Math.min(b, W); c = Math.max(c, 0); d = Math.min(d, H);
    for (let r = c; r < d; r++) to.fill(color, r * W + a, r * W + b);
  }
  const cell = (to, c, color) => box(to, t.x[c] * SITE, t.y[c] * ROW, width[c] * SITE, ROW, color);
  function inside() {                                         // the part of the die that is in view, in nm
    const s = scale();
    return [view.x, view.y, view.x + W / s, view.y + H / s];
  }
  function rest() {                                           // the picture without light
    base.fill(STILL);
    const [a, b, c, d] = inside(), near = scale() * SITE > 1.4;
    if (near) { for (const [x, r, w] of fillers) if (r * ROW < d && (r + 1) * ROW > b && x * SITE < c && (x + w) * SITE > a) box(base, x * SITE, r * ROW, w * SITE, ROW, FILLER); }
    else for (const [x0, x1, r0, r1] of t.spans) box(base, x0 * SITE, r0 * ROW, (x1 - x0) * SITE, (r1 - r0 + 1) * ROW, FILLER);
    for (let i = 0; i < n; i++) if (width[i] && t.y[i] * ROW < d && (t.y[i] + 1) * ROW > b && t.x[i] * SITE < c && (t.x[i] + width[i]) * SITE > a)
      cell(base, i, only !== null && t.block[i] !== only ? DIM : quiet[+bright][t.isFF[i]][t.block[i]]);
    dirty = false;
  }
  function paint() {
    if (!W) return;
    if (dirty) rest();
    frame.set(base);
    const small = scale() * ROW < 9, more = small ? .8 / scale() : 0;       // seen from far away a lit cell gets a little wider
    for (let c = 0; c < n; c++) if (heat[c] > .04 && width[c] && (only === null || t.block[c] === only)) {
      const color = ramp[t.block[c]][Math.min(STEPS - 1, heat[c] * STEPS | 0)];
      if (small && c < t.first.tree) box(frame, t.x[c] * SITE - more, t.y[c] * ROW - more, width[c] * SITE + 2 * more, ROW + 2 * more, color); else cell(frame, c, color);
    }
    if (broken) cell(frame, broken[0], 0xff3040ff);
    ctx.putImageData(image, 0, 0);
    const px = W / canvas.clientWidth, s = scale();
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    for (const m of t.mems) {
      const [x, y, w, h] = m.at, k = mems.find(e => e.name === m.name), on = k ? k.heat : 0, a = X(x), b = Y(y + h), size = Math.min(15 * px * Math.sqrt(view.zoom), w * s / 8.5);
      ctx.fillStyle = `rgb(${mix([48, 41, 33], [255, 230, 204], on * .3)})`; ctx.fillRect(a, b, w * s, h * s);
      ctx.lineWidth = 1.5 * px; ctx.strokeStyle = `rgb(${mix([170, 146, 120], [255, 240, 220], on)})`; ctx.strokeRect(a, b, w * s, h * s);
      ctx.fillStyle = "#ffe6cc"; ctx.font = `700 ${size}px Arial,Helvetica,sans-serif`;
      const parts = MEMORIES[m.name].split(" ").reduce((l, v) => { if (l.length && (l[l.length - 1] + v).length < 9) l[l.length - 1] += " " + v; else l.push(v); return l; }, []);
      parts.forEach((p, i) => ctx.fillText(p, a + w * s / 2, b + h * s / 2 + (i - (parts.length - 1) / 2) * size * 1.25));
    }
    if (s * ROW > 15 * px) {                                  // close enough to read the kind of a cell
      const [a, b, c, d] = inside();
      ctx.font = `${Math.min(13 * px, s * ROW * .5)}px Arial,Helvetica,sans-serif`; ctx.fillStyle = "#fff";
      for (let i = 0; i < n; i++) if (width[i] && t.y[i] * ROW < d && (t.y[i] + 1) * ROW > b && t.x[i] * SITE < c && (t.x[i] + width[i]) * SITE > a) {
        const label = t.isFF[i] ? "flip-flop" : t.kinds[t.kind[i]][0].replace(/_\d+$/, "").replace("dlygate4sd3", "delay");
        if (ctx.measureText(label).width < width[i] * SITE * s - 4) ctx.fillText(label, X((t.x[i] + width[i] / 2) * SITE), Y((t.y[i] + .5) * ROW));
      }
    }
    const ring = (c, color) => {
      const w = width[c] * SITE * s, r = Math.max(9 * px, Math.min(w, 200 * px) * .62), x = X(t.x[c] * SITE) + w / 2, y = Y((t.y[c] + .5) * ROW);
      for (const [l, k] of [[5, "#0b0e13"], [2.5, color]]) { ctx.lineWidth = l * px; ctx.strokeStyle = k; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.stroke(); }
    };
    if (chosen !== null && !(broken && broken[0] === chosen)) ring(chosen, "#ffffff");
    if (broken) ring(broken[0], "#ff5b50");
  }
  function size() {
    const w = Math.round(canvas.clientWidth * Math.min(3, Math.max(1.5, devicePixelRatio || 1)));
    if (!w || w === W) return;
    W = canvas.width = w; H = canvas.height = Math.round(w * HIGH / WIDE);
    image = ctx.createImageData(W, H); frame = new Uint32Array(image.data.buffer); base = new Uint32Array(frame.length);
    dirty = true; paint();
  }
  function move(x, y, zoom) {                                 // the corner of the view; it never leaves the die
    const z = Math.min(40, Math.max(1, zoom));
    view = { zoom: z, x: Math.min(WIDE - WIDE / z, Math.max(0, x)), y: Math.min(HIGH - HIGH / z, Math.max(0, y)) };
    canvas.classList.toggle("near", z > 1);
    dirty = true;
  }
  function at(px, py) {                                       // the logic cell at a point of the canvas (0 to 1), or the nearest one a few pixels away
    const s = scale(), x = Math.floor((view.x + px * W / s) / SITE), y = Math.floor((view.y + (1 - py) * H / s) / ROW), reach = 8 * W / canvas.clientWidth / s;
    let best = null, d = Infinity;
    for (let r = Math.max(0, y - Math.ceil(reach / ROW)); r <= Math.min(rows - 1, y + Math.ceil(reach / ROW)); r++)
      for (let k = Math.max(0, x - Math.ceil(reach / SITE)); k <= Math.min(sites - 1, x + Math.ceil(reach / SITE)); k++) {
        const c = place[r * sites + k] - 1, e = Math.hypot((k - x) * SITE, (r - y) * ROW);
        if (c >= 0 && t.truthful[c] && e < d) { d = e; best = c; }
      }
    return best;
  }
  t.truthful = Uint8Array.from({ length: n }, (_, c) => t.pin[c + 1] > t.pin[c] ? 1 : 0);      // cells with inputs: not the constants and the antenna cells
  return {
    size, paint, at, heat, width,
    memory(px, py) {                                          // the name of the memory at a point of the canvas, or ""
      const x = view.x + px * W / scale(), y = view.y + (1 - py) * H / scale(), m = t.mems.find(e => x >= e.at[0] && x <= e.at[0] + e.at[2] && y >= e.at[1] && y <= e.at[1] + e.at[3]);
      return m ? MEMORIES[m.name] : "";
    },
    zoom(f, px = .5, py = .5) { const s = scale(), x = view.x + px * W / s, y = view.y + (1 - py) * H / s, z = Math.min(40, Math.max(1, view.zoom * f)), q = W / WIDE * z; move(x - px * W / q, y - (1 - py) * H / q, z); paint(); },
    pan(dx, dy) { const s = scale(); move(view.x - dx * W / s, view.y + dy * H / s, view.zoom); paint(); },
    all() { move(0, 0, 1); paint(); },
    show(c, zoom) { const z = zoom || view.zoom, w = WIDE / z, h = HIGH / z, x = (t.x[c] + width[c] / 2) * SITE, y = (t.y[c] + .5) * ROW; if (zoom || x < view.x || x > view.x + w || y < view.y || y > view.y + h) move(x - w / 2, y - h / 2, z); paint(); },
    get zoomed() { return view.zoom; },
    set only(b) { only = b; dirty = true; paint(); },
    set bright(b) { if (b !== bright) { bright = b; dirty = true; } },
    set chosen(c) { chosen = c; },
    set broken(b) { broken = b; },
    neighbor(c, dx, dy) {                                     // the next logic cell to the side, or the nearest one in the next rows
      if (c === null) return at(.5, .3);
      let x = t.x[c] + (width[c] >> 1), y = t.y[c];
      if (dx) { for (x = dx > 0 ? t.x[c] + width[c] : t.x[c] - 1; x >= 0 && x < sites; x += dx) { const k = place[y * sites + x] - 1; if (k >= 0 && t.truthful[k]) return k; } return c; }
      for (y += dy; y >= 0 && y < rows; y += dy) for (let d = 0; d < 60; d++) for (const q of [x + d, x - d]) { const k = q >= 0 && q < sites ? place[y * sites + q] - 1 : -1; if (k >= 0 && t.truthful[k]) return k; }
      return c;
    },
    // The light after some clocks. A cell that switched is lit, more if it switched more often; then the light fades.
    light(gates, clocks, fade) {
      let cells = 0, sum = 0;
      for (let c = 0; c < n; c++) {
        const now = c < t.first.tree ? gates.count[c] : gates.changes(c), d = now - seen[c];
        seen[c] = now;
        const h = d > 0 ? .45 + .55 * Math.min(1, d / clocks) : 0;
        heat[c] = c >= t.first.tree ? h * .3 : Math.max(h, heat[c] * fade);
        if (d > 0 && c < t.first.tree) { cells++; sum += d; }
      }
      mems = gates.mems.map((m, i) => { const k = m.reads + m.writes, was = mems[i] || { sum: 0, heat: 0 }; return { name: m.m.name, sum: k, heat: k > was.sum ? 1 : was.heat * fade }; });
      return [cells, sum];
    },
    dark() { heat.fill(0); seen.fill(0); mems = []; },
  };
}
const TABLES = readGates(GATES), DIE = typeof document === "undefined" ? null : makeDie(document.getElementById("die"), TABLES);
if (DIE) DIE.size();
