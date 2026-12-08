"""Crossover on the player page: the Clue Giver's pairs and clue, everyone else's two picks on the grid
(shared parts in party_html)."""

HTML = r"""
<style>
  #crossover .cx-clue { display: flex; align-items: baseline; flex-wrap: wrap; gap: 6px 10px; margin: 12px 0 0;
    padding: 10px 12px; background: #111; border: 1px solid #2a2a2a; border-radius: 8px }
  #crossover .cx-clue-word { font-size: 1.6em; font-weight: 800; letter-spacing: .02em; overflow-wrap: anywhere }
  #crossover .cx-clue-from { color: #999; font-size: .85em }
  #crossover .cx-pairs { display: grid; gap: 8px; margin-top: 12px }
  #crossover .cx-pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; width: 100%;
    padding: 8px; background: #1a1a1a;
    border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit; text-align: left; cursor: pointer;
    transition: background .15s, border-color .15s }
  #crossover .cx-pair:hover:not(:disabled):not([data-selected="true"]) { background: #222; border-color: #3a7abf }
  #crossover .cx-pair[data-selected="true"] { background: #2a2410; border-color: #ffc428 }
  #crossover .cx-pair-card { display: flex; gap: 8px; align-items: center; min-width: 0 }
  #crossover .cx-pair-card img { flex: none; width: 42px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #crossover .cx-pair-card span { font-size: .85em; font-weight: 700; line-height: 1.25; overflow-wrap: break-word;
    display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden }
  #crossover .cx-form { margin-top: 12px; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px }
  #crossover .cx-input { width: 100%; padding: 12px; background: #222; border: 1px solid #444; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1em }
  #crossover .cx-input:focus { outline: none; border-color: #3a7abf }
  #crossover .cx-submit { padding: 12px 18px; background: #2a6a2a; border: none; border-radius: 8px; color: #fff;
    font: inherit; font-size: 1em; cursor: pointer }
  #crossover .cx-submit:hover:not(:disabled) { background: #3a8a3a }
  #crossover .cx-submit:disabled { background: #444; cursor: default }
  #crossover .cx-problem { margin: 6px 0 0; color: #ff8080; font-size: .9em }
  #crossover .cx-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px }
  #crossover .cx-card { position: relative; padding: 0; background: #1e1e1e; border: 2px solid #333; border-radius: 6px;
    overflow: hidden; color: #ccc; font: inherit; text-align: center }
  #crossover button.cx-card { cursor: pointer }
  #crossover button.cx-card:disabled { cursor: default }
  #crossover .cx-card img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: cover; background: #000 }
  #crossover .cx-card > span { display: block; padding: 4px 5px; font-size: .75em; font-weight: 700; line-height: 1.25;
    overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden }
  #crossover .cx-card[data-new="true"]::after { content: 'NEW'; position: absolute; left: 4px; top: 4px; padding: 1px 5px;
    border-radius: 4px; background: #fff; color: #000; font-size: .7em; font-weight: 800 }
  #crossover .cx-card[data-picked="true"] { border-color: #3a7abf; box-shadow: 0 0 0 2px #3a7abf }
  #crossover .cx-card[data-mine="true"] { border-color: #ffc428; box-shadow: 0 0 0 2px #ffc428 }
  #crossover .cx-card[data-pair="true"] { border-color: #3cc85a; box-shadow: 0 0 0 2px #3cc85a }
  #crossover .cx-card[data-wrong="true"] { border-color: #e64040; box-shadow: 0 0 0 2px #e64040 }
  #crossover .cx-card[data-dim="true"] { opacity: .45 }
  #crossover .cx-pickers { display: flex; flex-wrap: wrap; justify-content: center; gap: 2px; padding: 0 4px 4px; font-size: .7em }
  #crossover .cx-result { margin: 0 0 14px; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; font-size: 1em; line-height: 1.5 }
  #crossover .cx-result strong { color: #fff }
</style>
<section id="crossover" class="party-panel" hidden aria-label="Crossover">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Crossover</div><h2 class="pp-title"></h2></div>
      <div class="pp-clock" aria-hidden="true"></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="cx-clue" hidden><span class="cx-clue-word"></span><span class="cx-clue-from"></span></div>
    <div class="cx-pairs" hidden></div>
    <form class="cx-form" hidden>
      <input class="cx-input" maxlength="24" placeholder="One word" aria-label="Your clue" autocomplete="off"
             autocapitalize="none" spellcheck="false">
      <button type="submit" class="cx-submit">Give clue</button>
    </form>
    <p class="cx-problem" hidden></p>
    <div class="pp-seat" hidden><button type="button" class="pp-seat-btn"></button></div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol>
      <li>Everyone sees a grid of <strong>12 anime</strong>.</li>
      <li>Each turn, the <strong>Clue Giver</strong> secretly picks <strong>two of them</strong> and links them with a <strong>one-word clue</strong>:
        the story, the characters, the studio, the year, or just the cover art.</li>
      <li>Everyone else picks the <strong>two anime</strong> they think the clue means.</li>
      <li>The pair then makes way for <strong>two new anime</strong>, and the next player gives a clue.</li>
    </ol>
    <h4>Scoring</h4>
    <ul class="cx-scoring"></ul>
  </div>
  <div class="cx-result" hidden></div>
  <section class="pp-shelf cx-grid-shelf" hidden><h3>The grid</h3><div class="cx-grid"></div></section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
  <details class="pp-shelf pp-manage" hidden><summary><h3>Players</h3></summary><ul class="pp-ranks"></ul></details>
</section>
<script>
(() => {
  const panel = document.getElementById('crossover');
  const { chip, setText } = Party;
  const form = panel.querySelector('.cx-form');
  const input = panel.querySelector('.cx-input');
  const submit = panel.querySelector('.cx-submit');
  const problem = panel.querySelector('.cx-problem');
  const pairsBox = panel.querySelector('.cx-pairs');
  const clueBox = panel.querySelector('.cx-clue');
  const result = panel.querySelector('.cx-result');
  const gridShelf = panel.querySelector('.cx-grid-shelf');
  const manage = panel.querySelector('.pp-manage');
  try { manage.open = localStorage.getItem('gta_storyteller_players_open') === '1'; } catch {}
  manage.addEventListener('toggle', () => {
    try { localStorage.setItem('gta_storyteller_players_open', manage.open ? '1' : '0'); } catch {}
  });
  let view = null;
  let chosen = null;      // the pair the Clue Giver is linking, as its index; theirs to change until the clue is out

  const cardOf = id => (view.grid || []).find(card => card.id === id);
  const chosenPair = () => (chosen !== null && view.pairs[chosen]) || null;
  const words = text => String(text).toLowerCase().split(/[^0-9a-z]+/).filter(Boolean);
  // The same rules the game checks: one word, and nothing from either title.
  function clueProblem(text) {
    const clue = text.trim();
    if (!clue) return '';
    if (/\s/.test(clue)) return 'One word only.';
    if (clue.length > 24) return 'Keep it under 24 letters.';
    const titles = (chosenPair() || []).map(id => cardOf(id)?.title || '');
    const banned = new Set(titles.flatMap(title => words(title)).filter(word => word.length > 2));
    if (words(clue).some(word => banned.has(word))) return 'No words from either title.';
    return '';
  }
  function updateSubmit() {
    const issue = clueProblem(input.value);
    problem.hidden = !issue;
    setText(problem, issue);
    setText(submit, chosenPair() ? 'Give clue' : 'Pick a pair');
    submit.disabled = !socket.connected || !view?.can_clue || !chosenPair() || !input.value.trim() || Boolean(issue);
  }
  input.addEventListener('input', updateSubmit);
  form.onsubmit = event => {
    event.preventDefault();
    const pair = chosenPair();
    if (!submit.disabled && pair) Party.send({ clue: input.value.trim(), card: pair[0] });
  };

  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  function renderScoring(scoring) {
    const list = panel.querySelector('.cx-scoring');
    const key = JSON.stringify(scoring);
    if (!scoring || list.dataset.key === key) return;
    list.dataset.key = key;
    const item = (lead, text) => {
      const li = document.createElement('li');
      li.append(Object.assign(document.createElement('strong'), { textContent: lead }), ' ', text);
      return li;
    };
    list.replaceChildren(
      item('Find the pair:', '+' + pointsText(scoring.found) + ', for both anime (one isn’t enough).'),
      item('Clue Giver:', '+' + pointsText(scoring.everyone) + ' when everyone finds it, +' + pointsText(scoring.half)
        + ' when at least half do, +' + pointsText(scoring.anyone) + ' when anyone does.'));
  }

  function renderClue() {
    clueBox.hidden = !view.clue || !['guess', 'reveal', 'answer'].includes(view.phase);
    if (clueBox.hidden) return;
    setText(clueBox.querySelector('.cx-clue-word'), '“' + view.clue + '”');
    const from = clueBox.querySelector('.cx-clue-from');
    const key = JSON.stringify([view.giver, view.colors?.[view.giver], view.role]);
    if (from.dataset.key !== key) {
      from.dataset.key = key;
      from.replaceChildren(...(view.role === 'giver' ? ['your clue'] : ['from ', chip(view.giver)]));
    }
  }

  function renderPairs() {
    pairsBox.hidden = !view.can_clue || !(view.pairs || []).length;
    if (pairsBox.hidden) return;
    const key = JSON.stringify([view.pairs, chosen, socket.connected]);
    if (pairsBox.dataset.key === key) return;
    pairsBox.dataset.key = key;
    pairsBox.replaceChildren(...view.pairs.map((pair, index) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'cx-pair';
      button.disabled = !socket.connected;
      button.dataset.selected = index === chosen;
      button.setAttribute('aria-label', 'Link ' + pair.map(id => cardOf(id)?.title || '').join(' and '));
      button.onclick = () => { chosen = index; render(view, false); input.focus({ preventScroll: true }); };
      button.append(...pair.map(id => {
        const card = cardOf(id) || { title: '', cover: '' };
        const box = document.createElement('span');
        box.className = 'cx-pair-card';
        const image = document.createElement('img');
        image.src = card.cover;
        image.alt = '';
        const name = document.createElement('span');
        name.textContent = card.title;
        box.append(image, name);
        return box;
      }));
      return button;
    }));
  }

  function renderGrid() {
    const grid = panel.querySelector('.cx-grid');
    gridShelf.hidden = !(view.grid || []).length || ['recap', 'finished'].includes(view.phase);
    if (gridShelf.hidden) return;
    const picks = view.own_picks || [];
    const heading = view.can_guess ? 'Tap the 2 anime the clue links · ' + picks.length + '/2 picked'
      : view.can_clue ? 'The grid: make sure your clue doesn’t fit the others better' : 'The grid';
    setText(gridShelf.querySelector('h3'), heading);
    const pair = view.phase === 'answer' ? (view.pair || []) : [];
    const mine = view.role === 'giver' ? (view.pair || chosenPair() || []) : [];
    const pickers = new Map();
    for (const entry of view.picks || []) {
      for (const card of entry.cards) pickers.set(card, [...(pickers.get(card) || []), entry.name]);
    }
    const key = JSON.stringify([view.grid.map(card => card.id), view.phase, picks, pair, mine, view.fresh, view.picks,
      view.can_guess, view.colors, socket.connected]);
    if (grid.dataset.key === key) return;
    grid.dataset.key = key;
    grid.replaceChildren(...view.grid.map(card => {
      const box = document.createElement(view.can_guess ? 'button' : 'div');
      box.className = 'cx-card';
      if (view.can_guess) {
        box.type = 'button';
        box.disabled = !socket.connected;
        box.setAttribute('aria-pressed', picks.includes(card.id));
        box.onclick = () => Party.send({ card: card.id });
      } else {
        box.onclick = () => Party.preview(card);
      }
      box.dataset.new = (view.fresh || []).includes(card.id);
      box.dataset.picked = picks.includes(card.id) && !pair.length;
      box.dataset.mine = mine.includes(card.id) && !pair.length;
      box.dataset.pair = pair.includes(card.id);
      box.dataset.wrong = pair.length === 2 && picks.includes(card.id) && !pair.includes(card.id);   // once both are out
      box.dataset.dim = pair.length > 0 && !pair.includes(card.id) && !picks.includes(card.id);
      const image = document.createElement('img');
      image.src = card.cover;
      image.alt = card.title;
      image.loading = 'lazy';
      const name = document.createElement('span');
      name.textContent = card.title;
      box.append(image, name);
      const names = pickers.get(card.id);
      if (names) {
        const row = document.createElement('div');
        row.className = 'cx-pickers';
        row.append(...names.map(name => chip(name)));
        box.append(row);
      }
      if (view.can_guess) box.append(Party.zoomButton(card));
      return box;
    }));
  }

  function renderResult() {
    let parts = null;
    const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
    if (view.phase === 'answer' && (view.pair || []).length === 1) {      // the pair comes out one anime at a time
      parts = ['The first anime: ', bold(cardOf(view.pair[0])?.title || ''), '…'];
    } else if (view.phase === 'answer' && view.pair) {
      const [first, second] = view.pair.map(id => cardOf(id)?.title || '');
      parts = ['The pair was ', bold(first), ' and ', bold(second), '. '];
      const found = view.found || [];
      if (view.role === 'guesser') {
        parts.push(found.includes(playerName) ? 'You found it!' : (view.own_picks || []).length ? 'Not this time.' : 'You didn’t pick.');
      } else if (view.role === 'giver') {
        parts.push(found.length ? 'Your clue landed.' : 'Nobody found it.');
      }
      if (found.length) parts.push(document.createElement('br'), 'Found by ', ...found.map(name => chip(name)));
      if ((view.awards || []).length) {
        parts.push(document.createElement('br'), ...view.awards.map(award => chip(award.name, award.name + ' +' + award.points)));
      }
    }
    result.hidden = !parts;
    if (parts) {
      const key = JSON.stringify([view.turn, view.pair, view.found, view.awards, view.colors, view.own_picks]);
      if (result.dataset.key !== key) {
        result.dataset.key = key;
        result.replaceChildren(...parts);
      }
    }
  }

  function render(snapshot, fresh) {
    view = snapshot;
    if (fresh && view.phase === 'clue') { input.value = ''; chosen = null; }
    if (chosen !== null && !(view.pairs || [])[chosen]) chosen = null;
    renderScoring(view.scoring);
    const giver = view.role === 'giver';
    const titles = { lobby: 'Get ready', waiting: 'Next round', clue: giver ? 'Link two anime' : 'Waiting for the clue',
      guess: giver ? 'Your clue is out' : 'Find the pair', reveal: 'The picks', answer: 'The answer',
      recap: 'Round scores', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Crossover');
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const ready = view.ready + '/' + view.guessing + ' ready.';
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || view.status || 'The next round starts soon.',
      clue: (view.status ? view.status + ' ' : '') + (giver
        ? 'Pick a pair and give a one-word clue that links them: the story, characters, studio, year, or just the '
          + 'covers. No words from their titles.'
        : view.role ? (view.giver || 'The Clue Giver') + ' is picking a pair and a clue…'
          : 'You’ll be dealt in next round.'),
      guess: (giver ? 'Everyone’s guessing. ' : view.role ? 'Both anime, or no points. You can change your picks until time’s up. '
        : '') + ready,
      reveal: 'Here come the picks…',
      answer: '', recap: 'Round ' + view.round, finished: '',
    }[view.phase] || '';
    setText(panel.querySelector('.pp-info'), info);
    form.hidden = !view.can_clue;
    if (view.can_clue) updateSubmit();
    else problem.hidden = true;
    renderClue();
    renderPairs();
    renderResult();
    renderGrid();
  }

  Party.register('crossover', {
    panel, render, title: 'Crossover',
    reset: () => { chosen = null; },
    acting: v => v.can_clue || (v.can_guess && (v.own_picks || []).length < 2),
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
