"""Bingo on the player page: the call (its cover to enlarge, its title, its facts at the reveal), your own board to tap
(every square named, yours filled in your colour, your pick picked out), and everyone's grids small
(shared parts in party_html). Grids come as lists of filled squares, so each update stays small on the tunnel."""

HTML = r"""
<style>
  #bingo .bg-workspace { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; align-items: start }
  @container party-content (min-width: 620px) {
    #bingo .bg-workspace:has(.bg-call-shelf:not([hidden])) { grid-template-columns: minmax(0, 2fr) minmax(0, 3fr) }
  }
  #bingo .bg-call { display: flex; gap: 12px; align-items: flex-start; padding: 10px; background: #1a1a1a;
    border: 1px solid #2a2a2a; border-radius: 8px }
  #bingo .bg-cover { position: relative; flex: none; width: 96px }
  #bingo .bg-cover img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain; background: #000;
    border-radius: 5px; cursor: zoom-in }
  #bingo .bg-cover img:not([src]) { visibility: hidden }
  #bingo .bg-call-body { min-width: 0; flex: 1 }
  #bingo .bg-count { margin: 0; color: #aaa; font-size: .85em; font-weight: 700; letter-spacing: .04em }
  #bingo .bg-title { margin: 2px 0 6px; font-weight: 700; font-size: 1.1em; overflow-wrap: anywhere }
  #bingo .bg-facts { margin: 0; font-weight: 600 }
  #bingo .bg-genres { margin: 2px 0 0; color: #aaa; font-size: .9em }
  #bingo .bg-facts:empty, #bingo .bg-genres:empty { display: none }
  #bingo .bg-result { margin: 8px 0 0; padding: 4px 10px; border-radius: 5px; display: inline-block; font-weight: 800 }
  #bingo .bg-result[data-outcome="right"], #bingo .bg-result[data-outcome="free"] { background: #24a048; color: #fff }
  #bingo .bg-result[data-outcome="wrong"] { background: #d63434; color: #fff }
  #bingo .bg-result[data-outcome="no-pick"] { background: #4e4e58; color: #fff }
  #bingo .bg-result[data-outcome="bingo"] { background: #f0bc34; color: #000 }
  #bingo .bg-result:empty { display: none }
  #bingo .bg-board { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 4px }
  #bingo .bg-board button { position: relative; aspect-ratio: 1 / .92; min-width: 0; padding: 2px; border: 2px solid #333;
    border-radius: 6px; background: #161618; color: #fff; font: inherit; font-size: clamp(.58em, 2.6cqi, .85em);
    font-weight: 700; line-height: 1.12; hyphens: auto; overflow-wrap: anywhere; cursor: default;
    transition: background .15s, border-color .15s }
  #bingo .bg-board[data-placing="true"] button:not([data-filled="true"]) { cursor: pointer }
  #bingo .bg-board[data-placing="true"] button:not([data-filled="true"]):hover { border-color: #888 }
  #bingo .bg-board button[data-wild="true"] { background: #3e3e48 }
  #bingo .bg-board button[data-wild="true"] small { display: block; font-weight: 600; opacity: .8 }
  #bingo .bg-board button[data-filled="true"] { background: var(--mine-bg, #2a6a2a); color: var(--mine-text, #fff) }
  #bingo .bg-board button[data-filled="true"]::after { content: ''; position: absolute; top: 4px; right: 4px; width: 7px;
    height: 7px; border-radius: 50%; background: currentColor }
  #bingo .bg-board button[data-line="true"] { box-shadow: inset 0 0 0 3px #f0bc34 }
  #bingo .bg-board button[data-pick="true"] { border-color: #f0bc34; background: #4a3c10; color: #fff;
    animation: bg-pulse 1.2s ease-in-out infinite }
  #bingo .bg-board button[data-fit="true"] { border-color: #f0bc34 }
  #bingo .bg-board button[data-result="right"], #bingo .bg-board button[data-result="free"] { border-color: #fff;
    border-width: 3px }
  #bingo .bg-board button[data-result="wrong"] { background: #d63434; border-color: #fff; color: #fff }
  #bingo .bg-board button:disabled { opacity: 1; color: inherit }
  @keyframes bg-pulse { 50% { border-color: #fff } }
  @media (prefers-reduced-motion: reduce) { #bingo .bg-board button[data-pick="true"] { animation: none } }
  #bingo .bg-pick { margin: 8px 0 0; color: #ddd }
  #bingo .bg-note { margin: 8px 0 0; color: #aaa; font-size: .9em; line-height: 1.4 }
  #bingo .bg-pick:empty, #bingo .bg-note:empty { display: none }
  #bingo .bg-grids { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px;
    grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)) }
  #bingo .bg-grids > li { padding: 8px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px; min-width: 0 }
  #bingo .bg-grids > li[data-you="true"] { border-color: #888 }
  #bingo .bg-grids .pp-chip { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
  #bingo .bg-grids > li[data-ready="true"] .pp-chip { outline: 1px solid #aae4b3 }
  #bingo .bg-mini { position: relative; display: grid; grid-template-columns: repeat(5, 1fr); gap: 2px; margin: 6px 0 0 }
  #bingo .bg-grids > li[data-ready="true"] .bg-mini::after { content: 'READY'; position: absolute; inset: 0;
    display: grid; place-items: center; background: #0009; color: #aae4b3; font-size: .8em; font-weight: 800 }
  #bingo .bg-mini span { aspect-ratio: 1; border-radius: 2px; background: #2a2a2e }
  #bingo .bg-mini span[data-wild="true"] { background: #3e3e48 }
  #bingo .bg-mini span[data-line="true"] { outline: 2px solid #f0bc34; outline-offset: -2px }
  #bingo .bg-mini span[data-result="right"], #bingo .bg-mini span[data-result="free"] { outline: 2px solid #fff;
    outline-offset: -2px }
  #bingo .bg-mini span[data-result="wrong"] { background: #d63434 }
  #bingo .bg-tag { display: block; margin: 5px 0 0; color: #aaa; font-size: .8em; font-weight: 700 }
  #bingo .bg-tag[data-kind="bingo"] { color: #f0bc34 }
  #bingo .bg-results { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px }
  #bingo .bg-results li { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; padding: 8px 10px;
    background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px }
  #bingo .bg-results .bg-meta { color: #aaa; font-size: .9em }
  #bingo .bg-results .bg-sum { flex: 1 1 8em; color: #ccc }
  #bingo .bg-results .bg-points { padding: 2px 10px; border-radius: 5px; background: #3cc85a; color: #000; font-weight: 800 }
  #bingo .bg-results .bg-points[data-points="0"] { background: #555; color: #fff }
</style>
<section id="bingo" class="party-panel" hidden aria-label="Bingo" lang="en">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Bingo</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="bg-rules"></ol>
    <h4>Scoring</h4>
    <ul class="bg-scoring"></ul>
  </div>
  <div class="bg-workspace">
    <section class="pp-shelf bg-call-shelf" hidden>
      <h3>The call</h3>
      <div class="bg-call">
        <div class="bg-cover"><img alt="" referrerpolicy="no-referrer"></div>
        <div class="bg-call-body">
          <p class="bg-count"></p>
          <p class="bg-title"></p>
          <p class="bg-facts"></p>
          <p class="bg-genres"></p>
          <p class="bg-pick" role="status"></p>
          <p class="bg-result" role="status"></p>
        </div>
      </div>
    </section>
    <section class="pp-shelf bg-board-shelf" hidden>
      <h3>Your board</h3>
      <div class="bg-board" role="group" aria-label="Your board"></div>
      <p class="bg-note"></p>
    </section>
  </div>
  <section class="pp-shelf bg-results-shelf" hidden><h3>The round</h3><ul class="bg-results"></ul></section>
  <section class="pp-shelf bg-grids-shelf" hidden><h3>Everyone’s grids</h3><ul class="bg-grids"></ul></section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('bingo');
  const { chip, setText } = Party;
  const $ = selector => panel.querySelector(selector);
  const SIZE = 5, MID = 12;
  const LINES = [];
  for (let r = 0; r < SIZE; r++) LINES.push([0, 1, 2, 3, 4].map(c => r * SIZE + c));
  for (let c = 0; c < SIZE; c++) LINES.push([0, 1, 2, 3, 4].map(r => r * SIZE + c));
  LINES.push([0, 6, 12, 18, 24], [4, 8, 12, 16, 20]);
  const ROUND = ['board', 'call', 'reveal', 'results'];
  let view = null, latest = null, receivedAt = 0, revealTimer = null;

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const span = (className, text) => Object.assign(document.createElement('span'), { className, textContent: text });
  const item = (...parts) => {
    const li = document.createElement('li');
    li.append(...parts);
    return li;
  };
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const bingosText = count => count + (count === 1 ? ' bingo' : ' bingos');
  const ordinal = place => place + (place % 100 >= 11 && place % 100 <= 13 ? 'th'
    : ({ 1: 'st', 2: 'nd', 3: 'rd' }[place % 10] || 'th'));
  const squareText = cell => cell === MID ? 'the wildcard' : (view.board?.[cell]?.text || '');
  const linesOf = filled => {
    const set = new Set(filled);
    return LINES.filter(line => line.every(cell => set.has(cell)));
  };

  // The screen shows the picks first and the bingo line later. Match both beats using the server's timing.
  function holdReveal(snapshot) {
    clearTimeout(revealTimer);
    const timing = snapshot.reveal_timing;
    if (!timing) return snapshot;
    const elapsed = snapshot.paused ? 0 : performance.now() - receivedAt;
    const resultWait = timing.result_in * 1000 - elapsed;
    const bingoWait = timing.bingo_in * 1000 - elapsed;
    const holdResult = resultWait > 0;
    const holdBingo = bingoWait > 0;
    if (!holdResult && !holdBingo) return snapshot;
    if (!snapshot.paused) {
      const wait = holdResult ? resultWait : bingoWait;
      revealTimer = setTimeout(() => render(latest), wait + 20);
    }
    const players = snapshot.players.map(row => {
      const [cell, outcome] = row.result || [];
      const filled = holdResult && ['right', 'free'].includes(outcome)
        ? row.filled.filter(spot => spot !== cell) : row.filled;
      return { ...row, filled, result: holdResult ? undefined : row.result,
        new_bingo: !holdBingo && row.new_bingo, bingo: holdBingo && row.new_bingo ? null : row.bingo };
    });
    const mine = players.find(row => row.you);
    return {
      ...snapshot, held: holdResult, players,
      fits: holdResult ? [] : snapshot.fits,
      facts: holdResult ? [] : snapshot.facts,
      genres: holdResult ? '' : snapshot.genres,
      new_bingos: holdBingo ? [] : snapshot.new_bingos,
      bingos: holdBingo ? snapshot.bingos - snapshot.new_bingos.length : snapshot.bingos,
      own: snapshot.own && mine ? { ...snapshot.own, filled: mine.filled, bingo: mine.bingo } : snapshot.own,
    };
  }

  function renderRules() {
    const scoring = view.scoring;
    const key = JSON.stringify(scoring);
    const rules = $('.bg-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    rules.replaceChildren(
      item('Everyone has ', bold('the same 5×5 board'), ': 24 categories around a ', bold('wildcard middle'),
        ' that takes any anime, once.'),
      item('Each call is an anime, with its theme. You have ', bold(scoring.place + ' seconds'), ' to put it on ',
        bold('a square it fits'), '. Tap another square to move it until time’s up.'),
      item('At the reveal the squares it fits light up. A right pick fills its square; a wrong one just doesn’t.'),
      item(bold('Five in a row is bingo:'), ' a row, a column or a diagonal.'),
      item('A round ends after 1 bingo at 2 or 3 players, 2 at 4 or 5, 3 from 6 players on, or after '
        + scoring.calls + ' calls. ', bold('A new board each round.')));
    $('.bg-scoring').replaceChildren(
      item('Bingos rank first, in the order they came (on the same call, tied). Then everyone else, by squares filled.'),
      item(bold('Each round:'), ' first place +' + pointsText(scoring.points) + ', last place nothing, and the places '
        + 'between evenly spread, to the nearest point. Ties share their places’ points, rounded down.'));
  }

  function renderCall() {
    const shelf = $('.bg-call-shelf');
    const call = view.call;
    shelf.hidden = !ROUND.includes(view.phase);
    if (shelf.hidden) return;
    const image = $('.bg-cover img');
    if (call) {
      if (image.getAttribute('src') !== call.cover) image.src = call.cover;
      image.alt = call.title;
      image.onclick = () => Party.preview({ cover: call.cover, title: call.title });
    } else {
      image.removeAttribute('src');
      image.onclick = null;
    }
    setText($('.bg-count'), call ? 'CALL ' + view.call_number + ' OF ' + view.call_limit
      : 'ROUND ' + (view.round_number || 1));
    setText($('.bg-title'), call ? call.title : view.phase === 'board' ? 'A new board' : 'Round over');
    setText($('.bg-facts'), view.phase === 'reveal' ? view.facts.join(' · ')
      : view.phase === 'board' ? bingosText(view.needed) + ' end the round.' : view.phase === 'results'
        ? view.call_number + ' calls · ' + bingosText(view.bingos) : '');
    setText($('.bg-genres'), view.phase === 'reveal' ? view.genres : '');
    const own = view.own;
    let pick = '';
    if (view.phase === 'call' && own) {
      if (own.bingo) pick = 'Bingo, ' + ordinal(own.bingo) + '! You sit back until the round ends.';
      else if (own.pick !== -1) pick = 'Your pick: ' + squareText(own.pick) + '.';
    }
    setText($('.bg-pick'), pick);
    const result = $('.bg-result');
    const mine = view.players.find(row => row.you);
    let text = '', outcome = '';
    if (view.phase === 'reveal' && !view.held && mine?.result) {
      const [cell, how] = mine.result;
      outcome = mine.new_bingo ? 'bingo' : how || 'no-pick';
      text = mine.new_bingo ? 'BINGO! ' + ordinal(mine.bingo).toUpperCase()
        : how === 'right' ? 'Placed on ' + squareText(cell)
          : how === 'free' ? 'Placed on the wildcard'
            : how === 'wrong' ? 'Doesn’t fit: ' + squareText(cell) : 'No pick';
    }
    result.dataset.outcome = outcome;
    setText(result, text);
  }

  function renderBoard() {
    const shelf = $('.bg-board-shelf');
    const own = view.own;
    shelf.hidden = !own || !view.board;
    if (shelf.hidden) return;
    const board = $('.bg-board');
    const key = JSON.stringify(view.board);
    if (board.dataset.key !== key) {
      board.dataset.key = key;
      board.replaceChildren(...view.board.map((square, cell) => {
        const button = document.createElement('button');
        button.type = 'button';
        if (cell === MID) {
          button.dataset.wild = 'true';
          button.append('WILD', Object.assign(document.createElement('small'), { textContent: 'Any anime' }));
        } else button.textContent = square.text;
        button.onclick = () => {
          const own = view?.own;
          if (own?.can_place && !own.filled.includes(cell) && own.pick !== cell) Party.send({ cell });
        };
        return button;
      }));
    }
    const colors = view.colors?.[view.players.find(row => row.you)?.name] || {};
    board.style.setProperty('--mine-bg', colors.bg || '#2a6a2a');
    board.style.setProperty('--mine-text', colors.text || '#fff');
    board.dataset.placing = own.can_place;
    const filled = new Set(own.filled);
    const lined = new Set(own.bingo ? linesOf(own.filled).flat() : []);
    const fits = new Set(view.phase === 'reveal' ? view.fits : []);
    const mine = view.players.find(row => row.you);
    const [resultCell, resultHow] = view.phase === 'reveal' && mine?.result ? mine.result : [null, null];
    [...board.children].forEach((button, cell) => {
      button.dataset.filled = filled.has(cell);
      button.dataset.line = lined.has(cell);
      button.dataset.pick = view.phase === 'call' && own.pick === cell;
      button.dataset.fit = fits.has(cell) && !filled.has(cell);
      button.dataset.result = cell === resultCell ? resultHow : '';
      button.disabled = !socket.connected || !own.can_place || filled.has(cell);
      const label = cell === MID ? 'Wildcard: any anime' : view.board[cell].text;
      button.setAttribute('aria-label', label + (filled.has(cell) ? ', filled' : '')
        + (button.dataset.pick === 'true' ? ', your pick' : '') + (fits.has(cell) ? ', it fits' : ''));
    });
    setText($('.bg-note'), view.phase !== 'call' || own.bingo ? ''
      : own.can_place ? 'Tap a square it fits. Tap another square to move it until time’s up. '
        + (own.wild ? 'The wildcard middle takes any anime, once.' : '')
        : 'Time’s up: the reveal is next.');
  }

  function renderGrids() {
    const shelf = $('.bg-grids-shelf');
    const rows = ROUND.includes(view.phase) ? view.players : [];
    shelf.hidden = !rows.length;
    const list = $('.bg-grids');
    const key = JSON.stringify([rows, view.colors, view.phase, view.held]);
    if (shelf.hidden || list.dataset.key === key) return;
    list.dataset.key = key;
    list.replaceChildren(...rows.map(row => {
      const li = item(chip(row.name, row.you ? row.name + ' (you)' : row.name));
      li.dataset.you = row.you;
      const ready = view.phase === 'call' && row.placed && !row.away;
      li.dataset.ready = ready;
      const colors = view.colors?.[row.name] || {};
      const filled = new Set(row.filled);
      const lined = new Set(row.bingo ? linesOf(row.filled).flat() : []);
      const [resultCell, resultHow] = view.phase === 'reveal' && row.result ? row.result : [null, null];
      const mini = document.createElement('div');
      mini.className = 'bg-mini';
      mini.setAttribute('aria-hidden', 'true');
      mini.replaceChildren(...Array.from({ length: SIZE * SIZE }, (_, cell) => {
        const spot = document.createElement('span');
        if (filled.has(cell)) spot.style.background = colors.bg || '#2a6a2a';
        else if (cell === MID) spot.dataset.wild = 'true';
        if (lined.has(cell)) spot.dataset.line = 'true';
        if (cell === resultCell && resultHow) spot.dataset.result = resultHow;
        return spot;
      }));
      li.append(mini);
      let tag = '', kind = '';
      if (row.bingo) { tag = 'BINGO · ' + ordinal(row.bingo).toUpperCase(); kind = 'bingo'; }
      else if (view.phase === 'reveal' && row.result && !view.held) {
        tag = { right: 'placed', free: 'placed', wrong: 'missed' }[row.result[1]] || 'no pick';
      } else tag = row.filled.length + (row.filled.length === 1 ? ' square' : ' squares');
      if (row.away) tag += ' · away';
      const label = span('bg-tag', tag);
      if (kind) label.dataset.kind = kind;
      li.append(label);
      li.setAttribute('aria-label', row.name + ': ' + (ready ? 'ready, ' : '') + tag + ', ' + row.filled.length + ' filled');
      return li;
    }));
  }

  function renderResults() {
    const shelf = $('.bg-results-shelf');
    const rows = ['results', 'recap', 'finished'].includes(view.phase) ? view.players.filter(row => row.result_row) : [];
    shelf.hidden = !rows.length;
    const list = $('.bg-results');
    const key = JSON.stringify([rows, view.colors]);
    if (shelf.hidden || list.dataset.key === key) return;
    list.dataset.key = key;
    const ordered = [...rows].sort((a, b) => a.result_row.place - b.result_row.place);
    list.replaceChildren(...ordered.map(row => {
      const result = row.result_row;
      const points = span('bg-points', '+' + pointsText(result.points));
      points.dataset.points = result.points;
      return item(span('bg-meta', ordinal(result.place)), chip(row.name),
        span('bg-sum', (result.bingo ? 'Bingo · ' : '') + result.filled + (result.filled === 1 ? ' square' : ' squares')),
        points);
    }));
  }

  function render(snapshot) {
    if (snapshot !== latest) receivedAt = performance.now();
    latest = snapshot;
    view = holdReveal(snapshot);
    renderRules();
    const own = view.own;
    const mine = view.players.find(row => row.you);
    const fits = view.fits.length;
    const titles = { lobby: 'Get ready', waiting: 'Next round', board: 'A new board', results: 'Round over',
                     recap: 'Round results', finished: 'Final standings' };
    let title = titles[view.phase] || 'Bingo';
    if (view.phase === 'call') title = own?.bingo ? 'Bingo!' : own ? 'Where does it go?' : 'The call';
    else if (view.phase === 'reveal') {
      title = view.held ? 'The reveal' : mine?.new_bingo ? 'Bingo!' : 'It fits ' + fits + (fits === 1 ? ' square' : ' squares');
    }
    setText($('.pp-title'), title);
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const roundText = view.round_number ? 'Round ' + view.round_number + (view.ends.rounds ? ' of ' + view.ends.rounds : '') + ' · ' : '';
    let info = '';
    if (view.watching) info = roundText + 'This round started before you joined. You’ll play from the next one.';
    else if (view.phase === 'lobby') {
      info = (view.status ? view.status + ' ' : '') + view.active_players + ' joined. '
        + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
    } else if (view.phase === 'waiting') info = needMore || view.status || 'The next round starts soon.';
    else if (view.phase === 'board') info = roundText + 'The same board for everyone. Read it before the first call.';
    else if (view.phase === 'call') info = roundText + bingosText(view.bingos) + ' of ' + view.needed + ' so far.';
    else if (view.phase === 'reveal') {
      info = view.held ? 'The squares it fits are lighting up on the screen…'
        : (view.new_bingos.length ? 'Bingo: ' + view.new_bingos.join(', ') + '. ' : '')
          + bingosText(view.bingos) + ' of ' + view.needed + '.';
    } else if (view.phase === 'results') info = roundText + (view.last_turn ? 'Final standings next.' : 'Standings next.');
    else if (view.phase === 'recap') info = roundText + (view.last_turn ? 'Final standings next.' : 'A new board next.');
    setText($('.pp-info'), info);
    renderCall();
    renderBoard();
    renderResults();
    renderGrids();
  }

  Party.register('bingo', {
    panel, render, title: 'Bingo',
    acting: v => Boolean(v.own?.can_place),
    standings: v => v.phase === 'recap' ? { heading: 'Overall standings', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
