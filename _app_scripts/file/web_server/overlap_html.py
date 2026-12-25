"""Overlap on the player page (shared parts in party_html).

The anime up now, and the board to tap: the same rings and the same cover places as the screen (the packing below
matches overlap_stage's), each area lit when you hover it, yours in blue, the answer in green. Tapping a cover shows
its details; while an anime is up, a tap anywhere on the board places it there.

Beside the board (under it on a phone): your notes and solve. Each ring lists its possible rules: tap one to strike it
out, and the dropdown under it offers only the ones left. Lock in a solve once every ring has a guess; it can change or
be taken back until time's up. Notes stay on this device. Then the board's anime, listed by area, with their details.

Views carry the board as "id:area" strings; the page keeps each anime's details from the answer that placed it, and
asks the server ('party_card_info') only for ones it missed, such as a new set's clues.
"""

HTML = r"""
<style>
  #overlap { --ov-title: #f6be28; --ov-year: #46a0ff; --ov-tag: #f660aa; --ov-green: #3cc85a; --ov-red: #e24040;
    --ov-blue: #3a7abf }
  #overlap .ov-workspace { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; align-items: start; margin: 0 0 14px }
  #overlap .ov-shortcuts { position: sticky; top: 8px; z-index: 2; grid-column: 1 / -1; display: flex;
    justify-content: center; gap: 8px; padding: 4px 8px; background: #1a1a1a; border: 1px solid #333; border-radius: 8px }
  #overlap .ov-shortcuts .pp-seat-btn { min-height: 44px }
  #overlap :is(.ov-main, .ov-notes) { scroll-margin-top: 66px }
  @container party-content (width < 760px) {
    #overlap .ov-workspace[data-rules="true"] .ov-side { grid-row: 2 }
  }
  @container party-content (min-width: 760px) {
    #overlap .ov-workspace { grid-template-columns: minmax(0, 1fr) minmax(300px, 1fr) }
    #overlap .ov-side { position: sticky; top: 66px }
  }
  @media (min-width: 761px) {
    #question-box.party-active:has(#overlap:not([hidden]) .ov-workspace:not([hidden])) { max-width: 1160px }
  }
  #overlap .ov-box { background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 10px; padding: 12px }
  #overlap .ov-current { display: flex; gap: 12px; align-items: center; margin: 0 0 10px }
  #overlap .ov-cover { position: relative; flex: none; width: 56px; border: 2px solid #444; border-radius: 7px; overflow: hidden;
    background: #000; cursor: zoom-in }
  #overlap .ov-cover img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain }
  #overlap .ov-cover .pp-zoom-btn { width: 24px; height: 24px; right: 3px; top: 3px }
  #overlap .ov-current-title { font-size: 1.1em; font-weight: 700; line-height: 1.3; overflow-wrap: anywhere }
  #overlap .ov-current-sub { margin-top: 4px; color: #aaa; font-size: .9em; line-height: 1.45 }
  #overlap .ov-current-sub strong { color: #fff }
  #overlap .ov-verdict { display: inline-block; margin-left: 4px; padding: 0 6px; border-radius: 4px; font-weight: 800; color: #000 }
  #overlap .ov-board { display: block; width: min(100%, max(310px, calc((100dvh - 395px) * 1.389))); height: auto;
    margin-inline: auto; border-radius: 8px; background: #0b0b0d; touch-action: manipulation;
    user-select: none; -webkit-user-select: none }
  #overlap .ov-board[data-picking="true"] { cursor: pointer }
  #overlap .ov-area { fill: transparent; transition: fill .12s }
  #overlap .ov-area[data-hover="true"] { fill: rgba(255, 255, 255, .1) }
  #overlap .ov-area[data-mine="true"] { fill: rgba(58, 122, 191, .45) }
  #overlap .ov-area[data-wrong="true"] { fill: rgba(226, 64, 64, .32) }
  #overlap .ov-area[data-truth="true"] { fill: rgba(60, 200, 90, .42) }
  #overlap .ov-ring { fill: none; stroke-width: 7 }
  #overlap .ov-ring-edge { fill: none; stroke: #000; stroke-width: 12; stroke-opacity: .9 }
  #overlap .ov-label-text { font: 800 27px 'Segoe UI', sans-serif; fill: #000; pointer-events: none }
  #overlap .ov-outside { font: 800 24px 'Segoe UI', sans-serif; fill: #8a8f99; letter-spacing: 1px; pointer-events: none }
  #overlap .ov-mark-text { font: 800 26px 'Segoe UI', sans-serif; fill: #fff; pointer-events: none }
  #overlap .ov-cover-frame { fill: none; stroke: #ddd; stroke-width: 2 }
  #overlap .ov-cover-frame[data-clue="true"] { stroke: #9aa0aa; stroke-dasharray: 7 5; stroke-width: 3 }
  #overlap .ov-cover-frame[data-new="true"] { stroke: var(--ov-green); stroke-width: 6; stroke-dasharray: none }
  #overlap .ov-cover-frame[data-shown="true"] { stroke: #fff; stroke-width: 6; stroke-dasharray: none }
  #overlap .ov-pick { margin: 8px 0 0; color: #ddd; font-size: .92em; line-height: 1.45 }
  #overlap .ov-pick:empty { display: none }
  #overlap .ov-picks { display: flex; flex-wrap: wrap; gap: 6px 10px; margin: 8px 0 0; font-size: .88em; color: #bbb }
  #overlap .ov-picks:empty { display: none }
  #overlap .ov-picks > span { display: inline-flex; align-items: center; gap: 4px }
  #overlap .ov-picks .ov-right { color: var(--ov-green); font-weight: 800 }
  #overlap .ov-detail { display: grid; grid-template-columns: 58px minmax(0, 1fr); gap: 10px; margin: 10px 0 0; padding: 10px;
    background: #141416; border: 1px solid #2c2c30; border-radius: 8px }
  #overlap .ov-detail img { width: 58px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000; cursor: zoom-in }
  #overlap .ov-detail-title { font-weight: 700; line-height: 1.3; overflow-wrap: anywhere }
  #overlap .ov-detail-meta { margin-top: 3px; color: #aaa; font-size: .88em }
  #overlap .ov-tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px }
  #overlap .ov-tags span { padding: 1px 7px; border: 1px solid #3a3f4a; border-radius: 4px; color: #d6d9e0; font-size: .8em }
  #overlap .ov-notes h3 { display: flex; justify-content: space-between; gap: 8px; align-items: baseline }
  #overlap .ov-notes h3 small { color: #777; font-size: .9em; letter-spacing: 0; text-transform: none; font-weight: 400 }
  #overlap .ov-note-ring { padding: 10px 0; border-top: 1px solid #2a2a2a }
  #overlap .ov-note-ring:first-of-type { border-top: 0; padding-top: 2px }
  #overlap .ov-ring-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin: 0 0 7px }
  #overlap .ov-chip { display: inline-block; padding: 2px 8px; border-radius: 4px; background: var(--ring); color: #000;
    font-size: .78em; font-weight: 800; letter-spacing: .06em; box-shadow: 0 0 0 1px #000 }
  #overlap .ov-left { color: #888; font-size: .82em }
  #overlap .ov-revealed-rule { margin: 0; color: #f0f0f0; font-weight: 700 }
  #overlap .ov-options { display: flex; flex-wrap: wrap; gap: 5px }
  #overlap .ov-option { padding: 5px 9px; border: 1px solid #3a3f4a; border-radius: 14px; background: #22252c; color: #e8e8ea;
    font: inherit; font-size: .84em; line-height: 1.25; text-align: left; cursor: pointer; transition: background .12s, opacity .12s }
  #overlap .ov-option:hover:not(:disabled) { border-color: #6a7080 }
  #overlap .ov-option[aria-pressed="true"] { background: transparent; color: #6c6f78; text-decoration: line-through;
    border-style: dashed; opacity: .75 }
  #overlap .ov-option[data-guess="true"] { border-color: var(--ring); box-shadow: inset 0 0 0 1px var(--ring) }
  #overlap .ov-guess { display: flex; align-items: center; gap: 8px; margin: 8px 0 0; color: #aaa; font-size: .85em }
  #overlap .ov-guess select { flex: 1; min-width: 0; padding: 7px 8px; background: #222; color: #fff; border: 1px solid #444;
    border-radius: 6px; font: inherit; font-size: 1.05em }
  #overlap .ov-guess select:focus { outline: none; border-color: var(--ov-blue) }
  #overlap .ov-mark { display: inline-grid; place-items: center; width: 1.35em; height: 1.35em; border-radius: 4px; color: #000;
    font-weight: 900; font-size: .85em }
  #overlap .ov-mark[data-right="true"] { background: var(--ov-green) }
  #overlap .ov-mark[data-right="false"] { background: var(--ov-red) }
  #overlap .ov-solve { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 12px 0 0; border-top: 1px solid #2a2a2a }
  #overlap .ov-lock { flex: 1 1 12em; min-height: 44px; padding: 8px 14px; border: 0; border-radius: 8px; background: #2e8a46;
    color: #fff; font: inherit; font-weight: 700; cursor: pointer }
  #overlap .ov-lock:hover:not(:disabled) { background: #36a052 }
  #overlap .ov-lock:disabled { background: #2a2d33; color: #8a8d94; cursor: default }
  #overlap .ov-lock[data-locked="true"]:disabled { background: #16301c; color: var(--ov-green); box-shadow: inset 0 0 0 2px var(--ov-green) }
  #overlap .ov-solve-note { flex-basis: 100%; margin: 0; color: #aaa; font-size: .86em; line-height: 1.45 }
  #overlap .ov-solve-note:empty { display: none }
  #overlap .ov-solves { list-style: none; margin: 10px 0 0; padding: 0; display: grid; gap: 6px; font-size: .88em }
  #overlap .ov-solves li { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px }
  #overlap .ov-solves .ov-guessed { color: #bbb }
  #overlap .ov-list summary { cursor: pointer; color: #889; font-size: .82em; font-weight: 700; letter-spacing: .07em;
    text-transform: uppercase }
  #overlap .ov-group { margin: 10px 0 0 }
  #overlap .ov-group h4 { margin: 0 0 6px; color: #ccc; font-size: .82em; letter-spacing: .05em; text-transform: uppercase }
  #overlap .ov-group ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px }
  #overlap .ov-row { display: grid; grid-template-columns: 34px minmax(0, 1fr); gap: 8px; align-items: start; cursor: pointer }
  #overlap .ov-row img { width: 34px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 3px; background: #000 }
  #overlap .ov-row[data-shown="true"] .ov-row-title { color: #fff; text-decoration: underline }
  #overlap .ov-row-title { color: #ddd; font-size: .88em; font-weight: 700; line-height: 1.3; overflow-wrap: anywhere }
  #overlap .ov-row-meta { color: #999; font-size: .8em }
  #overlap .ov-rules-list { margin: 0; padding-left: 1.4em }
</style>
<section id="overlap" class="party-panel" hidden aria-label="Overlap">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Overlap</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol>
      <li>Each ring hides a <strong>rule</strong>: about the <strong>title</strong>, the <strong>year</strong> it aired, or its <strong>tags</strong>. Its difficulty is on its label.</li>
      <li>Each turn an <strong>anime</strong> comes up. Tap the <strong>area</strong> it goes in: inside every ring whose rule it fits, or <strong>Outside</strong>. Tap another area to change it until time’s up.</li>
      <li>Then it goes where it belongs, showing its <strong>year</strong> and <strong>tags</strong>, and stays on the board.</li>
      <li>In <strong>Notes and solve</strong>, tap a rule to strike it out once an anime rules it out. Think you know every rule? <strong>Lock in a solve</strong>: <strong>one try</strong> each set.</li>
    </ol>
    <h4>Scoring</h4>
    <ul class="ov-scoring"></ul>
  </div>
  <div class="ov-workspace" hidden>
    <nav class="ov-shortcuts" aria-label="Overlap navigation">
      <button type="button" class="pp-seat-btn" aria-controls="overlap-board">Board</button>
      <button type="button" class="pp-seat-btn ov-notes-link" aria-controls="overlap-notes">Notes &amp; solve</button>
    </nav>
    <div class="ov-main" id="overlap-board" tabindex="-1">
      <div class="ov-box">
        <div class="ov-current" hidden>
          <div class="ov-cover"><img alt=""></div>
          <div><div class="ov-current-title"></div><div class="ov-current-sub"></div></div>
        </div>
        <svg class="ov-board" viewBox="0 0 1000 720" role="img" aria-label="The board"></svg>
        <p class="ov-pick" role="status"></p>
        <div class="ov-picks"></div>
        <div class="ov-detail" hidden></div>
      </div>
    </div>
    <div class="ov-side">
      <section class="ov-box ov-notes" id="overlap-notes" tabindex="-1" aria-labelledby="overlap-notes-heading">
        <h3 id="overlap-notes-heading"><span>Notes and solve</span><small>Notes stay on this device</small></h3>
        <div class="ov-note-rings"></div>
        <div class="ov-solve">
          <button type="button" class="ov-lock">Lock in solve</button>
          <button type="button" class="pp-seat-btn ov-takeback" hidden>Take back</button>
          <p class="ov-solve-note"></p>
        </div>
        <ul class="ov-solves" hidden></ul>
      </section>
      <details class="ov-box ov-list" style="margin-top: 14px">
        <summary></summary>
        <div class="ov-groups"></div>
      </details>
    </div>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('overlap');
  const { chip, setText } = Party;
  const SVG = 'http://www.w3.org/2000/svg';
  const workspace = panel.querySelector('.ov-workspace');
  const current = panel.querySelector('.ov-current');
  const board = panel.querySelector('.ov-board');
  const pickLine = panel.querySelector('.ov-pick');
  const picksRow = panel.querySelector('.ov-picks');
  const detail = panel.querySelector('.ov-detail');
  const noteRings = panel.querySelector('.ov-note-rings');
  const notesLink = panel.querySelector('.ov-notes-link');
  const notesHeading = panel.querySelector('#overlap-notes-heading');
  const lock = panel.querySelector('.ov-lock');
  const takeBack = panel.querySelector('.ov-takeback');
  const solveNote = panel.querySelector('.ov-solve-note');
  const solvesList = panel.querySelector('.ov-solves');
  const list = panel.querySelector('.ov-list');
  const groups = panel.querySelector('.ov-groups');
  for (const button of panel.querySelectorAll('.ov-shortcuts button')) {
    const target = document.getElementById(button.getAttribute('aria-controls'));
    button.onclick = () => {
      target.focus({ preventScroll: true });
      target.scrollIntoView({ block: 'start' });
    };
  }

  // ── the board's geometry: the same as overlap_stage's, so covers sit where they do on the screen ──
  const W = 1000, H = 720;
  const GEOMETRY = {
    3: { circles: [[385, 268, 225], [615, 268, 225], [500, 455, 225]],
         middles: { 0: [78, 560], 1: [262, 205], 2: [738, 205], 3: [500, 132], 4: [500, 606], 5: [362, 452],
                    6: [638, 452], 7: [500, 336] },
         labels: [[14, 12, 'start'], [986, 12, 'end'], [986, 708, 'end']],
         reserved: [[0, 0, 262, 58], [738, 0, 1000, 58], [738, 662, 1000, 720], [0, 676, 178, 720]] },
    2: { circles: [[372, 382, 262], [628, 382, 262]],
         middles: { 0: [66, 380], 1: [232, 382], 2: [768, 382], 3: [500, 382] },
         labels: [[14, 12, 'start'], [986, 12, 'end']],
         reserved: [[0, 0, 262, 58], [738, 0, 1000, 58], [0, 676, 178, 720]] },
  };
  const SIZES = [124, 112, 100, 88, 80, 72, 64, 57, 51, 45, 40, 35, 31, 27];
  const STEP = 6, GAP = 5;
  const COLORS = { title: '#f6be28', year: '#46a0ff', tag: '#f660aa' };
  const NAMES = { title: 'Title', year: 'Year', tag: 'Tag' };
  const areaAt = (rings, x, y) => GEOMETRY[rings].circles.reduce((area, [cx, cy, r], ring) =>
    area | ((x - cx) ** 2 + (y - cy) ** 2 <= r * r ? 1 << ring : 0), 0);

  const slotCache = new Map();
  function slots(rings, size) {
    // Places for a cover this wide, wholly inside one area and clear of the labels, each area's nearest its middle
    // first and packed so none overlap (overlap_stage.slots).
    const key = rings + ':' + size;
    if (slotCache.has(key)) return slotCache.get(key);
    const geometry = GEOMETRY[rings];
    const w = size, h = Math.round(size / 0.7), inset = 2;
    const xs = [], ys = [];
    for (let x = 4; x <= W - 4 - w; x += STEP) xs.push(x);
    for (let y = 4; y <= H - 4 - h; y += STEP) ys.push(y);
    const points = [[Math.floor(w / 2), Math.floor(h / 2)], [inset, inset], [w - inset, inset], [inset, h - inset],
      [w - inset, h - inset], [Math.floor(w / 2), inset], [Math.floor(w / 2), h - inset], [inset, Math.floor(h / 2)],
      [w - inset, Math.floor(h / 2)]];
    const candidates = Array.from({ length: 1 << rings }, () => []);
    ys.forEach((top, row) => xs.forEach((left, column) => {
      const area = areaAt(rings, left + points[0][0], top + points[0][1]);
      for (let index = 1; index < points.length; index++) {
        if (areaAt(rings, left + points[index][0], top + points[index][1]) !== area) return;
      }
      if (geometry.reserved.some(([x0, y0, x1, y1]) => left < x1 && left + w > x0 && top < y1 && top + h > y0)) return;
      candidates[area].push([row, column]);
    }));
    const reachX = Math.ceil((w + GAP) / STEP), reachY = Math.ceil((h + GAP) / STEP);
    const found = candidates.map((list, area) => {
      const [mx, my] = geometry.middles[area];
      const distance = ([row, column]) => (xs[column] + w / 2 - mx) ** 2 + (ys[row] + h / 2 - my) ** 2;
      const order = list.map(spot => [distance(spot), spot]).sort((a, b) => a[0] - b[0]);
      const blocked = new Uint8Array(ys.length * xs.length);
      const kept = [];
      for (const [, [row, column]] of order) {
        if (blocked[row * xs.length + column]) continue;
        kept.push([xs[column], ys[row]]);
        for (let r = Math.max(0, row - reachY + 1); r < Math.min(ys.length, row + reachY); r++) {
          for (let c = Math.max(0, column - reachX + 1); c < Math.min(xs.length, column + reachX); c++) blocked[r * xs.length + c] = 1;
        }
      }
      return kept;
    });
    const result = { w, h, found };
    slotCache.set(key, result);
    return result;
  }

  function placements(entries, rings) {
    const byArea = new Map();
    for (const entry of entries) byArea.set(entry.area, [...(byArea.get(entry.area) || []), entry.id]);
    const placed = new Map();
    for (const [area, ids] of byArea) {
      const size = SIZES.find(size => (slots(rings, size).found[area] || []).length >= ids.length) || SIZES[SIZES.length - 1];
      const { w, h, found } = slots(rings, size);
      const [mx, my] = GEOMETRY[rings].middles[area];
      const spots = found[area]?.length ? found[area] : [[mx - Math.floor(w / 2), my - Math.floor(h / 2)]];
      ids.forEach((id, index) => {
        const [x, y] = spots[index % spots.length];
        const shift = 7 * Math.floor(index / spots.length);
        placed.set(id, [x + shift, y + shift, w, h]);
      });
    }
    return placed;
  }

  function areaName(kinds, area) {
    const inside = kinds.filter((_kind, ring) => (area >> ring) & 1).map(kind => NAMES[kind]);
    if (!inside.length) return 'Outside';
    if (inside.length === 1) return inside[0] + ' only';
    return inside.length === 3 ? 'All three' : inside.join(' + ');
  }
  const AREA_ORDER = { 3: [1, 2, 4, 3, 5, 6, 7, 0], 2: [1, 2, 3, 0] };
  const pointsText = points => points + (points === 1 ? ' point' : ' points');

  // ── the board's anime: details kept from each answer, or asked for when missing ──
  const details = new Map();      // game/id -> {title, cover, year, tags}
  let asked = '';
  function remember(card) {
    if (card && card.year !== undefined) details.set(view().game + '/' + card.id, card);
  }
  function known(id) { return details.get(view().game + '/' + id) || null; }
  function askMissing(entries) {
    const missing = entries.filter(entry => !known(entry.id));
    const key = view().game + '/' + view().set + '/' + entries.length;
    if (!missing.length || asked === key || !socket.connected) return;
    asked = key;
    socket.emit('party_card_info', { game: view().game, id: missing.length === 1 ? missing[0].id : 'board' });
  }
  socket.on('party_card_info', data => {
    const v = view();
    if (!v || v.mode !== 'overlap' || data?.game !== v.game || !data.card?.cards) return;
    for (const [id, card] of Object.entries(data.card.cards)) details.set(data.game + '/' + id, card);
    if (!panel.hidden) render(v, false);
  });
  socket.on('connect', () => { asked = ''; });
  const view = () => Party.view;

  function entriesOf(v) {
    return (v.board || []).map(item => {
      const [id, rest] = item.split(':');
      return { id, area: parseInt(rest, 10), clue: rest.endsWith('c') };
    });
  }

  // ── notes: struck-out rules and each ring's guess, on this device, for this set ──
  const notesKey = v => 'overlap-notes:' + v.game + ':' + v.set;
  function loadNotes(v) {
    try {
      const saved = JSON.parse(localStorage.getItem(notesKey(v)) || 'null');
      if (saved && Array.isArray(saved.struck) && Array.isArray(saved.guess)) return saved;
    } catch (_error) { /* a bad entry starts fresh */ }
    return { struck: v.rings.map(() => []), guess: v.rings.map(() => '') };
  }
  function saveNotes(v, notes) {
    try { localStorage.setItem(notesKey(v), JSON.stringify(notes)); } catch (_error) { /* private mode: kept until reload */ }
    notesCache = { key: notesKey(v), notes };
  }
  let notesCache = null;
  function notesFor(v) {
    if (notesCache?.key !== notesKey(v)) notesCache = { key: notesKey(v), notes: loadNotes(v) };
    const notes = notesCache.notes;
    // A solve locked in elsewhere (or before a reload) fills in the guesses; one that can't change any more always does.
    const locked = v.own_solve?.guess || v.own_draft;
    const final = Boolean(v.own_solve || (v.own_draft && !v.can_solve));
    if (locked && (final || !notes.guess.some(Boolean))) notes.guess = locked.slice();
    v.rings.forEach((ring, index) => {
      notes.struck[index] = (notes.struck[index] || []).filter(text => ring.options.includes(text));
      const gone = !ring.options.includes(notes.guess[index]) || notes.struck[index].includes(notes.guess[index]);
      if (gone && !final) notes.guess[index] = '';
    });
    return notes;
  }

  // ── the board ──
  let hover = null, shown = null, built = '';
  function buildBoard(v) {
    const rings = v.rings.length;
    const key = rings + '/' + v.rings.map(ring => ring.kind + ring.level).join(',');
    if (built === key) return;
    built = key;
    const geometry = GEOMETRY[rings];
    const make = (tag, attrs, parent) => {
      const node = document.createElementNS(SVG, tag);
      for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
      if (parent) parent.append(node);
      return node;
    };
    board.replaceChildren();
    const defs = make('defs', {}, board);
    geometry.circles.forEach(([cx, cy, r], ring) => {
      const clip = make('clipPath', { id: 'ov-c' + ring }, defs);
      make('circle', { cx, cy, r }, clip);
    });
    for (let area = 0; area < 1 << rings; area++) {
      const mask = make('mask', { id: 'ov-m' + area, maskUnits: 'userSpaceOnUse', x: 0, y: 0, width: W, height: H }, defs);
      let fill = make('rect', { width: W, height: H, fill: 'white' });
      geometry.circles.forEach((_circle, ring) => {
        if ((area >> ring) & 1) {
          const group = make('g', { 'clip-path': 'url(#ov-c' + ring + ')' });
          group.append(fill);
          fill = group;
        }
      });
      mask.append(fill);
      geometry.circles.forEach(([cx, cy, r], ring) => {
        if (!((area >> ring) & 1)) make('circle', { cx, cy, r, fill: 'black' }, mask);
      });
    }
    for (let area = 0; area < 1 << rings; area++) {
      make('rect', { class: 'ov-area', 'data-area': area, width: W, height: H, mask: 'url(#ov-m' + area + ')' }, board);
    }
    make('g', { class: 'ov-covers' }, board);
    v.rings.forEach((ring, index) => {
      const [cx, cy, r] = geometry.circles[index];
      make('circle', { class: 'ov-ring-edge', cx, cy, r }, board);
      make('circle', { class: 'ov-ring', cx, cy, r, stroke: COLORS[ring.kind] }, board);
    });
    v.rings.forEach((ring, index) => {
      const [x, y, anchor] = geometry.labels[index];
      const text = (NAMES[ring.kind] + ' · ' + ring.level).toUpperCase();
      const label = make('g', {}, board);
      const top = y < H / 2 ? y : y - 42;
      const width = Math.round(text.length * 17.5 + 22);
      const left = anchor === 'start' ? x : x - width;
      make('rect', { x: left - 2, y: top - 2, width: width + 4, height: 46, fill: '#000' }, label);
      make('rect', { x: left, y: top, width, height: 42, fill: COLORS[ring.kind] }, label);
      make('text', { class: 'ov-label-text', x: left + width / 2, y: top + 30, 'text-anchor': 'middle' }, label).textContent = text;
    });
    make('text', { class: 'ov-outside', x: 16, y: 706 }, board).textContent = 'OUTSIDE';
    make('g', { class: 'ov-marks' }, board);
  }

  function boardPoint(event) {
    const point = board.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const matrix = board.getScreenCTM();
    return matrix ? point.matrixTransform(matrix.inverse()) : null;
  }

  function drawCovers(v, entries) {
    const covers = board.querySelector('.ov-covers');
    const answered = v.reveal_stage === 'answer' && v.card?.id;
    const key = JSON.stringify([entries, answered, shown, entries.map(entry => Boolean(known(entry.id)))]);
    if (covers.dataset.key === key) return;
    covers.dataset.key = key;
    const placed = placements(entries, v.rings.length);
    const nodes = [];
    for (const entry of entries) {
      const [x, y, w, h] = placed.get(entry.id);
      const card = known(entry.id);
      const group = document.createElementNS(SVG, 'g');
      group.dataset.id = entry.id;
      if (card) {
        const image = document.createElementNS(SVG, 'image');
        image.setAttribute('href', card.cover);
        for (const [name, value] of Object.entries({ x, y, width: w, height: h, preserveAspectRatio: 'xMidYMid slice' })) {
          image.setAttribute(name, value);
        }
        const title = document.createElementNS(SVG, 'title');
        title.textContent = card.title;
        group.append(title, image);
      } else {
        const blank = document.createElementNS(SVG, 'rect');
        for (const [name, value] of Object.entries({ x, y, width: w, height: h, fill: '#222' })) blank.setAttribute(name, value);
        group.append(blank);
      }
      const frame = document.createElementNS(SVG, 'rect');
      for (const [name, value] of Object.entries({ x, y, width: w, height: h, class: 'ov-cover-frame' })) frame.setAttribute(name, value);
      frame.dataset.clue = entry.clue;
      frame.dataset.new = entry.id === answered;
      frame.dataset.shown = entry.id === shown;
      group.append(frame);
      nodes.push(group);
    }
    covers.replaceChildren(...nodes);
  }

  function lightAreas(v) {
    const answered = v.reveal_stage === 'answer' || v.phase === 'solve';
    const truth = answered && v.card ? v.card.area : null;
    const mine = v.own_pick;
    board.dataset.picking = Boolean(v.can_pick);
    board.querySelectorAll('.ov-area').forEach(node => {
      const area = Number(node.dataset.area);
      node.dataset.hover = v.can_pick && area === hover && area !== mine;
      node.dataset.mine = mine === area && truth === null;
      node.dataset.truth = truth === area;
      node.dataset.wrong = truth !== null && mine === area && area !== truth;
    });
  }

  board.addEventListener('click', event => {
    const v = view();
    if (!v || v.mode !== 'overlap' || !v.rings?.length) return;
    const cover = event.target.closest?.('[data-id]');
    if (cover) showDetail(cover.dataset.id);
    const point = boardPoint(event);
    if (!v.can_pick || !point || !socket.connected) return;
    const area = areaAt(v.rings.length, point.x, point.y);
    if (area !== v.own_pick) Party.send({ area });
  });
  board.addEventListener('pointermove', event => {
    const v = view();
    if (event.pointerType !== 'mouse' || !v?.rings?.length) return;
    const point = boardPoint(event);
    const area = point ? areaAt(v.rings.length, point.x, point.y) : null;
    if (area !== hover) { hover = area; lightAreas(v); }
    const cover = event.target.closest?.('[data-id]');
    if (cover && cover.dataset.id !== shown) showDetail(cover.dataset.id);
  });
  board.addEventListener('pointerleave', () => { hover = null; const v = view(); if (v?.rings?.length) lightAreas(v); });

  function tagsNode(tags) {
    const box = document.createElement('div');
    box.className = 'ov-tags';
    box.append(...(tags || []).map(tag => Object.assign(document.createElement('span'), { textContent: tag })));
    return box;
  }

  function showDetail(id) {
    shown = id;
    const v = view();
    if (v && !panel.hidden) render(v, false);
  }

  function renderDetail(v, entries) {
    const entry = entries.find(item => item.id === shown);
    const card = entry && known(entry.id);
    detail.hidden = !card;
    if (!card) return;
    const key = JSON.stringify([shown, card, entry.area, v.rings.map(ring => ring.kind)]);
    if (detail.dataset.key === key) return;
    detail.dataset.key = key;
    const image = Object.assign(document.createElement('img'), { src: card.cover, alt: card.title });
    image.onclick = () => Party.preview(card);
    const body = document.createElement('div');
    body.append(Object.assign(document.createElement('div'), { className: 'ov-detail-title', textContent: card.title }),
      Object.assign(document.createElement('div'), { className: 'ov-detail-meta',
        textContent: card.year + ' · ' + areaName(v.rings.map(ring => ring.kind), entry.area) + (entry.clue ? ' · a clue' : '') }),
      tagsNode(card.tags));
    detail.replaceChildren(image, body);
  }

  // ── notes and solve ──
  function renderNotes(v) {
    const notes = notesFor(v);
    const solve = v.own_solve;
    const key = JSON.stringify([notesKey(v), notes, v.rings, v.own_draft, solve, v.can_solve, v.phase, socket.connected]);
    if (noteRings.dataset.key === key) return;
    noteRings.dataset.key = key;
    const rows = v.rings.map((ring, index) => {
      const row = document.createElement('div');
      row.className = 'ov-note-ring';
      row.style.setProperty('--ring', COLORS[ring.kind]);
      const head = document.createElement('div');
      head.className = 'ov-ring-head';
      head.append(Object.assign(document.createElement('span'), { className: 'ov-chip',
        textContent: (NAMES[ring.kind] + ' · ' + ring.level).toUpperCase() }));
      if (v.phase === 'rules') {
        row.append(head, Object.assign(document.createElement('p'), { className: 'ov-revealed-rule',
          textContent: ring.rule || '…' }));
        return row;
      }
      const left = ring.options.length - notes.struck[index].length;
      head.append(Object.assign(document.createElement('span'), { className: 'ov-left',
        textContent: left + ' of ' + ring.options.length + ' left' }));
      const options = document.createElement('div');
      options.className = 'ov-options';
      for (const text of ring.options) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'ov-option';
        button.textContent = text;
        const struck = notes.struck[index].includes(text);
        button.setAttribute('aria-pressed', struck);
        button.title = struck ? 'Struck out: tap to bring it back' : 'Tap to strike it out';
        button.dataset.guess = notes.guess[index] === text;
        button.onclick = () => {
          const list = notes.struck[index];
          notes.struck[index] = struck ? list.filter(other => other !== text) : [...list, text];
          if (!struck && notes.guess[index] === text) notes.guess[index] = '';
          saveNotes(v, notes);
          render(view(), false);
        };
        options.append(button);
      }
      row.append(head, options);
      const label = document.createElement('label');
      label.className = 'ov-guess';
      const select = document.createElement('select');
      select.append(new Option('Your guess…', ''));
      for (const text of ring.options) {
        if (!notes.struck[index].includes(text) || text === notes.guess[index]) select.append(new Option(text, text));
      }
      select.value = notes.guess[index];
      select.disabled = Boolean(solve) || Boolean(v.own_draft && !v.can_solve);
      select.onchange = () => { notes.guess[index] = select.value; saveNotes(v, notes); render(view(), false); };
      label.append('Guess', select);
      row.append(label);
      return row;
    });
    noteRings.replaceChildren(...rows);
  }

  function renderSolve(v) {
    const notes = notesFor(v);
    const draft = v.own_draft;
    const solve = v.own_solve;
    const ready = notes.guess.every(Boolean);
    const same = draft && draft.every((text, index) => text === notes.guess[index]);
    const revealed = v.phase === 'rules';
    lock.hidden = Boolean(solve) || revealed;
    takeBack.hidden = !draft || !v.can_solve;
    takeBack.disabled = !socket.connected;
    takeBack.onclick = () => Party.send({ solve: null });
    lock.dataset.locked = Boolean(draft && same);
    lock.disabled = !socket.connected || !v.can_solve || !ready || Boolean(draft && same);
    setText(lock, draft ? (same ? 'Solve locked in' : 'Update solve') : 'Lock in solve');
    lock.onclick = () => { if (!lock.disabled) Party.send({ solve: notes.guess.slice() }); };
    let note = '';
    if (solve) {
      const right = solve.marks ? solve.marks.filter(Boolean).length : null;
      note = solve.right ? 'You solved it!' : right !== null
        ? 'Your solve had ' + right + ' of ' + v.rings.length + ' rules right.'
        : 'You used your solve this set, and it wasn’t right. Which rule was wrong shows when the set ends.';
    } else if (revealed) {
      note = '';
    } else if (draft && !v.can_solve) {
      note = 'Locked in: it’s judged after this anime’s reveal.';
    } else if (draft) {
      note = same ? 'Locked in: it’s judged after this anime’s reveal. Change a guess, or take it back, until time’s up.'
        : 'Changed a guess: tap Update solve to lock the new one in, or it stays as it was.';
    } else if (v.can_solve) {
      note = ready ? 'One try each set: a wrong solve can’t be tried again until the next set.'
        : 'Pick a guess for every ring, then lock it in. Strike out rules to narrow the lists.';
    } else if (['board', 'reveal', 'solve'].includes(v.phase) && v.seated && !v.sitting_out) {
      note = 'Solves lock in while an anime is up.';
    }
    setText(solveNote, note);
    // The set's end: everyone's solves, with which rules each had right.
    const judged = revealed ? (v.judged || []) : [];
    solvesList.hidden = !judged.length;
    const key = JSON.stringify([judged, v.colors]);
    if (solvesList.dataset.key !== key) {
      solvesList.dataset.key = key;
      solvesList.replaceChildren(...judged.map(entry => {
        const li = document.createElement('li');
        li.append(chip(entry.name));
        (entry.marks || []).forEach(right => li.append(Object.assign(document.createElement('span'),
          { className: 'ov-mark', textContent: right ? '✓' : '✗' }), ''));
        li.querySelectorAll('.ov-mark').forEach((mark, index) => { mark.dataset.right = entry.marks[index]; });
        if (entry.points) li.append(Object.assign(document.createElement('strong'), { textContent: '+' + entry.points }));
        li.append(Object.assign(document.createElement('span'), { className: 'ov-guessed', textContent: entry.guess.join(' · ') }));
        return li;
      }));
    }
  }

  // ── the board's anime, listed by area ──
  function renderList(v, entries) {
    setText(list.querySelector('summary'), 'On the board (' + entries.length + ')');
    const kinds = v.rings.map(ring => ring.kind);
    const key = JSON.stringify([entries, kinds, shown, entries.map(entry => Boolean(known(entry.id)))]);
    if (groups.dataset.key === key) return;
    groups.dataset.key = key;
    const sections = [];
    for (const area of AREA_ORDER[v.rings.length]) {
      const here = entries.filter(entry => entry.area === area);
      if (!here.length) continue;
      const section = document.createElement('section');
      section.className = 'ov-group';
      section.append(Object.assign(document.createElement('h4'), { textContent: areaName(kinds, area) + ' (' + here.length + ')' }));
      const ul = document.createElement('ul');
      for (const entry of here.slice().reverse()) {
        const card = known(entry.id);
        const li = document.createElement('li');
        li.className = 'ov-row';
        li.dataset.shown = entry.id === shown;
        const image = document.createElement('img');
        image.alt = '';
        if (card) image.src = card.cover;
        image.loading = 'lazy';
        image.onclick = event => { event.stopPropagation(); if (card) Party.preview(card); };
        const text = document.createElement('div');
        text.append(Object.assign(document.createElement('div'), { className: 'ov-row-title', textContent: card ? card.title : '…' }));
        if (card) {
          text.append(Object.assign(document.createElement('div'), { className: 'ov-row-meta',
            textContent: card.year + (entry.clue ? ' · clue' : '') }), tagsNode(card.tags));
        }
        li.append(image, text);
        li.onclick = () => showDetail(entry.id);
        ul.append(li);
      }
      section.append(ul);
      sections.push(section);
    }
    groups.replaceChildren(...sections);
  }

  function renderScoring(scoring) {
    const ul = panel.querySelector('.ov-scoring');
    const key = JSON.stringify(scoring);
    if (ul.dataset.key === key) return;
    ul.dataset.key = key;
    const item = (lead, text) => {
      const li = document.createElement('li');
      li.append(Object.assign(document.createElement('strong'), { textContent: lead }), ' ', text);
      return li;
    };
    ul.replaceChildren(item('Right area:', pointsText(scoring.correct) + '.'),
      item('Right solve:', pointsText(scoring.solve) + ' for each ring (' + pointsText(scoring.solve * scoring.rings)
        + '), and the set ends. Every rule has to be right.'),
      item('Wrong solve:', 'no points, and no more tries this set. Which rule was wrong waits for the end of the set.'));
  }

  function renderCurrent(v) {
    const card = v.card;
    current.hidden = !card;
    if (!card) return;
    const image = current.querySelector('img');
    if (image.getAttribute('src') !== card.cover) image.src = card.cover;
    image.alt = card.title;
    const cover = current.querySelector('.ov-cover');
    if (cover.dataset.id !== card.id) {
      cover.dataset.id = card.id;
      cover.querySelector('.pp-zoom-btn')?.remove();
      cover.append(Party.zoomButton(card));
      cover.onclick = () => Party.preview(card);
    }
    setText(current.querySelector('.ov-current-title'), card.title);
    const sub = current.querySelector('.ov-current-sub');
    const kinds = v.rings.map(ring => ring.kind);
    if (v.phase === 'place') {
      sub.textContent = v.own_pick === null || v.own_pick === undefined
        ? (v.can_pick ? 'Where does it go? Tap the board: inside every ring whose rule it fits, or Outside.' : 'Where does it go?')
        : 'Your pick: ' + areaName(kinds, v.own_pick) + '. Tap another area to change it until time’s up.';
    } else if (card.area !== undefined) {
      const parts = ['Goes in ', Object.assign(document.createElement('strong'), { textContent: areaName(kinds, card.area) }),
        ' · ' + card.year];
      if (v.own_right !== null && v.own_right !== undefined) {
        const verdict = document.createElement('span');
        verdict.className = 'ov-verdict';
        verdict.style.background = v.own_right ? 'var(--ov-green)' : '#888';
        verdict.textContent = v.own_right ? 'Right' + (v.own_points ? ' +' + v.own_points : '') : 'Not this time';
        parts.push(' ', verdict);
      }
      sub.replaceChildren(...parts, tagsNode(card.tags));
    } else {
      sub.textContent = 'Every pick is in. Here comes the answer…';
    }
  }

  function renderPicks(v) {
    const kinds = v.rings.map(ring => ring.kind);
    const picks = ['reveal', 'solve'].includes(v.phase) ? (v.picks || []) : [];
    const key = JSON.stringify([picks, kinds, v.colors]);
    if (picksRow.dataset.key === key) return;
    picksRow.dataset.key = key;
    picksRow.replaceChildren(...picks.map(pick => {
      const item = document.createElement('span');
      item.append(chip(pick.name), areaName(kinds, pick.area));
      if (pick.right) item.append(Object.assign(document.createElement('span'), { className: 'ov-right',
        textContent: pick.points ? '+' + pick.points : '✓' }));
      return item;
    }));
  }

  function render(v, fresh) {
    renderScoring(v.scoring);
    const kinds = (v.rings || []).map(ring => ring.kind);
    const answer = v.phase === 'reveal' && v.reveal_stage === 'answer' && v.card?.area !== undefined;
    const titles = { lobby: 'Get ready', waiting: 'Waiting for players', board: 'A new board', place: 'Where does it go?',
      reveal: answer ? areaName(kinds, v.card.area) : 'The picks are in', solve: 'Solve attempts',
      rules: 'The rules were…', recap: 'Scores', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[v.phase] || 'Overlap');
    const missing = v.min_players - v.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const waiting = (v.waiting_for || []).slice(0, 5);
    const more = (v.waiting_for || []).length - waiting.length;
    const where = 'Set ' + v.set + (v.sets_total ? ' of ' + v.sets_total : '') + ' · Anime ' + v.cards_this_set;
    const end = v.set_end;
    const endText = !end ? '' : end.solvers?.length ? 'Solved by ' + end.solvers.join(', ') + '.'
      : end.reason === 'solves' ? 'Everyone has used their solve.' : 'Nobody solved it.';
    const info = {
      lobby: v.active_players + ' joined. ' + (needMore || (v.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || 'The next anime comes soon.',
      board: 'Set ' + v.set + (v.sets_total ? ' of ' + v.sets_total : '') + ' · 3 clues are in place. The first anime comes soon.',
      place: where + ' · ' + v.picked + ' placed'
        + (waiting.length ? ' · Waiting for ' + waiting.join(', ') + (more ? ' and ' + more + ' more' : '') : ''),
      reveal: where, solve: where, rules: endText, recap: 'Set ' + v.set, finished: '',
    }[v.phase] || '';
    setText(panel.querySelector('.pp-info'), info);

    const playing = (v.rings || []).length > 0 && ['board', 'place', 'reveal', 'solve', 'rules', 'waiting'].includes(v.phase);
    workspace.hidden = !playing;
    if (!playing) { shown = null; return; }
    const showingRules = v.phase === 'rules';
    workspace.dataset.rules = String(showingRules);
    setText(notesLink, showingRules ? 'Rules & solves' : 'Notes & solve');
    setText(notesHeading.firstElementChild, showingRules ? 'Ring rules' : 'Notes and solve');
    notesHeading.querySelector('small').hidden = showingRules;
    if (fresh && v.phase === 'board') { shown = null; detail.dataset.key = ''; }
    remember(v.card);
    const entries = entriesOf(v);
    askMissing(entries);
    buildBoard(v);
    renderCurrent(v);
    drawCovers(v, entries);
    lightAreas(v);
    let pick = '';
    if (v.phase === 'board') pick = 'A new board: the 3 clues show one anime in each of three areas. Tap a cover to see it.';
    else if (v.phase === 'rules') pick = 'The rules are on the notes. Tap a cover to see its details.';
    setText(pickLine, pick);
    renderPicks(v);
    renderDetail(v, entries);
    renderNotes(v);
    renderSolve(v);
    renderList(v, entries);
  }

  Party.register('overlap', {
    panel, render, title: 'Overlap',
    acting: v => v.can_pick && (v.own_pick === null || v.own_pick === undefined),
    standings: v => v.phase === 'recap' ? { heading: 'Points this set / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
