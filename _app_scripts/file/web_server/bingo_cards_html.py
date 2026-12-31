"""Bingo cards during regular themes on the player page: your card below the buzzer.

Tap a square to put the playing theme on it, and another to move it, until the anime's info shows (the title-only
popup doesn't lock it). At the reveal your pick
fills (or shows ✗), and the squares it also fitted light up gold. Hide folds the card into a strip that still says
what to do; the page remembers that on the device. The server sends one view per player (bingo_card) and takes one
message per tap (bingo_card_pick).
"""

HTML = r"""
<style>
  #bingo-card { margin: 14px 0 4px; container-type: inline-size }
  #bingo-card[hidden], #bingo-card [hidden] { display: none !important }
  #bingo-card .bc-box { padding: 10px; background: #141416; border: 1px solid #2a2a2a; border-radius: 10px }
  #bingo-card .bc-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin: 0 0 8px;
    font-weight: 800; letter-spacing: .04em; font-size: .8em; color: #aaa }
  #bingo-card .bc-head b { color: #fff }
  #bingo-card .bc-head-buttons { display: flex; flex: none; gap: 6px }
  /* The rules box: the party games' rules dialog (party_html's pp-dialog and pp-rules styles). */
  #bc-rules-dialog { width: min(880px, calc(100vw / var(--ui-zoom, 1) - 32px)) }
  #bc-rules-dialog .pp-rules { margin: 0; border: 0; padding: 12px 16px 16px; line-height: 1.45;
    container-type: inline-size; container-name: party-content }
  #bc-rules-dialog .pp-more h4:not(:first-of-type) { margin-top: 12px }
  #bc-rules-dialog .bc-example { color: #aaa; font-size: .9em }
  #bingo-card .bc-toggle { padding: 3px 10px; border-radius: 6px; border: 1px solid #444; background: #222; color: #ddd;
    font: inherit; font-size: 1em; letter-spacing: 0; font-weight: 700; cursor: pointer }
  #bingo-card .bc-board { position: relative; display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 4px }
  #bingo-card .bc-board button { position: relative; aspect-ratio: 1 / .92; min-width: 0; padding: 2px;
    border: 2px solid #333; border-radius: 6px; background: #161618; color: #fff; font: inherit;
    font-size: clamp(.58em, 2.6cqi, .85em); font-weight: 700; line-height: 1.12; hyphens: auto;
    overflow-wrap: anywhere; cursor: default; transition: background .15s, border-color .15s }
  #bingo-card .bc-board[data-placing="true"] button:not([data-filled="true"]) { cursor: pointer }
  #bingo-card .bc-board[data-placing="true"] button:not([data-filled="true"]):hover { border-color: #888 }
  #bingo-card .bc-board button[data-wild="true"] { background: #3e3e48 }
  #bingo-card .bc-board button[data-wild="true"] small { display: block; font-weight: 600; opacity: .8 }
  #bingo-card .bc-board button[data-filled="true"] { background: var(--mine-bg, #2a6a2a); color: var(--mine-text, #fff) }
  #bingo-card .bc-board button[data-filled="true"]::after { content: ''; position: absolute; top: 4px; right: 4px;
    width: 7px; height: 7px; border-radius: 50%; background: currentColor }
  #bingo-card .bc-board button[data-line="true"] { box-shadow: inset 0 0 0 3px #f0bc34 }
  #bingo-card .bc-board button[data-pick="true"] { border-color: #f0bc34; background: #4a3c10; color: #fff;
    animation: bc-pulse 1.2s ease-in-out infinite }
  #bingo-card .bc-board button[data-fit="true"] { border-color: #f0bc34 }
  #bingo-card .bc-board button[data-result="right"], #bingo-card .bc-board button[data-result="free"] {
    border-color: #fff; border-width: 3px }
  #bingo-card .bc-board button[data-result="wrong"] { background: #d63434; border-color: #fff; color: #fff }
  #bingo-card .bc-board button:disabled { opacity: 1; color: inherit }
  @keyframes bc-pulse { 50% { border-color: #fff } }
  @media (prefers-reduced-motion: reduce) { #bingo-card .bc-board button[data-pick="true"] { animation: none } }
  #bingo-card .bc-stamp { position: absolute; left: 50%; top: 62%; transform: translate(-50%, -50%) rotate(-6deg);
    padding: 6px 16px; background: #f0bc34; color: #000; border: 3px solid #fff; font-weight: 900; font-size: 1.6em;
    white-space: nowrap; box-shadow: 0 4px 18px #000a; pointer-events: none }
  #bingo-card .bc-note { margin: 8px 0 0; color: #aaa; font-size: .85em; line-height: 1.35 }
  #bingo-card .bc-note:empty, #bingo-card .bc-result:empty, #bingo-card .bc-done:empty { display: none }
  #bingo-card .bc-result { display: inline-block; margin: 8px 0 0; padding: 4px 10px; border-radius: 5px;
    font-weight: 800; background: #24a048; color: #fff; overflow-wrap: anywhere }
  #bingo-card .bc-result[data-outcome="wrong"] { background: #d63434 }
  #bingo-card .bc-result[data-outcome="none"] { background: #4e4e58 }
  #bingo-card .bc-done { margin: 10px 0 0; text-align: center; font-weight: 700 }
  #bingo-card .bc-done small { display: block; color: #aaa; font-weight: 600; margin-top: 3px }
  #bingo-card .bc-strip { display: flex; align-items: center; gap: 10px; padding: 9px 12px; background: #141416;
    border: 1px solid #2a2a2a; border-radius: 10px; font-weight: 700; cursor: pointer; width: 100%; color: #fff;
    font: inherit; text-align: left }
  #bingo-card .bc-mini { display: grid; grid-template-columns: repeat(5, 9px); gap: 2px; flex: none }
  #bingo-card .bc-mini span { width: 9px; height: 9px; border-radius: 2px; background: #2a2a2e }
  #bingo-card .bc-mini span[data-wild="true"] { background: #3e3e48 }
  #bingo-card .bc-mini span[data-filled="true"] { background: var(--mine-bg, #2a6a2a) }
  #bingo-card .bc-mini span[data-pick="true"] { background: #4a3c10; outline: 1px solid #f0bc34 }
  #bingo-card .bc-mini span[data-result="wrong"] { background: #d63434 }
  #bingo-card .bc-mini span[data-result="right"], #bingo-card .bc-mini span[data-result="free"] { outline: 1px solid #fff }
  #bingo-card .bc-strip-label { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
  #bingo-card .bc-ok { color: #4cd06e } #bingo-card .bc-no { color: #ff6b6b } #bingo-card .bc-dim { color: #aaa }
  #bingo-card .bc-badge { padding: 1px 8px; border-radius: 9px; background: #f0bc34; color: #000; font-size: .85em }
  #bingo-card .bc-gold { color: #f0bc34 }
</style>
<div id="bingo-card" hidden lang="en" aria-label="Bingo card">
  <div class="bc-box">
    <p class="bc-head"><span class="bc-head-text"></span><span class="bc-head-buttons"><button type="button" class="bc-toggle bc-rules-btn" aria-haspopup="dialog">Rules</button><button type="button" class="bc-toggle bc-hide-btn">Hide &#9652;</button></span></p>
    <div class="bc-board" role="group" aria-label="Your Bingo card"></div>
    <p class="bc-result" role="status"></p>
    <p class="bc-done"></p>
    <p class="bc-note"></p>
  </div>
  <button type="button" class="bc-strip" hidden>
    <span class="bc-mini" aria-hidden="true"></span>
    <span class="bc-strip-label"></span>
    <span class="bc-dim">Show &#9662;</span>
  </button>
</div>
<dialog id="bc-rules-dialog" class="party-panel pp-dialog" aria-labelledby="bc-rules-title">
  <header>
    <h2 id="bc-rules-title">Bingo Cards</h2>
    <form method="dialog"><button type="submit" class="pp-seat-btn" autofocus>Close</button></form>
  </header>
  <div class="pp-rules pp-dialog-body" tabindex="0"></div>
</dialog>
<script>
(() => {
  const root = document.getElementById('bingo-card');
  const box = root.querySelector('.bc-box');
  const board = root.querySelector('.bc-board');
  const strip = root.querySelector('.bc-strip');
  const HIDE_KEY = 'gta_bingo_card_hidden';
  let view = null;
  let hidden = false;
  try { hidden = localStorage.getItem(HIDE_KEY) === '1'; } catch (e) {}

  // Below the question area (the buzzer, when it's up), whether or not a question is showing.
  const area = document.getElementById('question-area');
  if (area && area.parentNode) area.after(root);

  const cells = [];
  for (let cell = 0; cell < 25; cell++) {
    const button = document.createElement('button');
    button.type = 'button';
    button.addEventListener('click', () => pick(cell));
    board.appendChild(button);
    cells.push(button);
  }
  const mini = root.querySelector('.bc-mini');
  const dots = [];
  for (let cell = 0; cell < 25; cell++) { const dot = document.createElement('span'); mini.appendChild(dot); dots.push(dot); }

  function setHidden(value) {
    hidden = value;
    try { localStorage.setItem(HIDE_KEY, value ? '1' : '0'); } catch (e) {}
    render();
  }
  root.querySelector('.bc-hide-btn').addEventListener('click', () => setHidden(true));

  // ── the rules box: how a card works and scores, with the host's bonus ──
  const rulesDialog = document.getElementById('bc-rules-dialog');
  const rulesBody = rulesDialog.querySelector('.pp-rules');
  // The party games' how to play: the goal, three steps in pictures (bingo_cards_rules draws them, one under the
  // other in one image) and the scoring, with the fuller rules folded under them.
  const STEPS = [
    'While a theme plays, **tap a square it fits**. You can move it until the **anime\'s info** shows.',
    'When the info shows, a **right pick fills** its square. A **wrong** one stays empty.',
    '**Five in a row** finishes the card for points, and you get a **new card**.',
  ];
  const bold = text => text.replace(/[&<>]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'})[c])
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  function rulesHtml() {
    const bonus = view && Number.isInteger(view.bonus) ? view.bonus : 5;
    const per = view && Number.isInteger(view.per_point) && view.per_point > 0 ? view.per_point : 2;
    const each = per === 1 ? '1 point for every filled square' : `1 point for every ${per} filled squares`;
    const exampleSquares = Math.floor(8 / per);
    const image = /^\/party_image\/[\w-]+$/.test((view && view.rules_image) || '') ? view.rules_image : null;
    const steps = STEPS.map((caption, index) => {
      const picture = image ? `<div class="pp-step-pic" style="background-image:url('${image}');`
        + `background-size:100% ${STEPS.length * 100}%;background-position:0 ${index / (STEPS.length - 1) * 100}%"></div>` : '';
      return `<li>${picture}<p><span class="pp-step-n">${index + 1}</span>${bold(caption)}</p></li>`;
    }).join('');
    return `
      <div class="pp-howto">
        <p class="pp-goal"><span class="pp-tag">Goal</span> ${bold('Fill **five in a row** on your own card while the themes play.')}</p>
        <ol class="pp-steps" data-count="${STEPS.length}">${steps}</ol>
        <h4>Scoring</h4>
        <p class="pp-score"><span class="pp-pts">+${bonus}</span><span>${bold(`for a **finished card**, plus **${each}**.`)}</span></p>
        <p class="pp-score"><span>${bold(`The host can **score every card** at once: ${each}, no bonus. Everyone gets a new card.`)}</span></p>
      </div>
      <details class="pp-more"><summary>All the rules</summary>
        <h4>Placing</h4>
        <ul>
          <li>Everyone has their own card. Put each theme on one square you think it fits, and move it until the anime's info shows on the screen. The title on its own doesn't lock it.</li>
          <li><strong>WILD</strong> fits any anime, but it uses up that theme's pick.</li>
          <li>Only regular themes count: not lightning rounds or party games.</li>
        </ul>
        <h4>Scoring</h4>
        <ul>
          <li>A finished card: ${bonus} bonus points, plus ${each} (WILD counts).
            <div class="bc-example">A row of 5 and 3 more squares is 8 filled: ${bonus} + ${exampleSquares} = ${bonus + exampleSquares} points.</div></li>
          <li>Points go on the main scoreboard.</li>
        </ul>
        <h4>Your card</h4>
        <ul>
          <li>Your card is saved under your name, so it's still there next time.</li>
          <li>Hide folds it away. Tap the strip to bring it back.</li>
        </ul>
      </details>`;
  }
  root.querySelector('.bc-rules-btn').addEventListener('click', () => {
    rulesBody.innerHTML = rulesHtml();
    if (!rulesDialog.open) rulesDialog.showModal();
  });
  strip.addEventListener('click', () => setHidden(false));

  function placing() { return view && view.phase === 'theme' && view.card; }

  function pick(cell) {
    if (!placing() || view.card.filled.includes(cell) || !socket.connected) return;
    view.pick = cell;           // shown straight away; the server's view confirms it
    render();
    socket.emit('bingo_card_pick', {theme: view.theme, cell});
  }

  function colours() {
    // A colour the player just picked first (it updates live), then the server's: saved or derived from the name.
    const own = (typeof _playerColors === 'object' && _playerColors && _playerColors[playerName]) || {};
    const sent = (view && view.color) || {};
    root.style.setProperty('--mine-bg', own.bg || sent.bg || '#2a6a2a');
    root.style.setProperty('--mine-text', own.text || sent.text || '#fff');
  }

  function render() {
    if (!view || !view.on || view.hidden) {
      root.hidden = true;
      if (rulesDialog.open) rulesDialog.close();
      return;
    }
    root.hidden = false;
    colours();
    const finished = view.phase === 'reveal' ? view.finished : null;
    const card = finished || view.card;
    const result = view.phase === 'reveal' ? view.result : null;
    const head = root.querySelector('.bc-head-text');
    const note = root.querySelector('.bc-note');
    const shown = root.querySelector('.bc-result');
    const done = root.querySelector('.bc-done');
    shown.textContent = ''; done.textContent = ''; note.textContent = '';
    root.querySelectorAll('.bc-stamp').forEach(stamp => stamp.remove());
    if (!card) {
      head.textContent = 'YOUR BINGO CARD';
      board.hidden = true;
      note.textContent = view.waiting ? 'Making your card…' : "This playlist can't make a Bingo card.";
      box.hidden = false; strip.hidden = true;
      return;
    }
    board.hidden = false;
    const filled = new Set(card.filled);
    const line = new Set();
    (card.lines || []).slice(0, 1).forEach(index => LINES[index].forEach(cell => line.add(cell)));
    head.innerHTML = '';
    head.append('YOUR CARD · ');
    const number = document.createElement('b'); number.textContent = 'CARD ' + card.number; head.appendChild(number);
    head.append(' · ' + filled.size + ' / 25');
    board.dataset.placing = placing() && !finished ? 'true' : 'false';
    const fits = new Set(result && !finished ? result.fits : []);
    card.squares.forEach((text, cell) => {
      const button = cells[cell];
      if (text === null) button.innerHTML = 'WILD<small>Any anime</small>'; else button.textContent = text;
      button.dataset.wild = text === null ? 'true' : 'false';
      button.dataset.filled = filled.has(cell) ? 'true' : 'false';
      button.dataset.line = line.has(cell) ? 'true' : 'false';
      button.dataset.pick = view.phase === 'theme' && view.pick === cell ? 'true' : 'false';
      button.dataset.fit = fits.has(cell) ? 'true' : 'false';
      button.dataset.result = result && result.cell === cell ? (result.outcome || '') : '';
      button.disabled = !(placing() && !finished) || filled.has(cell);
      const dot = dots[cell];
      dot.dataset.wild = button.dataset.wild; dot.dataset.filled = button.dataset.filled;
      dot.dataset.pick = button.dataset.pick; dot.dataset.result = button.dataset.result;
    });
    const label = root.querySelector('.bc-strip-label');
    label.innerHTML = '';
    label.append('Card ' + card.number + ' · ');
    const tag = document.createElement('span');
    if (finished) {
      const stamp = document.createElement('div');
      stamp.className = 'bc-stamp';
      stamp.textContent = 'BINGO! · +' + finished.points;
      board.appendChild(stamp);
      const squares = finished.filled.length;
      done.textContent = `Card ${finished.number} finished in ${finished.themes} theme${finished.themes === 1 ? '' : 's'}: `
        + `${finished.bonus} bonus + ${finished.points - finished.bonus} for ${squares} squares`;
      const small = document.createElement('small'); small.textContent = 'Your next card is ready for the next theme.';
      done.appendChild(small);
      tag.className = 'bc-gold'; tag.textContent = 'BINGO! +' + finished.points;
    } else if (result) {
      const title = result.title || 'The theme';
      if (result.outcome === 'right') { shown.textContent = `✓ ${title} fits ${result.square}`; tag.className = 'bc-ok'; tag.textContent = '✓ ' + result.square; }
      else if (result.outcome === 'free') { shown.textContent = '✓ Wild square filled'; tag.className = 'bc-ok'; tag.textContent = '✓ Wild'; }
      else if (result.outcome === 'wrong') { shown.textContent = `✗ ${title} doesn't fit ${result.square}`; tag.className = 'bc-no'; tag.textContent = '✗ ' + result.square; }
      else { shown.textContent = `You didn't place ${title}`; tag.className = 'bc-dim'; tag.textContent = 'Not placed'; }
      shown.dataset.outcome = result.outcome || 'none';
      if (fits.size) note.textContent = (result.outcome === 'right' || result.outcome === 'free' ? 'It also fit' : 'It fit')
        + ' the squares outlined in gold.';
    } else if (view.phase === 'theme') {
      if (view.pick === null || view.pick === undefined) { tag.className = 'bc-badge'; tag.textContent = 'Place it'; }
      else { tag.className = 'bc-dim'; tag.textContent = 'Picked: ' + (card.squares[view.pick] || 'WILD'); }
      note.textContent = "Put this theme on a square it fits. You can move it until the anime's info shows. "
        + 'Five in a row: a bonus, 1 point for every 2 filled squares, and a new card.';
    } else {
      tag.className = 'bc-dim'; tag.textContent = filled.size + ' / 25';
      note.textContent = 'Wait for the next theme.';
    }
    label.appendChild(tag);
    box.hidden = hidden; strip.hidden = !hidden;
  }

  const LINES = [];
  for (let r = 0; r < 5; r++) LINES.push([0, 1, 2, 3, 4].map(c => r * 5 + c));
  for (let c = 0; c < 5; c++) LINES.push([0, 1, 2, 3, 4].map(r => r * 5 + c));
  LINES.push([0, 6, 12, 18, 24], [4, 8, 12, 16, 20]);

  socket.on('bingo_card', data => { view = data || null; render(); });
  socket.on('connect', () => render());
})();
</script>
"""
